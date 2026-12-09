"""Bounded Football-Data.org free-tier standings fallback.
Only selected league tables; never import odds, images, or historic results.
Publication requires confirmation that FOOTBALLDATA is the registered token
for this application/domain and the subscription is active.
"""
import collections,datetime as dt,gzip,json,os,pathlib,runpy,unicodedata,urllib.request,urllib.error
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
LIFECYCLE=runpy.run_path(str(ROOT/'scripts/api-lifecycle.py'))
OUT=ROOT/'dist/football-data-standings.json'
STATE=ROOT/'data/football-data-recovery-health.json'
MATCHES=ROOT/'dist/football-data-matches.json'
MATCH_URL='https://api.football-data.org/v4/matches'
TZ=ZoneInfo('Asia/Bangkok')
BASE='https://api.football-data.org/v4/competitions/'
FEEDS={'soccer/eng.1':'PL','soccer/eng.2':'ELC','soccer/esp.1':'PD','soccer/ger.1':'BL1','soccer/ita.1':'SA','soccer/fra.1':'FL1','soccer/ned.1':'DED','soccer/por.1':'PPL','soccer/bra.1':'BSA'}
CREDIT='Football data provided by the Football-Data.org API'
MATCH_CODES=set(FEEDS.values())|{'CL','WC','EC'}
def read(path,default):
    if not path.exists():return default
    raw=path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix=='.gz' else raw)
def save(path,doc):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,separators=(',',':'))+'\n');tmp.replace(path)
def integer(v,minimum=0,maximum=10000):
    return type(v) is int and minimum<=v<=maximum
def identity(v):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(v or '')).casefold() if c.isalnum() and not unicodedata.combining(c))
def source_contexts(row):
    contexts=row.get('sourceContexts')
    return [c for c in contexts if isinstance(c,dict)] if isinstance(contexts,list) else []
def target(row):
    if row.get('kickoffConfirmed') is False:return None
    if row.get('status') not in ('scheduled','live') or row.get('gender')=='women' or row.get('gender')=='mixed' or row.get('sourceConflicts') or row.get('supplemental'):return None
    keys=set()
    for c in source_contexts(row):
        feed=c.get('feed');year=c.get('seasonYear');ids=c.get('teamIds')
        if c.get('provider')=='ESPN' and feed in FEEDS and integer(year,1900,2100) and c.get('tableEligible') is not False and c.get('tableKey')==f'ESPN|{feed}|{year}' and isinstance(ids,list) and len(ids)==2 and all(isinstance(v,str) and v.strip() and v not in ('0','-1','-2') for v in ids) and ids[0]!=ids[1]:keys.add((feed,year))
    return next(iter(keys)) if len(keys)==1 else None
def exclusion_reason(row):
    if row.get('sourceConflicts'):return 'sourceConflict'
    if row.get('kickoffConfirmed') is False:return 'pendingKickoff'
    if row.get('supplemental'):return 'supplemental'
    if row.get('gender') in ('women','mixed'):return 'genderOutsideScope'
    if not any(c.get('provider')=='ESPN' and c.get('feed') in FEEDS for c in source_contexts(row)):return 'noSupportedLeagueContext'
    return 'unverifiedOrAmbiguousLeagueContext'
def missing(row):
    result=0
    for side in range(2):
        sides=row.get('standings') or []
        r=(sides[side] if side<len(sides) else None) or {}
        overall=(r.get('views') or {}).get('overall') or {}
        rank=r.get('rank')
        result+=not (type(rank) in (int,float) and 0<rank<10000 and int(rank)==rank)
        for v in (r.get('points'),*(overall.get(k,r.get(k)) for k in ('wins','draws','losses'))):
            result+=not (type(v) in (int,float) and 0<=v<10000 and int(v)==v)
    return result
