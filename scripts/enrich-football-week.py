"""Fill missing Football Daily fields on today's Bangkok board and the next seven."""
import argparse
from collections import Counter
import copy
import datetime as dt
from http.client import HTTPException
import json
from pathlib import Path
import re
import runpy
import time
import zlib

ROOT = Path(__file__).resolve().parents[1]


def script(name):
    return runpy.run_path(str(ROOT / 'scripts' / (name + '.py')))


TABLES = script('football-week-standings')
ROUNDS = script('football-week-rounds')
FORMS = script('team-match-form')
RECOVERY = script('recover-football-daily-columns')
AUDIT = script('football-v913-column-audit')
ODDS = script('project-priority-daily-odds')
read, save = ODDS['BRIDGE']['read'], ODDS['BRIDGE']['save']
TZ = AUDIT['TZ']
INVALID = (HTTPException, OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError, EOFError, zlib.error)


def due_for_refresh(row, now):
    """Only a complete, dated pre-kickoff board can replace a retained pair."""
    pair = row.get('standings')
    start = TABLES['instant'](row.get('start'))
    if (row.get('provider') != 'ESPN' or row.get('status') != 'scheduled'
            or not start or start <= now or row.get('kickoffConfirmed') is not True
            or row.get('standingsEvidence') or not isinstance(pair, list) or len(pair) != 2):
        return False
    for standing in pair:
        if not isinstance(standing, dict) or standing.get('provider') not in ('ESPN', 'Scores24'):
            return False
        checked = TABLES['instant'](standing.get('checkedAt'))
        if not checked or checked.astimezone(TZ).date() >= now.astimezone(TZ).date():
            return False
    return True


def refresh_pairs(rows, tables, day, now):
    choices = TABLES['tables_by_title'](tables, dt.date.fromisoformat(day), now)
    changed = 0
    for row in rows:
        if not due_for_refresh(row, now):
            continue
        proposal = dict(row, standings=[None, None])
        code = TABLES['recover_pair'](proposal, choices.get(row['competition'], []), day, now)
        if not code:
            continue
        pairs = list(zip(row['standings'], proposal['standings']))
        if any(TABLES['instant'](new['checkedAt']).astimezone(TZ).date() != now.astimezone(TZ).date()
               or new['checkedAt'] == old['checkedAt']
               or (old['provider'] == 'ESPN' and (str(old.get('teamId')) != new['teamId']
                   or old.get('seasonYear') != new['seasonYear']))
               or any(isinstance(old.get(k), (int, float)) and old[k] > new[k]
                      for k in ('played', 'wins', 'draws', 'losses'))
               for old, new in pairs):
            continue
        row['standings'] = proposal['standings']
        row['sourceContexts'] = proposal['sourceContexts']
        changed += 1
    return changed


def requested_tables(boards, now=None):
    """Only query reviewed league codes on the fixed ESPN host."""
    jobs = Counter()
    for day, board in boards.items():
        date = dt.date.fromisoformat(day)
        year = date.year if date.month >= 7 else date.year - 1
        for r in board['matches']:
            if (r.get('provider') != 'ESPN' or r.get('status') != 'scheduled'
                    or (r.get('standings') not in (None, [None, None]) and not (now and due_for_refresh(r, now)))
                    or r.get('sourceConflicts') or r.get('supplemental')):
                continue
            for code, titles in TABLES['TITLES'].items():
                if r.get('competition') in titles | TABLES['DISPLAY'].get(code, set()):
                    jobs[code, year] += 1
    return jobs.most_common()


def fetch_sources(boards, fetch, parse_table, now):
    started = time.monotonic()
    tables, rounds, errors = [], {}, {}
    for (code, year), _ in requested_tables(boards, now())[:12]:
        if time.monotonic() - started >= 45:
            errors['tables'] = 'deferred'
            break
        url = (f'https://site.api.espn.com/apis/v2/sports/soccer/{code}/standings'
               f'?season={year}&groups=50&limit=1000')
        try:
            raw, checked = fetch(url, 3600)
            doc = json.loads(raw)
            if (doc.get('name') not in TABLES['TITLES'][code]
                    or doc['season']['year'] != year or not AUDIT['stamp'](checked)):
                raise ValueError('Unexpected league or season')
            rows = parse_table(doc, 'football', url, checked)
            if not rows:
                raise ValueError('No standings')
            tables.append(dict(key=f'ESPN|soccer/{code}|{year}', leagueName=doc['name'],
                               provider='ESPN', checkedAt=checked, source=url, rows=rows))
        except INVALID as exc:
            errors[code] = type(exc).__name__
    # One board per date, never one call per fixture.
    for day, board in boards.items():
        if time.monotonic() - started >= 60:
            errors['rounds'] = 'deferred'
            break
        if not any(not r.get('round') and ROUNDS['daily_key'](r) and ROUNDS['safe'](r)
                   for r in board['matches']):
            continue
        url = ROUNDS['source_url'](day)
        try:
            raw, _ = fetch(url, 1800)
            data = json.loads(raw)
            if not isinstance(data.get('Stages'), list):
                raise ValueError('Invalid board')
            rounds[day] = data
        except INVALID as exc:
            errors[day] = type(exc).__name__
    return dict(sport='football', tables=tables, generatedAt=now().isoformat()), rounds, errors


