"""Offline tennis evidence build. See docs/SPORT-RESEARCH-PREMATCH-TH.md."""
import argparse
import csv
import datetime as dt
import gzip
import io
import json
import math
import os
from pathlib import Path
import re
import zipfile
from collections import Counter
from research_sources import individual_archive as ia

PUBLIC = Path(__file__).resolve().parents[1] / 'dist'


def read(file):
    with gzip.open(file, 'rb') as fp:
        return json.load(fp)


def save(pack, doc, check):
    file = PUBLIC / ('research-prematch-' + pack + '.json.gz')
    data = json.dumps(doc, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
    if check:
        if gzip.decompress(file.read_bytes()) != data:
            raise ValueError(f'Outdated {file}')
    else:
        tmp = file.with_name(f'{file.name}.{os.getpid()}.tmp')
        tmp.write_bytes(gzip.compress(data, compresslevel=7, mtime=0))
        tmp.replace(file)
    print(file.name, file.stat().st_size)


def main_pack():
    # Retain complete publication dates, rank pairs per native URL and static handedness.
    # Never expose the undated current rank embedded in a player bio.
    tours = {}
    bios = read(PUBLIC / 'ranking-bios.json.gz')
    for tour in ('men', 'women'):
        chart = read(PUBLIC / f'rank-chart-history/{tour}-singles.json.gz')
        if not chart['calendarVerified']:
            raise ValueError('Unverified publication calendar')
        pubs = {i: p[0] for i,p in enumerate(chart['publications'])
                if p[2] is True and p[0] in chart['expected'] and p[3] == 'TennisExplorer'}
        dates = list(pubs.values())
        if not dates or dates != sorted(set(dates)):
            raise ValueError('Invalid publication dates')
        if dates != sorted(d for d in chart['expected'] if dates[0] <= d <= chart['today']):
            raise ValueError('Missing rank publication in the covered period')
        hands, ranks = {}, {}
        ix = {j:i for i,j in enumerate(pubs)}
        for url, info in bios.items():
            m = re.fullmatch(r'https://www\.tennisexplorer\.com/(player/[\w-]+)/',url)
            if m and info.get('tour') == tour and info.get('url') == url and info.get('hand') in ('left','right','both'):
                hands[m[1]] = info['hand']
        for url, series in chart['players'].items():
            m = re.fullmatch(r'https://www\.tennisexplorer\.com/(player/[\w-]+)/',url)
            if not m:
                continue
            # No carry-forward or interpolation of a missing player.
            timeline = [0]*len(dates)
            for pub,rank in series:
                if pub in ix:
                    if not isinstance(rank,int) or rank <= 0 or timeline[ix[pub]]:
                        raise ValueError('Invalid player series')
                    timeline[ix[pub]] = rank
            ranks[m[1]] = timeline
        tours[tour] = dict(dates=dates,ranks=ranks,hands=hands)
        print(tour,len(dates),'publications',len(ranks),'ranked players',len(hands),'hands')
    venues = {}
    for file in sorted((PUBLIC/'daily/dates').glob('20??-??-??.json.gz')):
        if file.name[:10] < '2025-01-01':
            continue
        day = read(file)
        if day.get('date') != file.name[:10]:
            raise ValueError('Incorrect date')
        for m in day['matches']:
            if len(m) < 16 or m[10] != 'singles' or m[5] != 'completed':
                continue
            event = day['events'].get(m[2]) or {}
            facts = ((m[16] if len(m)>16 else None) or {}).get('matchFields') or {}
            actual = {a for a in (event.get('venue'),facts.get('venue')) if a}
            if len(actual)!=1 or not actual <= {'I','O'}:
                continue
            record = [day['date'],m[3],m[4],actual.pop()]
            venues[m[0]] = record if m[0] not in venues else None
    venues = {k:v for k,v in venues.items() if v is not None}
    print(len(venues),'explicit indoor/outdoor')
    return dict(schema=1,pack='main',tours=tours,venues=venues)


def integer(v,low=0,high=99999):
    try:
        n=float(v)
        if low <= n <= high and n.is_integer():
            return int(n)
    except (TypeError,ValueError):
        pass
    return None


def serve(stats, prefix):
    # Suppress inconsistent or incomplete evidence, not just the invalid denominator.
    a,d,s,i,f,b,g,v,t = [integer(stats.get(prefix+k)) for k in
                         ['ace','df','svpt','1st_in','1st_won','2nd_won','sv_gms','bp_saved','bp_faced']]
    if None in (a,d,s,i,f,b) or not s or i>s or f>i or d+b>s-i or a>f+b:
        return None
    if None in (g,v,t) or not g or v>t or t-v>g or t>s:
        g=v=t=None
    return [a,d,s,i,f,b,g,v,t]


def rating(val):
    try:
        n=float(val)
        if 0<n<5000 and math.isfinite(n):
            return round(n,2)
    except (TypeError,ValueError):
        pass
    return None


def read_csv(z,member):
    if z.getinfo(member).file_size > 25_000_000:
        raise ValueError('Unexpected release size')
    with z.open(member) as f:
        yield from csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig'))


def extended_pack(cache):
    # The compact key is computed by the existing adapter (provider, day, event, round, pair).
    # Retain both participant IDs because the digest intentionally ignores side order.
    source = read(PUBLIC/'research-data/extended-tennis.json.gz')
    game = {v['id']:v for v in source['rows']}
    if len(game)!=len(source['rows']):
        raise ValueError('Ambiguous archive IDs')
    people,records = {},{}
    for file,(slug,member,sex) in ia.TOURS.items():
        meta=json.loads((cache/(file+'.meta')).read_text())
        if meta.get('ref')!=slug or not meta['licenseName'].startswith('CC0:' if sex else 'Attribution 4.0 International'):
            raise ValueError('Source identity or license changed')
        provider=('dissfya · '+('ATP' if sex=='men' else 'WTA')) if sex else 'Cito API · TennisDataset.com'
        stats={}
        with zipfile.ZipFile(cache/file) as z:
            if not sex:
                for row in read_csv(z,'tennis-match-stats-sample-30d.csv'):
                    key=row['match_id']
                    stats[key]=row if key not in stats else None
            for row in read_csv(z,member):
                v=ia.tennis_match(row,provider,sex)
                if not v or v['id'] not in game:
                    continue
                prior=game[v['id']]
                if any(prior.get(k)!=v.get(k) for k in ('provider','date','ak','bk','score','periods','round','league','gender','surface')):
                    raise ValueError('Mismatch with the match archive. Rebuild from the same release.')
                if v['id'] in records:
                    raise ValueError('Ambiguous supplemental records')
                out=[v['id'],v['date'],*[people.setdefault(v[k],len(people)) for k in ('ak','bk')]]
                if sex:
                    out.extend([integer(row['Rank_1'],1),integer(row['Rank_2'],1),
                                {'Indoor':'I','Outdoor':'O'}.get(row['Court'])])
                else:
                    match_stats=stats.get(row['match_id'])
                    if match_stats and any(row[k]!=match_stats[k] for k in ('match_date','tour','surface','winner_id','loser_id')):
                        match_stats=None
                    out.extend([integer(row['winner_rank'],1),integer(row['loser_rank'],1),
                                {'True':'I','False':'O'}.get(row['indoor']),integer(row['duration_minutes'],1,1440),
                                rating(row['winner_elo_pre']),rating(row['loser_elo_pre']),
                                serve(match_stats or {},'w_'),serve(match_stats or {},'l_')])
                records[v['id']]=out
    if len(game)!=len(records):
        raise ValueError('Incomplete match coverage')
    details=list(records.values())
    print(len(details),'tennis extended',sum(bool(r[4] and r[5]) for r in details),'both ranks',
          sum(bool(r[6]) for r in details),'venues',sum(len(r)>10 and bool(r[10] and r[11]) for r in details),'serve pairs')
    return dict(schema=1,pack='extended',people=list(people),records=details)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cache',type=Path,nargs='?',help='Offline individual_archive.py cache; omit to build only main')
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    save('main',main_pack(),args.check)
    if args.cache:
        save('tennis',extended_pack(args.cache),args.check)