def normalize(doc,feed,year,stamp):
    if not isinstance(doc,dict) or feed not in FEEDS:return None
    c=doc.get('competition') or {};s=doc.get('season') or {}
    if c.get('code')!=FEEDS[feed] or c.get('type')!='LEAGUE':return None
    try:
        start=dt.date.fromisoformat(s['startDate']);end=dt.date.fromisoformat(s['endDate'])
    except (KeyError,TypeError,ValueError):return None
    if start.year!=year or not 0<(end-start).days<=550:return None
    tables=[x for x in doc.get('standings',[]) if isinstance(x,dict) and x.get('type')=='TOTAL' and x.get('stage')=='REGULAR_SEASON' and x.get('group') in (None,'')]
    if len(tables)!=1:return None
    entries=tables[0].get('table')
    if not isinstance(entries,list) or not 8<=len(entries)<=30:return None
    rows=[];ids=set();ranks=set()
    for entry in entries:
        if not isinstance(entry,dict):return None
        team=entry.get('team') or {};tid=team.get('id');rank=entry.get('position')
        if not integer(tid,1,1000000000) or tid in ids or not integer(rank,1,len(entries)) or rank in ranks:return None
        names=[v for v in (team.get('name'),team.get('shortName')) if isinstance(v,str) and identity(v)]
        vals={k:entry.get(src) for k,src in [('played','playedGames'),('wins','won'),('draws','draw'),('losses','lost'),('points','points')]}
        if not names or not all(integer(v) for v in vals.values()) or vals['played']!=sum(vals[k] for k in ('wins','draws','losses')):return None
        ids.add(tid);ranks.add(rank);rows.append({'teamId':tid,'aliases':names,'rank':rank,**vals})
    return {'feed':feed,'seasonYear':year,'start':start.isoformat(),'end':end.isoformat(),'source':BASE+FEEDS[feed]+'/standings?season='+str(year),'checkedAt':stamp,'rows':rows}
def age(v,now):
    try:
        t=dt.datetime.fromisoformat(v)
        return (now-t).total_seconds() if t.tzinfo else None
    except (ValueError,TypeError):return None
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def fixture_round(m):
    # Only explicit competition stage and matchday; never infer from date or rank.
    stage=m.get('stage')
    rounds={'ROUND_OF_32':'Round of 32','LAST_16':'Round of 16','QUARTER_FINALS':'Quarter-finals','SEMI_FINALS':'Semi-finals','FINAL':'Final','THIRD_PLACE':'Third-place play-off'}
    if isinstance(stage,str) and stage in rounds:return rounds[stage]
    prefix={'REGULAR_SEASON':'Matchweek','LEAGUE_STAGE':'League stage matchday','GROUP_STAGE':'Group stage matchday'}.get(stage) if isinstance(stage,str) else None
    matchday=m.get('matchday')
    return f'{prefix} {matchday}' if prefix and integer(matchday,1,100) else None

def regulation_halves(m,final,checked,kickoff):
    # Football-Data.org explicitly distinguishes regulation from extra time.
    # No half inference for awarded or penalty-decided matches.
    if m.get('status')!='FINISHED' or not all(integer(x,0,100) for x in final):return None
    s=m.get('score')
    if not isinstance(s,dict) or s.get('duration')!='REGULAR':return None
    ht=s.get('halfTime')
    if not isinstance(ht,dict):return None
    first=[ht.get('home'),ht.get('away')]
    if not all(integer(x,0,100) for x in first) or any(a>b for a,b in zip(first,final)):return None
    elapsed=age(checked,kickoff)
    if elapsed is None or elapsed>0:return None
    return {'firstHalf':first,'secondHalf':[b-a for a,b in zip(first,final)],'final':final,'basis':'Football-Data.org explicit halfTime and REGULAR fullTime','checkedAt':checked}

