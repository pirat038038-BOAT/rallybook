"""Recovery scheduling uses known provider identities, never guessed team matches."""
import collections,datetime as dt,re,runpy
from pathlib import Path
BASKETBALL_RECORD=runpy.run_path(str(Path(__file__).with_name('sports-statistics.py')))['basketball_verified_record']

def count(v):
    return type(v) in (int,float) and v>=0 and v<1e9 and int(v)==v

def missing_table_fields(row,sport):
    if sport=='badminton':return 0
    n=0
    for side in range(2):
        sides=row.get('standings') or []
        s=(sides[side] if len(sides)>side else None) or {}
        if sport=='basketball':
            # Treat contradictory and zero-game records as missing W/L.
            # Use the same coherence rule as the actual standings display.
            n+=not (isinstance(s,dict) and count(s.get('rank')) and s['rank']>0)
            n+=2*int(not BASKETBALL_RECORD(s))
            continue
        overall=(s.get('views') or {}).get('overall') or {}
        n+=not (count(s.get('rank')) and s['rank']>0)
        if sport in ('football','volleyball'):n+=not count(s.get('points'))
        keys=('wins','losses') if sport in ('basketball','volleyball') else ('wins','draws','losses')
        n+=sum(not count(overall.get(k) if overall.get(k) is not None else s.get(k)) for k in keys)
    return n

def basketball_current_table_decision(old,new,now):
    """Bounded retention of a more complete, same-season source snapshot.

    Never splice records across observation times. A partial response may
    temporarily lose teams or W/L fields. Retain the whole older observation
    for at most six hours, without claiming a new successful observation.
    """
    def instant(v):
        try:
            t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
            return t if t.tzinfo is not None and t<=now else None
        except (TypeError,ValueError,AttributeError):return None
    def evidence(table):
        if not isinstance(table,dict) or table.get('sport')!='basketball' or table.get('provider') not in ('ESPN','Scores24','AiScore'):return None
        at=instant(table.get('checkedAt'))
        rows=table.get('rows')
        if not at or not isinstance(rows,list) or not rows or not isinstance(table.get('source'),str) or not table['source'].startswith('https://'):return None
        seasons=set();teams=collections.defaultdict(list)
        for r in rows:
            if not isinstance(r,dict) or r.get('provider')!=table['provider'] or r.get('source')!=table['source'] or r.get('basis')!='latest_verified_table' or instant(r.get('checkedAt'))!=at:return None
            tid=r.get('teamId');scope=r.get('scope');season=r.get('season')
            if not isinstance(tid,str) or tid.strip().lower() in ('','0','-1','-2','none','null','unknown','undefined') or not isinstance(scope,str) or not scope.strip() or not isinstance(season,str) or not season.strip():return None
            if any(type(r.get(k)) not in (str,int,type(None)) for k in ('seasonYear','seasonId')):return None
            seasons.add((season,r.get('seasonYear'),r.get('seasonId')))
            teams[tid].append(r)
        if len(seasons)!=1:return None
        fields={}
        for tid,records in teams.items():
            # Do not count ambiguous multi-group identities as recoverable cells.
            if len(records)!=1:continue
            r=records[0]
            fields[tid]=(r['scope'],int(count(r.get('rank')) and r['rank']>0)+3*int(BASKETBALL_RECORD(r)))
        return at,seasons,fields
    if not isinstance(old,dict) or not isinstance(new,dict):return 'replace'
    if any(old.get(k)!=new.get(k) for k in ('sport','provider','source','leagueName','gender')):return 'replace'
    before=evidence(old);after=evidence(new)
    if not before or not after:return 'replace'
    old_at,old_seasons,old_fields=before
    new_at,new_seasons,new_fields=after
    if old_seasons!=new_seasons or now-old_at>=dt.timedelta(hours=6):return 'replace'
    if new_at<old_at:return 'newer_cache_retained'
    # A stage/scope change for a shared team is not a partial refresh.
    if any(old_fields[t][0]!=new_fields[t][0] for t in old_fields.keys()&new_fields.keys()):return 'replace'
    if sum(v[1] for v in old_fields.values())>sum(v[1] for v in new_fields.values()):return 'partial_retained'
    return 'replace'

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
    rows=doc.get('matches',[])
    fixture_counts=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    for row in rows:
        if not isinstance(row,dict) or row.get('status') not in ('scheduled','live','completed') or row.get('sourceConflicts'):continue
        # Completed fixtures must carry a unique same-day identity and
        # confirmed kickoff before they compete for current-table recovery.
        if row.get('status')=='completed':
            if not isinstance(row.get('id'),str) or fixture_counts[row['id']]!=1 or row.get('date')!=today.isoformat() or row.get('kickoffConfirmed') is False:continue
            try:
                from zoneinfo import ZoneInfo
                start=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
                if start.tzinfo is None or start.astimezone(ZoneInfo('Asia/Bangkok')).date()!=today:continue
            except (KeyError,TypeError,ValueError,AttributeError):continue
        gap=missing_table_fields(row,'volleyball')
        if not gap:continue
        keys=set()
        for c in row.get('sourceContexts') or []:
            if not isinstance(c,dict) or c.get('tableEligible') is False:continue
            key=c.get('tableKey');ids=c.get('teamIds');provider=c.get('provider')
            if not isinstance(key,str) or not isinstance(ids,list) or len(ids)!=2 or any(type(v) not in (str,int) or str(v).strip().lower() in ('','0','-1','-2','none','null','unknown','undefined') for v in ids) or str(ids[0])==str(ids[1]):continue
            if provider=='Scores24' and isinstance(c.get('leagueSlug'),str) and re.fullmatch(r'[A-Za-z0-9_-]+',c['leagueSlug']) and key=='Scores24|volleyball|'+c['leagueSlug']:keys.add(key)
            elif provider=='ESPN' and previous_job(key,{**c,'sport':'volleyball'},{},None):keys.add(key)
            elif provider=='AiScore' and key.startswith('AiScore|volleyball|') and isinstance(c.get('leagueURL'),str) and c['leagueURL'].startswith('https://www.aiscore.com/'):keys.add(key)
        for key in keys:scores[key]+=gap
    return scores

