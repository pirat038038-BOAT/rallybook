"""Refresh published player entry lists and future fixtures (lxml required).

Public entry-list snapshots are declarations, not a guarantee of attendance.
Missing names never imply withdrawal. Keep the last successful snapshot on errors.
Called by refresh-daily.py; can also run independently, without a fixed year limit.
"""
import concurrent.futures
import datetime as dt
import gzip
import json
import os
import pathlib
import re
import subprocess
import unicodedata
from zoneinfo import ZoneInfo
from lxml import html

ROOT = pathlib.Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist'
OUT = DIST / 'daily'
BASE = 'https://entries.ticktocktennis.com/'

def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))

def norm(value):
    value = re.sub(r'\([^)]*\)', '', value)
    value = unicodedata.normalize('NFD', value).encode('ascii', 'ignore').decode().lower()
    return ' '.join(sorted(re.findall('[a-z0-9]+', value)))

def declarations(file):
    return {k: json.loads(v) for k, v in re.findall(r'const (\w+)=(.*?);(?:\n|$)', file.read_text())}

def parse_snapshot(body, url, today):
    """Read only JSON-like literals; never execute the provider's scripts."""
    page = html.fromstring(body)
    year = re.search(r'Entry Lists\s*(20\d{2})\s+Season', page.text_content())
    footer = page.xpath('//*[contains(@class,"footer-text")]')
    source_date = re.search(r'updated\s+([A-Za-z]+ \d{1,2}, 20\d{2})', footer[0].text_content() if footer else '')
    if not year or not source_date:
        raise ValueError('Entry-list season / publication date missing')
    published = dt.datetime.strptime(source_date[1], '%b %d, %Y').date()
    if published > today:
        raise ValueError('Entry-list publication is in the future')
    blocks = re.findall(r'// WEEK[^\n]*? - (\w+ \d+)\s+(?:wta|atp)Data\.week\d+\s*=\s*(.*?);\s*renderWeek', body, re.S)
    if not blocks:
        raise ValueError('No readable entry-list snapshots')
    events = []
    for date, raw in blocks:
        # Preserve quoted strings and quote unquoted object property names only.
        raw = re.sub(r'("(?:\\.|[^"\\])*")|([A-Za-z_$][\w$]*)(\s*:)',
                     lambda m: m[1] if m[1] else json.dumps(m[2]) + m[3], raw)
        data = json.loads(raw)
        week = dt.datetime.strptime(year[1] + ' ' + date, '%Y %b %d').date().isoformat()
        for tier, tournaments in data.items():
            for event in tournaments:
                if not isinstance(event.get('name'), str):
                    raise ValueError('Invalid tournament name')
                events.append((week, tier, event))
    return {'source': url, 'sourceDate': published.isoformat(), 'checkedAt': dt.datetime.now(ZoneInfo('Asia/Bangkok')).isoformat(), 'events': events}

def fetch_snapshot(tour, today):
    url = BASE + tour
    result = subprocess.run(['curl', '-fLsS', '--retry', '1', '--max-time', '40', url], capture_output=True, check=True)
    return parse_snapshot(result.stdout.decode(), url, today)

