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

def volleyball_forward_priority(docs,today,now,offsets=(1,2,3)):
    """Exact existing table demand for upcoming fixtures, Bangkok D+1..D+3."""
    from zoneinfo import ZoneInfo
    scores=collections.Counter()
    for offset in offsets:
        day=today+dt.timedelta(days=offset)
        key=('volleyball',day.isoformat())
        if key not in docs:continue
        path,doc=docs[key]
        rows=doc.get('matches',[])
        ids=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
        eligible=[]
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get('id'),str) or not row['id'].strip() or ids[row['id']]!=1 or row.get('date')!=key[1] or row.get('status')!='scheduled' or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False or row.get('timeValid') is False:continue
            try:
                kickoff=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
                if kickoff.tzinfo is None or kickoff<=now or kickoff.astimezone(ZoneInfo('Asia/Bangkok')).date()!=day:continue
            except (KeyError,TypeError,ValueError,AttributeError):continue
            eligible.append(row)
        for table,gap in volleyball_today_priority({key:(path,{'matches':eligible})},day).items():
            scores[table]+=(4-offset)*gap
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
    """Preserve the existing basketball scheduler contract."""
    original=sorted(set(jobs),key=lambda j:(abs((dt.date.fromisoformat(j[1])-today).days),j))
    return _board_recovery_order(original,docs,today,state,now,winner_gap,'basketball',2)

def volleyball_board_recovery_order(jobs,docs,today,state,now,winner_gap):
    """Reorder volleyball slots only; preserve all other sports and request limits."""
    return _board_recovery_order(list(jobs),docs,today,state,now,winner_gap,'volleyball',3)

def _board_recovery_order(original,docs,today,state,now,winner_gap,target_sport,ahead):
    """Prioritize existing board jobs by current/forward gaps and real attempt age."""
    weights=collections.Counter();urgent=collections.Counter();focus=collections.Counter()
    from zoneinfo import ZoneInfo
    tz=ZoneInfo('Asia/Bangkok')
    for (sport,day),(_,doc) in docs.items():
        if sport!=target_sport or not today.isoformat()<=day<=(today+dt.timedelta(days=ahead)).isoformat():continue
        rows=doc.get('matches',[])
        counts=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get('id'),str) or counts[row['id']]!=1 or row.get('date')!=day or row.get('status') not in ('scheduled','live') or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False:continue
            try:
                start=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
                if start.tzinfo is None or start.astimezone(tz).date().isoformat()!=day or (row['status']=='scheduled' and start<=now) or (row['status']=='live' and (start>now or day!=today.isoformat())):continue
            except (KeyError,ValueError,TypeError,AttributeError):continue
            gap=winner_gap(row,target_sport,now)
            if gap not in (1,2):continue
            # The source board can use the preceding date for early Bangkok games.
            for source_day in (day,(dt.date.fromisoformat(day)-dt.timedelta(days=1)).isoformat()):
                weights[source_day]+=gap*(3 if day==today.isoformat() else 1)
                if target_sport=='volleyball' and day<=(today+dt.timedelta(days=1)).isoformat():focus[source_day]+=gap
                # Only actual upcoming moneyline gaps get the deadline boost.
                # Never treat a live or elapsed fixture as pre-match.
                if row['status']=='scheduled' and 0<(start-now).total_seconds()<=10800:
                    urgent[source_day]+=gap*(3 if (start-now).total_seconds()<=3600 else 1)
    def priority(job):
        day=job[1];check=state.get('oddsChecks',{}).get(target_sport+'|'+day,{})
        at=check.get('attemptedAt') or check.get('checkedAt') or ''
        if check.get('status')=='deferred' and not check.get('attemptedAt'):at=''
        try:
            stamp=dt.datetime.fromisoformat(at.replace('Z','+00:00'))
            age=stamp.timestamp() if stamp.tzinfo is not None and stamp<=now else 0
        except (ValueError,TypeError,AttributeError,OverflowError):age=0
        # Alternate deadline and oldest-attempt ordering in existing hourly slots.
        # The shared fetch/cache/backoff limits remain unchanged.
        prefix=(-int(focus[day]>0),) if target_sport=='volleyball' else ()
        if now.astimezone(tz).hour%2==0:
            return prefix+(-int(weights[day]>0),-urgent[day],age,-weights[day],abs((dt.date.fromisoformat(day)-today).days),day)
        return prefix+(-int(weights[day]>0),age,-weights[day],abs((dt.date.fromisoformat(day)-today).days),day)
    # Reorder only the selected sport; other sports retain their exact order.
    ranked=iter(sorted((j for j in original if j[0]==target_sport),key=priority))
    return [next(ranked) if j[0]==target_sport else j for j in original]

def basketball_forward_priority(docs,today):
    """Keep a current-day priority lane while preparing tomorrow and day +2."""
    scores=collections.Counter()
    for offset,weight in ((0,3),(1,1),(2,1)):
        date=today+dt.timedelta(days=offset)
        for key,gap in basketball_today_priority(docs,date).items():
            scores[key]+=weight*gap
    return scores

