"""Publish verified sports boards independently of a failed tennis listing.

Reuse the already executed four-sport collection. A separate Git index keeps
failed tennis writes, old archives and all unrelated assets outside this commit.
"""
import argparse
import datetime as dt
import gzip
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo('Asia/Bangkok')
SPORTS = ('football', 'basketball', 'volleyball', 'badminton')
INDEX = 'sports-daily/index.json'
HEALTH = 'sports-daily/hourly-recovery.json'
BACKOFF = 'data/sports-source-backoff.json'
BADMINTON_QUOTAS = ('data/badminton-sportsapi-quota.json', 'data/badmintonapi-free-quota.json')
FOOTBALL_ARCHIVE = 'sports-detail/football'
FOOTBALL_MASTER = f'{FOOTBALL_ARCHIVE}/league-master.json.gz'
TERMINAL = {'completed', 'cancelled', 'postponed', 'abandoned', 'walkover', 'retired'}
HOSTS = {
    'AiScore': 'www.aiscore.com',
    'ESPN': 'site.api.espn.com',
    'Scores24': 'scores24.live',
    'Betapilive': 'stats.betapilive.com',
}
FIXTURE_HOSTS = {
    'AiScore': {'www.aiscore.com'},
    'SportsAPI': {'api.sportsapi.app'},
    'Badminton API': {'api.badmintonapi.com'},
    'ESPN': {'www.espn.com', 'espn.com', HOSTS['ESPN']},
    'Scores24': {HOSTS['Scores24']},
    'Betapilive': {HOSTS['Betapilive']},
}
VB_CALENDAR = runpy.run_path(str(ROOT/'scripts/volleyball-calendar.py'))
BASKETBALL_WINDOW = runpy.run_path(str(ROOT/'scripts/basketball-daily-window.py'))
TIPOFFS = runpy.run_path(str(ROOT/'scripts/basketball-tipoff-recovery.py'))
BASKETBALL_RECORDS = runpy.run_path(str(ROOT/'scripts/basketball-scoreboard-records.py'))
BASKETBALL_PREVIOUS = runpy.run_path(str(ROOT/'scripts/basketball-previous-season.py'))
BASKETBALL_SCORES24 = runpy.run_path(str(ROOT/'scripts/basketball-scores24-tables.py'))
BASKETBALL_CLOSE = runpy.run_path(str(ROOT/'scripts/basketball-final-prices.py'))
BASKETBALL_ESPN_FORM = runpy.run_path(str(ROOT/'scripts/basketball-espn-form.py'))
BASKETBALL_FINALS = runpy.run_path(str(ROOT/'scripts/basketball-past-finals.py'))
BASKETBALL_INTERNATIONAL = runpy.run_path(str(ROOT/'scripts/basketball-international-tables.py'))
BASKETBALL_DIVISION = runpy.run_path(str(ROOT/'scripts/basketball-espn-division.py'))
BASKETBALL_ARCHIVE = runpy.run_path(str(ROOT/'scripts/basketball-archive-form.py'))
PREVIOUS_FILE = 'data/previous-league-tables.json.gz'
SPORT_CONTEXT = runpy.run_path(str(ROOT/'scripts/sports-context.py'))
FOOTBALL_RULES = runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
PRIOR_FORM = runpy.run_path(str(ROOT/'scripts/prepare-independent.py'))['prior_form']
PREVIOUS_RANKS = runpy.run_path(str(ROOT/'scripts/team-match-form.py'))['previous_ranks']
RESULTS = runpy.run_path(str(ROOT/'scripts/badminton-yesterday-results.py'))
ORDER = runpy.run_path(str(ROOT/'scripts/badminton-order-of-play.py'))
RECEIPTS = runpy.run_path(str(ROOT/'scripts/badminton-daily-sources.py'))
FIXTURE_HOSTS['BWF import'] = ORDER['HOSTS']
VALID_GAMES = runpy.run_path(str(ROOT/'scripts/badminton-data-quality.py'))['valid_games']
PLAN = runpy.run_path(str(ROOT / 'scripts/preflight-independent-sports.py'))


def instant(value):
    try:
        stamp = dt.datetime.fromisoformat(value)
        return stamp if stamp.tzinfo is not None else None
    except (ValueError, TypeError):
        return None


