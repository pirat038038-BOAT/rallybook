"""Verified pre-match A/B prices. Keep distinct from regulation 1/X/2."""
from pathlib import Path
from collections import defaultdict
import json
DATA=Path(__file__).resolve().parents[1]/'data/primary-winner'

def supplement(s,events,now,api):
    norm,stamp,read=api['norm'],api['stamp'],api['read']
    rows={g['nativeId']:(g,r) for _,g,r in events}
    def attach(g,r,q):
        v=q['prices']
        if len(v)!=2 or not all(type(p) in (int,float) and 1<p<=10000 for p in v):return
        if not stamp(q['checkedAt']) or stamp(q['checkedAt'])>now:return
        if not q['source'].startswith('https://') or not q['provider'] or not q['book']:return
        phase=q['phase']
        book=q['book']
        if phase=='1' and not g['ft']:return
        if q.get('at') and not (stamp(q['at']) and stamp(q['at'])<=min(now,stamp(q['checkedAt']),stamp(g['utc']))):return
        sheet=[v[0],None,v[1]]+[None]*6
        if phase=='pre' or q.get('at'):
            if not q.get('at'):return
            r.setdefault('priceTrail',[]).append(dict(phase=phase,at=q['at'],quotes={book:sheet},period='match',provider=q['provider'],source=q['source']))
        elif phase in ('0','1','archive'):
            ix=int(phase=='1')
            if (r.get('priceTimes') or {}).get(str(ix)):return
            bucket=r.setdefault('odds',[{},{}])[ix]
            if book in bucket:return
            bucket[book]=sheet
        else:return
        r.setdefault('priceSources',{})[book]={k:q.get(k) for k in ('provider','source','checkedAt','phase','at','matchId')}
    for suffix in ['.json','.json.gz']:
        p=DATA/(s.lower()+suffix)
        if not p.exists():continue
        for q in (read(p) if suffix.endswith('.gz') else json.loads(p.read_text())):
            if q['id'] not in rows:continue
            g,r=rows[q['id']]
            if (g['home'],g['away'],stamp(g['utc']),g['ft'])==(q['a'],q['b'],stamp(q['start']),q['score']):
                attach(g,r,q)
    p=DATA/(s+'-tv.json.gz')
    if not p.exists():return
    doc=read(p)
    lookup=defaultdict(list)
    for g,r in rows.values():
        lookup[stamp(g['utc']),norm(g['home']),norm(g['away'])].append((g,r))
    for mid,start,a,b,ft,prices,parts in doc['rows']:
        key=(stamp(start),norm(a),norm(b))
        if key in lookup:
            if len(lookup[key])!=1:continue
            g,r=lookup[key][0]
            if g['ft']!=ft:continue
        elif s=='TT' and (key[0],key[2],key[1]) not in lookup:
            raw=dict(id='tvevents-tabletennis-'+mid,start=start,date=key[0].astimezone(api['TZ']).date().isoformat(),
                     competition='Table Tennis · TVEvents',provider=doc['provider'],country='World',source=doc['archive'],
                     checkedAt=doc['checkedAt'],a=a,b=b,status='completed',score=ft,periods=parts,
                     discipline='singles' if '/' not in a+b else 'doubles')
            result=api['normalize'](s,raw,now)
            if not result:continue
            info,g=result
            r=raw
            events.append((info,g,r))
            lookup[key].append((g,r))
        else:continue
        attach(g,r,dict(prices=prices,phase='1',provider=doc['provider'],book='TVEvents · รวม',
                        checkedAt=doc['checkedAt'],source=doc['archive'],matchId=mid))
    if s=='TT':events.sort(key=lambda x:(x[1]['utc'],x[1]['id']))
