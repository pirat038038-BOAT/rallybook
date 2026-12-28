"""Extend only basketball and count fixtures by their Bangkok tip-off date."""
import datetime as dt
import re
import time
from http.client import HTTPException
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
HORIZON = 7
LEAGUES = {'basketball/nba-development': '69', 'basketball/nbl': '55', 'basketball/nba': '46', 'basketball/wnba': '59',
           'basketball/mens-college-basketball': '41', 'basketball/womens-college-basketball': '54'}


def extend_jobs(jobs, feeds, days, today, ahead):
    """Preserve current-day priority and shared Betapilive budget."""
    extra = sorted({today + dt.timedelta(days=n) for n in range(ahead + 1)} - set(days))
    for day in extra:
        jobs.append(('scores24', 'basketball', None, None, day))
        jobs.extend(('espn', 'basketball', feed, label, day) for feed, label in feeds)
    return sorted(set(days).union(extra))


def tournament_count(rows):
    """Use the daily table's (country, competition) key on the published fixtures."""
    if any(not isinstance(r.get('competition'), str) or not r['competition'].strip()
           or not isinstance(r.get('country') or '', str) for r in rows):
        return None
    return len({(r.get('country') or '', r['competition']) for r in rows})


def binding(row):
    return [row.get(k) for k in ('start', 'aId', 'bId', 'checkedAt')]


def observations(rows, report):
    # Capture before the collector mixes in retained rows.
    report['observations'] = {r['id']: [r['date'], *binding(r)] for r in rows}


BETA = 'https://stats.betapilive.com/basketball/'


def beta_identity(row):
    return [row.get(k) for k in ('date', 'start', 'aId', 'bId', 'checkedAt', 'source',
                                 'status', 'statusDetail', 'score', 'winner')]


def beta_capture(rows, report, stamp):
    """Bind native rows to the actual page clock before mixing in retained fixtures."""
    report.update(calendarAt=stamp, betaEvents={})
    if report.get('status') not in ('ok', 'partial'):
        return
    pages = report.get('pageProofs', [])
    clocks = [p['checkedAt'] for p in pages if p.get('retainedObservation') is False]
    if (report.get('source') != BETA + report['date'] or report.get('matches') != len(rows)
            or len({r['id'] for r in rows}) != len(rows)
            or report.get('periodEvidence', {}).get('completedRows') != sum(r['status'] == 'completed' for r in rows)):
        report['status'] = 'invalid_count'
        return
    for row in rows:
        if clocks.count(row.get('checkedAt')) == 1:
            report['betaEvents'][row['id']] = beta_identity(row)


def beta_days(boards, days):
    # Native counts and pagination still drive the next run. Only accepted
    # counts and event proofs describe the local day.
    indexed, conflicts, seen = {}, set(), set()
    for board in boards:
        indexed.setdefault(board['date'], []).append(board)
        for mid in board.get('betaEvents', {}):
            if mid in seen:
                conflicts.add(mid)
            seen.add(mid)
        conflicts.update('betapilive-basketball-' + str(r.get('id')) for r in board.get('rejected', []))
    for day in days:
        key = str(day)
        if len(indexed.get(key, [])) != 1:
            continue
        base = indexed[key][0]
        local, proofs = {}, {}
        for date in (str(day - dt.timedelta(days=1)), key):
            if len(indexed.get(date, [])) != 1:
                continue
            native = indexed[date][0]
            if (native.get('status') not in ('ok', 'partial') or not native.get('calendarAt')
                    or native.get('calendarAt') != base.get('calendarAt')):
                continue
            for mid, entry in native.get('betaEvents', {}).items():
                if mid not in conflicts and entry[0] == key:
                    local[mid] = [date, *entry]
                    if date not in proofs:
                        proofs[date] = {k: v for k, v in native.items() if k in (
                            'source', 'date', 'provider', 'checkedAt', 'status', 'pageProofs', 'matches',
                            'retainedPages', 'retainedObservation', 'periodEvidence', 'calendarAt')}
        record = dict(base, accepted=len(local), scope='bangkok_day', boardStatus=base['status'],
                      betaEvents=local, betaBoards=proofs)
        if local and base['status'] not in ('ok', 'partial'):
            record.update(status='partial', source=next(iter(proofs.values()))['source'])
        yield record


