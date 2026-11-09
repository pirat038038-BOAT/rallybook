"""Attach verified same-bookmaker pairs from JSON files named te-ID.json ([book, [A,B]] in daily order)."""
import collections
import datetime
import gzip
import json
import pathlib
import re
import sys

root = pathlib.Path(__file__).resolve().parents[1] / 'dist'
cache = pathlib.Path(sys.argv[1])
def sets(score):
    return re.findall(r'(?<!\d)\d+-\d+(?!\d)', score)
lookup = collections.defaultdict(dict)
for path in (root/'daily/dates').glob('*.gz'):
    day = json.loads(gzip.decompress(path.read_bytes()))
    for r in day['matches']:
        file = cache/(r[0]+'.json')
        if r[6] not in (1,2) or r[10]!='singles' or not file.exists():
            continue
        players = [day['players'][k]['id'] for k in r[3:5]]
        score = sets(r[7])
        if not all(players) or not score:
            continue
        if r[6]==2:
            score=[s.split('-')[1]+'-'+s.split('-')[0] for s in score]
        key=(r[15],players[r[6]-1],players[2-r[6]],' '.join(score))
        lookup[key][r[0]]=(r[12],players,json.loads(file.read_text()))
counts=collections.Counter()
for path in root.glob('**/matches/*.json'):
    gender='men' if 'men' in path.parts else 'women'
    bucket=json.loads(path.read_text());changed=False
    for pid,data in bucket.items():
        for r in data['rows']:
            if not r[10]:continue
            sides=(int(pid),r[10]) if r[7] else (r[10],int(pid))
            matches=lookup.get((gender,*sides,' '.join(sets(r[8]))),{})
            o=(r[20] if len(r)>20 else None) or {}
            ref=r[16] or o.get('date') or r[0]
            candidates=[]
            for mid,(date,players,quote) in matches.items():
                delta=(datetime.date.fromisoformat(date)-datetime.date.fromisoformat(ref)).days
                if -1<=delta<=(1 if r[16] or o.get('date') else 14):candidates.append(mid)
            if len(candidates)!=1:continue
            mid=candidates[0]
            if str(o.get('matchId','')).startswith('te-') and o['matchId']!=mid:continue
            date,players,(book,pair)=matches[mid];side=players.index(int(pid))
            while len(r)<=20:r.append(None)
            r[20]={**o,'paired':{'book':book,'player':pair[side],'opponent':pair[1-side],'url':'https://www.tennisexplorer.com/match-detail/?id='+mid[3:]}}
            changed=True;counts[gender]+=1
    if changed:path.write_text(json.dumps(bucket,ensure_ascii=False,separators=(',',':')))
print(dict(counts))