def basketball_espn_demand_key(row,today):
    """Known official table scope for scheduling only, not team mapping."""
    if row.get('provider') not in ('ESPN','Scores24','Betapilive','AiScore') or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False or row.get('discipline')!='teams' or row.get('date')!=today.isoformat():return None
    if row.get('country') not in ('US','USA','United States','United States of America','สหรัฐอเมริกา'):return None
    labels={'nba':('nba','men'),'nationalbasketballassociation':('nba','men'),'wnba':('wnba','women'),'womensnationalbasketballassociation':('wnba','women'),'ncaam':('mens-college-basketball','men'),'ncaamensbasketball':('mens-college-basketball','men'),'mensncaabasketball':('mens-college-basketball','men'),'ncaaw':('womens-college-basketball','women'),'wncaa':('womens-college-basketball','women'),'ncaawomensbasketball':('womens-college-basketball','women'),'womensncaabasketball':('womens-college-basketball','women')}
    scope=labels.get(''.join(c for c in str(row.get('competition') or '').casefold() if c.isalnum()))
    if not scope or row.get('gender')!=scope[1]:return None
    ids=[row.get('aId'),row.get('bId')]
    if any(type(v) not in (str,int) or str(v).strip().lower() in ('','0','-1','-2','none','null','unknown','undefined') for v in ids) or str(ids[0])==str(ids[1]):return None
    names=[''.join(c for c in str(row.get(k) or '').casefold() if c.isalnum()) for k in ('a','b')]
    if not all(names) or names[0]==names[1]:return None
    try:
        from zoneinfo import ZoneInfo
        kickoff=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
        if kickoff.tzinfo is None or kickoff.astimezone(ZoneInfo('Asia/Bangkok')).date()!=today:return None
    except (KeyError,TypeError,ValueError,AttributeError):return None
    year=today.year+(scope[0]!='wnba' and today.month>=7)
    return f'ESPN|basketball/{scope[0]}|{year}'

