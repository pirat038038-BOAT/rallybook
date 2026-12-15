"""Bounded ESPN summary enrichment. Only match-bound, final, source-reported sections."""
import concurrent.futures,datetime as dt,gzip,json,pathlib,re,runpy,urllib.request
ROOT=pathlib.Path(__file__).resolve().parents[1]
CACHE=ROOT/'data/football-summary-cache.json.gz'
ARCHIVE=ROOT/'dist/sports-detail/football/history.json.gz'
LIMIT=8
def read(path,default):
    return json.loads(gzip.decompress(path.read_bytes())) if path.exists() else default
def timestamp(s):
    try:
        v=dt.datetime.fromisoformat(str(s).replace('Z','+00:00'))
        return v.timestamp() if v.tzinfo else None
    except ValueError:return None
def score(v):
    return int(str(v)) if re.fullmatch(r'[0-9]{1,4}',str(v)) else None
def binding(row):
    if row.get('provider')!='ESPN' or row.get('status')!='completed' or row.get('sourceConflicts') or row.get('winner') not in (1,2,'draw'):return None
    mid=str(row.get('id'));ids=[str(row.get(k)) for k in ('aId','bId')]
    if not re.fullmatch(r'espn-football-[1-9][0-9]*',mid) or any(not re.fullmatch(r'[1-9][0-9]*',i) for i in ids) or ids[0]==ids[1]:return None
    stamp=timestamp(row.get('start'));scores=row.get('score')
    if stamp is None or not isinstance(scores,list) or len(scores)!=2:return None
    scores=list(map(score,scores))
    if None in scores:return None
    return {'id':mid,'teamIds':ids,'start':row['start'],'score':scores}
def feed_for(row):
    keys=set(k.split('|')[1] for k in row.get('tableKeys',[]) or [] if isinstance(k,str) and re.fullmatch(r'ESPN\|soccer/[a-zA-Z0-9._-]+\|[0-9]{4}',k))
    return next(iter(keys)) if len(keys)==1 and 'soccer/all' not in keys else None
