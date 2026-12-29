"""Collect *dated* ITTF rankings and event-specific WTT ranking evidence.

Use WTT static JSON and ETTU official monthly PDFs. A draw list's CurrentRanking
belongs only to that particular event. It is neither the seed nor proof of
a ranking published on match day. Never transfer a draw to another event.
"""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
import argparse
import html
import subprocess
import gzip
import json
import re
import runpy
import time
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
BASE = 'data/history-ittf/'
SERIES = runpy.run_path(str(ROOT/'scripts/tt-series.py'))
WTT = SERIES['WTT'].removesuffix('ranking/')
EVENTS = WTT+'websitestaticapifiles/general/wtt_all_events_only_name.json'
CALENDAR = WTT+'ranking/PUBLISH_DATE.json'
RANKINGS = WTT+'ranking/SEN_{}.json'
ENTRIES = WTT+'websitestaticapifiles/{0}/{0}_player_seed_list_all_subevents.json'
RESULTS = WTT+'websitearchivedresults/{0}/officialresult/officialresult.json'
BANGKOK = timezone(timedelta(hours=7))
TODAY = datetime.now(timezone.utc).date()


def fetch(url):
    return json.loads(SERIES['fetch'](url))


def packed(value):
    return gzip.compress(json.dumps(value, ensure_ascii=False, allow_nan=False,
                                    separators=(',', ':')).encode(), mtime=0)


def key(name):
    return sorted(re.findall(r'[^\W\d_]+', unicodedata.normalize('NFC', name.casefold())))


def events(listing):
    """Index only completed senior tournaments with an explicit date interval."""
    for item in listing:
        eid, name = item['eventId'], item['eventName']
        if type(eid) is not int or eid <= 0 or not name:
            continue
        title = re.match(r'(.+?)\s*\((\d+ \w+ 20\d\d) - (\d+ \w+ 20\d\d)\)\s*$', name)
        if (not title or not re.search(r'WTT (?:Champions|Star Contender|Feeder|Contender|Finals)|Smash|World Cup', name)
                or re.search(r'\b(?:Youth|Junior|Team|Mixed|Para|Veteran|Masters)\b', name, re.I)):
            continue
        start, end = (datetime.strptime(v, '%d %b %Y').date() for v in title.groups()[1:])
        label = re.split(r' presented by ', title[1], flags=re.I)[0].strip()
        if date(2024, 8, 24) <= start <= end < TODAY and (end-start).days < 22:
            yield eid, label, start, end