def basketball_today_priority(docs,today):
    """Count today's standings gaps for exact contexts and known official scopes."""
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
        official=basketball_espn_demand_key(row,today)
        if official:keys.add(official)
        for key in keys:scores[key]+=gap
    return scores

def basketball_board_recovery_order(jobs,docs,today,state,now,winner_gap):
    """Prioritize existing board jobs by current/forward gaps and real attempt age."""
    original=sorted(set(jobs),key=lambda j:(abs((dt.date.fromisoformat(j[1])-today).days),j))
    weights=collections.Counter();urgent=collections.Counter()
    from zoneinfo import ZoneInfo
    tz=ZoneInfo('Asia/Bangkok')
    for (sport,day),(_,doc) in docs.items():
        if sport!='basketball' or not today.isoformat()<=day<=(today+dt.timedelta(days=2)).isoformat():continue
        rows=doc.get('matches',[])
        counts=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get('id'),str) or counts[row['id']]!=1 or row.get('date')!=day or row.get('status') not in ('scheduled','live') or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False:continue
            try:
                start=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
                if start.tzinfo is None or start.astimezone(tz).date().isoformat()!=day or (row['status']=='scheduled' and start<=now) or (row['status']=='live' and (start>now or day!=today.isoformat())):continue
            except (KeyError,ValueError,TypeError,AttributeError):continue
            gap=winner_gap(row,'basketball',now)
            if gap not in (1,2):continue
            # The source board can use the preceding date for early Bangkok games.
            for source_day in (day,(dt.date.fromisoformat(day)-dt.timedelta(days=1)).isoformat()):
                weights[source_day]+=gap*(3 if day==today.isoformat() else 1)
                # Only actual upcoming moneyline gaps get the deadline boost.
                # Never treat a live or elapsed fixture as pre-match.
                if row['status']=='scheduled' and 0<(start-now).total_seconds()<=10800:
                    urgent[source_day]+=gap*(3 if (start-now).total_seconds()<=3600 else 1)
    def priority(job):
        day=job[1];check=state.get('oddsChecks',{}).get('basketball|'+day,{})
        at=check.get('attemptedAt') or check.get('checkedAt') or ''
        if check.get('status')=='deferred' and not check.get('attemptedAt'):at=''
        try:
            stamp=dt.datetime.fromisoformat(at.replace('Z','+00:00'))
            age=stamp.timestamp() if stamp.tzinfo is not None and stamp<=now else 0
        except (ValueError,TypeError,AttributeError,OverflowError):age=0
        # Alternate deadline and oldest-attempt ordering in existing hourly slots.
        # The shared fetch/cache/backoff limits remain unchanged.
        if now.astimezone(tz).hour%2==0:
            return (-int(weights[day]>0),-urgent[day],age,-weights[day],abs((dt.date.fromisoformat(day)-today).days),day)
        return (-int(weights[day]>0),age,-weights[day],abs((dt.date.fromisoformat(day)-today).days),day)
    # Reorder only basketball slots; other sports retain their exact order.
    ranked=iter(sorted((j for j in original if j[0]=='basketball'),key=priority))
    return [next(ranked) if j[0]=='basketball' else j for j in original]

def basketball_forward_priority(docs,today):
    """Keep a current-day priority lane while preparing tomorrow and day +2."""
    scores=collections.Counter()
    for offset,weight in ((0,3),(1,1),(2,1)):
        date=today+dt.timedelta(days=offset)
        for key,gap in basketball_today_priority(docs,date).items():
            scores[key]+=weight*gap
    return scores

def basketball_forward_lanes(docs,today):
    """Today and next seven retained dates, without requesting additional boards."""
    current=collections.Counter();future=collections.Counter()
    for offset in range(8):
        day=today+dt.timedelta(days=offset);key=('basketball',day.isoformat())
        item=docs.get(key)
        if not item:continue
        rows=item[1].get('matches',[])
        if not isinstance(rows,list):continue
        counts=collections.Counter(r['id'] for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str) and r['id'])
        valid=[r for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str) and counts[r['id']]==1
               and r.get('date')==key[1] and r.get('kickoffConfirmed') is not False
               and r.get('status') in (('scheduled','live','completed') if offset==0 else ('scheduled',))]
        gaps=basketball_today_priority({key:(item[0],{'matches':valid})},day)
        for k,n in gaps.items():
            (current if offset==0 else future)[k]+=n*(1 if offset==0 else 3 if offset==1 else 2 if offset==2 else 1)
    return current,future

