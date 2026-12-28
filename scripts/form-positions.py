"""Rallybook Elo comparisons within one edition, separate from published rankings."""
from collections import defaultdict,Counter
from datetime import datetime,timedelta,timezone
import re,gzip,json,math
BAD=re.compile(r'^(?:unknown|winner|loser|bye|vacant|tbd|tba|to be (?:announced|determined)|qualifier|placeholder)(?:\b|$)|^[-?—]+$',re.I)

def calculate(index,editions,through):
    labels=index['teams'];keys=index['keys']
    allowed={i:ed[0] for i,ed in enumerate(index['editions']) if ed[0] in editions}
    valid={i for i,name in enumerate(labels) if name and name.strip() and not BAD.match(name.strip())}
    groups=defaultdict(lambda:defaultdict(lambda:[1500.,0,0,0,'']))
    # Use a single starting rating for all games on a Bangkok day, even without times.
    for day in sorted(d for d in index['events'] if d<=through):
        delta=defaultdict(float);times=Counter()
        for a,b,edition,_,result,*_ in index['events'][day]:
            if edition not in allowed or result not in (1,2,3) or a==b or a not in valid or b not in valid:continue
            table=groups[edition]
            x,y=table[a],table[b]
            change=24*({1:1,2:0,3:.5}[result]-1/(1+10**((y[0]-x[0])/400)))
            for pid,mv,column in ((a,change,{1:1,2:3,3:2}[result]),(b,-change,{1:3,2:1,3:2}[result])):
                delta[edition,pid]+=mv
                times[edition,pid]+=1
                table[pid][column]+=1
                table[pid][4]=day
        for (e,pid),total in delta.items():
            groups[e][pid][0]+=total/math.sqrt(times[e,pid])
    out={}
    for e,table in groups.items():
        if len(table)<2:continue
        ranked=sorted(table,key=lambda i:(-round(table[i][0],1),labels[i],keys[i]))
        previous=None
        entries={}
        for i,k in enumerate(ranked):
            elo,w,d,l,day=table[k]
            value=round(elo,1)
            if previous!=value:position=i+1;previous=value
            entries[keys[k]]=[position,labels[k],value,w,d,l,day]
        out[allowed[e]]=dict(date=max(row[-1] for row in table.values()),rows=entries)
    return out

def tables(tour,code,needed):
    file=tour/('meet-'+code+'.json.gz')
    if not needed or not file.is_file():return {}
    with gzip.open(file) as f:index=json.load(f)
    today=str(datetime.now(timezone(timedelta(hours=7))).date())
    return calculate(index,needed,today)

def position(tables,m,r,s):
    if not m:return
    doc=tables.get(m['id'])
    if not doc:return
    pid=r.get(s+'Key')
    item=doc['rows'].get(pid)
    if not item:return
    n,name,elo,w,d,l,last=item
    return [n,'rb',m['league'],doc['date'],'Rallybook · Elo',m['season'],m['id'],m['division'],pid,None,elo,len(doc['rows']),w,d,l,last]
