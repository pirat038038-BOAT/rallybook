"""Recover historical football results from exact ESPN native season boards.
Read-only canonical inputs; bounded source requests; candidate artifact only.
"""
import argparse,collections,datetime as dt,gzip,hashlib,json,pathlib,re,runpy,time,urllib.request,urllib.error,urllib.parse
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
KEY=re.compile(r'ESPN\|(soccer/(?!all\|)[a-z0-9._-]+)\|(\d{4})')
TEAM=re.compile(r'ESPN\|football\|[^|]*\|\|([1-9]\d*)')
SCHED=runpy.run_path(str(ROOT/'scripts/football-recovery-scheduler.py'))
MAX_REQUESTS=12
MAX_BYTES=8*1024*1024
DAYS=14

def instant(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError):return None

def native_id(v):return re.fullmatch(r'[1-9]\d*',str(v)) is not None
def team_key(k,i):return isinstance(k,str) and bool(TEAM.fullmatch(k)) and k.rsplit('|',1)[-1]==str(i)
def integer(v):return int(v) if type(v) is int and v>=0 or isinstance(v,str) and re.fullmatch(r'\d{1,8}',v) else None
def score(r):
    s=r.get('score')
    if not isinstance(s,list) or len(s)!=2:return None
    a,b=map(integer,s)
    if a is None or b is None or max(a,b)>99:return None
    return (a,b) if r.get('winner')==('draw' if a==b else 1 if a>b else 2) else None

def source_ok(r):
    return isinstance(r.get('id'),str) and bool(re.fullmatch(r'espn-football-[1-9]\d*',r['id'])) and isinstance(r.get('source'),str) and bool(re.fullmatch(r'https://www\.espn\.com/soccer/match/_/gameId/'+r['id'].rsplit('-',1)[-1]+r'(?:/[a-z0-9-]+)?/?',r['source']))

def bound(r,now):
    keys=r.get('tableKeys');t=instant(r.get('start'));seen=instant(r.get('checkedAt'))
    if (r.get('provider')!='ESPN' or not source_ok(r) or r.get('sourceConflicts') or r.get('supplemental') or r.get('kickoffConfirmed') is False
        or not isinstance(keys,list) or len(keys)!=1 or not isinstance(keys[0],str) or not KEY.fullmatch(keys[0])
        or not t or not seen or seen>now or t.astimezone(TZ).date().isoformat()!=r.get('date')
        or not all(team_key(r.get(k+'Key'),r.get(k+'Id')) for k in ('a','b')) or str(r['aId'])==str(r['bId'])):return None
    return keys[0],t

def pair(r):
    t=instant(r.get('start'));a=r.get('aKey');b=r.get('bKey')
    return (t,tuple(sorted((a,b)))) if t and isinstance(a,str) and isinstance(b,str) and a!=b else None

def roster(t,now):
    k=t.get('key');stamp=instant(t.get('checkedAt'));rows=t.get('rows')
    if not isinstance(k,str) or not KEY.fullmatch(k) or t.get('provider')!='ESPN' or not stamp or stamp>now or not isinstance(rows,list) or not rows:return None
    try:
        url=urllib.parse.urlsplit(t.get('source',''));feed,year=KEY.fullmatch(k).groups()
        params=urllib.parse.parse_qs(url.query,keep_blank_values=True)
        if url.scheme!='https' or url.hostname not in ('site.api.espn.com','site.web.api.espn.com') or url.username or url.password or url.port or url.fragment or not url.path.endswith('/'+feed+'/standings') or params.get('season')!=[year] or set(params)-{'season','groups','limit'}:return None
    except (ValueError,TypeError):return None
    if not all(isinstance(r,dict) and isinstance(r.get('scope'),str) and r['scope'].strip() and r.get('season') not in (None,'') for r in rows):return None
    if len({r['scope'] for r in rows})!=1 or len({str(r['season']) for r in rows})!=1 or rows[0]['scope'].strip().casefold() in ('unknown','ไม่ระบุ','-'):return None
    out={}
    for r in rows:
        i=str(r.get('teamId'));v=(r.get('views') or {}).get('overall',r);p=integer(v.get('played')) if isinstance(v,dict) else None
        if not team_key(r.get('teamKey'),i) or i in out or p is None:return None
        out[i]={'key':r['teamKey'],'played':p}
    return out