def match_rows(event, players, results):
    """Join on federation IDs and validate participant, event, discipline and result."""
    eid, label, start, end = event
    roster = {}
    for p in players:
        code, pid = p['SubEventCode'], str(p['ittfid'])
        if (p['EventId'] != eid or p['SubEventAgeCategory'] != 'SEN' or code not in ('WS', 'MS')
                or p['Status'] != 'Confirmed' or p.get('IsDoubleEntry') or p.get('IsTeamEntry')
                or p['GenderValue'] != code[0] or not re.fullmatch('[1-9][0-9]+', pid)):
            continue
        name = ' '.join(p['IndividualName'].split())
        rank, points = p.get('CurrentRanking'), p.get('CurrentRankingPoints')
        if not (type(rank) is int and 0 < rank < 5000 and type(points) is int and points > 0
                and not p.get('ProtectedRanking')):
            rank = None
        index = code, pid
        # Withhold duplicates, including differently spelled or ranked IDs.
        roster[index] = None if index in roster else (name, rank, p['OrgCode'])
    rows = []
    # Some archived packets reuse the same result ID for different tables.
    # Skip both rows, retaining other unambiguous documents from that event.
    refs = Counter(r.get('id', r.get('iD')) for r in results)
    codes = Counter(r.get('documentCode') for r in results)
    for record in results:
        code = {'Men Singles':'MS', 'Women Singles':'WS'}.get(record.get('subEventType'))
        card = record.get('match_card') or {}
        ref = record.get('id', record.get('iD'))
        if (not code or str(record['eventId']) != str(eid) or str(card.get('eventId')) != str(eid)
                or type(ref) is not int or ref <= 0
                or record.get('fullResults') != 'OFFICIAL' or card.get('resultStatus') != 'OFFICIAL'
                or not str(record.get('documentCode')).startswith('TTE'+code[0]+'SINGLES')
                or card.get('documentCode') != record['documentCode']):
            continue
        if refs[ref] != 1 or codes[record['documentCode']] != 1:
            continue
        scores = card.get('overallScores') or ''
        if not re.fullmatch('[0-4]-[0-4]', scores) or scores != card.get('resultOverallScores'):
            continue
        a, b = map(int, scores.split('-'))
        if a == b or max(a,b)*2-1 != (card.get('matchConfig') or {}).get('bestOfXGames'):
            continue
        stamp = (card.get('matchDateTime') or {}).get('startDateUTC')
        if not stamp:
            continue
        when = datetime.strptime(stamp,'%m/%d/%Y %H:%M:%S').replace(tzinfo=timezone.utc)
        if not start-timedelta(days=1) <= when.date() <= end+timedelta(days=1):
            continue
        pair = card.get('competitiors') or []
        if [v.get('competitorType') for v in pair] != ['H','A']:
            continue
        sides = []
        for side in pair:
            pid = str(side['competitiorId'])
            info = roster.get((code, pid))
            ids = [str(v.get('playerId')) for v in side.get('players') or []]
            if (not info or ids != [pid] or side.get('irm') or info[2] != side.get('competitiorOrg')
                    or key(info[0]) != key(side.get('competitiorName') or '')):
                break
            sides.append((info[0], info[1], 'ittf-'+pid))
        if len(sides) != 2 or sides[0][2] == sides[1][2] or not any(s[1] for s in sides):
            continue
        home, away = sides
        rows.append((str(when.astimezone(BANGKOK).date()),
                     [home[0], away[0], home[1], away[1], code, eid, label, home[2], away[2],
                      a, b, when.strftime('%Y-%m-%dT%H:%M:%SZ'), ref]))
    return rows


def ranking_feed(doc):
    if doc.get('Source') != 'ITTF/WTT' or doc.get('StatusCode') != 200:
        raise ValueError('Expected WTT ranking feed')
    return doc['Result']


def issue_key(row):
    return int(row['RankingYear']), int(row['RankingWeek'])


def published(calendar, doc, kind):
    """Require a real WTT release. PreviousRank is for the preceding issue only."""
    dates = {}
    for item in ranking_feed(calendar):
        if item['CategoryCode'] != 'SEN' or item['OrganizationCode'] != 'WTT' or item['Status'] != 'Published':
            continue
        stamp = datetime.strptime(item['RankingStatusDate'].split()[0], '%m/%d/%Y').date()
        ref = issue_key(item)
        if stamp != dates.setdefault(ref, stamp):
            raise ValueError('Ambiguous WTT calendar')
    groups = ('MS', 'WS') if kind == 'SINGLES' else ('MD','WD','XD')
    for code in groups:
        players = [v for v in ranking_feed(doc) if v['SubEventCode'] == code]
        ref, = {issue_key(v) for v in players}
        day = dates[ref]
        prior = max((d for d in dates.values() if d < day), default=None)
        if day > TODAY or len(players) < 100:
            raise ValueError('Incomplete WTT ranking')
        current, previous = [], []
        for p in players:
            if (p.get('CategoryCode') != 'SEN'
                    or datetime.strptime(p['PublishDate'].split()[0], '%m/%d/%Y').date() != day):
                raise ValueError('Inconsistent WTT ranking')
            if kind == 'SINGLES':
                pid, name = 'ittf-'+str(p['IttfId']), p['PlayerName']
                points, country = int(p['RankingPointsYTD']), p['AssociationCountryCode']
            else:
                ids = sorted([str(p['IttfId1']), str(p['IttfId1d'])])
                if ids[0] == ids[1]:
                    raise ValueError('Invalid pair')
                pid = 'ittf-pair-'+'+'.join(ids)
                name = p['PlayerName1']+' / '+p['PlayerName1d']
                points, country = int(p['Points']), p['AssociationCountryCode1']
            rank = int(p['RankingPosition'])
            if (not re.fullmatch(r'ittf-(?:\d+|pair-\d+\+\d+)',pid) or not name or rank < 1
                    or points <= 0 or int(p['CurrentRank']) != rank):
                raise ValueError('Invalid WTT entry')
            current.append([rank, pid, name, points, country])
            old = int(p.get('PreviousRank') or 0)
            if old > 0 and prior and (day-prior).days == 7:
                previous.append([old, pid, name, None, country])
        if len(set(v[1] for v in current)) != len(current) or current[0][0] != 1:
            raise ValueError('Invalid WTT leaderboard')
        for dt, rows in [(day,current),(prior,previous)]:
            if rows:
                yield dict(key='TT-'+code, date=str(dt), source=RANKINGS.format(kind),
                           mode='official', rows=sorted(rows), field='RankingPosition' if dt==day else 'PreviousRank',
                           issue=str(day), calendar=CALENDAR, partial=dt!=day)


