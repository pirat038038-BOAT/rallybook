"""Small per-sport H2H lookup over the existing season packets, no second score archive."""
import re
from collections import defaultdict

def add_chess(out,game):
    pair=(game.get('stats') or {}).get('Elo')
    if isinstance(pair,list) and len(pair)==2:
        ratings=[int(str(x)) if re.fullmatch(r'[0-9]{3,4}',str(x)) and 100<=int(x)<=4000 else None for x in pair]
        if any(ratings):out['elo']=ratings
    for k in ('a','b'):
        raw=game.get(k+'Id') or game.get(k+'k') or ''
        match=re.fullmatch(r'(?:fide-|lichess:fide:)([1-9]\d{2,10})',str(raw))
        if match:out[k+'Id']='fide-'+match[1]

def build(dest,code,catalog,records,write,now):
    ids={}
    events=defaultdict(list)
    editions=[]
    for edition,m in enumerate(catalog):
        editions.append([m[k] for k in ('id','division','country','league','season','parts','gender')])
        for index,r in enumerate(records[m['id']]):
            if r['status']=='cancelled':continue
            a,b=[ids.setdefault(r[k],len(ids)) for k in ('a','b')]
            result={'a':1,'b':2,'draw':3}.get(r.get('winner'),0) if r['status']=='completed' else -1
            events[r['date']].append([a,b,edition,index,result,{"home":1,"neutral":2}.get(r.get("court"),0)])
    write(dest/('meet-'+code+'.json.gz'),dict(code=code,built=now.isoformat(),teams=list(ids),editions=editions,events=events,block=6500))