def make_plan(tables,history,now):
    groups=collections.defaultdict(list);by_key=collections.defaultdict(list)
    ids=collections.Counter(r.get('id') for r in history)
    pairs=collections.Counter(pair(r) for r in history if pair(r))
    for t in tables:
        if isinstance(t.get('key'),str) and KEY.fullmatch(t['key']):groups[t['key']].append(t)
    for r in history:
        b=bound(r,now)
        if b and ids[r['id']]==1 and pair(r) and pairs[pair(r)]==1 and r.get('status')=='completed' and score(r) is not None and b[1]<now:by_key[b[0]].append((r,b[1]))
    queue=[];skipped=collections.Counter()
    for key,group in groups.items():
        valid=[t for t in group if instant(t.get('checkedAt')) and instant(t['checkedAt'])<=now]
        if not valid:skipped['timestamp']+=1;continue
        latest=max(instant(t['checkedAt']) for t in valid)
        current=[t for t in valid if instant(t['checkedAt'])==latest]
        if len(current)!=1:skipped['ambiguous_snapshot']+=1;continue
        table=current[0];teams=roster(table,now)
        if not teams:skipped['roster_or_scope']+=1;continue
        observed=collections.Counter();dates=set()
        for r,t in by_key[key]:
            if t>=latest or not all(str(r[s+'Id']) in teams and teams[str(r[s+'Id'])]['key']==r[s+'Key'] for s in ('a','b')):continue
            dates.add(t.astimezone(dt.timezone.utc).date())
            observed.update((str(r['aId']),str(r['bId'])))
        deficit=sum(max(0,v['played']-observed[i]) for i,v in teams.items())
        if not deficit:skipped['no_count_deficit']+=1;continue
        if not dates:skipped['no_observed_date_anchor']+=1;continue
        feed,year=KEY.fullmatch(key).groups();year=int(year)
        # Probe before the earliest observed date, not an invented season start.
        end=min(dates)-dt.timedelta(days=1)
        start=max(dt.date(year,1,1),end-dt.timedelta(days=DAYS-1))
        if start>end or end.year>year+1:skipped['outside_native_year_window']+=1;continue
        queue.append(dict(key=key,feed=feed,year=year,league=table.get('leagueName'),checkedAt=table['checkedAt'],teams=teams,deficit=deficit,observedDates=len(dates),start=start.isoformat(),end=end.isoformat()))
    queue.sort(key=lambda g:(-g['deficit'],g['key']))
    return queue,dict(skipped)

def url_for(g):
    m=KEY.fullmatch(g['key'])
    if not m or m.groups()!=(g['feed'],str(g['year'])):raise ValueError('native key mismatch')
    a,b=map(dt.date.fromisoformat,(g['start'],g['end']))
    if not 0<=(b-a).days<DAYS:raise ValueError('date range')
    return 'https://site.api.espn.com/apis/site/v2/sports/'+g['feed']+'/scoreboard?dates='+a.strftime('%Y%m%d')+'-'+b.strftime('%Y%m%d')+'&limit=1000'