ETTU = ('https://www.ettu.org/current-ranking/', 'https://www.ettu.org/previous-ranking-ettu/')
PDF = r'https://storage.googleapis.com/stupaprodsguscentral/(?:ettu-website-wordpress|cbtm/ettu-ranking)/[a-zA-Z0-9._/-]+\.pdf'
get = runpy.run_path(str(ROOT/'scripts/world-rank.py'))['get']


def european_calendar(page):
    # File upload dates can precede the published ranking date. Use the
    # European federation's explicit date, category and linked document.
    links = re.sub(r'<a [^>]*href="([^"]+\.pdf)"[^>]*>', r' \1 ', page)
    lines = ' '.join(html.unescape(re.sub('<[^>]+>', ' ', links)).split())
    for day, month, year, source, group in re.findall(
            r"(\d{1,2}) (\w+) (20\d\d) ("+PDF+r") (Men|Women)[’']s Singles European Ranking", lines):
        dt = datetime.strptime(f'{day} {month[:3]} {year}', '%d %b %Y').date()
        if '..' not in source and date(2024, 8, 1) <= dt <= TODAY:
            yield group[0]+'S', str(dt), source


def european_issue(code, day, url, text):
    title = [line.strip() for line in text.splitlines() if line.strip()][:3]
    kind = 'WOMEN' if code == 'WS' else 'MEN'
    month = date.fromisoformat(day).strftime('%B %Y').upper()
    if title != ['EUROPEAN RANKING', kind+"'S SINGLES", month] or not re.fullmatch(PDF, url):
        raise ValueError('ETTU category or month mismatch')
    # Keep the printed rank and total points, never the "World Ranking"
    # points component or the draw seed. Long names sometimes wrap.
    rows = []
    missing = 0
    for n, label, country, total in re.findall(
            r'(?m)^ *(\d+) +[+-]?\d+ +(.+?)(?:\n)? +([A-Z]{3}) +(\d+[.,]\d+) +', text):
        label = ' '.join(label.split())
        rank, points = int(n), float(total.replace(',', '.'))
        last = rows[-1][0] if rows else 0
        if (not rows and rank != 1 or rank < last or len(label)>90
                or rows and rank == last and points != rows[-1][3]):
            raise ValueError('Unexpected ETTU rank sequence')
        # Ties have the same printed position. Omit individually unreadable
        # rows (e.g., missing association), never renumbering the rest.
        missing += max(0, rank-len(rows)-1-missing)
        if missing > 2:
            raise ValueError('Too many unparsed positions')
        rows.append([rank, 'ettu-'+country+'-'+label, label, points, country])
    if len(rows)<300 or len({r[1] for r in rows}) != len(rows):
        raise ValueError('ETTU incomplete or duplicate entries')
    return dict(key='TT-ETTU'+code, date=day, source=url, mode='official', rows=rows, partial=bool(missing))


