"""Daily football team records for existing primary and supplemental fixtures.

Keep independent tables in dated form files. Never replace the provider's
fixture, quotes, result or original standings with a community observation.
"""
import argparse
import collections
import copy
import datetime as dt
import json
import os
import runpy
import time
from pathlib import Path
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
WEEK = runpy.run_path(str(ROOT/'scripts/enrich-football-week.py'))
load, save, TZ = WEEK['read'], WEEK['save'], WEEK['TZ']
PREVIOUS = WEEK['script']('football-week-previous')
LEAGUE = WEEK['script']('football-week-league-source')
CACHE = WEEK['script']('football-week-table-cache')
ADJACENT = WEEK['script']('football-week-adjacent')
for module in ('football-week-northern', 'football-week-regions', 'football-week-additions', 'football-week-adjacent'):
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
    form = load(path)
    if form is None:
        form = {'matches': {}}
    if (form.get('date', day) != day or form.get('sport', 'football') != 'football'
            or not isinstance(form.get('matches'), dict) or not isinstance(form.get('footballTeamSeasons', {}), dict)):
        raise ValueError('Invalid form')

    def fixtures(doc, supplemental):
        if (doc.get('sport') != 'football' or doc.get('date') != day or not isinstance(doc.get('matches'), list)
                or (supplemental and doc.get('supplementalOnly') is not True)):
            raise ValueError('Wrong board')
        for r in doc['matches']:
            if (not isinstance(r.get('id'), str) or not r['id'] or r.get('date') != day
                    or bool(r.get('supplemental')) != supplemental):
                raise ValueError('Wrong fixture')
        if len({r['id'] for r in doc['matches']}) != len(doc['matches']):
            raise ValueError('Duplicate fixture ID')
        return doc['matches']

    rows = fixtures(board, False)
    result = dict(matches=rows, form=form, path=path)
    try:
        overlay = load(dist / 'moviodds-daily/football' / name)
        if overlay is not None:
            extra = fixtures(overlay, True)
            if {r['id'] for r in rows}.intersection(r['id'] for r in extra):
                raise ValueError('Duplicate fixture ID')
            result['matches'] = rows + extra
    except WEEK['INVALID'] as error:
        result['overlayError'] = type(error).__name__
    return result


def needed(boards, now, attempts, cached=None):
    """Retry failed leagues on a bounded cadence, prioritizing untried leagues."""
    demand = collections.Counter()
    today = now.astimezone(TZ).date()
    for day, doc in boards.items():
        stored = doc['form'].get('footballTeamSeasons', {})
        for r in ADJACENT['proposals'](doc['matches'], day, now):
            key = LEAGUE['candidate'](r, day, now)
            if not key or r.get('standings') not in (None,[None,None]):
                continue
            old = stored.get(r['id']) or {}
            stamp = instant(old.get('checkedAt'))
            prior_expected = key[0] not in LEAGUE['SPLIT']
            if (old.get('binding') == binding(r) and stamp and stamp <= now and
                    stamp.astimezone(TZ).date() == today and
                    (not prior_expected or all(old.get('previous') or [None, None]))):
                continue
            if (cached and LEAGUE['snapshot'](key, cached, now) and
                    (not prior_expected or LEAGUE['snapshot'](key, cached, now, True))):
                continue
            demand[key[0]] += 1
    priority = []
    for slug, hits in demand.items():
        last = instant(attempts.get(slug))
        if last and last <= now and last.astimezone(TZ).date() == today and now-last < dt.timedelta(hours=6):
            continue
        priority.append((last.timestamp() if last and last <= now else 0, -hits, slug))
    return [s for _,_,s in sorted(priority)[:MAX_LEAGUES]]