def encoded(doc):
    return json.dumps(doc, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def load(raw, zipped=False):
    return json.loads(gzip.decompress(raw) if zipped else raw)


def board_rows(board, sport, day):
    if board.get('sport') != sport or board.get('date') != day:
        raise ValueError('incorrect_board_identity')
    return PLAN['rows_by_id'](board.get('matches'), day)


def receipt(report, day):
    if not isinstance(report, dict) or report.get('date') != day or report.get('status') not in ('ok', 'partial'):
        return None
    hostname = HOSTS.get(report.get('provider'))
    source = report.get('source')
    if not hostname or not isinstance(source, str):
        return None
    url = urlsplit(source)
    if url.scheme != 'https' or url.netloc != hostname:
        return None
    count = report.get('accepted', report.get('matches'))
    if type(count) is not int or count < 0:
        return None
    return report['provider'], count


def football_source(report, day, stamp):
    """Bind an upcoming receipt to the exact football board collected in this run."""
    if (report.get('date') != day or report.get('retainedObservation') or 'sourceBoardDate' in report
            or report.get('scope', 'board') != 'board' or report.get('checkedAt', stamp) != stamp):
        return False
    provider = report.get('provider')
    if provider == 'ESPN':
        expected = ('https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard'
                    '?dates=' + day.replace('-', '') + '&limit=1000')
        if report.get('feed') != 'soccer/all' or report.get('source') != expected:
            return False
        if report.get('status') in ('failed', 'deferred'):
            return True
        starts = report.get('eventStarts')
        # Duplicate IDs collapse in the collector's map, invalidating the count.
        return (report.get('checkedAt') == stamp and isinstance(starts, dict)
                and type(report.get('accepted')) is int and len(starts) == report['accepted'])
    # Page collectors can hit their local budget before constructing a URL.
    # These dated failures can describe availability but never authorize a row.
    if report.get('status') in ('failed', 'deferred') and report.get('source') is None:
        return provider in ('Scores24', 'Betapilive')
    if provider == 'Scores24':
        return report.get('source') == 'https://scores24.live/en/soccer/' + day
    return provider == 'Betapilive' and report.get('source') == 'https://stats.betapilive.com/football/' + day


def football_reports(meta, day, stamp):
    """Preserve the original scoreboard date when a kickoff crosses Bangkok midnight."""
    previous = (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()
    reports = []
    for r in meta.get('sources', []):
        if not isinstance(r, dict):
            continue
        if football_source(r, day, stamp):
            reports.append(r)
        elif (r.get('provider') == 'ESPN' and football_source(r, previous, stamp)
              and r.get('status') in ('ok', 'partial')):
            starts = {mid: value for mid, value in r['eventStarts'].items()
                      if (kick := instant(value)) and kick.astimezone(TZ).date().isoformat() == day}
            if starts:
                finals = r.get('footballFinals')
                reports.append(dict(provider='ESPN', feed='soccer/all', source=r['source'],
                                    date=day, sourceBoardDate=previous, checkedAt=stamp,
                                    status='partial', accepted=len(starts), eventStarts=starts,
                                    footballFinals={k:v for k,v in finals.items() if k in starts}
                                    if isinstance(finals, dict) else {}))
    return reports


def football_day_health(reports, day, stamp, now):
    """Project exact collector receipts. Keep event IDs only in the index for the schedule gate."""
    sources, health = [], []
    for r in reports:
        provider, status = r['provider'], r.get('status')
        if status not in ('ok', 'partial', 'failed', 'deferred'):
            continue
        item = dict(provider=provider, date=day, status=status, checkedAt=stamp)
        if r.get('source'):
            item['source'] = r['source']
        if provider == 'ESPN':
            item['feed'] = 'soccer/all'
            if 'sourceBoardDate' in r:
                item['sourceBoardDate'] = r['sourceBoardDate']
        if status in ('ok', 'partial'):
            verified = receipt(r, day)
            if not verified:
                continue
            if provider == 'Betapilive':
                # Football page stamps may predate this run when a cached page was used.
                pages = r.get('pageProofs')
                if not isinstance(pages, list) or not pages or any(
                        not isinstance(p, dict) or p.get('retainedObservation')
                        or not (checked := instant(p.get('checkedAt')))
                        or not instant(stamp) <= checked <= now for p in pages):
                    continue
            count = verified[1]
            summary = dict(item)
            item['accepted' if provider == 'ESPN' else 'matches'] = count
            if provider == 'ESPN':
                item['eventStarts'] = r['eventStarts']
                count = sum(1 for value in r['eventStarts'].values()
                            if (kick := instant(value)) and kick.astimezone(TZ).date().isoformat() == day)
            summary['reportedRows'] = count
        else:
            if status == 'deferred' or str(r.get('error', '')).startswith((
                    'Conservative source request budget reached', 'Source frequency limit; retry after ',
                    'Source returned HTTP 429; respecting Retry-After',
                    'Deferred to next hourly update: time budget reached', 'Page deferred to next hourly update')):
                item.update(status='deferred', reason='request_budget_or_backoff')
            summary = dict(item)
        sources.append(item)
        health.append(summary)
    return sources, health


def football_rotation(meta, saved, today, now):
    """Keep a single verified ESPN attempt, even when it yielded no publishable fixtures."""
    slot = meta.get('rotatingUpcomingBoard')
    stamp = meta.get('lastAttemptAt')
    if (not isinstance(slot, dict) or slot.get('policy') != 'one_existing_espn_scoreboard_slot'
            or slot.get('horizonDays') != 120 or not PLAN['recent'](stamp, now)):
        return None
    day = slot.get('date')
    try:
        offset = (dt.date.fromisoformat(day) - today).days
    except (TypeError, ValueError):
        return None
    if not 2 <= offset <= 120 or day != (today + dt.timedelta(days=offset)).isoformat():
        return None
    reports = [r for r in meta.get('sources', []) if isinstance(r, dict)
               and r.get('provider') == 'ESPN' and r.get('date') == day]
    observations = meta.get('upcomingEspnObservations')
    entry = observations.get(day) if isinstance(observations, dict) else None
    if (len(reports) != 1 or not football_source(reports[0], day, stamp)
            or not isinstance(entry, dict) or entry.get('attemptedAt') != stamp
            or entry.get('sampledHorizonDays') != offset or entry.get('status') != reports[0].get('status')):
        return None
    source = reports[0]
    status = source.get('status')
    if status not in ('ok', 'partial', 'failed'):
        return None
    previous = saved.get('upcomingEspnObservations') or {}
    prior = previous.get(day, {}) if isinstance(previous, dict) else {}
    if not isinstance(prior, dict):
        return None
    last = instant(prior.get('attemptedAt'))
    if last and last >= instant(stamp):
        return None
    observation = dict(prior, attemptedAt=stamp, sampledHorizonDays=offset, status=status)
    if status != 'failed':
        count = source.get('accepted')
        if (type(count) is not int or count < 0 or entry.get('lastUsableAt') != stamp
                or type(entry.get('lastAccepted')) is not int or entry['lastAccepted'] != count):
            return None
        observation.update(lastUsableAt=stamp, lastAccepted=count)
    # Never import unverified observations for other dates from the candidate index.
    dates = {(today + dt.timedelta(days=n)).isoformat() for n in range(2, 121)}
    retained = {d: v for d, v in previous.items() if d in dates} if isinstance(previous, dict) else {}
    saved['upcomingEspnObservations'] = {**retained, day: observation}
    saved['rotatingUpcomingBoard'] = {k: slot[k] for k in ('date', 'horizonDays', 'policy')}
    for key in ('missingBoardDemand', 'unresolvedSourceDemand'):
        if type(slot.get(key)) is int and slot[key] >= 0:
            saved['rotatingUpcomingBoard'][key] = slot[key]
    return day


def football_future_row(row, reports, stamp):
    """Exclude stale rows carried in an otherwise fresh board and premature results."""
    provider = row.get('provider')
    if (row.get('status') not in ('scheduled', 'cancelled', 'postponed') or row.get('winner') is not None
            or row.get('score') not in (None, [], [None, None])
            or not row['id'].startswith(provider.lower() + '-football-')):
        return False
    if provider == 'Betapilive':
        return any(isinstance(page, dict) and not page.get('retainedObservation')
                   and page.get('checkedAt') == row.get('checkedAt') and instant(row['checkedAt']) >= instant(stamp)
                   for r in reports if r['provider'] == provider for page in r.get('pageProofs', []))
    if provider == 'ESPN':
        starts = [r['eventStarts'][row['id']] for r in reports
                  if r['provider'] == provider and row['id'] in r['eventStarts']]
        if starts != [row['start']] or not re.fullmatch(r'espn-football-[1-9][0-9]*', row['id']):
            return False
    return row.get('checkedAt') == stamp


def football_past_final(row, prior, detail, reports, stamp):
    """Close only the same unfinished fixture on both retained copies."""
    mid, provider = row['id'], row['provider']
    if (not prior or not detail or detail.get('aliasIds', [mid]) != [mid]
            or row.get('status') != 'completed' or not row.get('statusDetail')
            or not mid.startswith(provider.lower() + '-football-')
            or not instant(row['start']) < instant(row['checkedAt'])
            or instant(row['checkedAt']) < instant(stamp)):
        return None
    sources = [r for r in reports if r['provider'] == provider and
               isinstance(r.get('footballFinals'), dict) and mid in r['footballFinals']]
    if len(sources) != 1:
        return None
    proof = sources[0]
    native = mid.split('-football-', 1)[1]
    if not native or any(str(r.get('id')) in (mid, native)
                         for r in proof.get('rejected', []) if isinstance(r, dict)):
        return None
    if provider == 'ESPN' and (not native.isdigit()
            or not re.search('/gameId/' + native + r'([/?#]|$)', row['source'])):
        return None
    if provider == 'Betapilive' and (row['statusDetail'] != 'finished'
            or not row['source'].endswith('-' + native)):
        return None
    if provider == 'Scores24' and not any(isinstance(c, dict) and c.get('provider') == provider
            and c.get('source') == row['source'] and c.get('providerMatchId') == native
            and c.get('teamIds') == [row['aId'], row['bId']] for c in row.get('sourceContexts', [])):
        return None
    fields = ('start', 'checkedAt', 'aId', 'bId', 'source', 'score', 'winner')
    if (proof['footballFinals'][mid] != {k: row.get(k) for k in fields}
            or len(proof['footballFinals']) > receipt(proof, row['date'])[1]
            or provider == 'ESPN' and proof['eventStarts'].get(mid) != row['start']
            or provider == 'Betapilive' and not any(isinstance(p, dict)
                and not p.get('retainedObservation') and p.get('checkedAt') == row['checkedAt']
                for p in proof.get('pageProofs', []))
            or provider != 'Betapilive' and row['checkedAt'] != stamp):
        return None
    if any(r.get('supplemental') or r.get('sourceConflicts') or r.get('genderConflict')
           or r.get('kickoffConfirmed') is False or r.get('source') != row['source']
           or any(not isinstance(p, dict) or p.get('mappingConflict') for p in r.get('alsoReportedBy', []))
           for r in (prior, detail, row)):
        return None
    for retained in (prior, detail):
        before = score_pair(retained.get('score'))
        if (retained.get('status') not in ('live', 'scheduled', 'unconfirmed')
                or retained.get('winner') is not None or not instant(retained.get('checkedAt'))
                or retained.get('score') not in (None, [], [None, None]) and (
                    not before or any(a > b for a,b in zip(before, score_pair(row['score']))))
                or integrate(retained, row, 'football') is None):
            return None
    return {k:row[k] for k in ('status','score','winner','statusDetail','checkedAt')}


def badminton_board_receipt(report, day, now):
    if isinstance(report, dict) and report.get('provider') == 'AiScore':
        if RECEIPTS['aiscore_receipt'](report, day, now):
            return 'AiScore', report['matches']
        return None
    # Persist the actual dated collector evidence, never a timestamp from
    # publication, a cached observation, or a per-fixture detail response.
    if isinstance(report, dict) and report.get('provider') == 'Badminton API':
        stamp = instant(report.get('checkedAt'))
        proofs = report.get('eventProofs')
        if (report.get('publicationApproved') is True and report.get('date') == day
                and report.get('scope') == 'utc_yesterday_results' and not report.get('retainedObservation')
                and report.get('source') == RESULTS['URL'] and report.get('status') == 'partial'
                and stamp and dt.timedelta(0) <= now-stamp <= dt.timedelta(hours=1)
                and isinstance(proofs, dict) and proofs and type(report.get('matches')) is int
                and report['matches'] == len(proofs)):
            return 'Badminton API', len(proofs)
        return None
    if (isinstance(report, dict) and report.get('provider') == 'SportsAPI'):
        stamp = instant(report.get('checkedAt'))
        count = report.get('matches')
        if (report.get('publicationApproved') is True and report.get('date') == day
                and report.get('scope') == 'board' and not report.get('retainedObservation')
                and report.get('source') == 'https://api.sportsapi.app/v2/fixtures'
                and report.get('status') in ('ok', 'partial') and stamp
                and dt.timedelta(0) <= now-stamp <= dt.timedelta(hours=1)
                and type(count) is int and count > 0):
            return 'SportsAPI', count
        return None
    verified = receipt(report, day)
    if not verified or verified[0] not in ('Betapilive', 'Scores24'):
        return None
    stamp = instant(report.get('checkedAt'))
    path = urlsplit(report['source']).path.rstrip('/')
    expected = ('/en' if verified[0] == 'Scores24' else '') + '/badminton/' + day
    if (path != expected or report.get('scope', 'board') != 'board'
            or report.get('retainedObservation') or not stamp
            or not dt.timedelta(0) <= now-stamp <= dt.timedelta(hours=1)):
        return None
    if verified[1] == 0 and (report['status'] != 'ok' or report.get('rejected')
                             or report.get('errors') or report.get('missingPages')):
        return None
    return verified


def badminton_comparison(prior, published, day, now):
    audit = runpy.run_path(str(ROOT / 'scripts/badminton-daily-column-check.py'))['audit']
    day = dt.date.fromisoformat(day)
    old = {r['id']: r for r in prior['matches']}
    new = {r['id']: r for r in published['matches']}
    matched = sorted(old.keys() & new.keys())
    def compare(a, b):
        before = {c['column']: c for c in audit(a, None, day, now)['columns']}
        out = {}
        for c in audit(b, None, day, now)['columns']:
            k = c['column']
            if k in ('rankA', 'rankB', 'rankPointsA', 'rankPointsB'):
                continue
            x = before[k]
            out[k] = dict(beforeAvailable=x['available'], beforeEligible=x['eligible'],
                          beforePct=x['coveragePct'], afterAvailable=c['available'],
                          afterEligible=c['eligible'], afterPct=c['coveragePct'],
                          netAvailableChange=c['available']-x['available'],
                          additionalTo90=max(0, (9*c['eligible']+9)//10-c['available']))
        return out
    return dict(status='observed_snapshot_comparison', beforeRows=len(old), afterRows=len(new),
                matchedFixtureRows=len(matched), newFixtureIds=len(new.keys()-old.keys()),
                removedFixtureIds=len(old.keys()-new.keys()), changedOrIncompleteIdentityRows=0,
                columns=compare(prior, published),
                matchedFixtureColumns=compare(dict(prior, matches=[old[i] for i in matched]),
                                              dict(published, matches=[new[i] for i in matched])),
                rankingScope='private_archive_not_measured', causalRecoveryAttribution=False,
                requestsAttempted=0)

def native_key(sport, row, side):
    identity = row.get(side + 'Id')
    parts = [row.get('provider'), sport, row.get('gender') or '',
             (row.get('discipline') or '') if sport == 'badminton' else '', str(identity)]
    if type(identity) not in (str, int) or str(identity).strip().casefold() in {'', '0', '-1', '-2', 'none', 'null', 'unknown'}:
        return None
    if not all(isinstance(piece, str) and '|' not in piece for piece in parts):
        return None
    return '|'.join(parts)


def score_pair(value):
    if not isinstance(value, list) or len(value) != 2:
        return None
    if not all((type(item) is int and 0 <= item <= 1000) or
               (isinstance(item, str) and re.fullmatch(r'[0-9]{1,3}', item)) for item in value):
        return None
    return [int(item) for item in value]


def verified_row(row, sport, day, providers, now):
    start, checked = instant(row.get('start')), instant(row.get('checkedAt'))
    provider = row.get('provider')
    url = urlsplit(row['source']) if isinstance(row.get('source'), str) else None
    a, b = native_key(sport, row, 'a'), native_key(sport, row, 'b')
    if provider == 'AiScore' and sport not in ('basketball', 'badminton'):
        return False
    if provider == 'SportsAPI':
        if (sport != 'badminton' or not re.fullmatch('sportsapi-badminton-[1-9][0-9]*', str(row.get('id')))
                or row.get('source') != 'https://api.sportsapi.app/v2/fixtures/' + row['id'].rsplit('-', 1)[1]):
            return False
    if (provider not in providers or not url or url.scheme != 'https' or
            url.netloc not in FIXTURE_HOSTS[provider] or
            not re.fullmatch('[A-Za-z0-9_-]+', row['id']) or
            not a or not b or a == b or row.get('sourceConflicts') or
            (row.get('kickoffConfirmed') is False and not (sport == 'basketball' and BASKETBALL_WINDOW['pending_time'](row)))
            or not start or start.astimezone(TZ).date().isoformat() != day or
            not checked or not PLAN['recent'](checked.isoformat(), now)):
        return False
    status = row.get('status')
    if sport == 'football' and status in ('live', 'completed') and start > checked:
        return False
    if status == 'completed':
        score, winner = score_pair(row.get('score')), row.get('winner')
        if score is None:
            return False
        if sport == 'badminton' and sorted(score) not in ([0, 2], [1, 2]):
            return False
        if score[0] == score[1]:
            return sport == 'football' and winner == 'draw'
        return type(winner) is int and winner == (1 if score[0] > score[1] else 2)
    return status in TERMINAL or status in ('scheduled', 'live', 'unconfirmed')


def periods(sport, row):
    parts = row.get('periodScores')
    score = score_pair(row.get('score'))
    if (row.get('status') != 'completed' or row.get('periodScoreConflict') or not score
            or not isinstance(parts, list) or len(parts) != 2 or not all(isinstance(s, list) for s in parts)
            or not 2 <= len(parts[0]) == len(parts[1]) <= 12):
        return None
    pairs = [score_pair(list(pair)) for pair in zip(*parts)]
    if not all(pairs):
        return None
    if sport == 'badminton':
        return pairs if VALID_GAMES(row) else None
    if sport == 'volleyball':
        from volleyball_archive_import_v3 import verified_sets
        discipline = {'teams':'indoor', 'indoor':'indoor', 'beach':'beach'}.get(row.get('discipline'))
        if not discipline or max(score) != (3 if discipline == 'indoor' else 2):
            return None
        try:
            return pairs if verified_sets(parts, *score, discipline) else None
        except ValueError:
            return None
    if sport != 'basketball' or [sum(s) for s in zip(*pairs)] != score:
        return None
    return pairs


def fill_periods(sport, old, new, result):
    if old.get('periodScoreConflict') or new.get('periodScoreConflict'):
        result['periodScoreConflict'] = True
        return
    parts = periods(sport, new)
    if not parts:
        return
    ids = [new['aId'], new['bId']]
    proof = dict(sourceMatchId=new['id'], sourceTeamIds=ids, provider=new['provider'],
                 source=new['source'], checkedAt=new['checkedAt'], basis='native_periods_reconciled_to_final')
    supplied = (new.get('fieldEvidence') or {}).get('periodScores', proof)
    if (not isinstance(supplied, dict) or any(supplied.get(k)!=proof[k] for k in
            ('sourceMatchId','provider','source','checkedAt')) or supplied.get('sourceTeamIds',ids)!=ids):
        return
    existing = old.get('periodScores') or [[], []]
    if not isinstance(existing, list) or len(existing)!=2 or not all(isinstance(s,list) for s in existing):
        return
    if any(len(side)>len(parts) or any(value is not None and str(value)!=str(parts[i][j])
           for i,value in enumerate(side)) for j,side in enumerate(existing)):
        if old.get('status') == 'completed':
            result['periodScoreConflict'] = True
        return
    evidence = dict(result.get('fieldEvidence') or {})
    if not all(len(side)==len(parts) and None not in side for side in existing):
        result['periodScores'] = new['periodScores']
        if sport == 'badminton' and new.get('provider') == 'AiScore' and new.get('gamePointTarget'):
            result.update(gamePointTarget=new['gamePointTarget'], bestOf=new['bestOf'])
        evidence['periodScores'] = supplied
        result['fieldEvidence'] = evidence
    if sport != 'basketball' or result.get('halfScores') or result.get('halfScoreBasis'):
        return
    # Only provider-confirmed competition formats. An OT period must follow a tie.
    formats = {'basketball/mens-college-basketball':2, 'basketball/womens-college-basketball':4,
               'basketball/nba':4, 'basketball/wnba':4, 'basketball/nbl':4, 'basketball/nba-development':4}
    feeds = {c.get('feed') for c in new.get('sourceContexts', []) if isinstance(c, dict)
             and c.get('provider') == new['provider'] == 'ESPN' and c.get('teamIds') == ids
             and c.get('source') == new['source']}
    size = formats.get(next(iter(feeds))) if len(feeds)==1 else None
    if not size or len(parts)<size or any(sum(a-b for a,b in parts[:i]) for i in range(size,len(parts))):
        return
    result['halfScores'] = parts[:2] if size==2 else [[a+b for a,b in zip(*parts[i:i+2])] for i in (0,2)]
    result['halfScoreBasis'] = 'reported_halves' if size==2 else 'verified_quarter_sum'
    evidence['halfScores'] = dict(proof, basis=result['halfScoreBasis'], feed=next(iter(feeds)))
    result['fieldEvidence'] = evidence


def fill_football_metadata(old, new, result):
    meta = new.get('matchMetadata')
    if (new['provider']!='ESPN' or not isinstance(meta,dict) or meta.get('provider')!='ESPN'
            or meta.get('source')!=new['source'] or meta.get('checkedAt')!=new['checkedAt']
            or meta.get('homeAwayVerified') is not True or meta.get('start')!=new['start']
            or meta.get('teamIds')!=[str(new['aId']),str(new['bId'])]
            or new['id']!='espn-football-'+str(meta.get('eventId'))):
        return
    stored = old.get('matchMetadata') or {}
    if not isinstance(stored,dict) or stored and any(stored.get(k)!=meta.get(k) for k in
            ('eventId','source','teamIds','provider','start','homeAwayVerified')):
        return
    if (old.get('kickoffConfirmed') is None and new.get('kickoffConfirmed') is True
            and instant(new['start']) and instant(new['start']).astimezone(TZ).strftime('%H:%M') == new.get('time')):
        result['kickoffConfirmed'] = True
    merged = dict(stored or {k:meta[k] for k in ('provider','source','checkedAt','teamIds','eventId','start','homeAwayVerified')})
    proof = {k:meta[k] for k in ('provider','source','checkedAt','teamIds','eventId','start')}
    for field in ('attendance','neutralSite','officials','lineups','events','regulationHalves','venue'):
        value = meta.get(field)
        if stored.get(field) not in (None, [], {}) or value in (None, [], {}):
            continue
        if field=='regulationHalves':
            scores = value.get('scores') if isinstance(value,dict) else None
            if (new['status']!='completed' or not isinstance(value,dict) or value.get('periods')!=[1,2] or not isinstance(scores,list)
                    or len(scores)!=2 or not all(score_pair(s) for s in scores)
                    or [sum(score_pair(s)) for s in scores]!=score_pair(new.get('score'))):
                continue
        merged[field] = value
        if field == 'regulationHalves':
            merged['regulationHalvesCheckedAt'] = meta['checkedAt']
            merged['regulationHalvesSource'] = meta['source']
        result['fieldEvidence'] = {**result.get('fieldEvidence',{}), 'matchMetadata.'+field:proof}
    result['matchMetadata'] = merged


def complete_football_scope(old, new):
    """Reproduce missing classification from the same ordered native fixture."""
    changed = [k for k in ('gender', 'discipline') if old.get(k) != new.get(k)]
    if not changed:
        return old
    if (any(old.get(k) not in (None, '') or not new.get(k) for k in changed)
            or old.get('source') != new.get('source') or not instant(new.get('checkedAt'))
            or any(r.get('supplemental') or r.get('genderConflict') or r.get('disciplineConflict')
                   or r.get('sourceConflicts') or r.get('kickoffConfirmed') is False
                   or not isinstance(r.get('fieldEvidence', {}), dict)
                   or any(not isinstance(p, dict) or p.get('mappingConflict') for p in r.get('alsoReportedBy') or [])
                   for r in (old, new))):
        return None
    probe = dict(new, fieldEvidence={})
    for key in changed:
        probe.pop(key)
    FOOTBALL_RULES['recover_verified_competition_type'](probe, instant(new['checkedAt']))
    evidence = dict(old.get('fieldEvidence', {}))
    for key in changed:
        proof = probe['fieldEvidence'].get(key)
        if (not proof or new.get('fieldEvidence', {}).get(key) != proof
                or probe.get(key) != new[key] or key in evidence):
            return None
        evidence[key] = proof
    result = {**old, **{k:new[k] for k in changed}, 'fieldEvidence':evidence}
    if ('gender' in changed and new['provider'] == 'ESPN' and not old.get('sourceContexts')
            and new.get('sourceContexts')):
        result['sourceContexts'] = new['sourceContexts']
    return result


def integrate(old, new, sport=None):
    """Keep retained values. Observe an exact fixture and verified forward result."""
    scope = ('id', 'date', 'provider', 'aId', 'bId', 'a', 'b', 'start', 'competition')
    if any(old.get(key) != new.get(key) for key in scope):
        return None
    if (sport == 'badminton' and new.get('provider') == 'AiScore'
            and not new.get('gender') and old.get('gender') in ('men', 'women', 'mixed')
            and old.get('categoryBasis') == 'native_league_stage' and old.get('sourceStage')
            and (old.get('stageEvidence') or old.get('clubEvidence'))
            and old.get('round') == new.get('round') and not new.get('genderConflict')):
        # The rolling list often omits the gender. The same ordered native
        # event keeps its already verified category, including both partners.
        new = dict(new, gender=old['gender'])
    if sport == 'football':
        old = complete_football_scope(old, new)
        if old is None:
            return None
    elif any(old.get(key) != new.get(key) for key in ('gender', 'discipline')):
        return None
    if sport == 'badminton' and new.get('provider') == 'AiScore' and any(
            old.get(k) != new.get(k) for k in ('source', 'sourceLeagueId', 'aMemberIds', 'bMemberIds')):
        return None
    def contexts(row):
        return {c['tableKey'] for c in (row.get('sourceContexts') or []) if isinstance(c,dict)
                and c.get('provider')==row.get('provider') and c.get('tableKey')}
    before, after = contexts(old), contexts(new)
    if before and after and before != after:
        return None
    for key in ('seasonId','seasonYear','season','leagueId','sourceTournamentId'):
        if old.get(key) not in (None,'') and new.get(key) not in (None,'',old[key]):
            return None
    if old.get('sourceConflicts') or new.get('sourceConflicts') or old.get('kickoffConfirmed') is False:
        return None
    checked = instant(old.get('checkedAt'))
    if checked and checked >= instant(new.get('checkedAt')):
        return None
    old_status, new_status = old.get('status'), new.get('status')
    if old_status in TERMINAL:
        if new_status != old_status or (old_status == 'completed' and
                [score_pair(old.get('score')), old.get('winner')] != [score_pair(new.get('score')), new.get('winner')]):
            return None
    if old_status == 'live' and new_status in ('scheduled', 'unconfirmed'):
        return None
    if sport in ('basketball', 'football') and old_status == 'live' and new_status == 'live':
        # Never advance the display clock on a score we had to retain.
        before, after = score_pair(old.get('score')), score_pair(new.get('score'))
        if before and (not after or any(a > b for a, b in zip(before, after))):
            return None
    result = {**old, 'checkedAt': new['checkedAt']}
    if (sport in SPORTS and old.get('source') == new.get('source') and
            all(isinstance(r.get('fieldEvidence',{}),dict) for r in (old,new))) and not (
            old.get('supplemental') or new.get('supplemental')
            or any(p.get('mappingConflict') for row in (old, new)
                   for p in row.get('alsoReportedBy', []) if isinstance(p, dict))):
        # Recover only missing fields with same-fixture native proof; never
        # substitute inferred round, unknown values, or a conflicting country.
        proof_map = new.get('fieldEvidence') or {}
        if isinstance(proof_map, dict):
            for field in ('country', 'round', 'season', 'venue', 'time'):
                value, proof = new.get(field), proof_map.get(field)
                if not proof and field=='time' and instant(new.get('start')) and new.get('kickoffConfirmed') is True:
                    if instant(new['start']).astimezone(TZ).strftime('%H:%M')==value:
                        proof=dict(provider=new['provider'],source=new['source'],checkedAt=new['checkedAt'],
                                   sourceMatchId=new['id'],basis='confirmed_bangkok_kickoff')
                if (old.get(field) not in (None, '') or not isinstance(value, str)
                        or value.strip().casefold() in ('', '-', 'unknown', 'n/a', 'none', 'null', 'tbd', 'tba', 'ไม่ระบุ', 'ไม่มีข้อมูล')
                        or not isinstance(proof, dict) or not isinstance(old.get('fieldEvidence', {}), dict)
                        or any(r.get(field+'Conflict') for r in (old,new))
                        or str(new.get(field+'Basis', '')).startswith('conflicting_')
                        or proof.get('sourceTeamIds',[new['aId'],new['bId']]) != [new['aId'],new['bId']]
                        or proof.get('provider') != new['provider'] or proof.get('source') != new['source']
                        or proof.get('sourceMatchId') != new['id']
                        or instant(proof.get('checkedAt')) != instant(new['checkedAt'])):
                    continue
                result[field] = value
                result['fieldEvidence'] = {**result.get('fieldEvidence', {}), field: proof}
        if sport == 'football':
            fill_football_metadata(old,new,result)
        elif new_status == 'completed':
            fill_periods(sport,old,new,result)
    if new_status == 'completed' and old_status != 'completed':
        result.update(status=new_status, score=new['score'], winner=new['winner'])
        if new.get('statusDetail'):
            result['statusDetail'] = new['statusDetail']
    elif new_status == 'live' and old_status in ('scheduled', 'unconfirmed', 'live'):
        result['status'] = 'live'
        if sport == 'football':
            result['statusDetail'] = new.get('statusDetail') or 'live'
        old_score, new_score = score_pair(old.get('score')), score_pair(new.get('score'))
        if new_score is not None and (old_score is None or all(a <= b for a, b in zip(old_score, new_score))):
            result['score'] = new['score']
            if sport == 'badminton' and new['provider'] == 'AiScore' and new.get('statusDetail'):
                result['statusDetail'] = new['statusDetail']
    elif (sport == 'football' and old_status in ('scheduled','unconfirmed')
          and new_status in ('postponed','cancelled')):
        if (old.get('source') != new.get('source') or old.get('supplemental') or new.get('supplemental')
                or any(r.get('score') not in (None, [], [None,None]) or r.get('winner') is not None
                       for r in (old, new))):
            return None
        result.update(status=new_status, statusDetail=new.get('statusDetail') or new_status)
    elif old_status == 'unconfirmed' and new_status == 'scheduled':
        result['status'] = 'scheduled'
    return result


def possible_duplicate(row):
    return (row.get('date'), str(row.get('competition') or '').strip().casefold(),
            tuple(sorted(str(row.get(side)).strip().casefold() for side in ('a', 'b'))))


def direct_detail(sport, row):
    return {**row, 'aliasIds': [row['id']], 'aKey': native_key(sport, row, 'a'),
            'bKey': native_key(sport, row, 'b'), 'tableKeys': []}


def same_espn_game_links(records, mid, feed):
    """ESPN can switch to game?gameId=... or omit the team slug while live."""
    league = {'basketball/nba-development': 'nba-g-league'}.get(feed, feed.rsplit('/', 1)[-1])
    if feed not in BASKETBALL_WINDOW['LEAGUES']:
        return False
    native = mid.rsplit('-', 1)[1]
    prefix = 'https://www.espn.com/' + league + '/game'
    path = prefix + '/_/gameId/' + native
    slugs = set()
    for record in records:
        source = record.get('source')
        contexts = [c for c in record.get('sourceContexts', []) if isinstance(c, dict) and c.get('provider') == 'ESPN']
        if (record.get('id') != mid or record.get('provider') != 'ESPN' or not isinstance(source, str)
                or len(contexts) != 1 or contexts[0].get('source') != source or contexts[0].get('feed') != feed
                or contexts[0].get('teamIds') != [record.get('aId'), record.get('bId')]):
            return False
        if source in (prefix + '?gameId=' + native, path):
            continue
        match = re.fullmatch(re.escape(path) + '/([a-z0-9-]+)', source)
        if not match:
            return False
        slugs.add(match[1])
    return len(slugs) <= 1


def basketball_espn_detail(target, prior, row, published, history, reports, stamp, now):
    """Advance a direct detail only after merge_day verified the native ESPN event."""
    mid, day = row['id'], row['date']
    checked, score = instant(row['checkedAt']), score_pair(row.get('score'))
    if (row['checkedAt'] != stamp or not instant(row['start']) < checked <= now
            or not instant(target.get('checkedAt')) or row.get('kickoffConfirmed') is not True
            or target.get('status') not in ('scheduled', 'live') or target.get('winner') is not None
            or history['lookup'].get(mid) != mid or mid in history.get('reversedAliases', [])
            or target.get('aliasIds', [mid]) != [mid] or target['id'] != mid
            or target.get('discipline') not in (None, '', 'teams')
            or not re.fullmatch(r'espn-basketball-[1-9][0-9]*', mid)
            or not score or any(published.get(k) != row.get(k) for k in ('status', 'score', 'winner', 'checkedAt'))
            or (row['status'] == 'live' and row.get('winner') is not None)
            or (row['status'] == 'completed' and (min(score) <= 0 or not str(row.get('statusDetail')).startswith('Final')))):
        return None
    # Provider-only legacy receipts do not bind an observation to its teams and time.
    scoped = [r for r in reports if r.get('provider') == 'ESPN' and r.get('scope') == 'bangkok_day'
              and isinstance(r.get('observations'), dict) and mid in r['observations']]
    if (len(scoped) != 1 or scoped[0].get('retainedObservation') or mid in scoped[0].get('conflicts', [])
            or receipt(scoped[0], day) != ('ESPN', len(scoped[0]['observations']))):
        return None
    if not same_espn_game_links((target, prior, row), mid, scoped[0]['feed']):
        return None
    for record in (target, prior, row):
        if (record.get('supplemental') or record.get('sourceConflicts')
                or record.get('periodScoreConflict') or record.get('halfScoreConflict') or record.get('genderConflict')
                or record.get('sourceFinalScoreMissing') or any(not isinstance(p, dict) or p.get('mappingConflict')
                                                                for p in record.get('alsoReportedBy', []))):
            return None
        if record.get('score') not in (None, [], [None, None]):
            before = score_pair(record['score'])
            if not before or any(a > b for a, b in zip(before, score)):
                return None
    # Old ESPN details may predate the daily board's explicit teams discipline.
    base = dict(target, discipline='teams')
    result = integrate(base, row, 'basketball')
    if not result or result.get('score') != row['score'] or result.get('status') != row['status']:
        return None
    if row['status'] == 'live':
        result['statusDetail'] = row.get('statusDetail') or 'live'
    return BASKETBALL_FINALS['result_only'](base, result)


def merge_day(sport, day, now, prior, candidate, meta, history, order=None):
    old, new = board_rows(prior, sport, day), board_rows(candidate, sport, day)
    entry = meta.get('dates', {}).get(day, {})
    stamp = candidate.get('attemptedAt')
    before = instant(prior.get('attemptedAt'))
    if (type(entry.get('matches')) is not int or entry['matches'] != len(new) or
            stamp != entry.get('checkedAt') or not PLAN['recent'](stamp, now) or
            before and before >= instant(stamp) or
            candidate.get('connectionStatus') not in ('ok', 'partial')):
        raise ValueError('inconsistent_or_stale_board')
    reports = [r for r in meta.get('sources', []) if isinstance(r, dict) and r.get('date') == day]
    future = sport == 'football' and day >= (now.astimezone(TZ).date() + dt.timedelta(days=2)).isoformat()
    past = sport == 'football' and day < now.astimezone(TZ).date().isoformat()
    if sport == 'football' and (future or past or 'lastAttemptAt' in meta):
        if stamp != meta.get('lastAttemptAt'):
            raise ValueError('stale_football_attempt')
        if past and (now.astimezone(TZ).date() - dt.date.fromisoformat(day)).days > 2:
            raise ValueError('outside_football_past_window')
        reports = football_reports(meta, day, stamp)
        if day > (now.astimezone(TZ).date() + dt.timedelta(days=7)).isoformat():
            reports = [r for r in reports if r['provider'] == 'ESPN']
    vb = sport == 'volleyball'
    vb_offset = (dt.date.fromisoformat(day) - now.astimezone(TZ).date()).days if vb else 0
    # Legacy single-day callers have no run marker. All automated windows do.
    vb_checked = vb and ('lastAttemptAt' in meta or vb_offset not in (0, 1))
    if vb_checked:
        if stamp != meta.get('lastAttemptAt') or not -2 <= vb_offset <= VB_CALENDAR['HORIZON']:
            raise ValueError('invalid_volleyball_window')
        reports = [r for r in reports if r.get('calendarAt') == stamp]
    read_receipt = (lambda r: badminton_board_receipt(r, day, now)) if sport == 'badminton' else (lambda r: receipt(r, day))
    proven_reports = [r for r in reports if read_receipt(r) is not None]
    if sport not in ('basketball', 'badminton'):
        proven_reports = [r for r in proven_reports if r.get('provider') != 'AiScore']
    providers = {provider for provider, count in (read_receipt(r) for r in proven_reports) if count > 0}
    crossings = set()
    if sport == 'badminton':
        crossings, evidence = RECEIPTS['verified_crossings'](
            day, new, meta.get('sources', []), badminton_board_receipt, now)
        reports.extend(evidence)
        proven_reports.extend(evidence)
    if sport == 'badminton' and order:
        # Revalidate against the authorized input itself. A matching host,
        # a calendar date or a global import count alone is never a receipt.
        fields = ('id', 'date', 'time', 'start', 'provider', 'source', 'checkedAt',
                  'sourceMatchId', 'sourceEventId', 'category', 'gender', 'discipline',
                  'competition', 'round', 'aId', 'bId', 'a', 'b', 'status', 'score',
                  'periodScores', 'winner')
        approved = {mid for mid, row in new.items() if mid in order
                    and PLAN['recent'](row.get('checkedAt'), now)
                    and all(row.get(k) == order[mid].get(k) for k in fields)}
        if approved:
            providers.add('BWF import')
            reports.append(dict(provider='BWF import', date=day, scope='authorized_order',
                                status='partial', matches=len(approved),
                                checkedAt=min((new[i]['checkedAt'] for i in approved), key=instant)))
            proven_reports.append(reports[-1])
    else:
        approved = set()
    verified_empty = not (future or past) and not new and not old and any(r.get('status') == 'ok' for r in proven_reports) and not providers
    if vb:
        # An empty collegiate board is not evidence for the worldwide schedule.
        verified_empty = verified_empty and vb_offset >= 0 and any(
            r['provider'] in ('Scores24','Betapilive') and r.get('boardStatus') == 'ok'
            and r.get('checkedAt') and PLAN['recent'](r['checkedAt'],now)
            and not r.get('retainedObservation') and VB_CALENDAR['source_zero'](r, stamp) for r in proven_reports)
    if not providers and not verified_empty and not crossings:
        raise ValueError('no_verified_source_for_day')
    lookup, detail = (history or {}).get('lookup'), (history or {}).get('matches')
    if (history or {}).get('sport') != sport or not isinstance(lookup, dict) or not isinstance(detail, list):
        raise ValueError('invalid_prior_detail')
    targets = {row['id']: row for row in detail}
    if len(targets) != len(detail):
        raise ValueError('duplicate_prior_detail')
    merged, new_details, duplicate_keys = dict(old), {}, {possible_duplicate(row) for row in old.values()}
    updated = added = withheld = 0
    recovered, advanced = {}, {}
    review = []
    for mid, row in new.items():
        if (sport == 'badminton' and row.get('provider') == 'AiScore'
                and not RECEIPTS['aiscore_bound'](row, proven_reports)):
            withheld += 1
            continue
        if row.get('provider') == 'BWF import' and mid not in approved:
            withheld += 1
            continue
        if row.get('provider') == 'Badminton API':
            proof = RESULTS['event_proof'](row)
            if not proof or not any(r['provider'] == 'Badminton API' and r['checkedAt'] == row['checkedAt']
                                    and r['eventProofs'].get(mid) == proof for r in proven_reports):
                withheld += 1
                continue
        if sport == 'football' and not future and row.get('provider') == 'ESPN':
            receipts = [r for r in proven_reports if r.get('provider') == 'ESPN' and 'eventStarts' in r]
            if receipts and not any(r.get('checkedAt') == stamp == row.get('checkedAt')
                                    and isinstance(r['eventStarts'], dict)
                                    and r['eventStarts'].get(mid) == row.get('start') for r in receipts):
                withheld += 1
                continue
        if sport == 'badminton' and row.get('sourceBoardDate') and mid not in crossings:
            withheld += 1
            continue
        eligible = providers | {row['provider']} if mid in crossings else providers
        if (not verified_row(row, sport, day, eligible, now)
                or vb_checked and not VB_CALENDAR['proven'](row, proven_reports, stamp)
                or vb_checked and row.get('status') in ('live', 'completed') and instant(row['start']) > instant(row['checkedAt'])
                or future and not football_future_row(row, proven_reports, stamp)
                or sport == 'basketball' and not BASKETBALL_WINDOW['proven'](row, proven_reports, stamp)):
            withheld += 1
            continue
        if sport == 'badminton' and day < str(now.astimezone(TZ).date()):
            # Never import a stale listing as a prior-day match. Require the
            # exact dated response clock, including the page for paginated rows.
            provider = row['provider']
            if row.get('status') != 'completed' or instant(row['start']) > instant(row['checkedAt']):
                withheld += 1
                continue
            if provider in ('Scores24', 'Betapilive', 'SportsAPI') and mid not in crossings:
                if not any(r.get('provider') == provider and (
                        r.get('checkedAt') == row['checkedAt'] if provider != 'Betapilive' else
                        any(p.get('checkedAt') == row['checkedAt'] and not p.get('retainedObservation')
                            for p in r.get('pageProofs', []))) for r in proven_reports):
                    withheld += 1
                    continue
        prev = old.get(mid)
        if (sport == 'badminton' and prev and prev.get('round') and row.get('round')
                and RECEIPTS['normalized'](prev['round']) != RECEIPTS['normalized'](row['round'])):
            review.append(dict(id=mid, against=mid, provider=row['provider']))
            withheld += 1
            continue
        if sport == 'badminton' and prev is None:
            hit = next((r for r in merged.values() if RECEIPTS['collision'](row, r)
                        and not RECEIPTS['separate_aiscore_rubbers'](row, r, proven_reports)), None)
            if hit:
                # Do not duplicate a scheduled row even if a new provider
                # reverses sides, partner order or supplies another round.
                review.append(dict(id=mid, against=hit['id'], provider=row['provider']))
                withheld += 1
                continue
        target = targets.get(lookup.get(mid, mid))
        if target and target.get('date') != day:
            withheld += 1
            continue
        if vb_offset < 0 and not VB_CALENDAR['prior_final'](row, prev, target, history):
            withheld += 1
            continue
        if past:
            patch = football_past_final(row, prev, target, proven_reports, stamp)
            if not patch or lookup.get(mid) != mid or mid in history.get('reversedAliases', []):
                withheld += 1
                continue
            merged[mid], advanced[mid] = {**prev, **patch}, {**target, **patch}
            updated += 1
            recovered['finalResults'] = updated
            continue
        if prev is not None:
            base = BASKETBALL_WINDOW['confirm_time'](prev, row) if sport == 'basketball' else prev
            if (sport == 'basketball' and base.get('provider') == 'ESPN' and not base.get('discipline')
                    and row.get('discipline') == 'teams' and base.get('source') == row.get('source')):
                base = dict(base, discipline='teams')
            result = integrate(base, row, sport)
            if result is None:
                if (sport == 'badminton' and row['provider'] == 'AiScore'
                        and prev.get('start') != row.get('start')):
                    review.append(dict(id=mid, against=mid, provider='AiScore', reason='conflicting_kickoff',
                                       retainedStart=prev.get('start'), observedStart=row['start'],
                                       retainedCheckedAt=prev.get('checkedAt'), checkedAt=row['checkedAt']))
                withheld += 1
                continue
            if (sport == 'basketball' and prev.get('source') == row.get('source')
                    and not any(r.get('supplemental') or any(p.get('mappingConflict') for p in
                    r.get('alsoReportedBy', []) if isinstance(p, dict)) for r in (prev, row))):
                BASKETBALL_WINDOW['merge_standings'](result, row, now, SPORT_CONTEXT)
                BASKETBALL_RECORDS['merge_records'](result, row)
                BASKETBALL_WINDOW['update_prices'](result, row, now, SPORT_CONTEXT)
                if result.get('country') and not prev.get('country'):
                    result['countryBasis'] = row.get('countryBasis')
                if result.get('standings') != prev.get('standings'):
                    recovered['standings'] = recovered.get('standings', 0) + 1
                if result['status'] == row['status'] == 'live' and result.get('score') == row.get('score'):
                    result['statusDetail'] = row.get('statusDetail') or result.get('statusDetail')
                if target and target['id'] == mid and target.get('source') == row.get('source') and (
                        result.get('standings') != prev.get('standings') or base is not prev):
                    if (not target.get('sourceConflicts') and not target.get('supplemental')
                            and all(target.get(k) == prev.get(k) for k in ('date','start','aId','bId','a','b','provider'))
                            and target.get('standings') == prev.get('standings')):
                        patch = {'standings': result['standings']} if result.get('standings') else {}
                        if base is not prev and BASKETBALL_WINDOW['pending_time'](target):
                            patch.update(start=result['start'], time=result.get('time'), kickoffConfirmed=True)
                        if patch:
                            advanced[mid] = {**target, **patch}
            for field in ('time','country','gender','discipline','round','season','venue','periodScores','halfScores','winner'):
                if result.get(field) and result.get(field)!=prev.get(field):
                    recovered[field] = recovered.get(field,0)+1
            for field in result.get('fieldEvidence') or {}:
                if field.startswith('matchMetadata.') and field not in (prev.get('fieldEvidence') or {}):
                    recovered[field] = recovered.get(field,0)+1
            merged[mid] = result
            updated += 1
        elif (target or possible_duplicate(row) in duplicate_keys or
              sport == 'basketball' and BASKETBALL_WINDOW['same_game'](merged.values(), row)):
            # Do not reinterpret an old ID, bind an alias, or add a second
            # provider copy of a retained fixture during outage recovery.
            withheld += 1
            continue
        else:
            duplicate_keys.add(possible_duplicate(row))
            merged[mid] = row
            added += 1
        if target is None:
            new_details[mid] = direct_detail(sport, merged[mid])
        elif (sport == 'basketball' and stamp == meta.get('lastAttemptAt')
              and row['provider'] == 'ESPN' and row.get('discipline') == 'teams'
              and ((day == str(now.astimezone(TZ).date()) and (row['status'] == 'live' or (
                  row['status'] == 'completed' and (not target.get('discipline') or target.get('source') != row.get('source')))))
                  or (prev.get('status') == row['status'] == 'completed'
                      and (now.astimezone(TZ).date() - dt.date.fromisoformat(day)).days in (1, 2)))):
            patch = basketball_espn_detail(target, prev, row, merged[mid], history, proven_reports, stamp, now)
            if patch:
                if row['status'] == 'live':
                    merged[mid]['statusDetail'] = patch['statusDetail']
                if mid in advanced and advanced[mid].get('standings'):
                    patch['standings'] = advanced[mid]['standings']
                advanced[mid] = patch
        elif (target['id'] == mid and row['status'] == 'completed'
              and target.get('source') == row.get('source')
              and instant(row['start']) < instant(row['checkedAt']) <= now
              and not row.get('periodScoreConflict') and not target.get('periodScoreConflict')
              and not target.get('halfScoreConflict') and not row.get('halfScoreConflict')
              and all(not r.get('supplemental') and not any(
                  p.get('mappingConflict') for p in r.get('alsoReportedBy', []) if isinstance(p, dict))
                      for r in (target,row))):
            # The Daily board may have advanced since the original detail insert.
            # Never follow an alias to replace another provider's result.
            final = integrate(target, row, sport)
            if (final and not final.get('periodScoreConflict') and not final.get('halfScoreConflict')
                    and any(final.get(f) != target.get(f) for f in
                            ('status', 'winner', 'score', 'periodScores', 'halfScores'))):
                if mid in advanced and advanced[mid].get('standings'):
                    final['standings'] = advanced[mid]['standings']
                advanced[mid] = final
    if not (updated or added or verified_empty):
        raise ValueError('no_verified_fixture_advance')
    # A valid zero response describes only the checked provider board, not
    # the sport schedule. Keep the receipt without confirming an empty day.
    board_zero = sport in ('badminton', 'volleyball') and verified_empty
    state = ('source_returned_zero' if board_zero else 'verified_empty') if verified_empty else 'recovered'
    report = {'state': state, 'recoveredFields': recovered,
              'observedAt': stamp, 'matches': len(merged), 'updated': updated, 'added': added,
              'retained': len(old) - updated, 'withheld': withheld}
    if board_zero:
        report['zeroMatchProviders'] = sorted({r['provider'] for r in proven_reports})
    doc = {**prior, 'attemptedAt': stamp, 'matches': list(merged.values()),
           'connectionStatus': 'partial' if board_zero or withheld or updated != len(old)
                               or crossings or 'Badminton API' in providers else candidate['connectionStatus'],
           'coverage': ('แหล่งที่ตรวจส่งกลับ 0 คู่ ยังยืนยันไม่ได้ว่าวันนี้ไม่มีการแข่งขัน'
                        if board_zero else
                        'Verified source observations with retained fixtures during an independent hourly recovery'),
           'hourlyRecovery': report}
    merged_entry = {**entry, 'matches': len(merged), 'connectionStatus': doc['connectionStatus']}
    if vb:
        merged_entry['tournaments'] = BASKETBALL_WINDOW['tournament_count'](doc['matches'])
        reports = VB_CALENDAR['public_reports'](reports)
        doc['sourceHealth'] = candidate.get('sourceHealth', [])
        doc['errors'] = VB_CALENDAR['public_reports'](candidate.get('errors', []))
        doc['matches'].sort(key=lambda r: r.get('time') or '99:99')
        doc['providerCounts'] = {p: sum(r.get('provider') == p for r in doc['matches'])
                                 for p in sorted({r.get('provider') for r in doc['matches'] if r.get('provider')})}
        covered = {(r['provider'],r.get('feed')) for r in proven_reports
                   if r.get('boardStatus') == 'ok' and r.get('status') == 'ok' and r.get('checkedAt') == stamp}
        merged_entry['calendarComplete'] = {('Scores24',None),('ESPN','volleyball/mens-college-volleyball'),
                                             ('ESPN','volleyball/womens-college-volleyball')} <= covered
        if vb_offset < 0:
            doc['connectionStatus'] = merged_entry['connectionStatus'] = 'partial'
            doc['coverage'] = 'Verified prior-day volleyball finals with retained fixtures'
    if sport == 'football':
        reports, health = football_day_health(reports if stamp == meta.get('lastAttemptAt') else [], day, stamp, now)
        doc['providerCounts'] = {p: sum(r['provider'] == p for r in doc['matches'])
                                 for p in sorted({r['provider'] for r in doc['matches']})}
        doc['sourceHealth'] = health
        doc['errors'] = [r for r in health if r['status'] != 'ok']
        doc['recoveredFieldEvidenceCounts'] = {
            k: sum(bool(r.get(k)) and k in (r.get('fieldEvidence') or {}) and not r.get('sourceConflicts')
                   for r in doc['matches']) for k in FOOTBALL_RULES['FIELDS']}
        for key in ('hourlyMetadataRecovery', 'hourlyCrossMetadataRecovery'):
            doc.pop(key, None)
        if not health or doc['errors']:
            doc['connectionStatus'] = merged_entry['connectionStatus'] = 'partial'
        if past:
            doc['connectionStatus'] = merged_entry['connectionStatus'] = 'partial'
            doc['coverage'] = 'Verified prior-day football finals only. Other observations retained.'
    if sport == 'basketball':
        doc['matches'] = BASKETBALL_WINDOW['collapse_schedule']([dict(r) for r in merged.values()])
        report['mergedSchedules'] = len(merged) - len(doc['matches'])
        report['matches'] = merged_entry['matches'] = len(doc['matches'])
        merged_entry['tournaments'] = BASKETBALL_WINDOW['tournament_count'](doc['matches'])
        doc['sourceHealth'] = candidate.get('sourceHealth', [])
        doc['errors'] = candidate.get('errors', [])
        doc['providerCounts'] = {p: sum(r.get('provider') == p for r in doc['matches'])
                                 for p in sorted({r['provider'] for r in merged.values()})}
        doc['matches'].sort(key=lambda r: r.get('time') or '99:99')
    if sport == 'badminton':
        doc['providerCounts'] = {p: sum(r['provider'] == p for r in doc['matches'])
                                 for p in sorted(set(prior.get('providerCounts', {})) | {r['provider'] for r in doc['matches']})}
        doc['sourceHealth'] = proven_reports
        doc['fixtureReview'] = review[:100]
        doc['sourcePipeline'] = [dict(item) for item in candidate.get('sourcePipeline', [])]
        for item in doc['sourcePipeline']:
            item['published'] = sum(r.get('provider') == item['provider'] for r in merged.values())
            item['review'] += sum(r['provider'] == item['provider'] for r in review)
        doc['errors'] = [r for r in reports if r.get('status') in ('failed', 'partial', 'deferred')]
        comparison = badminton_comparison(prior, doc, day, now)
        doc['columnRecoveryResult'] = merged_entry['columnRecoveryResult'] = comparison
    result_history = history
    if advanced:
        report['updatedDetails'] = len(advanced)
    if new_details or advanced:
        retained = [advanced.get(r['id'],r) for r in detail]
        rows = sorted([*retained, *new_details.values()], key=lambda row: (row.get('start') or '', row['id']), reverse=True)
        coverage = history.get('coverage', {})
        result_history = {**history, 'matches': rows, 'lookup': {**lookup, **{mid: mid for mid in new_details}},
                          'coverage': {**coverage, 'records': len(rows),
                                       'from': min(row['date'] for row in rows),
                                       'to': max(row['date'] for row in rows),
                                       'completed': sum(row.get('status') == 'completed' for row in rows),
                                       'confirmedResults': sum(row.get('status') == 'completed' and
                                                               row.get('winner') in (1, 2, 'draw') and
                                                               not row.get('sourceConflicts') for row in rows)}}
    return doc, merged_entry, result_history, reports, report


def optional(read, path, zipped=False):
    try:
        return load(read(path), zipped)
    except FileNotFoundError:
        return None


def prior_tables(row, previous, cutoff):
    tables = {}
    for ctx in row.get('sourceContexts', []):
        key = ctx.get('tableKey')
        table = previous.get(key)
        if (not table or ctx.get('provider') != row['provider']
                or ctx.get('teamIds') != [row['aId'], row['bId']]
                or not key.startswith(row['provider']+'|') or ctx.get('tableEligible') is False):
            continue
        checked = instant(table.get('checkedAt'))
        if checked and checked < cutoff and table.get('source') and table.get('season'):
            tables[key] = table
    return tables


def pending_basketball_form(row, history, previous, now):
    """A completed prior season is independent of a provisional tip-off time."""
    if not BASKETBALL_WINDOW['pending_time'](row):
        return None
    ctx = BASKETBALL_RECORDS['context'](row, allow_pending=True)
    if not ctx or history.get('lookup', {}).get(row['id']) != row['id']:
        return None
    key = ctx['tableKey']
    table = previous.get(key)
    day = dt.datetime.fromisoformat(row['date']).replace(tzinfo=TZ)
    if (not table or not BASKETBALL_PREVIOUS['valid_table'](key, table, now)
            or instant(table['end']) >= min(day, now)
            or any(p.get('mappingConflict') for p in row.get('alsoReportedBy', []) if isinstance(p, dict))):
        return None
    archive = [m for m in history.get('matches', []) if m.get('id') == row['id']]
    keys = [native_key('basketball', row, side) for side in 'ab']
    if (len(archive) != 1 or archive[0].get('sourceConflicts') or archive[0].get('supplemental')
            or [archive[0].get('aKey'), archive[0].get('bKey')] != keys
            or any(archive[0].get(k) != row.get(k) for k in
                   ('provider','date','start','a','b','aId','bId','gender','competition','source'))):
        return None
    return dict(ids=ctx['teamIds'], start=row['start'], keys=keys, records=[None, None],
                previous=[None, None], basis='closed_season_only_pending_tipoff', cutoffDate=row['date'])


def recover_form(sport, doc, prior, history, previous, now, espn_finals=None):
    """Only fill absent sides. Archive W/D/L is separate from season standings."""
    matches = dict(prior['matches'])
    stats = {'archiveSides': 0, 'previousRankSides': 0}
    candidates = PRIOR_FORM(sport, doc['date'], doc, history, {}, now=now, include_empty=True)
    for row in doc['matches']:
        mid = row['id']
        candidate = candidates.get(mid)
        if not candidate and sport == 'basketball' and row.get('date') == doc['date']:
            candidate = pending_basketball_form(row, history, previous, now)
        if not candidate:
            continue
        ids = candidate['ids']
        empty = {**candidate, 'records': [None,None], 'hourlyFormEvidence': {}}
        base = matches.get(mid, empty)
        # Rebind a closed-season-only entry once the same fixture has a confirmed time.
        if (sport == 'basketball' and base.get('basis') == 'closed_season_only_pending_tipoff'
                and row.get('kickoffConfirmed') is True and base.get('records') == [None, None]
                and base.get('ids') == ids and base.get('keys') == candidate['keys']):
            base = empty
        if (any(base.get(f) != candidate[f] for f in ('ids','start','keys'))
                or any(not isinstance(base.get(f),list) or len(base[f]) != 2 for f in ('records','previous'))):
            continue
        start = instant(row['start'])
        tables = prior_tables(row, previous, min(now, start)) if None in base['previous'] else {}
        # Only resolve a native context with a stored entry for one of these teams.
        bound = any(any(str(team) in t.get('teams', {}) for team in ids) for t in tables.values())
        ranks = PREVIOUS_RANKS(row, tables) if bound else [None, None]
        records, saved = list(base['records']), list(base['previous'])
        proof = dict(base.get('hourlyFormEvidence', {}))
        for i, side in enumerate('ab'):
            if records[i] in (None, [0,0,0]) and candidate['records'][i]:
                records[i] = candidate['records'][i]
                proof[side] = candidate['hourlyFormEvidence'][side]
                stats['archiveSides'] += 1
            rank = ranks[i]
            if saved[i] is None and rank and type(rank.get('rank')) is int and rank['rank'] > 0:
                refs = [k for k,t in tables.items() if t['source']==rank['source'] and t['season']==rank['season']]
                if len(refs)==1:
                    saved[i] = {**rank, 'tableKey': refs[0], 'checkedAt': tables[refs[0]]['checkedAt']}
                    stats['previousRankSides'] += 1
        if records != base['records'] or saved != base['previous']:
            matches[mid] = {**base, 'records': records, 'previous': saved, 'hourlyFormEvidence': proof}
    form = {**prior, 'matches': matches}
    if sport == 'basketball':
        stats['archiveSides'] += BASKETBALL_ARCHIVE['extend'](doc, history, form, now)
        extra = BASKETBALL_ESPN_FORM['extend'](doc, history, form, now, espn_finals)
        stats['archiveSides'] += extra
        if extra:
            stats['espnPriorFinalSides'] = extra
    return form, stats


def bundle(read_old, read_new, now, outage, previous=None, order=None, basketball_tables=None,
           international=None, divisions=None, espn_finals=None, price_context=None):
    today = now.astimezone(TZ).date()
    prior, candidate = load(read_old(INDEX)), load(read_new(INDEX))
    sampled = None
    cooldown_changed = False
    assets, status = {}, {'checkedAt': now.isoformat(), 'mode': 'independent_hourly_recovery',
                          'tennis': outage, 'sports': {}}
    for sport in SPORTS:
        old_meta = prior['sports'][sport]
        meta = candidate['sports'].get(sport, {})
        new_meta = {**old_meta, 'dates': dict(old_meta['dates']), 'sources': list(old_meta.get('sources', []))}
        history_path = f'sports-detail/{sport}/history.json.gz'
        history = initial_history = optional(read_old, history_path, True)
        outcomes = status['sports'][sport] = {}
        schedules = {}
        days = [today.isoformat(), (today + dt.timedelta(days=1)).isoformat()]
        if sport == 'volleyball':
            # Only dates attempted by this run may be published. Never copy a
            # retained board forward simply because it appears in the index.
            stamp = meta.get('lastAttemptAt')
            if PLAN['recent'](stamp, now):
                days = [date for n in range(-2, VB_CALENDAR['HORIZON'] + 1)
                        if (date := str(today + dt.timedelta(days=n)))
                        and (n >= 0 or date in old_meta['dates'])
                        and meta.get('dates', {}).get(date, {}).get('checkedAt') == stamp]
        if sport == 'basketball':
            week = (str(today + dt.timedelta(days=i)) for i in range(2, BASKETBALL_WINDOW['HORIZON'] + 1))
            days.extend(day for day in week if day in meta.get('dates', {}))
            # Complete verified prior-day results before evaluating today's team form.
            past = [str(today - dt.timedelta(days=n)) for n in (2, 1)]
            days = [d for d in past if d in meta.get('dates', {}) and d in old_meta['dates']] + days
        if sport == 'football':
            # The collector already rotates a single ESPN request. Publish only
            # the week dates it actually attempted plus its validated distant slot.
            sampled = football_rotation(meta, new_meta, today, now)
            stamp = meta.get('lastAttemptAt')
            if PLAN['recent'](stamp, now):
                past = [str(today - dt.timedelta(days=n)) for n in (2, 1)]
                days = [d for d in past if d in meta.get('dates', {}) and d in old_meta['dates']] + days
                week = [(today + dt.timedelta(days=n)).isoformat() for n in range(2, 8)]
                days.extend(day for day in week if football_reports(meta, day, stamp))
                if sampled and sampled not in days:
                    days.append(sampled)
        if sport == 'badminton':
            # Reuse exact boards already collected by the hourly worker.
            # A date range, a stale page or an empty result cannot open a new day.
            for offset in (-2, -1, 2):
                extra = str(today + dt.timedelta(days=offset))
                if (any((badminton_board_receipt(r, extra, now) or ('', 0))[1] > 0
                        for r in meta.get('sources', []))
                        or any(r.get('date') == extra for r in (order or {}).values())):
                    days.append(extra)
        for day in days:
            path = f'sports-daily/{sport}/{day}.json.gz'
            try:
                old = optional(read_old, path, True) or {'sport': sport, 'date': day, 'matches': []}
                new = load(read_new(path), True)
                past_basketball = sport == 'basketball' and day < str(today)
                if past_basketball:
                    doc, entry, history, reports, outcome = BASKETBALL_FINALS['recover'](
                        day, now, old, new, meta, history,
                        dict(TZ=TZ, BASKETBALL_WINDOW=BASKETBALL_WINDOW, merge_day=merge_day, receipt=receipt,
                             instant=instant, score_pair=score_pair, periods=periods))
                    if outcome.get('state') == 'detail_only':
                        outcomes[day] = outcome
                        continue
                else:
                    doc, entry, history, reports, outcome = merge_day(sport, day, now, old, new, meta, history, order)

                if sport == 'basketball' and day == str(today):
                    new_meta.update(lastAttemptAt=doc['attemptedAt'], connectionStatus=doc['connectionStatus'])
                    if isinstance(meta.get('betaPaginationHints'), dict) and doc['attemptedAt'] == meta.get('lastAttemptAt'):
                        new_meta['betaPaginationHints'] = meta['betaPaginationHints']
                    if price_context:
                        outcome['historicalClosingPairs'] = BASKETBALL_CLOSE['apply'](
                            doc['matches'], dt.datetime.now(TZ), price_context)
                if sport == 'volleyball' and day == str(today):
                    new_meta.update(lastAttemptAt=doc['attemptedAt'], connectionStatus=doc['connectionStatus'],
                                    coverage=doc['coverage'])
                    if 'betaPaginationHints' in meta:
                        new_meta['betaPaginationHints'] = meta['betaPaginationHints']
                if sport == 'football' and day == str(today):
                    new_meta.update(connectionStatus=doc['connectionStatus'], coverage=doc['coverage'])
                if sport == 'basketball' and basketball_tables and not past_basketball:
                    outcome['scores24UpdatedSides'] = BASKETBALL_SCORES24['apply'](doc['matches'], basketball_tables, now)
                if sport == 'basketball' and not past_basketball:
                    if international:
                        outcome['internationalRankSides'] = BASKETBALL_INTERNATIONAL['apply'](
                            doc['matches'], international, now)
                    if divisions:
                        outcome['divisionEvidenceSides'] = BASKETBALL_DIVISION['apply'](doc['matches'], divisions, now)
                new_meta['dates'][day] = entry
                if sport == 'basketball':
                    reports = BASKETBALL_WINDOW['public_reports'](reports)
                new_meta['sources'] = [r for r in new_meta['sources'] if r.get('date') != day] + reports
                outcomes[day] = outcome
                if sport != 'badminton' and not past_basketball and not (sport in ('football','volleyball') and day < str(today)):
                    form_path = f'sports-detail/{sport}/form/{day}.json.gz'
                    try:
                        prior_form = optional(read_old, form_path, True)
                        if prior_form is None:
                            prior_form = {'matches': {}}
                        form, stats = recover_form(sport, doc, prior_form, history, previous or {}, now, espn_finals)
                        if form != prior_form:
                            assets[form_path] = gzip.compress(encoded(form), mtime=0)
                        outcome['teamForm'] = stats
                    except (OSError, ValueError, TypeError, AttributeError, KeyError, EOFError, IndexError) as error:
                        outcome['teamForm'] = {'state': 'retained', 'reason': type(error).__name__}
                assets[path] = gzip.compress(encoded(doc), mtime=0)
                if (sport == 'basketball' and day >= str(today) and outcome.get('state') == 'recovered'
                        and doc['attemptedAt'] == meta.get('lastAttemptAt')):
                    schedules[day] = new
            except (OSError, ValueError, TypeError, AttributeError, KeyError, EOFError) as error:
                reason = str(error) if isinstance(error, ValueError) and re.fullmatch('[a-z_]+', str(error)) else 'invalid_or_missing_evidence'
                outcomes[day] = {'state': 'retained', 'reason': reason}
        if sport == 'football' and (sampled or any(v['state'] == 'recovered' and v['observedAt'] == stamp
                                                  for v in outcomes.values())):
            last = instant(old_meta.get('lastAttemptAt'))
            if not last or last < instant(stamp):
                new_meta['lastAttemptAt'] = stamp
        if sport == 'badminton':
            # Carry only a newly observed denial, never shorten an existing pause.
            cooldown = meta.get('publicAiScoreCooldown') or {}
            if isinstance(cooldown, dict) and cooldown.get('reason') == 'http_403':
                denied, until = instant(cooldown.get('deniedAt')), instant(cooldown.get('retryAt'))
                saved = old_meta.get('publicAiScoreCooldown')
                old_until = instant(saved.get('retryAt')) if isinstance(saved, dict) else None
                if (denied and until and denied <= now < until and until-denied == dt.timedelta(hours=6)
                        and (not old_until or old_until < until)):
                    new_meta['publicAiScoreCooldown'] = {k: cooldown[k] for k in ('reason','deniedAt','retryAt')}
                    cooldown_changed = True
            if any(v.get('state') == 'recovered' for v in outcomes.values()):
                stamps = [v['observedAt'] for v in outcomes.values() if v.get('state') == 'recovered']
                latest = max(stamps, key=instant)
                if not instant(old_meta.get('lastAttemptAt')) or instant(old_meta['lastAttemptAt']) < instant(latest):
                    new_meta.update(lastAttemptAt=latest, connectionStatus='partial')
        if schedules:
            try:
                history = TIPOFFS['reconcile'](schedules, assets, outcomes, history, old_meta, meta, new_meta,
                                               now, read_old, (BASKETBALL_WINDOW, BASKETBALL_RECORDS, load, encoded))
            except (OSError, ValueError, KeyError, TypeError, AttributeError, EOFError) as exc:
                print('Retaining original basketball tipoffs:', type(exc).__name__)
        if new_meta != old_meta:
            prior['sports'][sport] = new_meta
        if history != initial_history:
            assets[history_path] = gzip.compress(encoded(history), mtime=0)
    # A failed rotating slot consumes its turn without changing any fixture clock.
    if assets or sampled or cooldown_changed:
        assets[INDEX] = encoded(prior)
        assets[HEALTH] = encoded(status)
    return assets, status


def retain_backoff(prior, candidate, now):
    """Persist only known public-provider counters and longer pauses."""
    if not isinstance(prior, dict) or not isinstance(candidate, dict):
        raise ValueError('invalid_source_policy')
    merged = dict(prior)
    def number(value):
        return type(value) in (int, float) and 0 <= value < 2**53
    for host in {*HOSTS.values(), 'www.aiscore.com'}:
        incoming = candidate.get(host)
        if not isinstance(incoming, dict):
            continue
        record = dict(prior.get(host, {}))
        retry = incoming.get('retryAfter')
        if number(retry) and retry > now.timestamp() and retry > record.get('retryAfter', 0):
            record['retryAfter'] = retry
        if host == HOSTS['Betapilive']:
            start, requests = incoming.get('windowStart'), incoming.get('requests')
            saved = record.get('windowStart', 0)
            if (number(start) and start <= now.timestamp() and type(requests) is int and
                    0 <= requests <= 8 and (start == saved or start >= saved + 3600)):
                record['windowStart'] = start
                record['requests'] = max(record.get('requests', 0), requests) if start == saved else requests
        if record:
            merged[host] = record
    return merged


def retain_badminton_quota(prior, candidate, now):
    """Keep local UTC reservations and provider pauses even if tennis cannot publish."""
    today = now.astimezone(dt.timezone.utc).date()
    current_hour = now.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H')

    def counters(ledger):
        day = dt.date.fromisoformat(ledger['date'])
        count = ledger['attempts']
        hour, hourly = ledger.get('hour'), ledger.get('hourAttempts', 0)
        if day > today or type(count) is not int or count < 0:
            raise ValueError('invalid_badminton_quota')
        if hour is not None:
            hour_day = dt.datetime.strptime(hour, '%Y-%m-%dT%H')
            if (hour_day.strftime('%Y-%m-%dT%H') != hour or hour_day.date() != day or hour > current_hour or
                    type(hourly) is not int or not 0 <= hourly <= count):
                raise ValueError('invalid_badminton_hourly_quota')
        return day, count, hour, hourly

    day, count, hour, hourly = counters(candidate)
    if prior:
        old_day, old_count, old_hour, old_hourly = counters(prior)
        if old_day > day:
            day, count, hour, hourly = old_day, old_count, old_hour, old_hourly
        elif old_day == day:
            count = max(count, old_count)
            if old_hour and (not hour or old_hour > hour):
                hour, hourly = old_hour, old_hourly
            elif hour and hour == old_hour:
                hourly = max(hourly, old_hourly)
    result = {'date': day.isoformat(), 'attempts': count}
    if hour is not None:
        result.update(hour=hour, hourAttempts=hourly)
    pauses = [(instant(ledger.get('cooldownUntil')), ledger.get('cooldownReason'))
              for ledger in (prior, candidate)]
    active = [until for until, reason in pauses if until and (until > now or reason == 'payment_required')]
    if active:
        result['cooldownUntil'] = max(active).isoformat()
    if any(reason == 'payment_required' for _, reason in pauses):
        result['cooldownReason'] = 'payment_required'
    return result


def git(*args, env=None, data=None):
    return subprocess.check_output(['git', *args], cwd=ROOT, env=env, input=data, timeout=180)


def refresh_football_master(assets, read_old):
    """Build the league projection from the exact archives in the recovery release."""
    history_path = f'{FOOTBALL_ARCHIVE}/history.json.gz'
    if history_path not in assets:
        return
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp)
        (archive / 'history.json.gz').write_bytes(assets[history_path])
        (archive / 'tables.json.gz').write_bytes(read_old(f'{FOOTBALL_ARCHIVE}/tables.json.gz'))
        output = archive / 'league-master.json.gz'
        subprocess.run(['node', 'scripts/football-v12-league-master.cjs', str(output), temp],
                       cwd=ROOT, check=True, timeout=60)
        assets[FOOTBALL_MASTER] = output.read_bytes()


def push_assets(base, assets):
    with tempfile.TemporaryDirectory() as temp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(temp) / 'index'))
        # The tree diff is fully derived from this small, validated bundle.
        # Carry forward unrelated commits if the recovery inputs are unchanged.
        git('fetch', '--no-tags', 'origin', 'refs/heads/main')
        tip = git('rev-parse', 'FETCH_HEAD').decode().strip()
        paths = list(assets)
        git('merge-base', '--is-ancestor', base, tip)
        dependencies = ['dist/daily/index.json']
        if 'data/football-auto-state.json' in assets:
            dependencies.extend(['dist/' + INDEX, 'dist/sports-daily/football', BACKOFF, PREVIOUS_FILE,
                                 f'dist/{FOOTBALL_ARCHIVE}/history.json.gz', f'dist/{FOOTBALL_ARCHIVE}/form'])
        if 'data/badminton-auto-state.json' in assets:
            dependencies.extend(['dist/sports-daily/index.json', 'dist/sports-daily/badminton',
                                 'dist/sports-detail/badminton/history.json.gz', BACKOFF,
                                 'data/badminton-fixture-receipts.json'])
        if 'dist/badminton-ranking/index.json' in assets:
            dependencies.extend(['dist/sports-daily/index.json', 'dist/sports-daily/badminton',
                                 'dist/sports-detail/badminton/history.json.gz', 'data/badminton-ranking-inbox'])
        if any('/form/' in path for path in paths):
            dependencies.append('data/previous-league-tables.json.gz')
            dependencies.extend(f'dist/sports-detail/{s}/history.json.gz' for s in SPORTS)
        if 'data/badminton-result-checks.json' in assets:
            dependencies.extend(['data/sports-history.json.gz', BACKOFF])
        if any(p.startswith('dist/tennis-net/') for p in assets):
            dependencies.append('dist/ranking-bios.json.gz')
        if 'dist/daily/tennis-free.json' in assets:
            dependencies.extend(['dist/singles-data/men.json.gz', 'scripts/data/country-codes.json'])
        if 'dist/ranking-history.json' in assets:
            dependencies.extend(['dist/ranking-bios.json.gz', 'dist/doubles-data/official-rankings.json'])
        if 'dist/' + FOOTBALL_MASTER in assets:
            dependencies.append(f'dist/{FOOTBALL_ARCHIVE}/tables.json.gz')
        if git('diff', '--name-only', base, tip, '--', *paths, *dependencies).strip():
            raise RuntimeError('Verified data moved concurrently; keep the newer main snapshot')
        git('read-tree', tip, env=env)
        changed_paths = set()
        for name, raw in assets.items():
            blob = git('hash-object', '-w', '--stdin', data=raw).decode().strip()
            # A deterministic projection (e.g. the football league master)
            # can be byte-identical even when its source archive changed.
            # Don't expect these no-op entries in the resulting tree diff.
            old = git('ls-tree', '-z', tip, '--', ':(literal)' + name)
            if old == f'100644 blob {blob}\t{name}\0'.encode():
                continue
            git('update-index', '--add', '--cacheinfo', '100644', blob, name, env=env)
            changed_paths.add(name)
        if not changed_paths:
            return None
        tree = git('write-tree', env=env).decode().strip()
        if set(git('diff-tree', '--no-commit-id', '--name-only', '-r', tip, tree).decode().splitlines()) != changed_paths:
            raise RuntimeError('Unexpected recovery commit scope')
        commit = git('commit-tree', tree, '-p', tip, '-m', 'Publish verified independent hourly sports boards').decode().strip()
        git('push', 'origin', commit + ':refs/heads/main')
        return commit


def archive_recovery_proof(mode, attempt, report, now):
    """Explicit cutover never manufactures a recent TennisExplorer outage."""
    if mode:
        return {'state': 'retired_archive_only', 'fixtureProvider': 'LiveTennisAPI'}
    outage = attempt.get('listingOutage', {})
    proof = any(isinstance(p, dict) and p.get('sourceDate') == now.date().isoformat() and
                type(p.get('matches')) is int and p['matches'] > 0 and not p.get('error')
                for p in report.get('sourcePages', []))
    failed = (attempt.get('status') == 'failed' and outage.get('archiveRetained') is True and
              type(outage.get('failedPages')) is int and outage['failedPages'] > 0)
    unverified_today = (attempt.get('status') == 'updated' and report.get('startedAt') == attempt.get('startedAt') and not proof)
    if not PLAN['recent'](attempt.get('finishedAt'), now) or not (failed or unverified_today):
        return None
    return {'state': 'retained', 'attemptedAt': attempt['finishedAt'], 'failedPages': outage.get('failedPages'),
            'failureKinds': sorted({r.get('kind') for r in outage.get('failedDates', [])
                                    if isinstance(r, dict) and isinstance(r.get('kind'), str)})}


def basketball_tables_for_window(read_new, previous, now, context):
    """Collect each table once per release and reuse it across all Bangkok dates."""
    rows = []
    for n in range(BASKETBALL_WINDOW['HORIZON'] + 1):
        day = str(now.astimezone(TZ).date() + dt.timedelta(days=n))
        try:
            doc = load(read_new(f'sports-daily/basketball/{day}.json.gz'), True)
            if PLAN['recent'](doc.get('attemptedAt'), now):
                rows.extend(board_rows(doc, 'basketball', day).values())
        except (OSError, ValueError, TypeError, AttributeError, KeyError, EOFError):
            continue
    def fetch(url):
        return load(context['fetch'](url, 0)[0])
    additions = (BASKETBALL_PREVIOUS['update'](previous, rows, now, fetch)
                 if isinstance(previous, dict) else {})
    scores = BASKETBALL_SCORES24['refresh'](rows, now, context)
    divisions = BASKETBALL_DIVISION['refresh'](rows, now, fetch, {**(previous or {}), **additions})
    international = BASKETBALL_INTERNATIONAL['refresh'](rows, now, context)
    finals = BASKETBALL_ESPN_FORM['refresh'](rows, now, fetch)
    return additions, scores, international, divisions, finals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--tennis-archive-only', action='store_true')
    args = parser.parse_args()
    if args.apply and (os.environ.get('GITHUB_REPOSITORY') != 'pirat038038-BOAT/rallybook'
                       or os.environ.get('GITHUB_REF') != 'refs/heads/main' or os.environ.get('GITHUB_ACTIONS') != 'true'):
        raise SystemExit('Authorized main workflow only')
    now = dt.datetime.now(TZ)
    attempt, report = ({}, {}) if args.tennis_archive_only else (
        load((ROOT / 'dist/daily/last-attempt.json').read_bytes()),
        load((ROOT / 'dist/daily/reconciliation-report.json').read_bytes()))
    outage = archive_recovery_proof(args.tennis_archive_only, attempt, report, now)
    if not outage:
        print('Independent recovery skipped: no current tennis listing failure or proof gap')
        return
    base = git('rev-parse', 'HEAD').decode().strip()
    def read_committed(path):
        if subprocess.run(['git', 'cat-file', '-e', base + ':' + path], cwd=ROOT,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
            raise FileNotFoundError(path)
        return git('show', base + ':' + path)
    def read_old(path):
        return read_committed('dist/' + path)
    def read_new(path):
        return (ROOT / 'dist' / path).read_bytes()
    try:
        previous = optional(read_committed, PREVIOUS_FILE, True)
    except (OSError, ValueError, EOFError):
        previous = None
    additions, tables, international, divisions = {}, {}, {}, {}
    espn_finals, context = [], None
    if args.apply and args.tennis_archive_only:
        try:
            context = runpy.run_path(str(ROOT / 'scripts/refresh-sports-context.py'))
            additions, tables, international, divisions, espn_finals = basketball_tables_for_window(read_new, previous, now, context)
            if additions:
                previous = {**previous, **additions}
            now = dt.datetime.now(TZ)
        except (ImportError, OSError, KeyError, IndexError, TypeError, ValueError, AttributeError, EOFError) as error:
            print('::warning::Retaining prior basketball standings due to', type(error).__name__)
    order, _ = ORDER['load'](ROOT/'data/badminton-order-of-play.json', now)
    assets, status = bundle(read_old, read_new, now, outage, previous, {r['id']: r for r in order},
                            tables, international, divisions, espn_finals, context)
    print(json.dumps(status, ensure_ascii=False))
    refresh_football_master(assets, read_old)
    scoped = {'dist/' + path: raw for path, raw in assets.items()}
    if additions and any(p.startswith('sports-daily/basketball/') for p in assets):
        scoped[PREVIOUS_FILE] = gzip.compress(encoded(previous), mtime=0)
    # An unsuccessful refresh must still be distinguishable from a provider
    # zero. Keep diagnostics separate from the last confirmed public board.
    receipts = {}
    for n in range(-6, 2):
        day = (now.date() + dt.timedelta(days=n)).isoformat()
        path = f'sports-daily/badminton/{day}.json.gz'
        try:
            observed = load(assets[path] if path in assets else read_new(path), True)
            if PLAN['recent'](observed.get('attemptedAt'), now) and observed.get('sourcePipeline'):
                receipts[day] = observed['sourcePipeline']
        except (OSError, ValueError, EOFError):
            continue
    if receipts:
        # The undated rolling board may have returned zero. Record the check
        # separately so it suppresses duplicate reads without claiming a date.
        capture = dict(days=receipts, attemptedAt=now.isoformat())
        current = load(read_new(INDEX)).get('sports', {}).get('badminton', {})
        for report in current.get('sources', []):
            if (isinstance(report, dict) and report.get('provider') == 'AiScore' and not report.get('date')
                    and report.get('source') == RECEIPTS['AISCORE_BOARD'] and not report.get('retainedObservation')
                    and report.get('status') in ('ok', 'partial') and PLAN['recent'](report.get('checkedAt'), now)):
                capture['rollingCheckedAt'] = report['checkedAt']
                break
        scoped['data/badminton-fixture-receipts.json'] = encoded(capture)
    if args.tennis_archive_only and args.apply:
        try:
            # Start from already verified days so a detail check cannot undo
            # a newer board from this cycle. Keep the shared host pause.
            results = runpy.run_path(str(ROOT / 'scripts/badminton-final-recovery.py'))
            context = runpy.run_path(str(ROOT / 'scripts/refresh-sports-context.py'))
            def latest(path):
                return scoped[path] if path in scoped else read_committed(path)
            scoped.update(results['refresh'](latest, now, context))
        except (ImportError, ValueError, KeyError, TypeError, OSError, AttributeError, EOFError) as error:
            print('::warning::Retaining badminton results due to', type(error).__name__)
    policy_file = ROOT / BACKOFF
    if policy_file.exists():
        old_policy = optional(read_committed, BACKOFF) or {}
        policy = retain_backoff(old_policy, load(policy_file.read_bytes()), now)
        if policy != old_policy:
            scoped[BACKOFF] = encoded(policy)
    for ledger_path in BADMINTON_QUOTAS:
        try:
            prior_ledger = optional(read_committed, ledger_path) or {}
            candidate_ledger = optional(lambda path: (ROOT / path).read_bytes(), ledger_path)
            if candidate_ledger is None or candidate_ledger == prior_ledger:
                continue
            ledger = retain_badminton_quota(prior_ledger, candidate_ledger, now)
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            print(f'Invalid badminton quota state for {ledger_path}; prior ledger retained')
            continue
        if ledger != prior_ledger:
            scoped[ledger_path] = encoded(ledger)
    if args.tennis_archive_only and args.apply:
        try:
            bwf = runpy.run_path(str(ROOT / 'scripts/build-badminton-ranking-center.py'))
            scoped.update(bwf['hourly_assets'](read_committed, scoped, now))
        except (OSError, ValueError, TypeError, KeyError, AttributeError, EOFError, IndexError) as error:
            print('::warning::Retaining BWF ranking archive due to', type(error).__name__)
    calendar_path = 'dist/badminton-season-calendar.json'
    try:
        saved = load(read_committed(calendar_path))
        candidate = load((ROOT/calendar_path).read_bytes())
        reports = load(read_new(INDEX))['sports']['badminton']['sources']
        calendar = RESULTS['retain_calendar'](saved, candidate, reports, now)
        if calendar != saved:
            scoped[calendar_path] = encoded(calendar)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        print('::warning::Retaining badminton calendar due to', type(error).__name__)
    if args.tennis_archive_only and args.apply:
        try:
            supplement = runpy.run_path(str(ROOT / 'scripts/badminton-free-results.py'))
            scoped.update(supplement['refresh'](read_committed, now))
        except (ImportError, ValueError, KeyError, TypeError, OSError, AttributeError, EOFError) as error:
            print('::warning::Badmintok retained due to', type(error).__name__)
        try:
            entries = runpy.run_path(str(ROOT / 'scripts/tennis-entry-ranks.py'))
            scoped.update(entries['refresh'](read_committed, now))
        except (ImportError, ValueError, KeyError, TypeError, OSError, AttributeError, EOFError) as error:
            print('::warning::Entry rankings retained due to', type(error).__name__)
        try:
            net = runpy.run_path(str(ROOT / 'scripts/tennis-net.py'))
            scoped.update(net['refresh'](read_committed, now))
        except Exception as error:
            print('::warning::TennisExplorer.net retained due to', type(error).__name__)
        try:
            evidence = runpy.run_path(str(ROOT / 'scripts/tennis-free-evidence.py'))
            scoped.update(evidence['refresh'](read_committed, now))
        except (ValueError, KeyError, TypeError, OSError, AttributeError, EOFError) as error:
            print('::warning::Tennis free sources retained due to', type(error).__name__)
        try:
            rankings = runpy.run_path(str(ROOT / 'scripts/tennis-weekly-rankings.py'))
            scoped.update(rankings['weekly'](read_committed, now))
        except (ValueError, KeyError, TypeError, OSError, AttributeError, EOFError) as error:
            print('::warning::Weekly rankings retained due to', type(error).__name__)
        try:
            primary = runpy.run_path(str(ROOT / 'scripts/refresh-primary.py'))
            scoped.update(primary['refresh'](read_committed))
        except Exception as error:
            print('::warning::Retaining primary Sports Center archives due to', type(error).__name__)
    if args.apply:
        try:
            feeds=runpy.run_path(str(ROOT / 'scripts/refresh-primary.py'))
            scoped.update(feeds['refresh_ranks'](read_committed))
        except Exception as error:
            print('::warning::Ranking sources retained due to',type(error).__name__)
    if scoped and args.apply:
        commit = push_assets(base, scoped)
        if commit and (assets or any(p.startswith(('data/season-gaps/', 'data/athletes/', 'data/world-rank/', 'data/world-beach/', 'data/tt-positions/', 'data/open-positions/', 'data/racket-ranks/', 'data/football-profiles/', 'data/history-tt-more/', 'data/history-tt-prices/', 'data/history-extra-leagues/', 'data/history-ufc/', 'data/history-markets/', 'data/history-fifa/', 'data/history-leagues/', 'data/history-ittf/', 'data/history-official/', 'data/history-odds-source/', 'data/history-federations/')) and p.endswith('.json.gz') for p in scoped) or 'data/racket-winner/calendar.json' in scoped or any(p.startswith(('dist/center-feeds/', 'dist/tennis-net/', 'dist/sports-daily/badminton/', 'dist/badminton-ranking/', 'dist/sports-detail/badminton/ranks/')) for p in scoped) or 'dist/daily/tennis-free.json' in scoped or 'dist/daily/entry-ranks.json.gz' in scoped or calendar_path in scoped or 'dist/ranking-history.json' in scoped or 'dist/badminton-free-results.json' in scoped):
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as handle:
                handle.write('commit=' + commit + '\n')


if __name__ == '__main__':
    main()