def normalize_matches(payload,today,stamp):
    if not isinstance(payload,dict) or not isinstance(payload.get('matches'),list):return None
    rows=[];seen=set();ids=collections.Counter(m.get('id') for m in payload['matches'] if isinstance(m,dict) and type(m.get('id')) is int)
    for m in payload['matches']:
        if not isinstance(m,dict):continue
        c=m.get('competition') or {};code=c.get('code')
        if code not in MATCH_CODES or not isinstance(c.get('name'),str):continue
        mid=m.get('id')
        try:
            kick=dt.datetime.fromisoformat(m['utcDate'].replace('Z','+00:00'))
            if not kick.tzinfo:continue
            local=kick.astimezone(TZ)
        except (KeyError,ValueError,TypeError,AttributeError):continue
        if not integer(mid,1,1000000000) or ids[mid]!=1 or mid in seen or not today-dt.timedelta(days=1)<=local.date()<=today+dt.timedelta(days=2):continue
        home=m.get('homeTeam') or {};away=m.get('awayTeam') or {}
        if not all(integer(t.get('id'),1,1000000000) and isinstance(t.get('name'),str) and identity(t['name']) for t in (home,away)) or home['id']==away['id']:continue
        status=m.get('status')
        if status not in ('SCHEDULED','TIMED','IN_PLAY','PAUSED','FINISHED','POSTPONED','SUSPENDED','CANCELLED','AWARDED'):continue
        score=(m.get('score') or {}).get('fullTime') or {}
        pair=[score.get('home'),score.get('away')] if status=='FINISHED' else [None,None]
        if not all(integer(x,0,100) for x in pair):pair=[None,None]
        seen.add(mid)
        halves=regulation_halves(m,pair,stamp,kick)
        rows.append({'sourceMatchId':mid,'date':local.date().isoformat(),'time':local.strftime('%H:%M'),'start':kick.isoformat(),'competition':c['name'],'competitionCode':code,'round':fixture_round(m),'a':home['name'],'b':away['name'],'status':status,'score':pair,'regulationHalves':halves,'source':'https://www.football-data.org/','checkedAt':stamp})
    return rows

def refresh_match_feed(token,state,now,today):
    # One independent list request/hour covers the four Bangkok dates; API
    # dateTo is exclusive and the UTC window begins one calendar day earlier.
    prior=state.get('matchFeed',{});a=age(prior.get('attemptedAt'),now)
    global_age=age(state.get('attemptedAt'),now)
    if global_age is not None and 0<=global_age<state.get('cooldownSeconds',3600) and state.get('cooldownSeconds',3600)>3600:return
    if a is not None and 0<=a<max(3600,prior.get('cooldownSeconds',3600)):return
    start=(today-dt.timedelta(days=2)).isoformat();end=(today+dt.timedelta(days=3)).isoformat()
    url=MATCH_URL+'?dateFrom='+start+'&dateTo='+end
    if not LIFECYCLE['request_allowed']('football_data',os.environ,dt.datetime.now(dt.timezone.utc)):return
    attempt={'attemptedAt':now.isoformat(),'status':'reserved','cooldownSeconds':3600}
    state['matchFeed']=attempt;save(STATE,state)
    try:
        req=urllib.request.Request(url,headers={'X-Auth-Token':token,'Accept':'application/json','User-Agent':'Rallybook/1.0'})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=12) as response:raw=response.read(2000001)
        if len(raw)>2000000:raise ValueError('oversize')
        stamp=dt.datetime.now(dt.timezone.utc).isoformat()
        rows=normalize_matches(json.loads(raw),today,stamp)
        if rows is None:raise ValueError('invalid fixture list')
        save(MATCHES,{'provider':'Football-Data.org','enabled':True,'checkedAt':stamp,'dateFrom':(today-dt.timedelta(days=1)).isoformat(),'dateTo':(today+dt.timedelta(days=2)).isoformat(),'matches':rows,'attribution':CREDIT})
        attempt.update(status='ok',matches=len(rows))
    except urllib.error.HTTPError as e:
        attempt.update(status='http_error',httpStatus=e.code,cooldownSeconds=86400)
        if e.code in (401,403,429):
            retry=e.headers.get('Retry-After','')
            wait=max(86400,int(retry)) if retry.isdigit() else 86400
            attempt['cooldownSeconds']=wait
    except (OSError,ValueError,TypeError,KeyError):
        attempt.update(status='invalid_or_unavailable',cooldownSeconds=86400)
    save(STATE,state)