def beta_board(row, report, stamp):
    """Return only the exact source board for an observed local fixture."""
    events = report.get('betaEvents', {})
    if (not stamp or report.get('calendarAt') != stamp or report.get('date') != row['date']
            or report.get('accepted') != len(events) or report.get('scope') != 'bangkok_day'):
        return None
    start = dt.datetime.fromisoformat(row['start'])
    utc = str(start.astimezone(dt.timezone.utc).date())
    board = report.get('betaBoards', {}).get(utc, {})
    mid = row['id']
    native = mid.removeprefix('betapilive-basketball-')
    if (not start.tzinfo or str(start.astimezone(TZ).date()) != row['date']
            or events.get(mid) != [utc, *beta_identity(row)] or not re.fullmatch('[0-9a-f]{24}', native)
            or not re.fullmatch(re.escape(BETA) + 'match/[a-z0-9-]+-' + native, row['source'])
            or board.get('date') != utc or board.get('provider') != 'Betapilive'
            or board.get('source') != BETA + utc or board.get('calendarAt') != stamp
            or board.get('status') not in ('ok', 'partial')):
        return None
    pages = [p for p in board.get('pageProofs', []) if p.get('checkedAt') == row['checkedAt']]
    if (len(pages) != 1 or pages[0].get('retainedObservation') is not False
            or pages[0].get('page') in board.get('retainedPages', [])):
        return None
    return board


def public_reports(reports):
    # The validated index carries board counts and clocks, not a second fixture archive.
    return [{k: v for k, v in r.items() if k not in ('betaEvents', 'betaBoards')} for r in reports]


def local_reports(reports, days):
    """Keep both original ESPN request dates and count only games on each Thai day."""
    result = [r for r in reports if r['provider'] != 'ESPN']
    beta = [r for r in result if r['provider'] == 'Betapilive']
    if any('betaEvents' in r for r in beta):
        result = [r for r in result if r['provider'] != 'Betapilive'] + list(beta_days(beta, days))
    by_feed = {}
    for r in reports:
        if r['provider'] == 'ESPN':
            by_feed.setdefault(r['feed'], {}).setdefault(r['date'], []).append(r)
    for feed, queried in by_feed.items():
        for day in days:
            local = day.isoformat()
            parts, fixtures, conflicts, evidence = [], {}, set(), []
            for date in (str(day - dt.timedelta(days=1)), local):
                boards = queried.get(date, [])
                if len(boards) != 1:
                    parts.append({'date': date, 'status': 'not_checked' if not boards else 'ambiguous_attempt'})
                    continue
                board = boards[0]
                parts.append({k: v for k, v in board.items() if k != 'observations'})
                if board['status'] not in ('ok', 'partial'):
                    continue
                evidence.append(board)
                for mid, obs in board['observations'].items():
                    if obs[0] != local:
                        continue
                    if mid in fixtures and fixtures[mid][1:] != obs[1:]:
                        conflicts.add(mid)
                    fixtures[mid] = [date, *obs[1:]]
            for mid in conflicts:
                del fixtures[mid]
            ok = not conflicts and all(p['status'] == 'ok' for p in parts)
            result.append(dict(provider='ESPN', feed=feed, date=local, accepted=len(fixtures),
                               status='ok' if ok else 'partial' if evidence else 'failed',
                               source=evidence[-1]['source'] if evidence else None,
                               scope='bangkok_day', boards=parts, observations=fixtures,
                               conflicts=sorted(conflicts)))
    return result


