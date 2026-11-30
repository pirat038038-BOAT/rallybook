"""Bounded previous-season ESPN table recovery for explicitly linked basketball fixtures."""
import datetime as dt
from collections import defaultdict
FEEDS={'basketball/nba','basketball/wnba','basketball/mens-college-basketball','basketball/womens-college-basketball'}

def context_key(ctx):
    feed=ctx.get('feed');year=ctx.get('seasonYear')
    if ctx.get('provider')!='ESPN' or ctx.get('tableEligible') is False or feed not in FEEDS or type(year) is not int or not 2001<=year<=2100:return None
    if ctx.get('tableKey')!=f'ESPN|{feed}|{year}':return None
    return f'ESPN|{feed}|{year-1}'

def stamp(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.tzinfo is not None else None
    except (AttributeError,ValueError,TypeError):return None

def jobs(docs,state,today,now,limit=2):
    demand=defaultdict(set)
    for (sport,day),(_,doc) in docs.items():
        if sport!='basketball' or day!=today.isoformat():continue
        for row in doc.get('matches',[]):
            for ctx in row.get('sourceContexts',[]):
                key=context_key(ctx)
                if not key or ctx['seasonYear']>today.year+1:continue
                ids=ctx.get('teamIds') or []
                if len(ids)!=2 or ids[0]==ids[1] or not all(isinstance(v,str) and v not in ('','0','-1','None') for v in ids):continue
                demand[key].update(ids)
    tables=state.get('basketballPreviousTables',{});checks=state.get('basketballPreviousChecks',{})
    order=[]
    for key,ids in demand.items():
        table=tables.get(key,{})
        check=checks.get(key,{})
        last=stamp(check.get('attemptedAt'))
        interval=dt.timedelta(days=7) if check.get('status')=='ok' else dt.timedelta(hours=6)
        if last and now-last<interval:continue
        missing=sum(team not in table.get('teams',{}) for team in ids)
        if not missing and table:continue
        order.append((last.timestamp() if last else 0,-missing,key))
    return [key for _,_,key in sorted(order)[:max(0,min(limit,2))]]

def parse(doc,key,checked,source,parser):
    provider,feed,year=key.split('|');year=int(year)
    if provider!='ESPN' or feed not in FEEDS or doc.get('season',{}).get('year')!=year:raise ValueError('Previous-season identity mismatch')
    rows=parser(doc,'basketball',source,checked)
    teams=defaultdict(set)
    for r in rows:
        rank=r.get('rank');tid=r.get('teamId');scope=r.get('scope')
        if r.get('seasonYear')!=year or type(rank) is not int or rank<=0 or not isinstance(tid,str) or not tid or not isinstance(scope,str) or not scope:continue
        teams[tid].add((rank,scope))
    result={k:[list(next(iter(v)))] for k,v in teams.items() if len(v)==1}
    if not result:raise ValueError('No unambiguous previous-season standings')
    return {'seasonYear':year,'season':doc['season'].get('displayName') or str(year),'source':source,'checkedAt':checked,'teams':result}

def ranks(row,tables):
    options=[[],[]]
    for ctx in row.get('sourceContexts',[]):
        key=context_key(ctx);table=tables.get(key,{})
        if not key or table.get('seasonYear')!=ctx['seasonYear']-1:continue
        # Explicit fixture season, not inferred from calendar month. The table is
        # the preceding regular-season standings, not the playoff champion.
        for i,tid in enumerate((ctx.get('teamIds') or [])[:2]):
            found=table.get('teams',{}).get(str(tid),[])
            if len(found)==1 and len(found[0])==2:
                rank,scope=found[0]
                if type(rank) is int and rank>0:
                    options[i].append({'rank':rank,'scope':scope,'season':table['season'],'source':table['source'],'checkedAt':table['checkedAt']})
    return [v[0] if v and all(x==v[0] for x in v) else None for v in options]
