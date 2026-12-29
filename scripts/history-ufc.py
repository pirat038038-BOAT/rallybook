"""Dated UFC divisional rankings preserved in a public archive of ufc.com.

Cross-check the division and position against the event history. Rank 0 means
champion, not #1. Never substitute pound-for-pound or another weight class.
"""
from bisect import bisect_left
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
import csv, io, json, re, runpy, time, zipfile

UTIL=runpy.run_path(str(Path(__file__).with_name('history-odds-source.py')))
BASE='data/history-ufc/'
FILE=BASE+'fights.json.gz'
RANKS='martj42/ufc-rankings'
BOUTS=UTIL['UFC']
fighter=UTIL['fighter']

def unique(table,key,value):
    table[key]=value if key not in table else None

def archive(blob,name):
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        member=z.getinfo(name)
        if member.file_size>14_000_000:raise ValueError('Oversized archive')
        with z.open(member) as raw:
            yield from csv.DictReader(io.TextIOWrapper(raw,encoding='utf-8-sig'))

def compile_rows(issues,bouts):
    dated=defaultdict(dict)
    for row in issues:
        stamp=row['date']
        date.fromisoformat(stamp)
        group=row['weightclass']
        if 'Pound-for-Pound' in group or not re.fullmatch(r"(Women's )?([A-Z][a-z]+ ?){1,2}",group):continue
        n=int(row['rank'])
        if 0<=n<=15:unique(dated[stamp],(group,fighter(row['fighter'])),n)
    days=sorted(dated)
    data=[]
    for row in bouts:
        day,w,group=row['date'],row['Winner'],row['weight_class']
        if w not in ('Red','Blue') or group=='Catch Weight':continue
        pos=bisect_left(days,day)
        if not pos:continue
        stamp=days[pos-1]
        if (date.fromisoformat(day)-date.fromisoformat(stamp)).days>21:continue
        pair=[]
        for side in 'RB':
            label=row[side+'_fighter']
            place=dated[stamp].get((group,fighter(label)))
            recorded=row[side+'_match_weightclass_rank']
            same=row.get(side+'_'+group+'_rank')
            pair.append(place if place and recorded and same and float(recorded)==place==float(same) else None)
        if any(pair):
            data.append([day,row['R_fighter'],row['B_fighter'],int(w=='Blue'),group,stamp,*pair])
    return data

def refresh(read_committed):
    read=UTIL['read']
    now=int(time.time())
    state=read(read_committed,BASE+'checkpoint.json')
    if now<state.get('next',0):return {}
    gates=read(read_committed,'data/sports-source-backoff.json')
    if any(gates.get(k,{}).get('retryAfter',0)>now for k in ('www.kaggle.com','storage.googleapis.com')):return {}
    out={BASE+'checkpoint.json':json.dumps({'next':now+7*86400}).encode()}
    old=read(read_committed,FILE)
    def version(ref,license):
        doc=json.loads(UTIL['download'](UTIL['KAGGLE']+'view/'+ref,1_000_000))
        if doc['ref']!=ref or doc['licenseName']!=license:raise ValueError('Source or licence changed')
        return int(doc['currentVersionNumber'])
    def rows(ref,v,name):
        url=UTIL['KAGGLE']+'download/'+ref+'?datasetVersionNumber='+str(v)
        return archive(UTIL['download'](url,4_000_000),name)
    try:
        v=version(RANKS,'CC0: Public Domain')
        w=version(BOUTS,'Attribution 4.0 International (CC BY 4.0)')
        if old and v<=old['issues'] and w<=old['events']:return out
        data=compile_rows(rows(RANKS,v,'rankings_history.csv'),rows(BOUTS,w,'ufc-master.csv'))
        keys={tuple(r[:4]) for r in data}
        if len(keys)!=len(data) or len(keys)<800 or any(tuple(r[:4]) not in keys for r in old.get('rows',[])):return out
        out[FILE]=UTIL['packed'](dict(issues=v,events=w,rows=data))
    except (OSError,KeyError,TypeError,ValueError,zipfile.BadZipFile) as e:
        print('Retaining UFC ranking archive',type(e).__name__)
    return out

def apply(meta,records,doc=None):
    if doc is None:doc=UTIL['read'](UTIL['read_disk'],FILE)
    if not doc:return 0
    source=f"https://www.kaggle.com/datasets/{RANKS}/versions/{int(doc['issues'])}"
    refs=defaultdict(list)
    for day,a,b,w,group,stamp,x,y in doc['rows']:
        pair=(fighter(a),fighter(b))
        if pair[0]==pair[1] or not 0<(date.fromisoformat(day)-date.fromisoformat(stamp)).days<=21:continue
        refs[frozenset(pair)].append((day,pair,pair[w],group,stamp,(x,y)))
    selected={}
    for uid,group in records.items():
        if meta[uid]['league']!='UFC':continue
        for r in group:
            if (not r['id'].startswith('espn-ufc-') or r.get('status')!='completed' or r.get('winner') not in ('a','b')
                or r.get('historyIdentityReview') or r.get('sourceConflicts')):continue
            t=UTIL['instant'](r.get('start'))
            if not t or str(t.astimezone(UTIL['TH']).date())!=r['date']:continue
            names=tuple(fighter(r[s]) for s in 'ab')
            dates={str(t.astimezone(zone).date()) for zone in (UTIL['NY'],UTIL['UTC'],UTIL['TH'])}
            choices=[v for v in refs.get(frozenset(names),[]) if v[0] in dates]
            if len(choices)!=1:continue
            day,pair,winner,weight,stamp,values=choices[0]
            if fighter(r[r['winner']])!=winner or stamp>=min(dates):continue
            unique(selected,(day,pair),(r,names,weight,stamp,values if pair==names else values[::-1]))
    count=0
    for match in selected.values():
        if not match:continue
        r,names,group,stamp,values=match
        scoped='MMA-UFC-'+re.sub('[^a-z]+','-',group.lower())
        pair=list(r.get('historyRanks') or [None,None])
        for i,n in enumerate(values):
            if pair[i] or type(n)!=int or not 1<=n<=15:continue
            pair[i]=[n,scoped,'UFC · '+group+' · คลัง martj42',stamp,source,'division','ufc-archive-'+names[i]]
            count+=1
        if any(pair):r['historyRanks']=pair
    return count