def closed_targets(row, old, day, now):
    """Use the ordered club articles bound to a verified pre-match pair."""
    if (not isinstance(old,dict) or old.get('binding') != binding(row) or row.get('provider')!='MoviOdds'
            or row.get('supplemental') is not True or row.get('countryBasis')!='league'
            or row.get('source')!='https://moviodds.com/odds?sport=soccer'
            or row.get('date')!=day or row.get('kickoffConfirmed') is False
            or row.get('identityVerified') is False or row.get('gender') not in (None,'','men')
            or any(row.get(k) for k in LEAGUE['ROUNDS']['CONFLICTS'] if k!='supplemental')
            or row.get('sourceSignature')!=dict(home=row['a'],away=row['b'],league=row['competition'],kickoffUtc=row['start'])):
        return
    rule = LEAGUE['LEAGUES'].get((row['country'],row['competition']))
    if not rule or rule[0] not in ('Egyptian_Premier_League','Liga_Portugal_2'):
        return
    start, last, seen = instant(row['start']),instant(old.get('checkedAt')),instant(row.get('checkedAt'))
    if not start or not seen or seen>now or not last or not last<start<=now or start.astimezone(TZ).date().isoformat()!=day:
        return
    year = int(day[:4])-int(day[5:7]<'07')
    slug,h2,h3,aliases = rule
    pair,ids,prior = old.get('standings'),old.get('sourceTeamIds'),old.get('previous')
    if (not all(isinstance(v,list) and len(v)==2 for v in (pair,ids,prior)) or all(prior)
            or not all(ids) or ids[0]==ids[1]
            or old.get('source')!=LEAGUE['source_url'](LEAGUE['season_title'](slug,year))
            or not all(isinstance(s,dict) and s.get('teamId')==ids[i] and s.get('provider')=='Wikipedia'
                       and s.get('basis')==LEAGUE['BASIS'] and s.get('seasonYear')==year
                       and s.get('checkedAt')==old['checkedAt'] and s.get('source')==old['source']
                       and s.get('league')==row['competition'] and s.get('name')==aliases.get(row[k],row[k])
                       for i,(k,s) in enumerate(zip(('a','b'),pair)))):
        return
    keys = [(slug,year,(h2,h3),())]
    if slug=='Liga_Portugal_2':
        keys.append(('Liga_3_(Portugal)',year,('Second stage','Promotion stage'),()))
    return keys


def close_missing(row, old, keys, tables, now):
    editions = [LEAGUE['snapshot'](key,tables,now,True) for key in keys]
    if not editions[0]:
        return 0
    filled = 0
    for i, team in enumerate(old['standings']):
        if old['previous'][i]:
            continue
        hits = [(j,edition,r) for j,edition in enumerate(editions) if edition for r in edition['rows']
                if r['teamId']==team['teamId'] or r['name']==team['name']]
        if len(hits)!=1:
            continue
        j,edition,club = hits[0]
        if (club['teamId']!=team['teamId'] or not club['played'] or edition.get('asOf') is not None
                or j and (len(edition['rows'])!=8 or any(t['played']!=14 for t in edition['rows']))):
            continue
        record = dict(**LEAGUE['attributes'](edition),name=club['name'],teamId=club['teamId'],
                      sourceTeamId=club['teamId'],rank=club['rank'],league=row['competition'],
                      basis='closed_same_league_verified_club_article')
        if j:
            record.update(league='Liga 3 Promotion stage',currentLeague=row['competition'],country='Portugal',
                          priorTier=3,currentTier=2,basis='closed_adjacent_wikipedia_division')
        if instant(edition['checkedAt'])>=instant(row['start']):
            record.update(afterKickoff=True,predictionEligible=False)
        old['previous'][i] = record
        filled += 1
    return filled


def collect(boards, attempts, fetch, clock, delay, cached=None):
    """One serial, paced download per needed article, never per match."""
    slugs = needed(boards, clock(), attempts, cached)
    tables, errors = dict(cached or {}), {}
    boards = {day: dict(doc, matches=ADJACENT['proposals'](doc['matches'], day, clock()))
              for day, doc in boards.items()}
    start = time.monotonic()
    last = None
    blocked = False

    def paced(url, ttl):
        nonlocal last, blocked
        if blocked:
            raise TimeoutError('Source pause')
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
        selected, failures = LEAGUE['fetch_tables'](boards, paced, clock, slugs=[slug], cached=tables)
        tables.update(selected)
        errors.update(failures)
        attempts[slug] = clock().isoformat()
        if blocked or 'TimeoutError' in failures.values():
            return tables, errors
    titles = set()
    for day, board in boards.items():
        for row in board['matches']:
            old = board['form'].get('footballTeamSeasons',{}).get(row['id'])
            for slug, year, *_ in closed_targets(row,old,day,clock()) or ():
                titles.add(LEAGUE['season_title'](slug,year-1))
    for title in sorted(titles - tables.keys() - errors.keys()):
        last_prior = instant(attempts.get('prior:'+title))
        if last_prior and dt.timedelta() <= clock()-last_prior < dt.timedelta(hours=6):
            continue
        try:
            raw, checked = paced(LEAGUE['source_url'](title),43200)
            sections = LEAGUE['parse'](raw,title,checked,clock(),previous=True)
            if not sections:
                raise ValueError('No closed standings')
            tables[title] = sections
        except LEAGUE['INVALID'] as exc:
            attempts['prior:'+title] = clock().isoformat()
            errors[title] = type(exc).__name__
            if blocked or isinstance(exc,TimeoutError):
                return tables,errors
    if tables and time.monotonic() - start < MAX_SECONDS:
        ADJACENT['supplement'](boards, tables, errors, LEAGUE, paced, clock, attempts)
    return tables, errors