def ordered_jobs(jobs,scores,state,volleyball_today=None,basketball_today=None,basketball_future=None):
    # Half of each pair of jobs is oldest-attempt rotation, the other targets
    # missing displayed fields. Interleave sports so one large league cannot starve others.
    lanes=collections.defaultdict(list)
    for key,ctx in jobs:lanes[ctx['sport']].append((key,ctx))
    def age(job):
        check=state.get('tableChecks',{}).get(job[0],{})
        if job[1].get('sport')=='basketball' and check.get('status') in ('partial_retained','newer_cache_retained'):
            return (check.get('attemptedAt') or check.get('checkedAt') or '',job[0])
        return ('' if check.get('status')=='deferred' else check.get('checkedAt') or '',job[0])
    out=[]
    basketball_turn=0
    while lanes:
        for sport in sorted(list(lanes)):
            lane=lanes[sport]
            today_scores=(volleyball_today if sport=='volleyball' else basketball_today if sport=='basketball' else None) or {}
            if sport=='basketball' and basketball_future is not None:
                # Rotate today's gaps, forward gaps and oldest active attempt.
                # Historical-only tables use spare slots, not the active lane.
                future=basketball_future
                for _ in range(min(2,len(lane))):
                    active=[j for j in lane if today_scores.get(j[0],0)>0 or future.get(j[0],0)>0]
                    turn=basketball_turn%3;basketball_turn+=1
                    preferred=today_scores if turn==0 else future
                    candidates=[j for j in active if preferred.get(j[0],0)>0] if turn!=2 else []
                    if turn!=2 and not candidates:
                        preferred=future if turn==0 else today_scores
                        candidates=[j for j in active if preferred.get(j[0],0)>0]
                    if candidates:job=min(candidates,key=lambda j:(-preferred[j[0]],age(j)))
                    elif active:job=min(active,key=age)
                    else:job=min(lane,key=lambda j:(age(j),-scores.get(j[0],0)))
                    lane.remove(job);out.append(job)
            else:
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

def volleyball_prior_standing_targets(row,day,cache):
    """Demand from exact NCAA current table bindings, even without sourceContexts."""
    if row.get('sourceConflicts') or row.get('discipline')!='teams' or row.get('date')!=day:return set()
    scope={'NCAA หญิง':('womens-college-volleyball','women'),'NCAA ชาย':('mens-college-volleyball','men'),
           "Women's NCAA Volleyball":('womens-college-volleyball','women'),"Men's NCAA Volleyball":('mens-college-volleyball','men')}.get(row.get('competition'))
    if not scope or row.get('gender')!=scope[1]:return set()
    sides=row.get('standings')
    if not isinstance(sides,list) or len(sides)!=2 or not any(isinstance(s,dict) for s in sides) or any(s is not None and not isinstance(s,dict) for s in sides):return set()
    year=dt.date.fromisoformat(day).year;feed='volleyball/'+scope[0];key=f'ESPN|{feed}|{year}'
    if key in cache:return set()
    url=f'https://site.api.espn.com/apis/v2/sports/{feed}/standings?season={year}&groups=50&limit=1000'
    def norm(v):return ''.join(c for c in v.casefold() if c.isalnum()) if isinstance(v,str) else ''
    names=[norm(row.get(k)) for k in ('a','b')]
    if not all(names) or names[0]==names[1]:return set()
    ids=[row.get('aId'),row.get('bId')]
    if row.get('provider') not in ('ESPN','Scores24','Betapilive','AiScore') or row.get('kickoffConfirmed') is False or any(type(v) not in (str,int) or str(v).strip().casefold() in ('','0','-1','-2','none','null','undefined','unknown') for v in ids) or str(ids[0])==str(ids[1]):return set()
    try:
        from zoneinfo import ZoneInfo
        kickoff=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
        if kickoff.tzinfo is None or kickoff.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=day:return set()
    except (KeyError,TypeError,ValueError,AttributeError):return set()
    found=set()
    for i,s in enumerate(sides):
        if s is None:continue
        tid=s.get('teamId')
        if s.get('provider')!='ESPN' or s.get('source')!=url or s.get('seasonYear')!=year or s.get('gender')!=scope[1] or s.get('basis')!='latest_verified_table' or not s.get('scope') or not isinstance(tid,str) or not re.fullmatch(r'[1-9][0-9]*',tid) or names[i]!=norm(s.get('name')):return set()
        if row['provider']=='ESPN' and str(ids[i])!=tid:return set()
        try:
            observed=dt.datetime.fromisoformat(s['checkedAt'].replace('Z','+00:00'))
            if observed.tzinfo is None or observed>min(kickoff,dt.datetime.now(dt.timezone.utc)):return set()
        except (KeyError,TypeError,ValueError,AttributeError):return set()
        found.add((key,i,tid))
    if len({v[2] for v in found})!=len(found):return set()
    return found