def inspect_targets(docs):
    scores=collections.Counter();summary=collections.Counter()
    for doc in docs:
        for row in doc.get('matches',[]):
            summary['fixtures']+=1
            if row.get('status') not in ('scheduled','live'):continue
            summary['activeFixtures']+=1
            t=target(row)
            gap=missing(row)
            if not t:
                summary['ineligibleFixtures']+=1
                if gap:
                    summary['ineligibleFixturesWithGaps']+=1
                    summary['ineligibleMissingFields']+=gap
                    summary['excludedGap_'+exclusion_reason(row)]+=1
                continue
            summary['eligibleFixtures']+=1
            if gap:
                summary['fixturesWithGaps']+=1
                scores[t]+=gap
            else:summary['eligibleFixturesComplete']+=1
    return scores,dict(summary)

def league_gap_report(docs):
    """Group observed active fixtures without equating unrelated league names."""
    groups={}
    for doc in docs:
        for row in doc.get('matches',[]):
            if row.get('status') not in ('scheduled','live'):continue
            labels=tuple(str(row.get(k) or 'unknown') for k in ('provider','country','competition','gender'))
            item=groups.setdefault(labels,{'activeFixtures':0,'fixturesWithGaps':0,'missingFields':0,'eligibleFixtures':0,'eligibleMissingFields':0,'excludedGapReasons':{}})
            gap=missing(row)
            item['activeFixtures']+=1
            item['fixturesWithGaps']+=bool(gap)
            item['missingFields']+=gap
            if target(row):
                item['eligibleFixtures']+=1
                item['eligibleMissingFields']+=gap
            elif gap:
                reason=exclusion_reason(row)
                item['excludedGapReasons'][reason]=item['excludedGapReasons'].get(reason,0)+1
    rows=[]
    for key,item in groups.items():
        total=item['activeFixtures']*10
        rows.append(dict(zip(('provider','country','competition','gender'),key),**item,fieldCoveragePct=round(100*(total-item['missingFields'])/total,2)))
    return sorted(rows,key=lambda x:(-x['missingFields'],x['provider'],x['country'],x['competition'],x['gender']))