def select_jobs(rows,cache,now,limit=LIMIT):
    # Prioritize genuinely missing regulation halves on recent completed games.
    # Keep weekly retry cooldown and a bounded older-detail lane for fairness.
    from collections import Counter
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    jobs=[]
    for row in rows:
        if not isinstance(row,dict):continue
        bound=binding(row);feed=feed_for(row)
        if not bound or not feed or ids[bound['id']]!=1 or row.get('supplemental') or row.get('kickoffConfirmed') is False:continue
        start=timestamp(bound['start'])
        if start>=now.timestamp():continue
        mid=bound['id'];old=cache.get('entries',{}).get(mid,{})
        last=timestamp(cache.get('attempts',{}).get(mid,{}).get('at'))
        exact=old.get('binding')==bound and old.get('feed')==feed
        lineups=old.get('lineups') or []
        complete_details=exact and len(lineups)==2 and all(g.get('elevenConfirmed') for g in lineups) and any(p.get('matchStats') for g in lineups for p in g.get('players',[])) and len(team_stats_cells(old))==len(bound['teamIds'])*len(TEAM_STATS)
        # Use existing provenance-aware archive projection, not presence alone.
        metadata=row.get('matchMetadata') or {}
        candidate=enrich(row,{mid:old}) if exact else None
        def proven(h):
            if not isinstance(h,dict) or h.get('provider')!='ESPN' or h.get('eventId')!=mid.removeprefix('espn-football-') or h.get('teamIds')!=bound['teamIds'] or h.get('start')!=bound['start'] or h.get('homeAwayVerified') is not True:return False
            source=h.get('regulationHalvesSource',h.get('source'));at=timestamp(h.get('regulationHalvesCheckedAt',h.get('checkedAt')))
            return isinstance(source,str) and source.startswith(('https://www.espn.com/','https://site.api.espn.com/')) and at is not None and start<=at<=now.timestamp() and valid_halves(h.get('regulationHalves'),bound['score'])
        conflicted=bool(row.get('periodScoreConflict') or metadata.get('regulationHalvesConflict') or (exact and old.get('regulationHalvesConflict')))
        has_halves=not conflicted and (proven(metadata) or proven(candidate))
        if complete_details and (has_halves or conflicted):continue
        if last is not None and now.timestamp()-last<7*86400:continue
        # Do not repeatedly seek disputed halves. Such rows compete only
        # for other missing detail, subject to the same retry limit.
        priority=not conflicted and not has_halves and now.timestamp()-start<=7*86400
        jobs.append((row,feed,last or 0,priority,start))
    cap=max(0,min(LIMIT,limit))
    recent=sorted((j for j in jobs if j[3]),key=lambda j:(j[2],-j[4],j[0]['id']))
    other=sorted((j for j in jobs if not j[3]),key=lambda j:(j[2],-j[4],j[0]['id']))
    # Reserve up to two of eight slots for older/general detail when present.
    reserve=min(2,cap//4,len(other))
    chosen=recent[:cap-reserve]+other[:reserve]
    used={j[0]['id'] for j in chosen}
    remaining=sorted((j for j in jobs if j[0]['id'] not in used),key=lambda j:(not j[3],j[2],-j[4],j[0]['id']))
    chosen+=remaining[:cap-len(chosen)]
    return [j[:3] for j in chosen]
TEAM_STATS={'possessionPct':100,'totalShots':None,'shotsOnTarget':None,'wonCorners':None,'foulsCommitted':None,'yellowCards':None,'redCards':None,'offsides':None,'expectedGoals':None}
def parse_team_stats(doc,team_ids):
    # Only named fields in exact team-bound boxscore groups; absent != zero.
    groups=(doc.get('boxscore') or {}).get('teams')
    if not isinstance(groups,list):return {}
    result={}
    for tid in team_ids:
        found=[g for g in groups if isinstance(g,dict) and isinstance(g.get('team'),dict) and str(g['team'].get('id'))==tid]
        if len(found)!=1 or not isinstance(found[0].get('statistics'),list):continue
        values={}
        for item in found[0]['statistics']:
            if not isinstance(item,dict) or item.get('name') not in TEAM_STATS:continue
            k=item['name'];raw=item.get('value',item.get('displayValue'))
            t=str(raw).strip()
            if k=='possessionPct':t=t.removesuffix('%')
            if k in ('possessionPct','expectedGoals'):
                v=float(t) if re.fullmatch(r'[0-9]{1,6}(?:\.[0-9]{1,6})?',t) else None
                if v is not None and TEAM_STATS[k] is not None and v>TEAM_STATS[k]:v=None
            else:v=int(t) if re.fullmatch(r'[0-9]{1,6}',t) else None
            values.setdefault(k,[]).append(v)
        valid={k:vs[0] for k,vs in values.items() if None not in vs and len(set(vs))==1}
        if valid.get('shotsOnTarget',0)>valid.get('totalShots',float('inf')):valid.pop('shotsOnTarget',None);valid.pop('totalShots',None)
        if valid:result[tid]=valid
    return result
def valid_halves(h,final):
    if not isinstance(h,dict) or h.get('basis')!='ESPN explicit period IDs, regulation final' or h.get('periods')!=[1,2]:return False
    sides=h.get('scores')
    return isinstance(sides,list) and len(sides)==2 and all(isinstance(p,list) and len(p)==2 and all(type(v) is int and 0<=v<=100 for v in p) for p in sides) and [sum(p) for p in sides]==final

def regulation_halves(competition):
    status=(competition.get('status') or {}).get('type') or {}
    if status.get('completed') is not True or status.get('name')!='STATUS_FULL_TIME':return None
    teams=competition.get('competitors') or []
    result=[];final=[]
    for side in ('home','away'):
        found=[t for t in teams if isinstance(t,dict) and t.get('homeAway')==side]
        if len(found)!=1:return None
        team=found[0];raw=team.get('linescores')
        if not isinstance(raw,list) or len(raw)!=2:return None
        values={}
        for item in raw:
            if not isinstance(item,dict):return None
            period=score(item.get('period'));value=score(item.get('value',item.get('displayValue')))
            if period not in (1,2) or period in values or value is None:return None
            if 'displayValue' in item and score(item['displayValue'])!=value:return None
            values[period]=value
        result.append([values[1],values[2]]);final.append(score(team.get('score')))
    h={'basis':'ESPN explicit period IDs, regulation final','periods':[1,2],'scores':result}
    return h if valid_halves(h,final) else None

def normalize_summary(doc,row,feed,url,checked,parse_lineups):
    bound=binding(row)
    if not bound or feed!=feed_for(row):raise ValueError('Unverified archive identity')
    header=doc.get('header') or {}
    comps=header.get('competitions') or []
    if str(header.get('id'))!=bound['id'].removeprefix('espn-football-') or len(comps)!=1:raise ValueError('Summary event mismatch')
    c=comps[0];stamp=timestamp(c.get('date'))
    if stamp is None or stamp!=timestamp(bound['start']) or (c.get('status') or {}).get('type',{}).get('completed') is not True:raise ValueError('Summary time or final status mismatch')
    sides={}
    for team in c.get('competitors',[]):
        side=team.get('homeAway')
        if side not in ('home','away') or side in sides:raise ValueError('Ambiguous summary participants')
        tid=str((team.get('team') or {}).get('id') or team.get('id'))
        sides[side]=(tid,score(team.get('score')))
    if [sides.get('home'),sides.get('away')]!=list(zip(bound['teamIds'],bound['score'])):raise ValueError('Summary teams or score mismatch')
    lineups=parse_lineups(doc,c,bound['teamIds'])
    team_stats=parse_team_stats(doc,bound['teamIds'])
    halves=regulation_halves(c) if not row.get('periodScoreConflict') else None
    if not lineups and not team_stats and not halves:raise ValueError('No validated match lineups, team statistics or regulation halves')
    return {'binding':bound,'feed':feed,'lineups':lineups or [],'teamStats':team_stats,'regulationHalves':halves,'source':url,'checkedAt':checked}
def enrich(row,entries):
    bound=binding(row)
    if not bound:return None
    item=entries.get(bound['id'])
    if not item or item.get('binding')!=bound:return None
    halves=item.get('regulationHalves')
    half_source=item.get('regulationHalvesSource',item.get('source'))
    half_checked=item.get('regulationHalvesCheckedAt',item.get('checkedAt'))
    half_ok=not row.get('periodScoreConflict') and valid_halves(halves,bound['score']) and item.get('feed')==feed_for(row) and isinstance(half_source,str) and half_source=='https://site.api.espn.com/apis/site/v2/sports/'+str(item.get('feed'))+'/summary?event='+bound['id'].removeprefix('espn-football-') and timestamp(half_checked) is not None
    if not (item.get('lineups') or item.get('teamStats') or half_ok or item.get('regulationHalvesConflict')):return None
    # Preserve separate source timestamps; never modify score, kickoff or odds.
    m=row.get('matchMetadata') or {}
    if m and (m.get('eventId')!=bound['id'].removeprefix('espn-football-') or m.get('teamIds')!=bound['teamIds'] or m.get('start')!=bound['start']):return None
    out={**m,'provider':'ESPN','eventId':bound['id'].removeprefix('espn-football-'),'teamIds':bound['teamIds'],'start':bound['start'],'homeAwayVerified':True,'checkedAt':m.get('checkedAt') or item['checkedAt']}
    if item.get('lineups'):out.update(lineups=item['lineups'],lineupSource=item.get('lineupSource',item['source']),lineupCheckedAt=item.get('lineupCheckedAt',item['checkedAt']))
    if item.get('teamStats'):out.update(teamStats=item['teamStats'],teamStatsSource=item.get('teamStatsSource',item['source']),teamStatsCheckedAt=item.get('teamStatsCheckedAt',item['checkedAt']))
    # A malformed or unproven native period score must not mask a verified
    # cached summary. Contradictory valid observations must not be published.
    native=m.get('regulationHalves')
    native_source=m.get('regulationHalvesSource',m.get('source'))
    native_at=timestamp(m.get('regulationHalvesCheckedAt',m.get('checkedAt')))
    kickoff=timestamp(bound['start'])
    now=dt.datetime.now(dt.timezone.utc).timestamp()
    native_ok=valid_halves(native,bound['score']) and isinstance(native_source,str) and native_source.startswith(('https://www.espn.com/','https://site.api.espn.com/')) and native_at is not None and kickoff<=native_at<=now
    cached_at=timestamp(half_checked)
    half_ok=half_ok and cached_at is not None and kickoff<=cached_at<=now
    if row.get('periodScoreConflict') or m.get('regulationHalvesConflict') or item.get('regulationHalvesConflict') or (native_ok and half_ok and native!=halves):
        out['regulationHalvesConflict']=True
        for k in ('regulationHalves','regulationHalvesSource','regulationHalvesCheckedAt'):out.pop(k,None)
    elif half_ok and not native_ok:
        out.update(regulationHalves=halves,regulationHalvesSource=half_source,regulationHalvesCheckedAt=half_checked)
    elif not native_ok:
        for k in ('regulationHalves','regulationHalvesSource','regulationHalvesCheckedAt'):out.pop(k,None)
    return out
def team_stats_cells(item):
    """Validate observed team fields without filling absent cells."""
    ids=(item.get('binding') or {}).get('teamIds') or []
    groups=item.get('teamStats')
    if len(ids)!=2 or len(set(ids))!=2 or not isinstance(groups,dict):return {}
    cells={}
    for tid in ids:
        g=groups.get(tid)
        if not isinstance(g,dict):continue
        for k,v in g.items():
            if k not in TEAM_STATS or type(v) not in (int,float) or not 0<=v<=1000000:continue
            if k=='possessionPct' and v>100:continue
            if k not in ('possessionPct','expectedGoals') and type(v) is not int:continue
            cells[(tid,k)]=v
        if cells.get((tid,'shotsOnTarget'),0)>cells.get((tid,'totalShots'),float('inf')):
            cells.pop((tid,'shotsOnTarget'),None);cells.pop((tid,'totalShots'),None)
    return cells

def retain_team_snapshot(old,new):
    """Keep the last complete compatible snapshot; never relabel old cells as fresh."""
    a,b=team_stats_cells(old),team_stats_cells(new)
    if not a:return new
    if a.keys()<=b.keys() and all(b[k]==v for k,v in a.items()):return new
    # A partial/conflicting retry is not authority to replace known values.
    # Keep old section timestamp and report the retry separately.
    out=dict(new)
    out['teamStats']=old['teamStats']
    out['teamStatsSource']=old.get('teamStatsSource',old.get('source'))
    out['teamStatsCheckedAt']=old.get('teamStatsCheckedAt',old.get('checkedAt'))
    out['teamStatsRetryReview']={'checkedAt':new.get('teamStatsCheckedAt',new.get('checkedAt')),
        'missingRetainedCells':len(a.keys()-b.keys()),'conflictingCells':sum(k in b and b[k]!=v for k,v in a.items()),
        'additionalCellsDeferred':len(b.keys()-a.keys())}
    return out

def retain_sections(old,new):
    # A partial retry cannot erase a previously validated section of the same match.
    if not old or old.get('binding')!=new.get('binding') or old.get('feed')!=new.get('feed'):return new
    result=retain_team_snapshot(old,new)
    for section,prefix in [('lineups','lineup'),('teamStats','teamStats'),('regulationHalves','regulationHalves')]:
        if not new.get(section) and old.get(section):
            result[section]=old[section]
            result[prefix+'Source']=old.get(prefix+'Source',old['source'])
            result[prefix+'CheckedAt']=old.get(prefix+'CheckedAt',old['checkedAt'])
    if old.get('regulationHalvesConflict') or new.get('regulationHalvesConflict') or (valid_halves(old.get('regulationHalves'),new['binding']['score']) and valid_halves(new.get('regulationHalves'),new['binding']['score']) and old['regulationHalves']!=new['regulationHalves']):
        result['regulationHalvesConflict']=True
        for k in ('regulationHalves','regulationHalvesSource','regulationHalvesCheckedAt'):result.pop(k,None)
    return result
def refresh():
    parser=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'))['football_match_lineups']
    cache=read(CACHE,{'entries':{},'attempts':{}})
    now=dt.datetime.now(dt.timezone.utc);jobs=select_jobs(read(ARCHIVE,{'matches':[]})['matches'],cache,now)
    def fetch(job):
        row,feed,_=job;mid=row['id'];url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/summary?event='+mid.removeprefix('espn-football-')
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Rallybook/1.0'}),timeout=9) as response:doc=json.load(response)
            return mid,normalize_summary(doc,row,feed,url,now.isoformat(),parser),'ok'
        except Exception as e:return mid,None,type(e).__name__+': '+str(e)[:180]
    ok=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for mid,item,status in pool.map(fetch,jobs):
            cache['attempts'][mid]={'at':now.isoformat(),'status':status}
            if item:cache['entries'][mid]=retain_sections(cache['entries'].get(mid),item);ok+=1
    CACHE.parent.mkdir(parents=True,exist_ok=True);tmp=CACHE.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(json.dumps(cache,ensure_ascii=False,separators=(',',':')).encode(),mtime=0));tmp.replace(CACHE)
    print(json.dumps({'attempted':len(jobs),'validated':ok,'retained':len(cache['entries'])}),flush=True)
if __name__=='__main__':refresh()
