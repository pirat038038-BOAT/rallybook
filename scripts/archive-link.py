"""Add leagues only on match/table evidence and preserve distinct quote clocks."""
from collections import defaultdict,Counter
from datetime import date
from pathlib import Path
import runpy,re,unicodedata
from functools import lru_cache
markets=runpy.run_path(str(Path(__file__).with_name('archive-markets.py')))
FILES={'FB':['fb'],'BB':['wnba','china','eur','italy','na'],'IH':['na'],'BS':['mlb'],'AF':['nfl']}
@lru_cache(maxsize=60000)
def keyname(v):
    x=''.join(c for c in unicodedata.normalize('NFKD',v).casefold() if c.isalnum())
    return ALIAS.get(x,x)
ALIAS={
 'manunited':'manchesterunited','manutd':'manchesterunited','mancity':'manchestercity','tottenham':'tottenhamhotspur',
 'wolves':'wolverhamptonwanderers','leicester':'leicestercity','westham':'westhamunited','newcastle':'newcastleunited',
 'brighton':'brightonhovealbion','bournemouth':'afcbournemouth','nottinghamforest':'nottmforest',
 'westbrom':'westbromwichalbion','psg':'parissg','parissaintgermain':'parissg',
 'athmadrid':'atleticomadrid','athbilbao':'athleticbilbao','celta':'celtavigo','vallecano':'rayovallecano',
 'einfrankfurt':'eintrachtfrankfurt','bayernmunchen':'bayernmunich','mgladbach':'borussiamonchengladbach',
 'dortmund':'borussiadortmund','intermilan':'inter','acmilan':'milan','asroma':'roma',
 'laclippers':'losangelesclippers','lasparks':'losangelessparks','laangels':'losangelesangels'}
def process(code,meta,records,pending,linked,changes,now,api):
    h=api['backfill'];grab=h['grab'];make=h['make']
    base=grab('register.json')
    occupied={r['ref'] for r in linked}
    left={r['ref'] for r in pending}
    divs={m['division']:m for m in meta.values()}
    editions={(m['division'],m['season']):k for k,m in meta.items()}
    tables={}; new={}; stats=Counter()
    def edition(div,label,basis='source'):
        if (div,label) not in editions:
            uid=api['key'](div,basis,label,label)
            editions[div,label]=uid
            meta[uid]=dict(divs[div],division=div,season=label,ref='',basis=basis,id=uid,imported=True)
        return editions[div,label]
    def resolve(t):
        ref=t['ref']
        if ref not in left or ref in occupied or ref not in base or base[ref]['code']!=code:return
        div=code+'-'+ref
        if div in divs and ref not in new:return
        if not (api['series']['safe'](t.get('source')) and t.get('season') and t.get('provider')):return
        divs[div]=dict(base[ref],competition=ref)
        new.setdefault(ref,dict(base[ref],division=div,method='source',added=0,quotes=0,
                                  note=t['provider'],collection='international'))
        return edition(div,t['season'],t.get('basis','source'))
    def signature(t):
        return tuple(t[k] for k in ('ref','season','date','a','b','x','y'))
    fiba=defaultdict(list)
    if code=='BB':
        for quote in grab('fiba-prices.json.gz',[]):
            fiba[signature(quote)].append(quote)
    seen=set()
    def combined(primary,kind):
        yield from grab(primary+'-'+code+'.json.gz',[])
        if code in ('FB','VB','BB'):
            yield from grab('bonus-'+kind+'-'+code+'.json.gz',[])
    for t in combined('new','games'):
        day=date.fromisoformat(t['date'])
        start=t.get('start')
        if start:
            kick=markets['instant'](start)
            if not kick or kick>now or kick.astimezone(markets['TH']).date()!=day:continue
        elif day>=now.astimezone(markets['TH']).date():continue
        x,y=t['x'],t['y']
        if not all(type(i)==int and 0<=i<=300 for i in (x,y)):continue
        if code=='BB' and x==y or code=='VB' and (max(x,y) not in (2,3) or x==y):continue
        a,b=t['a'].strip(),t['b'].strip()
        pair=sorted((keyname(a),keyname(b)))
        if not pair[0] or pair[0]==pair[1]:continue
        mid='int-'+api['key'](t['ref'],t['date'],pair)
        if mid in seen:continue
        uid=resolve(t)
        if not uid:continue
        seen.add(mid)
        r=make(mid,t['date'],start,a,b,x,y,t['provider'],t['source'])
        if t.get('stage'):r['stage']=t['stage']
        for raw in sorted(fiba.get(signature(t),()),key=lambda q:(not q.get('openAt'),markets['rank'](q['book']),q['book'])):
            if not start or not api['series']['safe'](raw.get('source')):continue
            temp=[None,None,None,day.isoformat(),start,None]
            if not all(len(raw[k])==2 and markets['prices'](*raw[k]) for k in ('opening','closing')):continue
            markets['boundary'](temp,raw['book'],raw['opening'],raw['closing'],raw.get('openAt'),raw.get('closeAt'))
            if not temp[-1] or not raw.get('closeAt'):continue
            historic={k:raw[k] for k in ('book','provider','source','opening','closing','openAt','closeAt')}
            if not r.get('history'):
                r['history']=historic
                r['matchSource']=r['source']
                h['attach'](r,[raw['book'],'close',raw['closing']],raw['provider'],raw['source'])
                r['at']=raw['closeAt']
                new[t['ref']]['quotes']+=1
                for field in ('history','backPrices'):stats[field]+=1
                if raw.get('openAt'):
                    stats['timed']+=1
                    stats['opens']+=1
            else:r.setdefault('otherBooks',[]).append(historic)
        records[uid].append(r)
        new[t['ref']]['added']+=1
        stats['newGames']+=1
    for t in combined('tables','tables'):
        if not t.get('groups') or not all(g['rows'] and all(len(r)==10 and r[1] for r in g['rows']) for g in t['groups']):continue
        uid=resolve(t)
        if uid:
            if t.get('partial')=='podium':
                if uid in tables or records.get(uid):continue
                meta[uid]['partial']='podium'
                new[t['ref']]['partial']='podium'
                new[t['ref']]['note']='เฉพาะแชมป์และรองแชมป์ · '+t['provider']
            if uid in tables:tables[uid]['groups'].extend(t['groups'])
            else:tables[uid]=dict(t,type='provider')
            records.setdefault(uid,[])
    for m in new.values():
        if not m['added']:m['method']='table'
    linked.extend(new.values())
    pending[:]=[p for p in pending if p['ref'] not in new]
    changes['linked']+=len(new)
    changes['source']+=len(new)
    changes['affected']+=len(new)
    if code=='MMA':
        offers=defaultdict(list)
        for _,_,_,day,_,a,b,winner,_,_,q in grab('market-mma.json.gz'):
            offers[tuple(sorted((keyname(a),keyname(b))))].append((h['when'](day),keyname(a),keyname(winner),q))
        for rows in records.values():
            for r in rows:
                if r.get('prices') or r.get('winner') not in ('a','b') or r.get('status')!='completed':continue
                names=(keyname(r['a']),keyname(r['b']))
                matches=[(a,q) for day,a,w,q in offers.get(tuple(sorted(names)),())
                         if abs(h['when'](r['date'])-day)<=1 and keyname(r[r['winner']])==w]
                if len(matches)==1:
                    home,q=matches[0]
                    if r.get('source'):r['matchSource']=r['source']
                    stats['backPrices']+=h['attach'](r,q,'archangel0x01 · Kaggle',
                        markets['PAGE']+markets['SOURCES']['mma'],home!=names[0])
    if code in FILES:attach(code,meta,records,divs,edition,stats,now,api,linked)
    changes['added']+=stats['newGames']+stats['backGames']
    changes['quotes']+=stats['backPrices']
    changes['expanded']=dict(stats,registry=len(new),standingOnly=sum(not v['added'] for v in new.values()),sourceTables=len(tables))
    return tables