def proven(row, reports, stamp=None):
    if row.get('provider') == 'Betapilive':
        scoped = [r for r in reports if r.get('provider') == 'Betapilive' and r.get('scope') == 'bangkok_day']
        if scoped:
            return len(scoped) == 1 and beta_board(row, scoped[0], stamp) is not None
    if row.get('provider') == 'AiScore':
        return rolling_proven(row, reports)
    if row.get('provider') != 'ESPN':
        return True
    scoped = [r for r in reports if r.get('provider') == 'ESPN' and r.get('scope') == 'bangkok_day']
    if not scoped:
        # Provider-only legacy receipts predate per-event observations.
        return not any(r.get('feed') for r in reports if r.get('provider') == 'ESPN')
    native = [c for c in row.get('sourceContexts', []) if c.get('provider') == 'ESPN']
    if len(native) != 1 or native[0].get('teamIds') != [row.get('aId'), row.get('bId')]:
        return False
    feed = native[0].get('feed')
    matches = [r for r in scoped if r['feed'] == feed and r['date'] == row['date']]
    if feed not in LEAGUES or len(matches) != 1:
        return False
    report = matches[0]
    proof = report.get('observations', {}).get(row['id'])
    if not isinstance(proof, list) or len(proof) != 5 or proof[1:] != binding(row):
        return False
    day = dt.date.fromisoformat(row['date'])
    if proof[0] not in {str(day), str(day - dt.timedelta(days=1))}:
        return False
    expected = f'https://site.api.espn.com/apis/site/v2/sports/{feed}/scoreboard?dates={proof[0].replace("-", "")}&limit=1000'
    if 'college' in feed:
        expected += '&groups=50'
    return any(p.get('date') == proof[0] and p.get('source') == expected
               and p.get('status') in ('ok', 'partial') for p in report.get('boards', []))


def standings_url(feed, year):
    return f'https://site.api.espn.com/apis/v2/sports/{feed}/standings?season={year}&groups=50&limit=1000'


def refresh_standings(rows, today, state, fetch, context, deadline):
    """One current table per observed league, shared by all Thai days."""
    wanted = {}
    for row in rows:
        if row.get('provider') != 'ESPN' or not str(today) <= row['date'] <= str(today + dt.timedelta(days=HORIZON)):
            continue
        for c in row.get('sourceContexts', []):
            feed, year = c.get('feed'), c.get('seasonYear')
            if feed not in LEAGUES or type(year) is not int or year not in (today.year, today.year+1):
                continue
            if c.get('tableKey') == f'ESPN|{feed}|{year}':
                wanted[feed] = c

    def read(c):
        feed, year = c['feed'], c['seasonYear']
        url = standings_url(feed, year)
        try:
            if time.monotonic() >= deadline:
                raise TimeoutError('standings deferred')
            data = fetch(url)
            stamp = dt.datetime.now(TZ).isoformat()
            if (not str(data.get('uid', '')).startswith('s:40~l:' + LEAGUES[feed] + '~')
                    or data.get('season', {}).get('year') != year):
                raise ValueError('standings scope')
            entries = context['espn_standings'](data, 'basketball', url, stamp)
            if not entries:
                raise ValueError('no standings')
            if feed in ('basketball/nbl','basketball/nba-development'):
                for entry in entries:
                    entry['gender'] = 'men'
            table = dict(sport='basketball', provider='ESPN', rows=entries, source=url, checkedAt=stamp,
                         leagueName=c['leagueName'], gender=entries[0]['gender'])
            return c['tableKey'], table, dict(status='ok', checkedAt=stamp, source=url)
        except (OSError, HTTPException, ValueError, TypeError, IndexError, KeyError, AttributeError) as exc:
            return c['tableKey'], None, dict(status='failed', error=type(exc).__name__,
                                             source=url, checkedAt=dt.datetime.now(TZ).isoformat())
    with ThreadPoolExecutor(max_workers=4) as pool:
        for key, table, check in pool.map(read, wanted.values()):
            state.setdefault('tableChecks', {})[key] = check
            if table is not None:
                state['tables'][key] = table