def attach(board, tables, prior, retained, day, now):
    rows = copy.deepcopy(board['matches'])
    form = copy.deepcopy(board['form'])
    primary = [m for m in rows if not m.get('supplemental')]
    stats = PREVIOUS['apply'](primary, form, prior, day, now, retained, LEAGUE, tables)
    rows = ADJACENT['proposals'](rows, day, now)
    changes = LEAGUE['apply'](rows, tables, day, now)
    slots = form.get('footballTeamSeasons', {})
    counts = collections.Counter()
    for row in rows:
        saved = slots.get(row['id'])
        keys = closed_targets(row,saved,day,now)
        if keys:
            counts['closedPreviousSides'] += close_missing(row,saved,keys,tables,now)
            continue
        evidence = row.get('standingsEvidence') or {}
        if evidence.get('basis') != LEAGUE['BASIS']:
            continue
        mid = row['id']
        verified = LEAGUE['candidate'](row, day, now)
        if not verified or not LEAGUE['pair'](verified, tables, now):
            continue
        # Current provider standings take precedence in the reader. The
        # independent pair can still supply a missing previous-season rank.
        observed = instant(evidence['checkedAt'])
        old = slots.get(mid, {})
        same = old.get('binding') == binding(row)
        last = instant(old.get('checkedAt')) if same else None
        pair = row['standings']
        previous = ADJACENT['previous_pair'](LEAGUE, row, tables, day, now)
        if same and (not last or not last <= now or not last < instant(row['start'])
                     or old.get('sourceTeamIds') != evidence['sourceTeamIds'] or old.get('source') != evidence['source']
                     or len(old['standings']) != 2 or any(
                         (x.get('teamId'), x.get('seasonYear')) != (y['teamId'], y['seasonYear'])
                         for x, y in zip(old['standings'], pair))):
            continue
        if same and (last >= observed or old.get('asOf', '') > evidence['asOf']
                     or any(x['played'] > y['played'] for x,y in zip(old['standings'],pair))):
            # Keep a fresher current pair intact while filling confirmed,
            # previously empty places from the closed edition.
            if last == observed and old.get('standings') != pair:
                continue
            prior_slots = old.get('previous', [None, None])
            if not isinstance(prior_slots, list) or len(prior_slots) != 2:
                continue
            merged = [a or b for a, b in zip(prior_slots, previous)]
            if merged != prior_slots:
                old['previous'] = merged
                counts['recoveredPreviousSides'] += sum(not a and bool(b) for a,b in zip(prior_slots, merged))
            continue
        if same:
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
                if doc.get('overlayError'):
                    errors['overlay:'+day] = doc['overlayError']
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
    cache_path = root/'data/football-week-table-cache.json.gz'
    try:
        original = load(cache_path)
    except WEEK['INVALID']:
        original = None
        errors['dailyCache'] = 'ignored_invalid'
    cached = CACHE['unpack'](original, clock(), LEAGUE)
    tables = dict(cached)
    if online:
        if fetch is None:
            fetch = WEEK['script']('refresh-sports-context')['fetch']
        tables, failures = collect(boards, attempts, fetch, clock, delay, cached)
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
    if write and online and tables:
        updated = CACHE['pack'](tables, now, LEAGUE)
        if updated != original and updated['articles']:
            cache_path.parent.mkdir(exist_ok=True, parents=True)
            save(cache_path, updated)
    return dict(checkedAt=now.isoformat(), fetchedArticles=sum(cached.get(k) is not v for k,v in tables.items()),
                cachedArticles=len(cached), days=days, errors=errors)


def summary(report, output):
    print('### สถิติและอันดับฟุตบอลรายวัน', file=output)
    print(f"ตรวจเมื่อ {report['checkedAt']} ใช้ตารางที่เก็บไว้ {report['cachedArticles']} บทความ "
          f"รับข้อมูลใหม่ {report['fetchedArticles']} บทความ", file=output)
    print('\n| วันที่ไทย | แถวที่ตรวจ | คู่ที่เติมใหม่ | คู่ที่อัปเดต | อันดับฤดูกาลก่อนที่กู้คืนเพิ่ม (ทีม) | สถานะ |', file=output)
    print('|---|---:|---:|---:|---:|---|', file=output)
    for day, row in sorted(report['days'].items()):
        stats = row.get('independent', {})
        print(f"| {day} | {row.get('rows', '—')} | {stats.get('newPairs', 0)} | {stats.get('refreshedPairs', 0)} "
              f"| {stats.get('recoveredPreviousSides', 0)} | {row['state']} |", file=output)
    if report['errors']:
        print(f"\nมี {len(report['errors'])} รายการที่ต้องตรวจซ้ำ ดูรายละเอียดในบันทึกการทำงาน", file=output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch', action='store_true')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    result = run(ROOT, online=args.fetch, write=args.write)
    print(json.dumps(result, ensure_ascii=False))
    if args.write and os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as output:
            summary(result, output)
