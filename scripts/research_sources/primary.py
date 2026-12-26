"""A bounded search index rebuilt from the same public files as the research page."""
import argparse
from collections import Counter
import datetime as dt
import gzip
import json
from pathlib import Path
import re
import unicodedata
import zlib

if __package__:
    from . import primary_teams, primary_tennis
else:
    import primary_teams, primary_tennis

SPORTS=('football','tennis','basketball','volleyball','badminton')
FIELDS=['date','time','a','b','scoreA','scoreB','league','provider','id','gender','discipline','detail']
TARGET='research-recent.json.gz'
WINDOW=30

def valid(r,sport,days):
    if not isinstance(r,list) or len(r)!=14:return False
    if any(not isinstance(value,str) or len(value)>512 or any(ord(c)<32 for c in value)
           for i,value in enumerate(r) if i not in (4,5)):return False
    if r[0] not in days or (r[1] and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',r[1])):return False
    if any(not r[i].strip() for i in (2,3,7,8,12,13)) or r[12]==r[13] or len(r[8])>200:return False
    a,b=r[4:6]
    if any(type(x) is not int or not 0<=x<1000 for x in (a,b)):return False
    if sport=='football':return max(a,b)<100
    if a==b:return False
    if sport=='basketball':return True
    if sport=='badminton':return max(a,b)==2
    return max(a,b) in (2,3)

def keys(row):
    date,time,a,b,_,_,_,provider,mid,gender,discipline,_,ka,kb=row
    # Keep an unambiguous link to each match. Withhold same-time reverse fixtures.
    labels=tuple(sorted(unicodedata.normalize('NFKC',' '.join(v.split())).casefold() for v in (a,b)))
    return ((provider,mid),(date,time,*sorted((ka,kb))),(date,time,gender,discipline,*labels))

def process(sport,raw,audit,days):
    # Normalize names once. Distinct upstream keys can still resolve to the
    # same display name, which leaves the two sides indistinguishable here.
    candidates=[]
    counts=[Counter() for _ in range(3)]
    for r in raw:
        if not valid(r,sport,days):continue
        identifiers=keys(r)
        candidates.append((r,identifiers))
        for bucket,key in zip(counts,identifiers):bucket[key]+=1
    rows=[r[:len(FIELDS)] for r,ids in candidates
          if ids[2][-2]!=ids[2][-1] and all(c[k]==1 for c,k in zip(counts,ids))]
    rows.sort(key=lambda r:(r[0],r[1],r[7],r[8]),reverse=True)
    invalid=sorted(set(audit['invalid']) & days)
    missing=sorted((set(audit['missing']) & days)-set(invalid))
    checked=audit.get('checkedAt','')
    if not isinstance(checked,str) or len(checked)>45:checked=''
    if type(audit['read']) is not int or audit['read']<len(candidates):raise ValueError('incorrect source count')
    return dict(state='partial' if invalid or missing else 'ready' if rows else 'empty',
                read=audit['read'],missing=missing,invalid=invalid,checkedAt=checked,
                supplement=sorted({r[0] for r in rows if r[7]=='LiveTennisAPI'}),
                excluded=audit['read']-len(candidates),ambiguous=len(candidates)-len(rows),rows=rows)

def build(public,today):
    last=dt.date.fromisoformat(today)-dt.timedelta(days=1)
    days={(last-dt.timedelta(days=delta)).isoformat() for delta in range(WINDOW)}
    start,end=min(days),max(days)
    sports={}
    for sport in SPORTS:
        try:
            rows,audit=(primary_tennis.collect(public,start,end) if sport=='tennis'
                        else primary_teams.collect(public,sport,start,end))
            sports[sport]=process(sport,rows,audit,days)
        except (OSError,EOFError,ValueError,TypeError,KeyError,IndexError,OverflowError,zlib.error) as exc:
            # Never publish an absent source as a verified zero or break other sports.
            print('Research unavailable',sport,type(exc).__name__)
            sports[sport]=dict(state='unavailable',rows=[])
    return {'schema':1,'from':start,'to':end,'columns':FIELDS,'sports':sports}

def stage(public,today,dest):
    doc=build(public,today)
    data=gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),mtime=0)
    if len(data)>25*1024*1024 or json.loads(gzip.decompress(data))!=doc:raise ValueError('Invalid research search index')
    dest.write_bytes(data)
    return {'from':doc['from'],'to':doc['to'],'sports':{k:{'state':v['state'],'rows':len(v['rows'])} for k,v in doc['sports'].items()}}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--public',type=Path,default=Path(__file__).resolve().parents[2]/'dist')
    parser.add_argument('--today',default=dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date().isoformat())
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(stage(args.public,args.today,args.output)))