def refresh():
    now = dt.datetime.now(ZoneInfo('Asia/Bangkok'))
    today = now.date()
    date = today.isoformat()
    path = OUT / 'entries.json.gz'
    saved = json.loads(gzip.decompress(path.read_bytes())) if path.exists() else {'players': {'women': {}, 'men': {}}, 'sources': {}, 'snapshots': {}}
    reports = {}
    snapshots = saved.get('snapshots', {})
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {g: pool.submit(fetch_snapshot, tour, today) for g, tour in [('women', 'wta'), ('men', 'atp')]}
        for gender, job in jobs.items():
            try:
                snapshot = job.result()
                if snapshot['sourceDate'] < saved.get('sources', {}).get(gender, {}).get('sourceDate', ''):
                    raise ValueError('Backward entry-list publication')
                snapshots[gender] = snapshot
                reports[gender] = {k: v for k, v in snapshot.items() if k != 'events'}
                reports[gender]['ok'] = True
            except Exception as error:
                print('ENTRY UPDATE FAILED', gender, str(error), '— preserved previous snapshot', flush=True)
                reports[gender] = {**saved.get('sources', {}).get(gender, {}), 'ok': False, 'error': str(error), 'lastAttempt': now.isoformat()}

    rosters = {'women': declarations(DIST / 'players.js')['players'], 'men': declarations(DIST / 'male-data.js')['malePlayers']}
    lookup = {}
    urls = {}
    for gender, roster in rosters.items():
        names = {}
        for p in roster:
            names.setdefault(norm(p['name']), []).append(p)
            for url in [p.get('explorerUrl'), p.get('profileUrl')]:
                if url and url.startswith('https://www.tennisexplorer.com/player/'):
                    urls[url.rstrip('/')] = (gender, p)
        lookup[gender] = names
    players = {g: {pid: [dict(e) for e in es] for pid, es in saved.get('players', {}).get(g, {}).items()} for g in rosters}
    # Retain the previously verified organizer declarations, including withdrawals.
    legacy = json.loads((OUT / 'tournaments.json').read_text())
    for pid, entries in legacy.get('entries', {}).items():
        players['men'].setdefault(pid, [dict(e, origin='legacy', dateBasis='start') for e in entries])
    for gender, entries in players.items():
        for pid, items in entries.items():
            merged = {}
            for entry in items:
                if entry.get('origin') != 'published_match':
                    entry['eventId'] = gender + ':' + entry['date'] + ':' + norm(entry['tournament'])
                key = entry['eventId']
                previous = merged.get(key)
                if previous and previous['status'] == 'withdrawn':
                    continue
                if previous:
                    entry.setdefault('history', []).append({'status': previous['status'], 'source': previous['source'], 'sourceDate': previous.get('sourceDate')})
                merged[key] = entry
            entries[pid] = list(merged.values())
    calendar = {(e.get('gender'), e['date'], norm(e['title'])): e for e in legacy['events']}
    def add(gender, pid, entry):
        items = players[gender].setdefault(str(pid), [])
        # Stable identity: do not merge separate editions or rounds by substring.
        key = entry['eventId']
        old = next((e for e in items if e.get('eventId') == key), None)
        if old:
            history = old.get('history', [])
            if old.get('status') != entry['status']:
                history = history + [{'status': old['status'], 'sourceDate': old.get('sourceDate'), 'source': old.get('source')}]
            if old['status'] == 'withdrawn' and old.get('origin') == 'legacy' and entry['status'] != 'withdrawn' and entry['sourceDate'] <= old.get('sourceDate', ''):
                return
            old.update(entry, history=history)
        else:
            items.append(entry)
    unmatched = {g: set() for g in rosters}
    for gender, snapshot in snapshots.items():
        active = set()
        for week, tier, event in snapshot['events']:
            title, _, surface = event['name'].rpartition(' - ')
            title = title or event['name']
            level = ('ITF ' + re.match(r'[WM]\d+', title)[0]) if tier == 'itf' and re.match(r'[WM]\d+', title) else ('WTA 125' if tier == 'wta125' else 'ATP Challenger' + (' ' + re.search(r'CH\s*(\d+)', title)[1] if re.search(r'CH\s*(\d+)', title) else '') if tier == 'atp125' else ('WTA' if gender == 'women' else 'ATP') + ' Finals' if tier == 'finals' else 'Grand Slam' if tier == 'gs' else tier.upper().replace('WTA', 'WTA ').replace('ATP', 'ATP '))
            court = {'Hardcourt': 'HARD', 'Claycourt': 'CLAY', 'Grass': 'GRASS', 'Carpet': 'CARPET'}.get(surface)
            event_id = gender + ':' + week + ':' + norm(title)
            calendar[(gender, week, norm(title))] = {**calendar.get((gender, week, norm(title)), {}), 'title': title, 'date': week, 'dateBasis': 'week', 'gender': gender, 'level': level, 'surface': court or calendar.get((gender, week, norm(title)), {}).get('surface'), 'url': snapshot['source'], 'status': 'entry_list', 'origin': 'entry_snapshot'}
            for group in ['main', 'wc', 'qual', 'qualWc', 'alt', 'qnext', 'qualAlt', 'withdrawn']:
                for row in event.get(group, []):
                    if not isinstance(row, list) or len(row) < 3:
                        continue
                    candidates = lookup[gender].get(norm(row[1]), [])
                    if len(candidates) != 1:
                        unmatched[gender].add(row[1])
                        continue
                    p = candidates[0]
                    status = 'withdrawn' if group == 'withdrawn' or 'W' in row[3:] else 'accepted' if group in ('main', 'wc') else 'qualifying' if group in ('qual', 'qualWc') else 'alternate'
                    active.add((str(p['id']), event_id))
                    add(gender, p['id'], {'eventId': event_id, 'tournament': title, 'date': week, 'dateBasis': 'week', 'status': status, 'source': snapshot['source'], 'sourceDate': snapshot['sourceDate'], 'checkedAt': snapshot['checkedAt'], 'surface': court, 'level': level, 'origin': 'entry_snapshot', 'detail': 'สถานะรายชื่อที่เผยแพร่: ' + {'accepted': 'รอบหลัก', 'qualifying': 'รอบคัดเลือก', 'alternate': 'สำรอง', 'withdrawn': 'ถอนตัวตามที่ต้นทางระบุ'}[status] + (' · Wild Card' if group in ('wc', 'qualWc') else '') + ' · วันแสดงเป็นสัปดาห์รายการ ยังไม่ใช่วันแข่งที่ยืนยัน'})
        if reports.get(gender, {}).get('ok'):
            # A name disappearing is insufficient evidence of withdrawal.
            for pid, entries in players[gender].items():
                for entry in entries:
                    if entry.get('origin') == 'entry_snapshot' and entry['status'] != 'withdrawn' and entry['date'] >= date and (pid, entry['eventId']) not in active:
                        if entry['status'] != 'unconfirmed':
                            entry['previousStatus'] = entry['status']
                        entry['status'] = 'unconfirmed'
                        entry['detail'] = 'ไม่พบชื่อในภาพรวมล่าสุด · เก็บรายชื่อเดิมไว้รอตรวจสอบ ไม่ถือว่าเป็นการถอนตัว'

    # Rebuild future fixtures from every saved date, including future years.
    fixtures = {g: {} for g in rosters}
    published_entries = set()
    registry = {'asOf': date, 'players': {}, 'events': {}, 'source': 'https://www.tennisexplorer.com'}
    index = json.loads((OUT / 'index.json').read_text())
    for day in index['dates']:
        if day < date:
            continue
        data = json.loads(gzip.decompress((OUT / 'dates' / (day + '.json.gz')).read_bytes()))
        for row in data['matches']:
            if row[5] not in ('scheduled', 'live', 'postponed'):
                continue
            for key in row[3:5]:
                person = dict(data['players'][key])
                identity = urls.get(person.get('url', '').rstrip('/'))
                identities = [identity] if identity else []
                for member in person.get('members', []):
                    found = urls.get(member.get('url', '').rstrip('/'))
                    if found:
                        member.update(id=found[1]['id'], gender=found[0])
                        identities.append(found)
                for gender, p in identities:
                    if not person.get('members'):
                        person.update(id=p['id'], gender=gender, name=p['name'])
                    fixtures[gender].setdefault(str(p['id']), []).append([day, row])
                    event = data['events'][row[2]]
                    event_id = 'draw:' + gender + ':' + event['url']
                    if (gender, str(p['id']), event_id) not in published_entries:
                        published_entries.add((gender, str(p['id']), event_id))
                        add(gender, p['id'], {'eventId': event_id, 'tournament': event['title'], 'date': day, 'dateBasis': 'match', 'status': 'qualifying' if 'qualification' in event['url'] or row[9] in ('Q1', 'Q2', 'Q3', 'Q4') else 'accepted', 'source': event['url'], 'sourceDate': data['asOf'], 'checkedAt': now.isoformat(), 'surface': event.get('surface'), 'level': event.get('level'), 'origin': 'published_match', 'detail': 'ยืนยันมีคู่แข่งขันประกาศแล้ว · วันที่แสดงเป็นวันแข่งถัดไปตามเวลาไทย ไม่ใช่วันเริ่มทัวร์นาเมนต์'})
                registry['players'][key] = person
            registry['events'][row[2]] = data['events'][row[2]]
    for gender, entries in players.items():
        for pid, rows in entries.items():
            # A dated declaration is history even after the source retires.
            # Only the separate upcoming fixture projection expires by day.
            rows.sort(key=lambda e: (e['date'], e['tournament']))
    result = {'asOf': date, 'checkedAt': now.isoformat(), 'players': players, 'sources': reports, 'snapshots': snapshots,
              'coverage': 'รวมรายชื่อสมัครและสำรองทุกทัวร์นาเมนต์ที่ประกาศในแหล่งที่ดึงได้ ไม่ใช่รายชื่อที่ครบทุกองค์กร การไม่มีชื่อไม่ใช่การถอนตัว',
              'unmatchedNames': {g: sorted(v) for g, v in unmatched.items()}}
    legacy['events'] = sorted(calendar.values(), key=lambda e: (e['date'], e['title']))
    legacy['asOf'] = date
    pending = {path: result, OUT / 'upcoming.json': fixtures, OUT / 'upcoming-registry.json': registry, OUT / 'tournaments.json': legacy}
    for file, content in pending.items():
        temp = file.with_name(file.name + '.tmp')
        temp.write_bytes(gzip.compress(encode(content).encode(),mtime=0)) if file.suffix=='.gz' else temp.write_text(encode(content))
        os.replace(temp, file)
    summary = {g: {'players': len(ps), 'entries': sum(len(es) for es in ps.values()), 'unmatchedNames': len(unmatched[g])} for g, ps in players.items()}
    print('Entry lists updated:', encode(summary), flush=True)
    return result

if __name__ == '__main__':
    refresh()
