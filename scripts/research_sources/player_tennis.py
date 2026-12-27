"""Build the singles history and exact-match metadata for the player report.

Use the daily importer's validated results, never player-profile scores as new
matches. In particular some daily men's Challenger pages also list Futures
fixtures. Their event header alone cannot identify an ITF M25 or M15 match.
"""
from collections import Counter
from datetime import date, datetime, timezone
import argparse
import gzip
import json
from pathlib import Path
import re
import runpy

if __package__:
    from . import primary, primary_tennis
else:
    import primary, primary_tennis

PUBLIC = Path(__file__).resolve().parents[2]/'dist'
PROVIDER = 'Rallybook tennis snapshot'
COURTS = {'HARD', 'GRASS', 'CLAY', 'CARPET'}
MAJORS = {'australian open', 'french open', 'roland garros', 'wimbledon', 'us open'}
explicit_round = runpy.run_path(str(PUBLIC.parent/'scripts/tennis-round-labels.py'))['explicit_round_label']


def load(path):
    with gzip.open(path) as fp:
        return json.load(fp)


def stage(value):
    if not isinstance(value, str):
        return ''
    value = value.strip()
    m = re.fullmatch(r'คัดเลือก · (R(?:16|32|64|128)|รอบ [1-4])', value)
    if m:
        return 'Q-'+m[1] if m[1].startswith('R') else 'Q'+m[1][-1]
    m = re.fullmatch(r'Q-([1-4])R', value)
    if m:
        return 'Q'+m[1]
    return explicit_round(value) or ''


def tier(ev, gender):
    level = ev.get('level') or ''
    if gender != ev.get('gender') or gender not in ('men', 'women'):
        return ''
    title = ev.get('title', '').casefold().strip()
    if level == 'Grand Slam' and title in MAJORS:
        return level
    if gender == 'women' and re.fullmatch(r'WTA (?:125|250|500|1000|Finals)', level):
        return level
    if gender == 'men' and re.fullmatch(r'ATP (?:250|500|1000|Masters 1000|Finals)', level):
        return 'ATP Masters 1000' if level == 'ATP 1000' else level
    if gender == 'women' and 'itf' in title and re.fullmatch(r'ITF W(?:15|25|35|50|75|100)', level):
        return level
    if level in ('Team competition', 'UTR Series', 'Exhibition'):
        return level
    return ''


def sets(detail):
    return tuple((int(a), int(b)) for a, b in re.findall(r'(\d+)[-:](\d+)', detail))


def men_edition(key, event):
    """Accept native edition codes + titles, never a tier inferred from prize money."""
    title, level = event.get('title', ''), event.get('level', '')
    if re.fullmatch(r'20\d\d-M-ITF-[A-Z]{3}-20\d\d-\d+', key):
        if level in ('ITF M15', 'ITF M25') and title.startswith(level[4:]+' '):
            return level
    if re.fullmatch(r'20\d\d-\d+',key) and level.startswith('ATP Challenger'):
        return 'ATP Challenger'
    return ''


def men_matches(public):
    """Index the edition, two exact profile URLs, match reference and score.

    Native match rows store each player's win indicator, with the set score in
    winner-first order. Require consistency across all records for that id.
    """
    data = {k:json.loads(v) for k,v in re.findall(
        r'const (malePlayers(?:25)?|maleEvents(?:25)?)=(.*?);(?:\n|$)',
        (public/'male-data.js').read_text(encoding='utf-8'))}
    matches = {}
    for year, suffix in (('2025','25'), ('2026','')):
        profiles = {}
        for p in data['malePlayers'+suffix]:
            url = p.get('explorerUrl') or p.get('profileUrl') or ''
            key = re.fullmatch(r'https://www\.tennisexplorer\.com/(player/[^/?#]+)/?', url)
            if key:
                profiles[str(p['id'])] = key[1]
        events = data['maleEvents'+suffix]
        for f in sorted((public/'men'/year/'matches').glob('*.json')):
            for pid, person in json.loads(f.read_bytes()).items():
                if pid not in profiles:
                    continue
                for m in person.get('rows', []):
                    if len(m) <= 20 or m[9] != 'W' or m[7] not in (0,1) or not isinstance(m[20],dict):
                        continue
                    event = events.get(m[13], {})
                    level = men_edition(m[13], event)
                    if not level or str(m[10]) not in profiles:
                        continue
                    ref = m[20]
                    link = re.fullmatch(r'https://www\.tennisexplorer\.com/match-detail/\?id=(\d+)',
                                        ref.get('reference') or ref.get('url') or '')
                    if not link or not ref.get('date') or not primary_tennis._sets(m[8],1,None,'singles'):
                        continue
                    mid = 'te-'+link[1]
                    if str(ref.get('matchId')).startswith('te-') and ref['matchId'] != mid:
                        continue
                    keys = (profiles[pid],profiles[str(m[10])])
                    if not m[7]:
                        keys = keys[::-1]
                    evidence=(ref['date'],keys,sets(m[8]),m[13],event['title'].strip(),level,
                              m[3] if m[3] in COURTS else '',stage(m[4]),event.get('host') or '')
                    matches[mid] = evidence if matches.get(mid,evidence)==evidence else None
    return matches