def basketball_prior_standing_targets(row,day,cache):
    """Schedule previous tables using exact current ESPN standing evidence.
    Only exact full names and verified provider IDs qualify; no ranks inferred.
    """
    if row.get('sourceConflicts') or row.get('date')!=day or row.get('discipline')=='ebasketball' or row.get('kickoffConfirmed') is False:return set()
    if row.get('provider') not in ('ESPN','Scores24','Betapilive','AiScore'):return set()
    sides=row.get('standings')
    if not isinstance(sides,list) or len(sides)!=2 or not any(isinstance(s,dict) for s in sides) or any(s is not None and not isinstance(s,dict) for s in sides):return set()
    ids=[row.get('aId'),row.get('bId')]
    if any(type(v) not in (str,int) or str(v).strip().lower() in ('','0','-1','-2','none','null','undefined','unknown') for v in ids) or str(ids[0])==str(ids[1]):return set()
    from zoneinfo import ZoneInfo
    try:
        kickoff=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
        if kickoff.tzinfo is None or kickoff.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=day:return set()
    except (KeyError,TypeError,ValueError,AttributeError):return set()
    def name(v):
        if not isinstance(v,str):return ''
        v=re.sub(r'\s+(?:women|womens|female|\(w\))\s*\Z','',v,flags=re.I) if row.get('gender')=='women' else v
        return ''.join(c for c in v.casefold() if c.isalnum())
    names=[name(row.get(k)) for k in ('a','b')]
    if not all(names) or names[0]==names[1]:return set()
    scope={'nba':('nba','men'),'nationalbasketballassociation':('nba','men'),
           'wnba':('wnba','women'),'womensnationalbasketballassociation':('wnba','women'),
           'ncaam':('mens-college-basketball','men'),'ncaamensbasketball':('mens-college-basketball','men'),'mensncaabasketball':('mens-college-basketball','men'),
           'wncaa':('womens-college-basketball','women'),'ncaaw':('womens-college-basketball','women'),'ncaawomensbasketball':('womens-college-basketball','women'),'womensncaabasketball':('womens-college-basketball','women')}.get(''.join(c for c in str(row.get('competition') or '').casefold() if c.isalnum()))
    if not scope or row.get('gender')!=scope[1]:return set()
    date=dt.date.fromisoformat(day);year=date.year+(scope[0]!='wnba' and date.month>=7);feed='basketball/'+scope[0]
    key=f'ESPN|{feed}|{year}'
    if key in cache:return set()
    url=f'https://site.api.espn.com/apis/v2/sports/{feed}/standings?season={year}&groups=50&limit=1000'
    found=set()
    for i,s in enumerate(sides):
        if s is None:continue
        tid=s.get('teamId')
        if s.get('provider')!='ESPN' or s.get('source')!=url or s.get('seasonYear')!=year or s.get('gender')!=scope[1] or s.get('basis')!='latest_verified_table' or not s.get('scope') or not isinstance(tid,str) or not re.fullmatch(r'[1-9][0-9]*',tid) or names[i]!=name(s.get('name')):return set()
        if row['provider']=='ESPN' and str(ids[i])!=tid:return set()
        try:
            observed=dt.datetime.fromisoformat(s['checkedAt'].replace('Z','+00:00'))
            if observed.tzinfo is None or observed>dt.datetime.now(dt.timezone.utc):return set()
        except (KeyError,ValueError,TypeError,AttributeError):return set()
        found.add((key,i,tid))
    if len({x[2] for x in found})!=len(found):return set()
    return found