def validate_board(g,doc,checked,normalize):
    leagues=doc.get('leagues');events=doc.get('events');slug=g['feed'].split('/',1)[1]
    if not isinstance(leagues,list) or len(leagues)!=1 or leagues[0].get('slug')!=slug:return [],{'league_identity_unverified':1}
    if not isinstance(events,list) or len(events)>=1000:return [],{'board_missing_or_truncated':1}
    meta=leagues[0];counts=collections.Counter(str(e.get('id')) for e in events if isinstance(e,dict));out=[];rejected=collections.Counter()
    for e in events:
        try:
            if not isinstance(e,dict) or not native_id(e.get('id')) or counts[str(e['id'])]!=1:raise ValueError('event_id')
            if e.get('season',{}).get('year')!=g['year']:raise ValueError('explicit_season')
            comps=e.get('competitions')
            if not isinstance(comps,list) or len(comps)!=1 or str(comps[0].get('id'))!=str(e['id']):raise ValueError('competition_id')
            c=comps[0];t=instant(e.get('date'));obs=instant(checked)
            if not t or not obs or t>=obs or instant(c.get('date'))!=t or c.get('timeValid') is False or not g['start']<=t.astimezone(dt.timezone.utc).date().isoformat()<=g['end']:raise ValueError('kickoff')
            st=c.get('status',{}).get('type',{})
            if st.get('completed') is not True or st.get('name')!='STATUS_FULL_TIME':raise ValueError('not_regulation_final')
            people=c.get('competitors')
            if not isinstance(people,list) or len(people)!=2 or {p.get('homeAway') for p in people}!={'home','away'}:raise ValueError('side_identity')
            people=sorted(people,key=lambda p:p['homeAway']=='away');ids=[str(p.get('id')) for p in people]
            if ids[0]==ids[1] or any(i not in g['teams'] or str(p.get('team',{}).get('id'))!=i for i,p in zip(ids,people)):raise ValueError('roster_identity')
            row=normalize(e,'football',meta.get('name') or g['league'] or slug,checked,g['feed'],meta)
            row.update(aKey=g['teams'][ids[0]]['key'],bKey=g['teams'][ids[1]]['key'],tableKeys=[g['key']])
            if not source_ok(row) or score(row) is None or row.get('status')!='completed' or [str(row.get('aId')),str(row.get('bId'))]!=ids or not bound(row,obs):raise ValueError('normalized_result')
            md=row.get('matchMetadata') or {}
            if md.get('homeAwayVerified') is not True or md.get('teamIds')!=ids or md.get('start')!=row['start']:raise ValueError('metadata')
            # Never infer historical odds or pre-kickoff ranks from a present observation.
            for k in ('priceQuotes','priceInfo','preKickoffRanks','rankA','rankB','prices'):row.pop(k,None)
            row['prices']=[None,None]
            row['historicalRecovery']={'basis':'native_scoreboard_observed_now','board':url_for(g),'checkedAt':checked,'seasonKey':g['key']}
            out.append(row)
        except (ValueError,KeyError,TypeError,AttributeError,IndexError) as exc:rejected[str(exc)[:80] if isinstance(exc,ValueError) else 'malformed_event']+=1
    return out,dict(rejected)

def select_new(rows,history):
    known=set();pairs=set()
    for r in history:
        if isinstance(r.get('id'),str):known.add(r['id'])
        known.update(x for x in r.get('aliasIds',[]) or [] if isinstance(x,str))
        if pair(r):pairs.add(pair(r))
    counts=collections.Counter(r['id'] for r in rows);pc=collections.Counter(pair(r) for r in rows)
    out=[];rejected=collections.Counter()
    for r in rows:
        p=pair(r)
        if r['id'] in known:rejected['existing_id_or_alias']+=1
        elif p in pairs:rejected['existing_pair']+=1
        elif counts[r['id']]!=1 or not p or pc[p]!=1:rejected['candidate_conflict']+=1
        else:out.append(r)
    return out,dict(rejected)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def collect(g,normalize):
    url=url_for(g)
    req=urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'Rallybook-Historical-Research/1'})
    with urllib.request.build_opener(NoRedirect).open(req,timeout=15) as res:
        if res.headers.get_content_type()!='application/json':raise ValueError('unexpected_content_type')
        raw=res.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError('response_too_large')
    checked=dt.datetime.now(dt.timezone.utc).isoformat()
    rows,rejected=validate_board(g,json.loads(raw),checked,normalize)
    return rows,dict(key=g['key'],url=url,checkedAt=checked,sha256=hashlib.sha256(raw).hexdigest(),accepted=len(rows),rejected=rejected)