def verified_previous(prior, now):
    # Older archive files omit currentSeason. Accept only the directly identified,
    # finished previous edition under the matching current season key.
    out = {}
    if not isinstance(prior, dict):
        return out
    for key, table in prior.items():
        m = re.fullmatch(r'ESPN\|soccer/' + TABLES['SLUG'] + r'\|([0-9]{4})', key)
        if not m or m[1] not in TABLES['TITLES'] or not isinstance(table, dict):
            continue
        year = int(m[2])
        expected_url = (f'https://site.api.espn.com/apis/v2/sports/soccer/{m[1]}/standings'
                        f'?season={year-1}&groups=50&limit=1000')
        names = {f'{year-1}-{year % 100:02} {title}' for title in TABLES['TITLES'][m[1]]}
        end, checked = (AUDIT['stamp'](table.get(k)) for k in ('end', 'checkedAt'))
        # Some closed editions give only an end date. Wait until that entire
        # date has elapsed, including the westernmost local timezone.
        if not end and isinstance(table.get('end'), str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', table['end']):
            parsed = AUDIT['stamp'](table['end'] + 'T00:00:00-12:00')
            if parsed:
                end = parsed + dt.timedelta(days=1)
        if (table.get('currentSeason', False) is False and table.get('source') == expected_url
                and isinstance(table.get('season'), str) and table['season'] in names
                and end and checked and end.year == year and end < checked <= now):
            out[key] = dict(table, currentSeason=False)
    return out


def closed_ranks(row, prior, now):
    """Use the current native pair to select a closed edition of that same league."""
    empty = [None, None]
    snapshot = TABLES['bound_snapshot'](row, row['date'], now, prior_only=True)
    if not snapshot:
        return empty
    context = snapshot['sourceContexts'][0]
    table = prior.get(context['tableKey'])
    if not table or not isinstance(table.get('teams'), dict):
        return empty
    checked = AUDIT['stamp'](table.get('checkedAt'))
    if not checked or checked >= AUDIT['stamp'](row['start']):
        return empty
    if context['leagueSlug'] != 'aus.w.1':
        return FORMS['football_previous_from_standings'](snapshot, prior, now)
    # Keep the women's competition in its own ESPN namespace. The shared
    # domestic helper intentionally accepts men's divisions only.
    result = []
    for tid in context['teamIds']:
        places = table['teams'].get(tid)
        if (isinstance(places, list) and len(places) == 1 and isinstance(places[0], list)
                and len(places[0]) == 2 and places[0][1] == 'Regular Season'
                and type(places[0][0]) is int and 0 < places[0][0] <= len(table['teams'])):
            result.append(dict(rank=places[0][0], scope=places[0][1], season=table['season'],
                               source=table['source'], basis='verified_current_espn_domestic_pair'))
        else:
            result.append(None)
    return empty if result[0] == result[1] else result


def fill_form(board, form, history, prior, recent, now):
    day = board['date']
    changes = Counter()
    for row in board['matches']:
        mid = row['id']
        if (row.get('sourceConflicts') or row.get('genderConflict') or row.get('supplemental')
                or row.get('kickoffConfirmed') is False or not row.get('start')
                or not row.get('aId') or not row.get('bId') or str(row['aId']) == str(row['bId'])):
            continue
        base = dict(ids=[row['aId'],row['bId']], start=row['start'])
        stored = form['matches'].get(mid, base)
        if not isinstance(stored, dict) or any(stored.get(k) != v for k,v in base.items()):
            continue
        result = dict(stored)
        ranks = stored.get('previous', [None, None])
        if (row.get('provider') == 'ESPN' and isinstance(ranks, list) and len(ranks) == 2
                and None in ranks and row.get('standings') and all(row['standings']) and prior):
            checked = closed_ranks(row, prior, now)
            filled = [new if old is None else old for old, new in zip(ranks, checked)]
            if filled != ranks:
                changes['previousRankSides'] += ranks.count(None) - filled.count(None)
                result['previous'] = filled
        if row.get('status') == 'completed' and 'footballHalves' not in stored:
            halves = FORMS['football_daily_halves'](row, row, now)
            if halves:
                changes['verifiedHalves'] += 1
                result['footballHalves'] = halves
        if stored != result:
            form['matches'][mid] = result
    changes.update(RECOVERY['extend_form'](board, form, history, day, now, by_team=recent))
    return dict(changes)


def process(board, form, tables, retained, rounds, history, prior, recent, now):
    day = board['date']
    rows = board['matches']
    before = AUDIT['measure'](rows, form['matches'], day, now)['columns']
    refreshed = refresh_pairs(rows, tables, day, now)
    paired = TABLES['apply'](rows, tables, day, now)
    # A fresh table that rejects this pair takes precedence over an older
    # snapshot of the same competition, even when the older names match.
    keys = {t['key'] for t in tables.get('tables', [])}
    if keys and isinstance(retained, dict) and isinstance(retained.get('tables'), list):
        retained = dict(retained, tables=[t for t in retained['tables']
                                         if isinstance(t,dict) and t.get('key') not in keys])
    archived = TABLES['apply'](rows, retained, day, now)
    bridged = TABLES['fill_same_fixture'](rows, day, now)
    metadata = RECOVERY['META']['apply'](rows, day, now)['appliedByField']
    round_report = ROUNDS['apply'](rows, rounds, day, now) if rounds else {}
    form_report = fill_form(board, form, history, prior, recent, now)
    after = AUDIT['measure'](rows, form['matches'], day, now)['columns']
    gains = {k:v['available']-before[k]['available'] for k,v in after.items()
             if v['available'] != before[k]['available']}
    if any(n < 0 for n in gains.values()):
        raise ValueError('Existing coverage regressed')
    return dict(fixtures=len(rows), refreshedPairs=refreshed, standings=paired, retainedStandings=archived, sameFixtureStandings=bridged,
                metadata=metadata, rounds=round_report, form=form_report, gains=gains)


def run(root, online=False, write=False, clock=lambda: dt.datetime.now(TZ)):
    dist = root / 'dist'
    detail = dist / 'sports-detail/football'
    daily = dist / 'sports-daily/football'
    results, boards = {}, {}
    days = ODDS['scope'](clock(), 'football')
    for day in days:
        try:
            b = read(daily / (day + '.json.gz'))
            if b is None:
                results[day] = dict(state='unavailable')
                continue
            rows = b['matches']
            if (b['sport'] != 'football' or b['date'] != day or not isinstance(rows, list)
                    or any(r['date'] != day or not isinstance(r['id'], str) or not r['id'] for r in rows)
                    or len({r['id'] for r in rows}) != len(rows)):
                raise ValueError('Invalid or duplicate fixture')
            boards[day] = b
        except INVALID:
            results[day] = dict(state='invalid_board_retained')

    live, rounds, errors = {}, {}, {}
    if online:
        context = script('refresh-sports-context')
        live, rounds, errors = fetch_sources(boards, context['fetch'], context['C']['espn_standings'], clock)
    now = clock()
    if days != ODDS['scope'](now, 'football'):
        raise ValueError('Bangkok date rolled over during collection')

    def optional(path, default):
        try:
            return read(path) or default
        except INVALID:
            errors[path.name] = 'invalid_archive'
            return default

    retained = optional(detail / 'tables.json.gz', {})
    history = optional(detail / 'history.json.gz', {})
    prior = verified_previous(optional(root / 'data/previous-league-tables.json.gz', {}), now)
    try:
        recent = RECOVERY['index_history'](history, now)
    except INVALID:
        errors['history'] = 'unavailable'
        history, recent = {'sport':'football', 'matches':[]}, {}
    for day, board in boards.items():
        path = detail / 'form' / (day + '.json.gz')
        try:
            form = read(path)
            if form is None:
                form = {'matches':{}}
            if (not isinstance(form.get('matches'), dict) or form.get('date', day) != day
                    or form.get('sport', 'football') != 'football'):
                raise ValueError('Unknown form')
            working, extended = copy.deepcopy(board), copy.deepcopy(form)
            stats = process(working, extended, live, retained, rounds.get(day), history, prior, recent, now)
            if write:
                if working != board:
                    save(daily / path.name, working)
                if extended != form:
                    path.parent.mkdir(exist_ok=True)
                    save(path, extended)
            results[day] = dict(state='checked', **stats)
        except INVALID as exc:
            results[day] = dict(state='review_required', error=type(exc).__name__)
    return dict(checkedAt=now.isoformat(), write=write, online=online, errors=errors, days=results)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fetch', action='store_true', help='Check public standings and matchdays')
    p.add_argument('--write', action='store_true', help='Save validated missing fields only')
    args = p.parse_args()
    print(json.dumps(run(ROOT, args.fetch, args.write), ensure_ascii=False))