def previous_targets(docs,today,cache):
    """Count unresolved exact previous-rank sides, not current-table gaps."""
    scores=collections.Counter()
    for (sport,day),(_,doc) in docs.items():
        if sport not in ('football','basketball','volleyball') or day<(today-dt.timedelta(days=2) if sport=='basketball' else today).isoformat():continue
        for row in doc.get('matches',[]):
            if row.get('status') not in (('scheduled','live','completed') if sport in ('basketball','volleyball') else ('scheduled','live')) or row.get('sourceConflicts'):continue
            seen=set()
            for c in row.get('sourceContexts',[]):
                key=c.get('tableKey')
                if c.get('tableEligible') is False or not previous_job(key,{**c,'sport':sport},cache,None):continue
                ids=c.get('teamIds')
                if not isinstance(ids,list) or len(ids)!=2 or any(not isinstance(v,(str,int)) or isinstance(v,bool) or str(v).strip().lower() in ('','0','-1','-2','none','null','undefined') for v in ids) or str(ids[0])==str(ids[1]):continue
                for side,team in enumerate(ids):
                    seen.add((key,side,str(team)))
            if sport=='volleyball':
                # Count each side once even if both source context and standing agree.
                seen.update(volleyball_prior_standing_targets(row,day,cache))
                seen={(key,side) for key,side,team in seen}
                for key,side in seen:scores[key]+=1
            elif sport=='basketball':
                seen.update(basketball_prior_standing_targets(row,day,cache))
                for key,side in {(key,side) for key,side,team in seen}:scores[key]+=1
            else:
                for key,side,team in seen:scores[key]+=1
    return scores

def basketball_prior_jobs(docs,today,cache,jobs):
    """Create missing prior-only jobs from verified current ESPN bindings.
    Never schedule a current table request or expand the prior queue limit.
    """
    result=dict(jobs)
    for (sport,day),(_,doc) in docs.items():
        if sport!='basketball' or day<(today-dt.timedelta(days=2)).isoformat():continue
        for row in doc.get('matches',[]):
            if row.get('status') not in ('scheduled','live','completed'):continue
            for key,side,team in basketball_prior_standing_targets(row,day,cache):
                if key in result:continue
                parts=key.split('|')
                if len(parts)!=3 or parts[0]!='ESPN' or parts[1] not in ('basketball/nba','basketball/wnba','basketball/mens-college-basketball','basketball/womens-college-basketball'):continue
                ctx={'sport':'basketball','provider':'ESPN','feed':parts[1],'seasonYear':int(parts[2]),'leagueName':row['competition'],'tableKey':key}
                if previous_job(key,ctx,cache,None):result[key]=ctx
    return list(result.items())