def self_test():
    now=dt.datetime.fromisoformat('2026-12-16T12:00:00+00:00');key='ESPN|soccer/eng.1|2026';stamp='2026-12-16T10:00:00Z'
    tk=lambda i:'ESPN|football|men||'+str(i)
    table=dict(key=key,provider='ESPN',leagueName='Test',source='https://site.api.espn.com/apis/v2/sports/soccer/eng.1/standings?season=2026',checkedAt=stamp,rows=[dict(teamId=i,teamKey=tk(i),scope='League',season='2026',played=3) for i in (1,2)])
    row=dict(id='espn-football-1',provider='ESPN',source='https://www.espn.com/soccer/match/_/gameId/1',aId='1',bId='2',aKey=tk(1),bKey=tk(2),tableKeys=[key],start='2026-12-10T10:00:00Z',date='2026-12-10',checkedAt=stamp,status='completed',score=['2','1'],winner=1)
    q,skip=make_plan([table],[row],now);g=q[0]
    assert g['deficit']==4 and g['end']=='2026-12-09'
    assert 'dates=20261126-20261209' in url_for(g)
    assert not make_plan([table,table],[row],now)[0]
    assert not make_plan([table],[],now)[0]
    assert not make_plan([dict(table,source='https://example.com')],[row],now)[0]
    assert not make_plan([table],[row,dict(row,id='espn-football-9',source='https://www.espn.com/soccer/match/_/gameId/9')],now)[0]
    assert not make_plan([table],[dict(row,winner=2)],now)[0]
    assert not make_plan([table],[row,row],now)[0]
    event=dict(id='2',date='2026-12-01T10:00:00Z',season={'year':2026},competitions=[dict(id='2',date='2026-12-01T10:00:00Z',status={'type':{'completed':True,'name':'STATUS_FULL_TIME'}},competitors=[dict(id=str(i),homeAway=s,team={'id':str(i)}) for i,s in [(1,'home'),(2,'away')]])])
    doc=dict(leagues=[{'slug':'eng.1','name':'Test'}],events=[event])
    def normalize(e,*args):return dict(row,id='espn-football-2',source='https://www.espn.com/soccer/match/_/gameId/2',start=e['date'],date='2026-12-01',matchMetadata={'homeAwayVerified':True,'teamIds':['1','2'],'start':e['date']},preKickoffRanks={'fake':True})
    rows,rejected=validate_board(g,doc,stamp,normalize)
    assert len(rows)==1 and not rejected and 'preKickoffRanks' not in rows[0]
    assert not validate_board(g,dict(doc,leagues=[{'slug':'eng.2'}]),stamp,normalize)[0]
    assert not validate_board(g,dict(doc,events=[dict(event,season={'year':2025})]),stamp,normalize)[0]
    assert not validate_board(g,dict(doc,events=[event,event]),stamp,normalize)[0]
    assert len(select_new(rows,[row])[0])==1
    assert not select_new(rows,rows)[0]
    assert not select_new(rows,[dict(row,aliasIds=['espn-football-2'])])[0]
    assert not select_new(rows+rows,[])[0]
    assert not select_new(rows,[dict(rows[0],id='other')])[0]
    # Exercise the real shared daily normalizer, not only a synthetic adapter.
    real=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'))['normalize']
    event['links']=[{'href':'https://www.espn.com/soccer/match/_/gameId/2'}]
    for i,p in enumerate(event['competitions'][0]['competitors']):
        p['team']['displayName']='Team '+p['id'];p['score']=str(2-i);p['winner']=i==0
    event['competitions'][0]['neutralSite']=False
    actual,errors=validate_board(g,doc,stamp,real)
    assert len(actual)==1 and not errors and actual[0]['score']==['2','1'],errors
    assert actual[0]['matchMetadata']['neutralSite'] is False
    print('PASS historical season backfill: 19 checks including real shared normalizer')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--self-test',action='store_true');p.add_argument('--collect',action='store_true');p.add_argument('--output',type=pathlib.Path);p.add_argument('--state',type=pathlib.Path);p.add_argument('--budget',type=int,default=MAX_REQUESTS)
    a=p.parse_args();self_test();SCHED['self_test']()
    if a.self_test:return
    if not a.output:raise ValueError('Output directory required')
    out=a.output.resolve()
    if out==ROOT/'dist' or ROOT/'dist' in out.parents or out==ROOT/'data' or ROOT/'data' in out.parents:raise ValueError('No canonical writes')
    out.mkdir(parents=True,exist_ok=True)
    base=ROOT/'dist/sports-detail/football'
    read=lambda n:json.loads(gzip.decompress((base/(n+'.json.gz')).read_bytes()))
    h,t=read('history'),read('tables')
    if h.get('sport')!='football' or t.get('sport')!='football':raise ValueError('archive identity')
    now=dt.datetime.now(dt.timezone.utc);queue,skipped=make_plan(t['tables'],h['matches'],now)
    state={}
    if a.state:
        state_path=a.state.resolve()
        if any(state_path==ROOT/x or ROOT/x in state_path.parents for x in ('dist','data')):raise ValueError('No canonical state writes')
        if state_path.exists():
            if state_path.stat().st_size>2*1024*1024:raise ValueError('State size limit')
            state=json.loads(state_path.read_text())
    state=SCHED['clean'](state,now)
    selected,scheduling=SCHED['schedule'](queue,state,now,a.budget)
    receipts=[];rows=[]
    if a.collect:
        normalize=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'))['normalize']
        for g in selected:
            found=[]
            try:
                found,receipt=collect(g,normalize);rows.extend(found)
            except (OSError,ValueError,TypeError,AttributeError) as e:
                receipt=dict(key=g['key'],status='request_failed',error=str(e)[:200],httpStatus=e.code if isinstance(e,urllib.error.HTTPError) else None)
            new,_=select_new(found,h['matches'])
            receipt.update(start=g['start'],end=g['end'],newCandidates=len(new))
            receipts.append(receipt)
            state=SCHED['record'](state,g,receipt,len(new),dt.datetime.now(dt.timezone.utc))
            if receipt.get('httpStatus') in (403,429):break
            time.sleep(0.6)
    candidates,duplicates=select_new(rows,h['matches'])
    summary=dict(schema=1,basis='exact native season historical candidates; not canonical',checkedAt=now.isoformat(),historyRows=len(h['matches']),eligibleSeasons=len(queue),scheduling=scheduling,selectedWindows=len(selected),skipped=skipped,requests=len(receipts),sourceAccepted=len(rows),newCandidates=len(candidates),duplicates=duplicates,canonicalWrites=0)
    (out/'football-season-backfill-report.json').write_text(json.dumps(dict(summary,queue=selected,plannedSeasons=queue,receipts=receipts),ensure_ascii=False,indent=2),encoding='utf8')
    (out/'football-season-backfill-candidates.json.gz').write_bytes(gzip.compress(json.dumps(dict(sport='football',basis=summary['basis'],matches=candidates),ensure_ascii=False).encode(),mtime=0))
    if a.collect and a.state:
        state_path.parent.mkdir(parents=True,exist_ok=True)
        tmp=state_path.with_suffix('.tmp');tmp.write_text(json.dumps(state,ensure_ascii=False),encoding='utf8');tmp.replace(state_path)
    print('FOOTBALL_SEASON_BACKFILL '+json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()