def ordered_jobs(jobs,scores,state,volleyball_today=None,basketball_today=None,volleyball_forward=None,volleyball_tomorrow=None):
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
            forward=(volleyball_forward or {}) if sport=='volleyball' else {}
            tomorrow=(volleyball_tomorrow or {}) if sport=='volleyball' else {}
            job=min(lane,key=lambda j:(-today_scores.get(j[0],0),-tomorrow.get(j[0],0),-forward.get(j[0],0),-scores.get(j[0],0),age(j)));lane.remove(job);out.append(job)
            if lane:
                # Reserve the second volleyball slot for tomorrow when there
                # is exact outstanding demand. If today's selected table also
                # serves tomorrow, it is already counted once.
                candidates=[j for j in lane if tomorrow.get(j[0],0)>0]
                job=min(candidates,key=lambda j:(-tomorrow[j[0]],age(j))) if candidates else min(lane,key=age)
                lane.remove(job);out.append(job)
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
    """Schedule missing closed-season tables from already verified league scopes.
    This selects requests only: the existing source parser validates season data.
    """
    scores=collections.Counter()
    for (sport,day),(_,doc) in docs.items():
        if sport!='basketball' or not (today-dt.timedelta(days=2)).isoformat()<=day<=(today+dt.timedelta(days=2)).isoformat():continue
        for row in doc.get('matches',[]):
            if not isinstance(row,dict) or row.get('date')!=day or row.get('status') not in ('scheduled','live','completed') or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False or row.get('discipline')=='ebasketball':continue
            found=set()
            for ctx in row.get('sourceContexts') or []:
                if not isinstance(ctx,dict) or ctx.get('provider')!='Scores24' or ctx.get('tableEligible') is False:continue
                slug=ctx.get('leagueSlug');key=ctx.get('tableKey');ids=ctx.get('teamIds')
                if not isinstance(slug,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',slug) or key!='Scores24|basketball|'+slug or key in cache:continue
                if not isinstance(ids,list) or len(ids)!=2 or any(type(v) not in (str,int) or str(v).strip().lower() in ('','0','-1','-2','none','null','unknown','undefined') for v in ids) or str(ids[0])==str(ids[1]):continue
                table=tables.get(key)
                if not isinstance(table,dict) or table.get('sport')!='basketball' or table.get('provider')!='Scores24' or table.get('source')!='https://scores24.live/en/basketball/l-'+slug+'/standings':continue
                rows=table.get('rows')
                if not isinstance(rows,list):continue
                # Prioritize only teams already evidenced by this current table.
                known={str(t['teamId']) for t in rows if isinstance(t,dict) and t.get('teamId') and count(t.get('rank')) and t['rank']>0}
                found.update((key,str(v)) for v in ids if str(v) in known)
            for key,team in found:scores[key]+=3 if day==today.isoformat() else 1
    eligible=[]
    for key,weight in scores.items():
        last=checks.get(key,{})
        try:
            at=dt.datetime.fromisoformat(last.get('checkedAt','').replace('Z','+00:00'))
            if at.tzinfo is not None and (now-at).total_seconds()<21600:continue
        except (TypeError,ValueError,AttributeError):pass
        eligible.append((key,weight))
    return [key for key,_ in sorted(eligible,key=lambda item:(-item[1],item[0]))[:max(0,min(1,limit))]]

def volleyball_scores24_focus_prior_queue(docs,today,tables,cache,checks,now):
    """At most one missing prior-season table in the existing hourly budget."""
    from volleyball_daily_recovery_v411 import cached_native_rank_pair, native_previous_scores24, season_year_pair
    scores=collections.Counter()
    for offset in (0,1):
        day=(today+dt.timedelta(days=offset)).isoformat()
        item=docs.get(('volleyball',day))
        if not item:continue
        rows=item[1].get('matches',[])
        counts=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get('id'),str) or counts[row['id']]!=1 or row.get('date')!=day or row.get('status')!='scheduled':continue
            try:
                start=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
                if start.tzinfo is None or start<=now:continue
            except (KeyError,ValueError,TypeError,AttributeError):continue
            pair,_=cached_native_rank_pair(row,tables,now)
            if not pair:continue
            keys={c.get('tableKey') for c in row.get('sourceContexts',[]) if isinstance(c,dict) and c.get('provider')=='Scores24' and c.get('tableEligible') is not False and isinstance(c.get('tableKey'),str) and c['tableKey'].startswith('Scores24|volleyball|')}
            if len(keys)!=1:continue
            key=next(iter(keys))
            old=cache.get(key)
            if key in cache:
                # Retry only a recognizable same-season partial table. Unknown
                # or contradictory cache metadata requires separate review.
                if not isinstance(old,dict):continue
                current=season_year_pair(row.get('season'))
                if not current or season_year_pair(old.get('currentSeason'))!=current or season_year_pair(old.get('season'))!=tuple(v-1 for v in current):continue
                probe={**row,'standings':pair}
                missing=sum(v is None for v in native_previous_scores24(probe,cache,now))
                if not missing:continue
            else:missing=2
            scores[key]+=missing*(2 if offset==0 else 1)
    eligible=[]
    for key,weight in scores.items():
        try:
            at=dt.datetime.fromisoformat(checks.get(key,{}).get('checkedAt','').replace('Z','+00:00'))
            if at.tzinfo is not None and 0<=(now-at).total_seconds()<21600:continue
        except (ValueError,TypeError,AttributeError):pass
        eligible.append((key,weight))
    return [k for k,_ in sorted(eligible,key=lambda item:(-item[1],item[0]))[:1]]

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
