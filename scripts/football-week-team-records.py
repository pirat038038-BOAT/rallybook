"""Daily football team records for existing primary and supplemental fixtures.

Keep independent tables in dated form files. Never replace the provider's
fixture, quotes, result or original standings with a community observation.
"""
import argparse
import collections
import copy
import datetime as dt
import json
import runpy
import time
from pathlib import Path
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
WEEK = runpy.run_path(str(ROOT/'scripts/enrich-football-week.py'))
load, save, TZ = WEEK['read'], WEEK['save'], WEEK['TZ']
PREVIOUS = WEEK['script']('football-week-previous')
LEAGUE = WEEK['script']('football-week-league-source')
for module in ('football-week-northern', 'football-week-regions'):
    additions = WEEK['script'](module)['LEAGUES']
    if LEAGUE['LEAGUES'].keys() & additions.keys():
        raise ValueError("Conflicting football competition rules")
    LEAGUE['LEAGUES'].update(additions)

BINDING = (*LEAGUE['BINDING'], 'provider', 'sourceMatchId', 'gender', 'discipline')
instant = WEEK['TABLES']['instant']
MAX_LEAGUES = 24
MAX_SECONDS = 115


def binding(row):
    return {k: row.get(k) for k in BINDING}


def load_day(dist, day):
    name = day + '.json.gz'
    path = dist / 'sports-detail/football/form' / name
    board = load(dist / 'sports-daily/football' / name)
    if board is None:
        return None
    overlay = load(dist / 'moviodds-daily/football' / name)
    form = load(path)
    if form is None:
        form = {'matches': {}}
    if (form.get('date', day) != day or form.get('sport', 'football') != 'football'
            or not isinstance(form.get('matches'), dict) or not isinstance(form.get('footballTeamSeasons', {}), dict)):
        raise ValueError('Invalid form')
    rows = []
    for doc in (board, overlay):
        if doc is None:
            continue
        if (doc.get('sport') != 'football' or doc.get('date') != day or not isinstance(doc.get('matches'), list)
                or (doc is overlay and doc.get('supplementalOnly') is not True)):
            raise ValueError('Wrong board')
        for r in doc['matches']:
            if (not r.get('id') or r.get('date') != day or bool(r.get('supplemental')) != (doc is overlay)):
                raise ValueError('Wrong fixture')
            rows.append(r)
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Duplicate fixture ID')
    return dict(matches=rows, form=form, path=path)


def needed(boards, now, attempts):
    """Retry failed leagues on a bounded cadence, prioritizing untried leagues."""
    demand = collections.Counter()
    today = now.astimezone(TZ).date()
    for day, doc in boards.items():
        stored = doc['form'].get('footballTeamSeasons', {})
        for r in doc['matches']:
            key = LEAGUE['candidate'](r, day, now)
            if not key or r.get('standings') not in (None,[None,None]):
                continue
            old = stored.get(r['id']) or {}
            stamp = instant(old.get('checkedAt'))
            if (old.get('binding') == binding(r) and stamp and stamp <= now and
                    stamp.astimezone(TZ).date() == today):
                continue
            demand[key[0]] += 1
    priority = []
    for slug, hits in demand.items():
        last = instant(attempts.get(slug))
        if last and last <= now and last.astimezone(TZ).date() == today and now-last < dt.timedelta(hours=6):
            continue
        priority.append((last.timestamp() if last and last <= now else 0, -hits, slug))
    return [s for _,_,s in sorted(priority)[:MAX_LEAGUES]]


def collect(boards, attempts, fetch, clock, delay):
    """One serial, paced download per needed article, never per match."""
    slugs = needed(boards, clock(), attempts)
    tables, errors = {}, {}
    start = time.monotonic()
    last = None
    blocked = False

    def paced(url, ttl):
        nonlocal last, blocked
        if not url.startswith(LEAGUE['DOMAIN']):
            raise ValueError('Unexpected host')
        if time.monotonic() - start >= MAX_SECONDS:
            raise TimeoutError('Time budget')
        if last is not None:
            time.sleep(max(0, delay - (time.monotonic() - last)))
        last = time.monotonic()
        try:
            return fetch(url, ttl)
        except HTTPError as exc:
            blocked = exc.code in (403, 429, 503)
            raise

    for slug in slugs:
        if time.monotonic() - start >= MAX_SECONDS:
            errors['deferred'] = 'budget'
            break
        selected, failures = LEAGUE['fetch_tables'](boards, paced, clock, slugs=[slug])
        tables.update(selected)
        errors.update(failures)
        attempts[slug] = clock().isoformat()
        if blocked or 'TimeoutError' in failures.values():
            break
    return tables, errors