def attach(code,meta,records,divs,edition,stats,now,api,linked):
    h=api['backfill'];grab=h['grab'];make=h['make'];when=h['when']
    routes=set(markets['ROUTES'].values())
    slots=defaultdict(list)
    spans={}
    linked_by_id={m['division']:m for m in linked}
    for uid,m in meta.items():
        div=m['division']
        if div not in routes or not records[uid]:continue
        for r in records[uid]:
            d=when(r['date'])
            spans[div]=min(d,spans.get(div,d))
            slots[div,d].append((keyname(r['a']),keyname(r['b']),h['points'](r),r))
    seen=set()
    for src in FILES[code]:
        source=markets['PAGE']+markets['SOURCES'][src]
        provider='archangel0x01 · Kaggle'
        items=grab(markets['path'](src).split('/')[-1])
        for mid,div,label,day,start,a,b,x,y,stage,q in items:
            if div not in spans or not div.startswith(code+'-') or day>=str(now.astimezone(markets['TH']).date()):continue
            i,j,d=keyname(a),keyname(b),when(day)
            if not i or not j or i==j:continue
            near=[]
            for dd in (d,d-1,d+1):
                for left,right,score,r in slots.get((div,dd),()):
                    if r['status']!='completed':continue
                    if (i,j)==(left,right) and score==(x,y):rev=False
                    elif (j,i)==(left,right) and score==(y,x):rev=True
                    else:continue
                    if start and r.get('start') and abs((markets['instant'](r['start'])-markets['instant'](start)).total_seconds())>10800:continue
                    near.append((r,rev))
            if len(near)>1:continue
            if near:
                r,rev=near[0]
            else:
                # Only introduce a fixture before this division's existing coverage.
                # Distinct game IDs are required for baseball doubleheaders.
                if d>=spans[div]-1 or src=='nfl' or code=='FB' and div[3:] in ('E0','E1','F1','I1','SP1','D1','N1','P1','SC0'):continue
                token=(div,day,(start if code=='BS' else None),min(i,j),max(i,j))
                if token in seen:continue
                seen.add(token)
                uid=edition(div,label)
                r=make('market-'+src+'-'+mid,day,start,a,b,x,y,provider,source)
                if stage:r['stage']=stage
                records[uid].append(r)
                stats['backGames']+=1
                if div in linked_by_id:linked_by_id[div]['added']+=1
                rev=False
            if not q or r.get('history'):continue
            book,opening,closing,op,cl,last=q
            if rev:
                if opening:opening=opening[::-1]
                closing=closing[::-1]
            if r.get('start') and any(t and markets['instant'](t)>markets['instant'](r['start']) for t in (op,cl,last)):continue
            r['history']=dict(book=book,opening=opening,closing=closing,openAt=op,closeAt=cl,
                              lastAt=last,provider=provider,source=source)
            if not r.get('prices'):
                h['attach'](r,[book,'close',closing],provider,source)
                if cl:r['at']=cl
                if last:r['tickAt']=last
                stats['backPrices']+=1
                if div in linked_by_id:linked_by_id[div]['quotes']+=1
            stats['history']+=int(bool(opening))
            stats['timed']+=int(bool(op and cl))
            stats['opens']+=int(bool(op))
            stats['lastUpdates']+=int(bool(last))
