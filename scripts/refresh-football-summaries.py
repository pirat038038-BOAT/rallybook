"""Bounded ESPN summary enrichment. Only match-bound, final, source-reported lineups."""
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
    jobs={}
    for row in rows:
        bound=binding(row);feed=feed_for(row)
        if not bound or not feed:continue
        mid=bound['id'];old=cache.get('entries',{}).get(mid,{})
        last=timestamp(cache.get('attempts',{}).get(mid,{}).get('at'))
        # Retry failed or partial observations no more than once per week.
        if old.get('binding')==bound and old.get('feed')==feed and old.get('lineups') and all(g.get('elevenConfirmed') for g in old['lineups']) and len(old['lineups'])==2 and any(p.get('matchStats') for g in old['lineups'] for p in g['players']) and all(old.get('teamStats',{}).get(t) for t in bound['teamIds']) and (old.get('regulationHalves') or (row.get('matchMetadata') or {}).get('regulationHalves')):continue
        if last is not None and now.timestamp()-last<7*86400:continue
        jobs[mid]=(row,feed,last or 0)
    return sorted(jobs.values(),key=lambda x:(x[2],-timestamp(x[0]['start']),x[0]['id']))[:max(0,min(LIMIT,limit))]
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
def regulation_halves(competition):
    # Explicit regulation period IDs and exact final reconciliation only.
    status=(competition.get('status') or {}).get('type') or {}
    if status.get('completed') is not True or status.get('name')!='STATUS_FULL_TIME':return None
    teams=competition.get('competitors') or []
    result=[]
    for side in ('home','away'):
        found=[t for t in teams if t.get('homeAway')==side]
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
        if sum(values.values())!=score(team.get('score')):return None
        result.append([values[1],values[2]])
    return {'basis':'ESPN explicit period IDs, regulation final','periods':[1,2],'scores':result}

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
    halves=regulation_halves(c)
    if not lineups and not team_stats and not halves:raise ValueError('No validated match lineups, team statistics or regulation halves')
    return {'binding':bound,'feed':feed,'lineups':lineups or [],'teamStats':team_stats,'regulationHalves':halves,'source':url,'checkedAt':checked}
def enrich(row,entries):
    bound=binding(row)
    if not bound:return None
    item=entries.get(bound['id'])
    if not item or item.get('binding')!=bound or not (item.get('lineups') or item.get('teamStats') or item.get('regulationHalves')):return None
    # Preserve separate source timestamps; never modify score, kickoff or odds.
    m=row.get('matchMetadata') or {}
    if m and (m.get('eventId')!=bound['id'].removeprefix('espn-football-') or m.get('teamIds')!=bound['teamIds'] or m.get('start')!=bound['start']):return None
    out={**m,'provider':'ESPN','eventId':bound['id'].removeprefix('espn-football-'),'teamIds':bound['teamIds'],'start':bound['start'],'homeAwayVerified':True,'checkedAt':m.get('checkedAt') or item['checkedAt']}
    if item.get('lineups'):out.update(lineups=item['lineups'],lineupSource=item.get('lineupSource',item['source']),lineupCheckedAt=item.get('lineupCheckedAt',item['checkedAt']))
    if item.get('teamStats'):out.update(teamStats=item['teamStats'],teamStatsSource=item.get('teamStatsSource',item['source']),teamStatsCheckedAt=item.get('teamStatsCheckedAt',item['checkedAt']))
    if item.get('regulationHalves') and not m.get('regulationHalves'):
        out.update(regulationHalves=item['regulationHalves'],regulationHalvesSource=item.get('regulationHalvesSource',item['source']),regulationHalvesCheckedAt=item.get('regulationHalvesCheckedAt',item['checkedAt']))
    return out
def retain_sections(old,new):
    # A partial retry cannot erase a previously validated section of the same match.
    if not old or old.get('binding')!=new.get('binding') or old.get('feed')!=new.get('feed'):return new
    result=dict(new)
    for section,prefix in [('lineups','lineup'),('teamStats','teamStats'),('regulationHalves','regulationHalves')]:
        if not new.get(section) and old.get(section):
            result[section]=old[section]
            result[prefix+'Source']=old.get(prefix+'Source',old['source'])
            result[prefix+'CheckedAt']=old.get(prefix+'CheckedAt',old['checkedAt'])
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