def merge_standings(result, new, now, context):
    """Replace whole observations, never compose ranks from unrelated records."""
    prior, observed = result.get('standings') or [None, None], new.get('standings')
    if (new.get('provider') != 'ESPN' or not isinstance(observed, list)
            or len(observed) != 2 or not isinstance(prior, list) or len(prior) != 2):
        return
    native = [c for c in new.get('sourceContexts', []) if c.get('provider') == 'ESPN']
    if len(native) != 1 or native[0].get('teamIds') != [result.get('aId'), result.get('bId')]:
        return
    c = native[0]
    feed, year = c.get('feed'), c.get('seasonYear')
    if feed not in LEAGUES or type(year) is not int or c.get('tableKey') != f'ESPN|{feed}|{year}':
        return
    saved = list(prior)
    for i, item in enumerate(observed):
        if (not isinstance(item, dict) or item.get('source') != standings_url(feed, year)
                or item.get('teamId') != c['teamIds'][i] or item.get('provider') != 'ESPN'
                or item.get('seasonYear') != year or item.get('gender') != result.get('gender')
                or item.get('basis') != 'latest_verified_table' or not item.get('scope')
                or type(item.get('rank')) != int or item['rank'] <= 0
                or not context['basketball_verified_record'](item)):
            continue
        try:
            stamp = dt.datetime.fromisoformat(item['checkedAt'])
            if not stamp.tzinfo or stamp > now:
                continue
            if prior[i] and dt.datetime.fromisoformat(prior[i]['checkedAt']) >= stamp:
                continue
        except (ValueError, TypeError, KeyError):
            continue
        saved[i] = item
    if saved != prior:
        result['standings'] = saved


def metadata(row, feed, league, comp):
    """Use competition jurisdiction, not a guess based on the home team's name."""
    if str(league.get('id')) != LEAGUES.get(feed):
        return
    country = {'basketball/nbl': 'Australia', 'basketball/nba-development': 'United States',
               'basketball/nba': 'United States', 'basketball/wnba': 'United States'}.get(feed)
    if country and not row.get('country'):
        row.update(country=country, countryBasis='league')
    season = league.get('season') or {}
    if season.get('year') == (row.get('sourceContexts') or [{}])[0].get('seasonYear') and season.get('displayName'):
        row['season'] = season['displayName']
    venue = (comp.get('venue') or {}).get('fullName')
    if isinstance(venue, str) and venue.strip():
        row['venue'] = venue
    for field in ('country', 'season', 'venue', 'time'):
        if row.get(field):
            row.setdefault('fieldEvidence', {})[field] = dict(
                provider='ESPN', source=row['source'], sourceMatchId=row['id'],
                sourceTeamIds=[row['aId'], row['bId']], checkedAt=row['checkedAt'],
                basis='league_jurisdiction' if field == 'country' and country and row['countryBasis'] == 'league'
                else 'native_scoreboard', category=feed)


def same_game(known, game):
    """Don't add another provider copy of an exact matchup at the same instant."""
    if not game.get('time'):
        return False
    def sides(r):
        return sorted(''.join(ch for ch in r[side].casefold() if ch.isalnum()) for side in ('a', 'b'))
    # Provider transliterations can differ. Withhold ambiguous overlapping
    # rolling-feed listings, without attaching their score to another fixture.
    if game['provider'] == 'AiScore':
        def tokens(row):
            return {word.strip('().,').casefold() for k in ('a','b') for word in row[k].split()
                    if len(word) >= 4} - {'women', 'basket', 'basketball', 'club', 'team', 'ladies'}
        words = tokens(game)
        if any(old['provider'] != 'AiScore' and old.get('country') == game.get('country')
               and old.get('time') == game['time'] and words.intersection(tokens(old)) for old in known):
            return True
    return any(old['provider'] != game['provider'] and old.get('time') == game['time']
               and not (old.get('gender') and game.get('gender') and old['gender'] != game['gender'])
               and sides(old) == sides(game) for old in known)


def rolling_receipts(rows, report):
    """AiScore is a rolling feed, not a dated board. Emit proof only for days seen."""
    if (report.get('source') != 'https://www.aiscore.com/en/today-matches/basketball'
            or report.get('status') not in ('ok', 'partial') or not report.get('sourceHash')):
        return []
    by_day = {}
    for r in rows:
        if (r.get('provider') == 'AiScore' and r.get('checkedAt') == report.get('checkedAt')
                and r.get('source', '').startswith('https://www.aiscore.com/basketball/match-')
                and r['id'] == 'aiscore-basketball-' + r['source'].split('/')[-1]):
            by_day.setdefault(r['date'], {})[r['id']] = binding(r)
    return [dict(report, date=d, scope='rolling_observations', observations=obs, accepted=len(obs))
            for d, obs in by_day.items()]