def european(book, deadline, budget):
    # The regular refresh only checks for new releases. A backfill can also
    # look through the archive. Restrict PDFs to ETTU's own storage area.
    for page in ETTU if budget > 3 else ETTU[:1]:
        for code, day, url in european_calendar(get(page).decode()):
            if day in book.get('TT-ETTU'+code, {}):
                continue
            if budget <= 0 or time.monotonic() >= deadline:
                return
            budget -= 1
            raw = get(url, 16_000_000)
            if not raw.startswith(b'%PDF-') or b'%%EOF' not in raw[-1024:]:
                raise ValueError('Unexpected PDF')
            text = subprocess.check_output(['pdftotext','-layout','-','-'], input=raw, timeout=12).decode()
            issue = european_issue(code, day, url, text)
            book.setdefault(issue['key'], {})[day] = issue


def refresh(read_committed, budget=3, initial=False):
    def load(name):
        try:
            raw = read_committed(BASE+name+'.json.gz')
        except (KeyError, FileNotFoundError):
            return {}
        return json.loads(gzip.decompress(raw)) if raw else {}
    state = load('checkpoint')
    if state.get('checked') == str(TODAY) and not initial:
        return {}
    book, matches = load('TT'), load('matches')
    updates = {}
    deadline = time.monotonic() + (900 if initial else 30)
    def update(name, doc):
        if doc != load(name):
            updates[BASE+name+'.json.gz'] = packed(doc)
    try:
        european(book, deadline, budget)
    except Exception as exc:
        print('Retaining ETTU publications', type(exc).__name__)
    # A failed fetch must never erase a prior release. The previous field is
    # positive evidence for named players only, never a complete publication.
    try:
        calendar = fetch(CALENDAR)
        for kind in ['SINGLES', 'DOUBLES']:
            issues = list(published(calendar, fetch(RANKINGS.format(kind)), kind))
            for issue in issues:
                series = book.setdefault(issue['key'], {})
                old = series.get(issue['date'])
                if not old or (issue['field'] == 'RankingPosition' and len(issue['rows']) >= len(old['rows'])):
                    series[issue['date']] = issue
    except Exception as exc:
        print('Retaining WTT publications', type(exc).__name__)
        if isinstance(exc, HTTPError) and exc.code in (401,403,429):
            update('TT', book)
            return updates
    update('TT', book)
    if time.monotonic() >= deadline:
        return updates
    try:
        queue = sorted(events(fetch(EVENTS)), key=lambda v:v[3], reverse=True)
    except Exception as exc:
        print('Retaining WTT tournament archive', type(exc).__name__)
        return updates
    done = {row[5] for rows in matches.values() for row in rows}
    retry = state.setdefault('retry', {})
    for item in queue:
        eid = item[0]
        if budget <= 0 or time.monotonic() >= deadline:
            break
        if eid in done or retry.get(str(eid),'') > str(TODAY):
            continue
        budget -= 1
        try:
            pairs = match_rows(item, fetch(ENTRIES.format(eid)), fetch(RESULTS.format(eid)))
            if not pairs:
                raise ValueError('No verified final')
            for day, row in pairs:
                matches.setdefault(day, []).append(row)
            done.add(eid)
            retry.pop(str(eid), None)
        except Exception as exc:
            print('WTT tournament skipped', eid, type(exc).__name__)
            if isinstance(exc, HTTPError) and exc.code in (401,403,429):
                break
            retry[str(eid)] = str(TODAY+timedelta(days=7))
        if initial:
            time.sleep(.75)
    update('matches', matches)
    state['checked'] = str(TODAY)
    update('checkpoint', state)
    return updates


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('--backfill', type=int, default=3)
    options = cli.parse_args()
    for path, content in refresh(lambda key:(ROOT/key).read_bytes(), options.backfill, True).items():
        dest = ROOT/path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
        print(path, len(content))