def basketball_scores24_prior_queue(docs,today,tables,cache,checks,now,limit=1):
    """Schedule missing or partial closed-season tables from verified league scopes.
    Keep the one-slot cap and existing parser/retention guard. A current team
    missing from a prior table may be newly promoted: retry only after 7 days,
    never manufacture a rank or treat a retry as a recovered side.
    """
    def instant(v):
        try:
            t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
            return t if t.tzinfo is not None else None
        except (TypeError,ValueError,AttributeError):return None
    def cached_missing(key,slug,ids):
        if key not in cache:return set(ids)
        prior=cache[key]
        if not isinstance(prior,dict):return set()
        source=prior.get('source')
        prefix='https://scores24.live/en/basketball/l-'+slug+'/standings?season='
        if not isinstance(source,str) or not source.startswith(prefix) or not re.fullmatch(r'(?:[0-9+/-]|%[0-9A-Fa-f]{2})+',source[len(prefix):]):return set()
        at=instant(prior.get('checkedAt'))
        if not at or at>now or now-at<dt.timedelta(days=7):return set()
        teams=prior.get('teams')
        if not isinstance(teams,dict) or not teams or not isinstance(prior.get('season'),str) or not prior['season'].strip() or not prior.get('currentSeason'):return set()
        def unique(rows):
            return isinstance(rows,list) and bool(rows) and all(isinstance(r,list) and len(r)==2 and type(r[0]) is int and r[0]>0 and isinstance(r[1],str) and r[1].strip() and r==rows[0] for r in rows)
        # A corrupt cache is a separate review problem, not retry authorization.
        if not any(unique(v) for v in teams.values()):return set()
        return {tid for tid in ids if not unique(teams.get(tid))}
    scores=collections.Counter();active=collections.Counter()
    for (sport,day),(_,doc) in docs.items():
        if sport!='basketball' or not (today-dt.timedelta(days=2)).isoformat()<=day<=(today+dt.timedelta(days=7)).isoformat():continue
        rows=doc.get('matches',[])
        if not isinstance(rows,list):continue
        ids_count=collections.Counter(r['id'] for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
        for row in rows:
            if not isinstance(row,dict) or row.get('date')!=day or row.get('status') not in ('scheduled','live','completed') or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False or row.get('discipline')=='ebasketball':continue
            if isinstance(row.get('id'),str) and ids_count[row['id']]!=1:continue
            found=set()
            for ctx in row.get('sourceContexts') or []:
                if not isinstance(ctx,dict) or ctx.get('provider')!='Scores24' or ctx.get('tableEligible') is False:continue
                slug=ctx.get('leagueSlug');key=ctx.get('tableKey');ids=ctx.get('teamIds')
                if not isinstance(slug,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',slug) or key!='Scores24|basketball|'+slug:continue
                if not isinstance(ids,list) or len(ids)!=2 or any(type(v) not in (str,int) or str(v).strip().lower() in ('','0','-1','-2','none','null','unknown','undefined') for v in ids) or str(ids[0])==str(ids[1]):continue
                table=tables.get(key)
                if not isinstance(table,dict) or table.get('sport')!='basketball' or table.get('provider')!='Scores24' or table.get('source')!='https://scores24.live/en/basketball/l-'+slug+'/standings':continue
                entries=table.get('rows')
                if not isinstance(entries,list):continue
                known={str(t['teamId']) for t in entries if isinstance(t,dict) and t.get('teamId') and count(t.get('rank')) and t['rank']>0}
                found.update((key,tid) for tid in cached_missing(key,slug,{str(v) for v in ids}&known))
            for key,team in found:
                offset=(dt.date.fromisoformat(day)-today).days
                weight=4 if offset==0 else 3 if offset==1 else 2 if offset==2 else 1
                scores[key]+=weight
                if offset==0 or offset>0 and row.get('status')=='scheduled':active[key]+=weight
    eligible=[]
    for key,weight in scores.items():
        last=checks.get(key,{})
        at=instant(last.get('checkedAt')) if isinstance(last,dict) else None
        cooldown=dt.timedelta(days=7) if key in cache else dt.timedelta(hours=6)
        if at and (at>now or now-at<cooldown):continue
        # Missing entire tables take precedence over periodic partial retries.
        eligible.append((key,weight))
    return [key for key,_ in sorted(eligible,key=lambda item:(not active[item[0]],item[0] in cache,-active[item[0]],-item[1],item[0]))[:max(0,min(1,limit))]]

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

def prior_queue(jobs,cache,checks,now,scores,limit=4,basketball_active=None):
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
    for sport,lane in lanes.items():
        active=basketball_active if sport=='basketball' and basketball_active is not None else {}
        lane.sort(key=lambda j:(not bool(active.get(j[0],0)),checks.get(j[0],{}).get('checkedAt') or '',-active.get(j[0],0),-scores.get(j[0],0),j[0]))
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