def rolling_proven(row, reports):
    return any(r.get('provider') == 'AiScore' and r.get('scope') == 'rolling_observations'
               and r.get('date') == row.get('date') and r.get('checkedAt') == row.get('checkedAt')
               and r.get('source') == 'https://www.aiscore.com/en/today-matches/basketball'
               and r.get('sourceHash') and r.get('observations', {}).get(row['id']) == binding(row)
               for r in reports)


def pending_time(row):
    return (row.get('provider') == 'ESPN' and row.get('status') == 'scheduled'
            and row.get('time') is None and row.get('kickoffConfirmed') is False
            and row.get('score') == [None, None] and row.get('winner') is None)


def confirm_time(old, new):
    """Resolve only a provisional time for the same native event and local date."""
    if (not pending_time(old) or new.get('kickoffConfirmed') is not True or not new.get('time')
            or not old.get('source') or old.get('source') != new.get('source')
            or old.get('priceInfo') or old.get('sourceConflicts')
            or any(old.get(k) != new.get(k) for k in ('date', 'id', 'aId', 'bId', 'a', 'b', 'provider'))):
        return old
    start = dt.datetime.fromisoformat(new['start'].replace('Z', '+00:00')).astimezone(TZ)
    if str(start.date()) != old['date'] or start.strftime('%H:%M') != new['time']:
        return old
    return dict(old, start=new['start'], kickoffConfirmed=True, statusDetail=new.get('statusDetail'))


def update_prices(old, row, now, context):
    """Use the existing A/B, stage, bookmaker and quote-age checks."""
    if (row.get('status') != old.get('status') or not row.get('priceInfo')
            or not context['basketball_verified_active_offer'](row, row['priceInfo'], now)
            or not context['basketball_verified_active_offer'](old, row['priceInfo'], now)):
        return
    quotes = list(old.get('priceQuotes') or [])
    if row['priceInfo'] not in quotes:
        quotes.append(row['priceInfo'])
    candidate = context['basketball_select_active'](dict(old, priceQuotes=quotes), now)
    if candidate.get('priceInfo') == row['priceInfo']:
        for field in ('prices', 'priceInfo', 'priceQuotes'):
            old[field] = candidate[field]


def reviewed_nba_pair(row):
    """Normalize the two native Clippers labels only for the reviewed NBA IDs."""
    provider = row.get('provider')
    pair = {'ESPN': ('nba', '12', 'LA Clippers'),
            'Scores24': ('usa-nba', '3425', 'Los Angeles Clippers')}.get(provider)
    if (not pair or row.get('sourceConflicts') or row.get('supplemental') or not row.get('time')
            or row.get('gender') != 'men' or row.get('discipline') not in (None, 'teams')):
        return None
    slug, team_id, name = pair
    ids = [row.get('aId'), row.get('bId')]
    names = [row.get('a'), row.get('b')]
    if ids.count(team_id) != 1 or names[ids.index(team_id)] != name:
        return None
    if not any(c.get('provider') == provider and c.get('teamIds') == ids and c.get('leagueSlug') == slug
               and c.get('source') == row.get('source') for c in row.get('sourceContexts', [])):
        return None
    names[ids.index(team_id)] = 'Los Angeles Clippers'
    return dt.datetime.fromisoformat(row['start'].replace('Z','+00:00')), *names


def collapse_schedule(rows):
    """Group only uniquely paired schedules. Keep detail URLs and all result history."""
    groups = {}
    for r in rows:
        key = reviewed_nba_pair(r)
        if key:
            groups.setdefault(key, []).append(r)
    skip = set()
    for group in groups.values():
        if len(group) != 2 or {r['provider'] for r in group} != {'ESPN', 'Scores24'}:
            continue
        main, other = sorted(group, key=lambda r: r['provider'] != 'ESPN')
        if (other.get('status') != 'scheduled' or other.get('score') != [None,None]
                or other.get('winner') is not None or other.get('priceInfo')
                or any(other.get('prices') or []) or main.get('status') in ('cancelled', 'postponed')):
            continue
        proof = {k: other[k] for k in ('provider','source','checkedAt')}
        if not any(p.get('source') == proof['source'] for p in main.get('alsoReportedBy', [])):
            main['alsoReportedBy'] = [*main.get('alsoReportedBy', []), proof]
        skip.add(other['id'])
    return [r for r in rows if r['id'] not in skip]