def main():
    now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(TZ).date()
    token=os.environ.get('FOOTBALLDATA','').strip()
    state=read(STATE,{})
    def report(status,**extra):
        state['latestCheck']={'checkedAt':now.isoformat(),'status':status,**extra};save(STATE,state)
    if os.environ.get('FOOTBALLDATA_PUBLICATION_APPROVED')!='yes' or not token:
        # Overwrite any prior public cache when disabled; do not keep serving it.
        if OUT.exists():save(OUT,{'provider':'Football-Data.org','enabled':False,'tables':{}})
        if MATCHES.exists():save(MATCHES,{'provider':'Football-Data.org','enabled':False,'matches':[]})
        report('disabled',keyPresent=bool(token),publicationApproved=os.environ.get('FOOTBALLDATA_PUBLICATION_APPROVED')=='yes')
        print('Football-Data.org disabled: key or publication confirmation missing');return
    if not token.isascii() or any(c.isspace() for c in token):report('invalid_token_format');print('Football-Data.org token format invalid');return
    if not LIFECYCLE['request_allowed']('football_data',os.environ,dt.datetime.now(dt.timezone.utc)):
        report('lifecycle_policy');return
    refresh_match_feed(token,state,now,today)
    match_check=state.get('matchFeed',{})
    match_age=age(match_check.get('attemptedAt'),now)
    if match_check.get('httpStatus') in (401,403,429) and match_age is not None and 0<=match_age<match_check.get('cooldownSeconds',86400):
        report('match_feed_access_cooldown');return
    cache=read(OUT,{'tables':{}})
    cache={'provider':'Football-Data.org','enabled':True,'attribution':CREDIT,'tables':{k:v for k,v in cache.get('tables',{}).items() if (a:=age(v.get('checkedAt'),now)) is not None and 0<=a<=86400}}
    docs=[read(ROOT/'dist/sports-daily/football'/((today+dt.timedelta(days=offset)).isoformat()+'.json.gz'),{}) for offset in range(3)]
    scores,summary=inspect_targets(docs)
    summary['rawTargetMissingFields']=sum(scores.values())
    summary['retainedFirstRouting']={'status':'publication_or_lifecycle_gate','removedMissingFields':0,'affectedFixtures':0}
    # Same permission and lifecycle rules as the approved source projection.
    # The board was generated by an earlier run, so only fresh bound evidence
    # is used. If unavailable or malformed, leave the original demand intact.
    if (os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REF')=='refs/heads/main'
            and os.environ.get('SPORTAPI_AI_PRIVATE_COLLECTION_ENABLED')=='yes'
            and os.environ.get('SPORTAPI_AI_PUBLICATION_APPROVED')=='yes'
            and os.environ.get('SPORTAPI_AI_FREE_KEY','').startswith('sk_live_')
            and LIFECYCLE['request_allowed']('sportapi_ai',os.environ,now)):
        try:
            routing=runpy.run_path(str(ROOT/'scripts/football-v1095-fallback-routing.py'))
            board=read(ROOT/'dist/sportapi-ai-football-board.json',{})
            scores,summary['retainedFirstRouting']=routing['route'](docs,board,now,scores,target,missing)
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            summary['retainedFirstRouting']={'status':'invalid_retained_evidence','removedMissingFields':0,'affectedFixtures':0}
    summary['targetLeagues']=len(scores)
    summary['targetMissingFields']=sum(scores.values())
    summary['bySourceLeague']=league_gap_report(docs)
    if not scores:report('no_eligible_gaps',**summary);save(OUT,cache);return
    last=age(state.get('attemptedAt'),now)
    if last is not None and 0<=last<max(3600,state.get('cooldownSeconds',3600)):report('global_cooldown',**summary);save(OUT,cache);return
    checks=state.setdefault('checks',{})
    choices=[]
    for (feed,year),gap in scores.items():
        key=f'{feed}|{year}';prior=checks.get(key,{})
        a=age(prior.get('attemptedAt'),now)
        if a is not None and 0<=a<max(14400,prior.get('cooldownSeconds',14400)):continue
        choices.append((prior.get('attemptedAt',''),-gap,key,feed,year))
    if not choices:report('league_cooldown',**summary);save(OUT,cache);return
    _,_,key,feed,year=min(choices)
    url=BASE+FEEDS[feed]+'/standings?season='+str(year)
    if not LIFECYCLE['request_allowed']('football_data',os.environ,dt.datetime.now(dt.timezone.utc)):
        report('lifecycle_policy',**summary);return
    attempt={'attemptedAt':now.isoformat(),'status':'reserved','cooldownSeconds':14400,'source':url}
    state.update(attemptedAt=now.isoformat(),cooldownSeconds=3600);checks[key]=attempt;save(STATE,state)
    try:
        request=urllib.request.Request(url,headers={'X-Auth-Token':token,'Accept':'application/json','User-Agent':'Rallybook/1.0'})
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=12) as response:raw=response.read(1000001)
        if len(raw)>1000000:raise ValueError('oversize')
        table=normalize(json.loads(raw),feed,year,dt.datetime.now(dt.timezone.utc).isoformat())
        if not table:raise ValueError('invalid table or season')
        cache['tables'][key]=table;attempt.update(status='ok',teams=len(table['rows']))
    except urllib.error.HTTPError as e:
        attempt.update(status='http_error',httpStatus=e.code,cooldownSeconds=86400)
        if e.code in (401,403,429):
            wait=86400
            retry=e.headers.get('Retry-After','')
            if retry.isdigit():wait=max(wait,int(retry))
            state['cooldownSeconds']=wait
    except (OSError,ValueError,TypeError,KeyError):
        attempt.update(status='invalid_or_unavailable',cooldownSeconds=86400)
    report(attempt['status'],tableKey=key,**summary);save(OUT,cache)
    print('Football-Data.org recovery',key,attempt['status'],flush=True)
if __name__=='__main__':main()
