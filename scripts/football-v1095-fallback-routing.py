"""Reduce existing Football-Data.org table demand using verified retained data.
Never fetch providers or alter canonical fixtures. Unknown evidence preserves demand.
"""
import collections
import copy
import datetime as dt
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/football-v1093-rank-recovery.py'))
P=R['P']
A=R['A']
S=R['S']
FIELDS=('rank','points','wins','draws','losses')
HOUR=dt.timedelta(hours=1)

def fresh(value,now):
    stamp=A['stamp'](value)
    return stamp is not None and dt.timedelta(0)<=now-stamp<=HOUR

def route(docs,board,now,scores,target,missing):
    remaining=collections.Counter(scores)
    reduced=collections.Counter()
    if not isinstance(board,dict) or board.get('enabled') is not True or board.get('provider')!='SportAPI.ai' or not fresh(board.get('checkedAt'),now):
        return remaining,dict(status='retained_board_unavailable',removedMissingFields=0,affectedFixtures=0)
    ids=collections.Counter(r.get('id') for doc in docs for r in doc.get('matches',[])
        if isinstance(r,dict) and isinstance(r.get('id'),str))
    affected=0
    for doc in docs:
        day=doc.get('date')
        if doc.get('sport')!='football' or not isinstance(day,str):continue
        batch=board.get('days',{}).get(day,{})
        receipts=batch.get('sourceCheckedAt')
        if batch.get('window')!='complete' or not isinstance(receipts,dict) or not receipts or not all(fresh(v,now) for v in receipts.values()):
            continue
        rows=[r for r in doc.get('matches',[]) if isinstance(r,dict)]
        # Rebuild from a fresh complete board, not a previously cached projection.
        bound=P['B']['project'](rows,day,board,{},now)
        for row,sides,pair in R['validated_pairs'](rows,bound,day,now):
            key=target(row)
            kick=A['stamp'](row.get('start'))
            if ids[row['id']]!=1 or not key or remaining[key]<=0 or not kick or kick<=now or row.get('status')!='scheduled':
                continue
            if not all(fresh(c.get('checkedAt'),now) for c in pair):continue
            probe=copy.deepcopy(row)
            projected=copy.deepcopy(sides)
            for st,c in zip(projected,pair):
                for f in FIELDS:
                    if S['value'](st,f) is None and st.get(f) is None:
                        st[f]=c[f]
                        if isinstance(st.get('views'),dict) and isinstance(st['views'].get('overall'),dict) and st['views']['overall'].get(f) is None:
                            st['views']['overall'][f]=c[f]
            probe['standings']=projected
            saved=max(0,missing(row)-missing(probe))
            if saved:
                remaining[key]-=saved
                reduced[key]+=saved
                affected+=1
    return +remaining,dict(status='evaluated',removedMissingFields=sum(reduced.values()),
        affectedFixtures=affected,reducedLeagueSeasons=len(reduced),
        policy='fresh_complete_retained_pair_first',extraRequests=0)
