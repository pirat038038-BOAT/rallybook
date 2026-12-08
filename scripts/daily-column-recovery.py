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
        keys=('wins','losses') if sport in ('basketball','volleyball') else ('wins','draws','losses')
        n+=sum(not count(overall.get(k) if overall.get(k) is not None else s.get(k)) for k in keys)
    return n

def table_priority(docs,today):
    scores=collections.Counter()
    for (sport,day),(_,doc) in docs.items():
        if sport=='badminton' or day<(today-dt.timedelta(days=2) if sport=='basketball' else today).isoformat():continue
        for row in doc.get('matches',[]):
            if row.get('status') not in (('scheduled','live','completed') if sport=='basketball' else ('scheduled','live')) or row.get('sourceConflicts'):continue
            gap=missing_table_fields(row,sport)
            for key in {c.get('tableKey') for c in row.get('sourceContexts',[]) if c.get('tableEligible') is not False and c.get('tableKey')}:
                scores[key]+=gap
    return scores

def volleyball_today_priority(docs,today):
    # Separate current-day missing fields from future fixture volume. Only
    # exact source table contexts may qualify for the priority lane.
    scores=collections.Counter()
    item=docs.get(('volleyball',today.isoformat()))
    if not item:return scores
    doc=item[1]
    for row in doc.get('matches',[]):
        if row.get('status') not in ('scheduled','live') or row.get('sourceConflicts'):continue
        gap=missing_table_fields(row,'volleyball')
        if not gap:continue
        keys=set()
        for c in row.get('sourceContexts',[]):
            if not isinstance(c,dict) or c.get('tableEligible') is False:continue
            key=c.get('tableKey');ids=c.get('teamIds');provider=c.get('provider')
            if not isinstance(key,str) or not isinstance(ids,list) or len(ids)!=2 or any(type(v) not in (str,int) or str(v).strip().lower() in ('','0','-1','-2','none','null','unknown','undefined') for v in ids) or str(ids[0])==str(ids[1]):continue
            if provider=='Scores24' and isinstance(c.get('leagueSlug'),str) and re.fullmatch(r'[A-Za-z0-9_-]+',c['leagueSlug']) and key=='Scores24|volleyball|'+c['leagueSlug']:keys.add(key)
            elif provider=='ESPN' and previous_job(key,{**c,'sport':'volleyball'},{},None):keys.add(key)
            elif provider=='AiScore' and key.startswith('AiScore|volleyball|') and isinstance(c.get('leagueURL'),str) and c['leagueURL'].startswith('https://www.aiscore.com/'):keys.add(key)
        for key in keys:scores[key]+=gap
    return scores

def basketball_today_priority(docs,today):
    """Count today's missing standings for already evidenced table contexts."""
    scores=collections.Counter()
    item=docs.get(('basketball',today.isoformat()))
    if not item:return scores
    for row in item[1].get('matches',[]):
        if row.get('status') not in ('scheduled','live','completed') or row.get('sourceConflicts') or row.get('discipline')=='ebasketball':continue
        gap=missing_table_fields(row,'basketball')
        if not gap:continue
        keys=set()
        for c in row.get('sourceContexts',[]):
            if not isinstance(c,dict) or c.get('tableEligible') is False:continue
            key=c.get('tableKey');ids=c.get('teamIds');provider=c.get('provider')
            if not isinstance(key,str) or not isinstance(ids,list) or len(ids)!=2 or any(type(v) not in (str,int) or str(v).strip().lower() in ('','0','-1','-2','none','null','unknown','undefined') for v in ids) or str(ids[0])==str(ids[1]):continue
            if provider=='Scores24' and isinstance(c.get('leagueSlug'),str) and re.fullmatch(r'[A-Za-z0-9_-]+',c['leagueSlug']) and key=='Scores24|basketball|'+c['leagueSlug']:keys.add(key)
            elif provider=='ESPN' and c.get('feed') in ('basketball/nba','basketball/wnba','basketball/mens-college-basketball','basketball/womens-college-basketball') and previous_job(key,{**c,'sport':'basketball'},{},None):keys.add(key)
            elif provider=='AiScore' and key.startswith('AiScore|basketball|') and isinstance(c.get('leagueURL'),str) and c['leagueURL'].startswith('https://www.aiscore.com/'):keys.add(key)
        for key in keys:scores[key]+=gap
    return scores

def ordered_jobs(jobs,scores,state,volleyball_today=None,basketball_today=None):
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
            today_scores=(volleyball_today if sport=='volleyball' else basketball_today if sport=='basketball' else None) or {}
            job=min(lane,key=lambda j:(-today_scores.get(j[0],0),-scores.get(j[0],0),age(j)));lane.remove(job);out.append(job)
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

def previous_targets(docs,today,cache):
    """Count unresolved exact previous-rank sides, not current-table gaps."""
    scores=collections.Counter()
    for (sport,day),(_,doc) in docs.items():
        if sport not in ('football','basketball','volleyball') or day<(today-dt.timedelta(days=2) if sport=='basketball' else today).isoformat():continue
        for row in doc.get('matches',[]):
            if row.get('status') not in (('scheduled','live','completed') if sport=='basketball' else ('scheduled','live')) or row.get('sourceConflicts'):continue
            seen=set()
            for c in row.get('sourceContexts',[]):
                key=c.get('tableKey')
                if c.get('tableEligible') is False or not previous_job(key,{**c,'sport':sport},cache,None):continue
                ids=c.get('teamIds')
                if not isinstance(ids,list) or len(ids)!=2 or any(not isinstance(v,(str,int)) or isinstance(v,bool) or str(v).strip().lower() in ('','0','-1','-2','none','null','undefined') for v in ids) or str(ids[0])==str(ids[1]):continue
                for side,team in enumerate(ids):
                    seen.add((key,side,str(team)))
            for key,side,team in seen:scores[key]+=1
    return scores

def previous_status(doc,year,now):
    if not isinstance(doc,dict) or not isinstance(doc.get('season'),dict):return 'missing_season'
    season=doc['season']
    if season.get('year')!=year:return 'season_mismatch'
    end=season.get('endDate')
    if not isinstance(end,str):return 'missing_season_end'
    try:end_day=dt.date.fromisoformat(end[:10])
    except ValueError:return 'invalid_season_end'
    if end_day>=now.date():return 'season_not_ended'
    if not isinstance(season.get('displayName'),str) or not season['displayName'].strip():return 'missing_season_label'
    return 'ok'

def previous_table(doc,ctx,year,rows,url,stamp,now):
    if previous_status(doc,year,now)!='ok':return None
    season=doc['season'];end_day=dt.date.fromisoformat(season['endDate'][:10]);label=season['displayName']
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