def attach(board, tables, prior, retained, day, now):
    rows = copy.deepcopy(board['matches'])
    form = copy.deepcopy(board['form'])
    primary = [m for m in rows if not m.get('supplemental')]
    stats = PREVIOUS['apply'](primary, form, prior, day, now, retained)
    changes = LEAGUE['apply'](rows, tables, day, now)
    slots = form.get('footballTeamSeasons', {})
    counts = collections.Counter()
    for row in rows:
        evidence = row.get('standingsEvidence') or {}
        if evidence.get('basis') != LEAGUE['BASIS']:
            continue
        mid = row['id']
        verified = LEAGUE['candidate'](row, day, now)
        if not verified or not LEAGUE['pair'](verified, tables, now):
            continue
        if mid in form.get('providerStandings', {}) or mid in form.get('supplementalStandings', {}):
            continue
        observed = instant(evidence['checkedAt'])
        old = slots.get(mid, {})
        same = old.get('binding') == binding(row)
        last = instant(old.get('checkedAt')) if same else None
        if last and last >= observed:
            continue
        pair = row['standings']
        previous = LEAGUE['previous_pair'](row, tables, day, now)
        if same:
            if (old.get('sourceTeamIds') != evidence['sourceTeamIds']
                    or old.get('asOf', '') > evidence['asOf']
                    or any(x['played'] > y['played'] for x,y in zip(old['standings'],pair))):
                continue
            # Failure to refresh a closed edition must not remove its verified values.
            for i, p in enumerate(old.get('previous', [])):
                if p and p.get('teamId') == pair[i]['teamId'] and p.get('seasonYear') == pair[i]['seasonYear']-1:
                    previous[i] = previous[i] or p
        slots[mid] = dict(binding=binding(row), sourceTeamIds=evidence['sourceTeamIds'],
                          checkedAt=evidence['checkedAt'], source=evidence['source'],
                          asOf=evidence['asOf'], standings=pair, previous=previous)
        counts['refreshedPairs' if same else 'newPairs'] += 1
        counts['previousSides'] += sum(bool(p) for p in previous)
    if slots:
        form['footballTeamSeasons'] = slots
    return form, dict(espn=stats, independent=dict(counts), candidates=changes['fixtures'])


def run(root, *, online=False, write=False, clock=lambda: dt.datetime.now(TZ), fetch=None, delay=1.1):
    dist = root / 'dist'
    detail = dist / 'sports-detail/football'
    path = root / 'data/football-week-team-attempts.json'
    boards, days, errors, tables = {}, {}, {}, {}
    window = WEEK['ODDS']['scope'](clock(), 'football')
    for day in window:
        try:
            doc = load_day(dist, day)
            if doc:
                boards[day] = doc
            else:
                days[day] = dict(state='unavailable')
        except WEEK['INVALID'] as exc:
            days[day] = dict(state='retained_invalid', error=type(exc).__name__)
    try:
        prior = load(root/'data/previous-league-tables.json.gz') or {}
        retained = load(detail/'tables.json.gz') or {}
    except WEEK['INVALID']:
        prior, retained, errors['archives'] = {}, {}, 'unavailable'
    attempts = json.loads(path.read_text()) if path.exists() else {}
    before = dict(attempts)
    if online:
        if fetch is None:
            fetch = WEEK['script']('refresh-sports-context')['fetch']
        tables, failures = collect(boards, attempts, fetch, clock, delay)
        errors.update(failures)
    now = clock()
    if WEEK['ODDS']['scope'](now, 'football') != window:
        raise ValueError('Bangkok date changed; retry on the next run')
    for day, doc in boards.items():
        try:
            result, stats = attach(doc, tables, prior, retained, day, now)
            if write and result != doc['form']:
                doc['path'].parent.mkdir(parents=True, exist_ok=True)
                save(doc['path'], result)
            days[day] = dict(state='checked', rows=len(doc['matches']), **stats)
        except WEEK['INVALID'] as exc:
            days[day] = dict(state='review_required', error=type(exc).__name__)
    if write and attempts != before:
        path.parent.mkdir(exist_ok=True, parents=True)
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(attempts, sort_keys=True, indent=2)+'\n')
        tmp.replace(path)
    return dict(checkedAt=now.isoformat(), fetchedArticles=len(tables), days=days, errors=errors)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(ROOT, online=args.fetch, write=args.write), ensure_ascii=False))
