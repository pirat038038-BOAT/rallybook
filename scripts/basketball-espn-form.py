"""Observed ESPN college basketball finals for sides without a published season record."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, wait
import datetime as dt
from http.client import HTTPException
from pathlib import Path
import re
import runpy
import time
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
RECORDS = runpy.run_path(str(HERE / 'basketball-scoreboard-records.py'))
WINDOW = runpy.run_path(str(HERE / 'basketball-daily-window.py'))
TZ, instant = RECORDS['TZ'], RECORDS['instant']
EASTERN = ZoneInfo('America/New_York')
FEEDS = ('basketball/mens-college-basketball', 'basketball/womens-college-basketball')
MAX_SECONDS = 9
IDENTITY = ('id', 'source', 'start', 'date', 'competition', 'gender', 'aId', 'bId', 'a', 'b')


def _native(row, now):
    ctx = RECORDS['context'](row)
    if (not ctx or ctx['feed'] not in FEEDS or instant(row['checkedAt']) > now
            or row.get('sport', 'basketball') != 'basketball' or row.get('discipline') not in (None, 'teams')
            or row.get('ageGroup') or row.get('genderConflict') or row['a'] == row['b']
            or not row.get('competition') or row['competition'] != ctx.get('leagueName')
            or not isinstance(row.get('alsoReportedBy', []), list)
            or any(not isinstance(item, dict) or item.get('mappingConflict') for item in row.get('alsoReportedBy', []))):
        return None
    return ctx


def _targets(rows, now):
    today = now.astimezone(TZ).date()
    for row in rows:
        ctx = _native(row, now)
        if not ctx or not 0 <= (dt.date.fromisoformat(row['date']) - today).days <= WINDOW['HORIZON']:
            continue
        table = row.get('standings')
        if isinstance(table, list) and len(table) == 2 and None in table:
            yield row, ctx


def _board(feed, month):
    return f'https://site.api.espn.com/apis/site/v2/sports/{feed}/scoreboard?dates={month}&limit=1000&groups=51'


def _score(values):
    if (isinstance(values, list) and len(values) == 2
            and all(type(v) in (str, int) and re.fullmatch('[1-9][0-9]{0,3}', str(v)) for v in values)):
        a, b = map(int, values)
        if a != b:
            return [a, b]


def _event(event, feed, month, name, now):
    """Require a regular-season final with two ordered teams and a consistent winner."""
    eid, season = event['id'], event['season']
    league = 's:40~l:' + WINDOW['LEAGUES'][feed]
    start = instant(event['date'])
    comp, = event['competitions']
    if (not re.fullmatch('[1-9][0-9]*', eid) or event['uid'] != league+'~e:'+eid
            or comp['id'] != eid or comp['uid'] != event['uid']+'~c:'+eid or comp['timeValid'] is not True
            or not start or not start < now or start != instant(comp['date'])
            or start.astimezone(EASTERN).strftime('%Y%m') != month
            or season['type'] != 2 or season['slug'] != 'regular-season'):
        return None
    for node in (event, comp):
        status = node['status']['type']
        if status['name'] != 'STATUS_FINAL' or status['state'] != 'post' or status['completed'] is not True:
            return None
    people = comp['competitors']
    if len(people) != 2 or {p['homeAway'] for p in people} != {'home', 'away'}:
        return None
    pair = sorted(people, key=lambda p: p['homeAway'] != 'home')
    score = _score([p['score'] for p in pair])
    if not score:
        return None
    winner = 1 if score[0] > score[1] else 2
    for i, p in enumerate(pair):
        if (p['id'] != p['team']['id'] or p['uid'] != league+'~t:'+p['id']
                or p['team']['uid'] != p['uid'] or p['winner'] is not (winner == i+1)):
            return None
    slug = feed.split('/')[1]
    path = f'https://www.espn.com/{slug}/game/_/gameId/{eid}'
    source, = (link['href'] for link in event['links']
               if re.fullmatch(re.escape(path) + r'(?:/[a-zA-Z0-9_-]*)?', link['href']))
    ids = [p['id'] for p in pair]
    ctx = dict(provider='ESPN', feed=feed, leagueSlug=slug, leagueName=name, teamIds=ids,
               seasonYear=season['year'], tableKey=f"ESPN|{feed}|{season['year']}", source=source)
    return dict(provider='ESPN', id='espn-basketball-'+eid, source=source, sourceContexts=[ctx],
                start=event['date'], date=str(start.astimezone(TZ).date()), checkedAt=now.isoformat(),
                competition=name, gender=RECORDS['GENDER'][slug], aId=ids[0], bId=ids[1],
                a=pair[0]['team']['displayName'], b=pair[1]['team']['displayName'],
                status='completed', statusDetail='Final', score=score, winner=winner, boardSource=_board(feed, month))


def refresh(rows, now, fetch):
    """Two monthly boards per active NCAA feed at most, shared by all eight Thai dates."""
    wanted = defaultdict(set)
    for row, ctx in _targets(rows, now):
        for i, k in enumerate('ab'):
            if row['standings'][i] is None:
                wanted[ctx['feed']].add((ctx['seasonYear'], row[k+'Id'], row[k]))
    if not wanted:
        return []
    first = now.astimezone(EASTERN).date().replace(day=1)
    months = [d.strftime('%Y%m') for d in (first, first - dt.timedelta(days=1))]
    deadline = time.monotonic() + MAX_SECONDS

    def collect(feed, month):
        if time.monotonic() >= deadline:
            return []
        doc = fetch(_board(feed, month))
        league, = doc['leagues']
        uid = WINDOW['LEAGUES'][feed]
        events = doc['events']
        if (league['id'] != uid or league['uid'] != 's:40~l:'+uid or league['slug'] != feed.split('/')[1]
                or doc['groups'] != ['51'] or not isinstance(events, list) or len(events) >= 1000):
            return []
        unique = Counter(e['id'] for e in events)
        found = []
        for event in events:
            try:
                if unique[event['id']] != 1:
                    continue
                row = _event(event, feed, month, league['name'], now)
                if row and _native(row, now) and any((event['season']['year'], row[k+'Id'], row[k])
                                                    in wanted[feed] for k in 'ab'):
                    found.append(row)
            except (KeyError, TypeError, AttributeError, ValueError, IndexError, OverflowError):
                continue
        return found

    pool = ThreadPoolExecutor(max_workers=4)
    tasks = [pool.submit(collect, feed, month) for feed in wanted for month in months]
    done, _ = wait(tasks, timeout=max(0, deadline-time.monotonic()))
    pool.shutdown(wait=False, cancel_futures=True)
    finals = []
    for task in done:
        try:
            finals.extend(task.result())
        except (OSError, HTTPException, KeyError, TypeError, ValueError, IndexError, AttributeError):
            continue
    return finals


def _final(row, now):
    score = _score(row.get('score'))
    return (row['status'] == 'completed' and str(row.get('statusDetail', '')).startswith('Final')
            and not any(row.get(k) for k in ('periodScoreConflict', 'halfScoreConflict', 'sourceFinalScoreMissing'))
            and score and type(row.get('winner')) is int and row['winner'] == (1 if score[0] > score[1] else 2)
            and instant(row['start']) < instant(row['checkedAt']) <= now)


def _proof(row):
    proof = {k: row[k] for k in ('id', 'source', 'start', 'checkedAt', 'winner', 'boardSource') if k in row}
    return dict(proof, teamIds=[row['aId'], row['bId']], teams=[row['a'], row['b']], score=_score(row['score']))


def extend(doc, history, form, now, extra=None):
    """Fill only unrecorded sides. Never change the board, graph aliases, ranks or season totals."""
    if (not isinstance(now, dt.datetime) or now.utcoffset() is None
            or not all(isinstance(d, dict) for d in (doc, history, form)) or not isinstance(doc.get('date'), str)
            or doc.get('sport') != 'basketball' or history.get('sport') != 'basketball'
            or form.get('sport', 'basketball') != 'basketball' or form.get('date', doc.get('date')) != doc.get('date')
            or not isinstance(history.get('lookup'), dict) or not isinstance(form.get('matches'), dict)
            or not isinstance(history.get('reversedAliases', []), list)
            or not all(isinstance(mid, str) for mid in history.get('reversedAliases', []))
            or not all(isinstance(d.get('matches'), list) for d in (doc, history))):
        return 0
    targets = list(_targets(doc['matches'], now))
    if not targets:
        return 0
    wanted = {r[k+'Id'] for r, _ in targets for i, k in enumerate('ab') if r['standings'][i] is None}
    archive = [r for r in history['matches'] if isinstance(r, dict) and isinstance(r.get('id'), str)]
    entries = {r['id']: r for r in archive}
    ids = Counter(r['id'] for r in archive)
    fixtures = Counter(r['id'] for r in doc['matches'] if isinstance(r, dict) and isinstance(r.get('id'), str))
    reversed_ids = set(history.get('reversedAliases', []))
    lookup = history['lookup']

    def direct(r):
        mid = r['id']
        return (ids[mid] == 1 and mid not in reversed_ids and lookup.get(mid) == mid
                and r.get('aliasIds', [mid]) == [mid])

    # An exact newer final may supersede an old scheduled result for this calculation only.
    # Never let an external result override an archive conflict or duplicate the same game.
    extras = [r for r in (extra or []) if isinstance(r, dict) and isinstance(r.get('id'), str)]
    duplicates = Counter(r['id'] for r in extras)
    finals, ambiguous = {}, set()
    for r in archive:
        if (r.get('provider') == 'ESPN' and r['id'].startswith('espn-basketball-')
                and any(isinstance(r.get(k), str) and r[k] in wanted for k in ('aId', 'bId'))
                and direct(r) and _native(r, now) and _final(r, now)):
            finals[r['id']] = r
    for r in extras:
        mid = r['id']
        ctx = _native(r, now)
        if (not ctx or not _final(r, now) or duplicates[mid] != 1
                or r.get('boardSource') != _board(ctx['feed'], instant(r['start']).astimezone(EASTERN).strftime('%Y%m'))):
            continue
        old = entries.get(mid)
        if old is not None:
            if (not direct(old) or not _native(old, now) or any(old.get(k) != r[k] for k in IDENTITY)
                    or old.get('status') == 'completed' and _score(old.get('score')) != r['score']):
                ambiguous.add(mid)
                continue
            if (old['status'] != 'scheduled' or old.get('winner') is not None
                    or any(old.get(k) for k in ('periodScoreConflict', 'halfScoreConflict', 'sourceFinalScoreMissing'))
                    or old.get('score') not in (None, [None, None])
                    or instant(old['checkedAt']) >= instant(r['checkedAt'])):
                continue
        elif mid in lookup or mid in reversed_ids:
            continue
        finals[mid] = r
    samples = defaultdict(list)
    appearances = Counter()
    for mid, r in finals.items():
        if mid in ambiguous or r['date'] >= doc['date']:
            continue
        key = _native(r, now)['tableKey']
        for i, k in enumerate('ab'):
            team = r[k+'Id']
            appearances[key, team, r['date']] += 1
            samples[key, team, r[k], r['competition']].append((r, r['winner'] == i+1))

    changed = 0
    for row, ctx in targets:
        mid, key = row['id'], ctx['tableKey']
        saved = entries.get(mid)
        keys = ['ESPN|basketball|' + row['gender'] + '||' + team for team in ctx['teamIds']]
        if (row['date'] != doc['date'] or fixtures[mid] != 1 or not saved or not direct(saved)
                or not _native(saved, now) or any(saved.get(k) != row[k] for k in IDENTITY)
                or [saved.get('aKey'), saved.get('bKey')] != keys):
            continue
        binding = dict(ids=ctx['teamIds'], keys=keys, start=row['start'])
        base = form['matches'].get(mid, dict(**binding, records=[None, None], previous=[None, None],
                                             basis='verified_archive_before_fixture_date', cutoffDate=row['date']))
        if (not isinstance(base, dict) or any(base.get(k) != v for k, v in binding.items())
                or base.get('cutoffDate', row['date']) != row['date']
                or not isinstance(base.get('hourlyFormEvidence', {}), dict)
                or not isinstance(base.get('records'), list) or len(base['records']) != 2):
            continue
        records, proof = list(base['records']), dict(base.get('hourlyFormEvidence', {}))
        for i, k in enumerate('ab'):
            if (row['standings'][i] is not None or k in proof or records[i] is not None
                    and not (records[i] == [0, 0, 0] and all(type(v) is int for v in records[i]))):
                continue
            team = row[k+'Id']
            selected = [(r, win) for r, win in samples[key, team, row[k], row['competition']]
                        if appearances[key, team, r['date']] == 1 and instant(r['checkedAt']) < instant(row['start'])]
            if not selected:
                continue
            selected.sort(key=lambda p: p[0]['date'])
            wins = sum(win for _, win in selected)
            records[i] = [wins, 0, len(selected)-wins]
            proof[k] = dict(basis='native_espn_same_season_prior_finals', tableKey=key,
                            observations=[[r['id'], r['checkedAt']] for r, _ in selected],
                            finals=[_proof(r) for r, _ in selected])
            changed += 1
        if records != base['records']:
            form['matches'][mid] = dict(base, records=records, hourlyFormEvidence=proof)
    return changed