def metadata(row, match, event, native):
    day,_,_,_,a,b,title,_,mid,gender,draw,detail,ak,bk = row
    p = sets(detail)
    info = (match[16] if len(match)>16 else None) or {}
    fields = info.get('matchFields') or {}
    level = tier(event, gender)
    courts = {x.upper() for x in (event.get('surface'), fields.get('surface')) if isinstance(x,str) and x}
    court = next(iter(courts)) if len(courts)==1 and courts<=COURTS else ''
    rounds = {stage(x) for x in (match[9], fields.get('round'))} - {''}
    rnd = next(iter(rounds)) if len(rounds)==1 else ''
    year = re.search(r'/(20\d\d)/',match[2])
    season = year[1] if year else ''
    country = event.get('country') or ''
    # When the source page grouped multiple draws under the same ATP heading,
    # only a draw-bound round substantiates that header for a men's match.
    if gender=='men' and level.startswith('ATP ') and not rnd:
        level = ''
    if native and gender=='men' and draw=='singles' and level!='Grand Slam':
        stamp,keys,score,code,name,status,surface,round_name,host = native
        # Native dates can be the source's local day. The daily time is Thai.
        if (0 <= (date.fromisoformat(day)-date.fromisoformat(stamp)).days <= 1
                and keys==((ak,bk) if a>b else (bk,ak))
                and score==(p if a>b else tuple((y,x) for x,y in p))):
            if fields.get('surface') and fields['surface'].upper()!=surface:
                surface=''
            if rnd and round_name and rnd!=round_name:
                rnd=''
            else:
                rnd=round_name or rnd
            return name,host,code[:4],gender,draw,status,surface,rnd
    return title,country,season,gender,draw,level,court,rnd


def build(public, start='2025-01-01'):
    deep = load(public/'research-data/deep-tennis.json.gz')
    keep = {r['id'] for r in deep['rows'] if r['provider']==PROVIDER}
    first = min(r['date'] for r in deep['rows'])
    last = max(r['date'] for r in deep['rows'])
    index = json.loads((public/'daily/index.json').read_bytes())
    if index.get('timezone')!='Asia/Bangkok':
        raise ValueError('Unexpected daily timezone')
    native = men_matches(public)
    cards, counts = [], Counter()
    for day, entry in sorted(index['dates'].items()):
        if not start<=day<=last:
            continue
        doc = load(public/'daily/dates'/(day+'.json.gz'))
        if doc['date']!=day or entry['matches']!=len(doc['matches']) or doc.get('sport','tennis')!='tennis':
            raise ValueError('Invalid archive day '+day)
        for m in doc['matches']:
            if not isinstance(m,list) or len(m)<11 or m[10]!='singles' and m[0] not in keep:
                continue
            row = primary_tennis._row(day,m,doc['players'],doc['events'])
            if not row or not primary.valid(row,'tennis',{day}):
                continue
            keys = primary.keys(row)
            counts.update(keys)
            if keys[2][-1]==keys[2][-2]:
                continue
            mid=row[8]
            if day>=first and mid not in keep:
                continue
            meta = metadata(row,m,doc['events'][m[2]],native.get(mid))
            if mid not in keep and (not meta[5] or meta[5] in ('UTR Series','Exhibition','Team competition')):
                continue
            cards.append((row,meta))
    people, events, history = {}, {}, []
    def number(mapping, key):
        return mapping.setdefault(key,len(mapping))
    for row, meta in cards:
        if any(counts[k]!=1 for k in primary.keys(row)):
            continue
        day,time,a,b,x,y,title,provider,mid,gender,draw,detail,ak,bk = row
        history.append([mid,day,time,number(people,(ak,a)),number(people,(bk,b)),number(events,meta[:-1]),
                        meta[-1],x,y,sets(detail)])
    return dict(schema=1,sport='tennis',provider=PROVIDER,
                generatedAt=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                sources=[dict(name='Rallybook · TennisExplorer', url='/api/data/daily/index.json',
                  note='ผลเดี่ยวเก่าจากคลังรายวันเฉพาะรายการที่ยืนยันระดับได้ ยืนยันระดับ ATP จากรอบในผังการแข่งขัน แยกผลรายเซต แยกคัดเลือกจากรอบหลัก ไม่มีการคาดเดาราคาย้อนหลัง'),
                  dict(name='Rallybook · ATP / ITF',url='male-data.js',
                  note='ตรวจ M15, M25 และ Challenger กับประวัติชายปี 2025–2026 ด้วยรหัสแมตช์ ผู้เล่นทั้งคู่ วันที่ และผลทุกเซต ไม่ตีความระดับจากเงินรางวัล')],
                people=list(people),events=list(events),matches=history)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--public',type=Path,default=PUBLIC)
    p.add_argument('--output',type=Path)
    args = p.parse_args()
    doc = build(args.public)
    payload = gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)
    print(len(doc['matches']), len(payload),Counter(doc['events'][r[5]][5] for r in doc['matches']))
    if len(payload)>3_700_000 or not doc['matches']:
        raise ValueError('Supplement outside size limits')
    (args.output or args.public/'research-data/player-tennis.json.gz').write_bytes(payload)


if __name__ == '__main__':
    main()
