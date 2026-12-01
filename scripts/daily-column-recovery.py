"""Recovery scheduling uses known provider identities, never guessed team matches."""
import collections,datetime as dt,re

def count(v):
    return type(v) in (int,float) and v>=0 and v<1e9 and int(v)==v

def missing_table_fields(row,sport):
    if sport=='badminton':return 0
    n=0
    for side in range(2):
        sides=row.get('standings') or []
        s=(sides[side] if len(sides)>side else None) or {}
        overall=(s.get('views') or {}).get('overall') or {}
        n+=not (count(s.get('rank')) and s['rank']>0)
        if sport in ('football','volleyball'):n+=not count(s.get('points'))
        keys=('wins','losses') if sport=='basketball' else ('wins','draws','losses')
        n+=sum(not count(overall.get(k,s.get(k))) for k in keys)
    return n

def table_priority(docs,today):
    scores=collections.Counter()
    for (sport,day),(_,doc) in docs.items():
        if day<today.isoformat() or sport=='badminton':continue
        for row in doc.get('matches',[]):
            if row.get('status') not in ('scheduled','live'):continue
            gap=missing_table_fields(row,sport)
            for key in {c.get('tableKey') for c in row.get('sourceContexts',[]) if c.get('tableEligible') is not False and c.get('tableKey')}:
                scores[key]+=gap
    return scores

def ordered_jobs(jobs,scores,state):
    # Half of each pair of jobs is oldest-attempt rotation, the other targets
    # missing displayed fields. Interleave sports so one large league cannot starve others.
    lanes=collections.defaultdict(list)
    for key,ctx in jobs:lanes[ctx['sport']].append((key,ctx))
    def age(job):
        check=state.get('tableChecks',{}).get(job[0],{})
        return ('' if check.get('status')=='deferred' else check.get('checkedAt') or '',job[0])
    out=[]
    while lanes:
        for sport in sorted(list(lanes)):
            lane=lanes[sport]
            job=min(lane,key=lambda j:(-scores.get(j[0],0),age(j)));lane.remove(job);out.append(job)
            if lane:
                job=min(lane,key=age);lane.remove(job);out.append(job)
            if not lane:del lanes[sport]
    return out

def previous_job(key,ctx,cache,now):
    year=ctx.get('seasonYear');feed=ctx.get('feed')
    prefix={'football':'soccer','basketball':'basketball','volleyball':'volleyball'}.get(ctx.get('sport'))
    if ctx.get('provider')!='ESPN' or not prefix or type(year) is not int or year<1901 or not isinstance(feed,str) or not re.fullmatch(prefix+r'/[a-zA-Z0-9._-]+',feed) or key!=f'ESPN|{feed}|{year}':return None
    if key in cache:return None
    return (key,ctx,year-1)

def previous_table(doc,ctx,year,rows,url,stamp,now):
    season=doc.get('season') or {};end=season.get('endDate')
    if season.get('year')!=year or not isinstance(end,str):return None
    try:
        end_day=dt.date.fromisoformat(end[:10])
    except ValueError:return None
    if end_day>=now.date():return None
    label=season.get('displayName')
    if not isinstance(label,str) or not label.strip():return None
    teams=collections.defaultdict(list)
    for r in rows:
        if r.get('seasonYear')!=year or not count(r.get('rank')) or r['rank']<1 or not r.get('scope') or not r.get('teamId'):continue
        pair=[int(r['rank']),r['scope']]
        if pair not in teams[str(r['teamId'])]:teams[str(r['teamId'])].append(pair)
    if not teams:return None
    return {'season':label,'end':end_day.isoformat(),'source':url,'checkedAt':stamp,'teams':dict(teams),'currentSeason':False}

def prior_queue(jobs,cache,checks,now,scores,limit=4):
    lanes=collections.defaultdict(list)
    for key,ctx in jobs:
        job=previous_job(key,ctx,cache,now)
        if not job:continue
        check=checks.get(key,{})
        try:
            t=dt.datetime.fromisoformat(check.get('checkedAt',''))
            if t.tzinfo and 0<=(now-t).total_seconds()<21600:continue
        except (ValueError,TypeError):pass
        lanes[ctx['sport']].append(job)
    for lane in lanes.values():
        lane.sort(key=lambda j:(checks.get(j[0],{}).get('checkedAt') or '',-scores.get(j[0],0),j[0]))
    out=[]
    while lanes and len(out)<limit:
        for sport in sorted(lanes,key=lambda k:(checks.get(lanes[k][0][0],{}).get('checkedAt') or '',k)):
            out.append(lanes[sport].pop(0))
            if not lanes[sport]:del lanes[sport]
            if len(out)>=limit:break
    return out

def price_pair(row):
    p=row.get('prices')
    q=row.get('priceInfo')
    return isinstance(q,dict) and bool(q) and isinstance(p,list) and len(p)==2 and all(type(v) in (int,float) and 1<v<100000 for v in p)

def snapshot_counts(rows,sport):
    # Availability, NOT freshness or complete market coverage. Those are
    # independently measured by report-odds-freshness.py.
    result={'matches':len(rows),'rankedSides':0,'pricedMatches':0,'missingStandingFields':0}
    for row in rows:
        sides=row.get('standings') or []
        if sport!='badminton':
            result['rankedSides']+=sum(bool(s and count(s.get('rank')) and s['rank']>0) for s in sides[:2])
        result['pricedMatches']+=int(price_pair(row))
        result['missingStandingFields']+=missing_table_fields(row,sport)
    return result
