"""Evidence, time boundaries, pagination, safe hydration and cross-source outcomes."""
import concurrent.futures,copy,datetime as dt,gzip,json,pathlib,runpy,tempfile,urllib.error
ROOT=pathlib.Path(__file__).resolve().parents[1];E=runpy.run_path(str(ROOT/'scripts/expanded-sports.py'));N=runpy.run_path(str(ROOT/'scripts/nuxt-literal.py'));M=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'));F=ROOT/'data/multisport-fixtures'
for sport in ['football','basketball','volleyball']:
 fixture=json.loads(gzip.decompress((F/('aiscore-'+sport+'.json.gz')).read_bytes()));rows,report=E['aiscore_extract'](fixture['body'].encode(),sport,'2026-11-16T06:00:00+07:00');assert len(rows)==fixture['count'];assert not report['rejected'];assert any(r['date']=='2026-11-15' for r in rows) and any(r['date']=='2026-11-16' for r in rows)
 try:E['aiscore_extract'](fixture['body'].encode(),'badminton','stamp');raise AssertionError('Wrong sport accepted')
 except ValueError:pass
fixture=json.loads(gzip.decompress((F/'betapilive-badminton.json.gz').read_bytes()));doc=E['beta_extract'](fixture['body'].encode(),'badminton','2026-11-17');assert doc['gamesCount']==24;rows=[E['beta_normalize'](g,s['stage'],'badminton','stamp') for s in doc['stages'] for g in s['games']];assert len(rows)==24 and all(r['score']==[None,None] and r['winner'] is None for r in rows)
try:E['beta_extract'](fixture['body'].encode(),'badminton','2026-11-16');raise AssertionError('Wrong page date accepted')
except ValueError:pass
# No source JavaScript execution, including constructor/function/call expressions.
assert N['decode']('window.__NUXT__=(function(a){return {x:a};}(3));')['x']==3
for expression in ['process.exit()','(function(){return 1})()','new Date()']:
 try:N['Literal'](expression).parse();raise AssertionError('Executable input accepted')
 except ValueError:pass
r={'id':'first','date':'2026-11-16','time':'12:00','competition':'League A','a':'Alpha','b':'Beta','aId':'a','bId':'b','provider':'ESPN','source':'one','checkedAt':'now','status':'completed','score':['100','90'],'winner':1,'gender':'men'};second={**r,'id':'second','provider':'AiScore','source':'two','competition':'Another spelling'}
original=copy.deepcopy([r,second]);assert len(M['deduplicate']([r,second]))==1;assert [r,second]==original
reverse={**second,'a':'Beta','b':'Alpha','score':['90','100'],'winner':2};merged=M['deduplicate']([r,reverse]);assert len(merged)==1 and merged[0]['winner']==1 and merged[0]['score']==['100','90']
assert len(M['deduplicate']([r,{**second,'gender':'women'}]))==2
conflict={**second,'score':['90','100'],'winner':2};third={**second,'provider':'Scores24','source':'three'};merged=M['deduplicate']([r,conflict,third]);assert len(merged)==1 and merged[0]['winner'] is None and merged[0]['sourceConflicts']
assert E['outcome']('basketball','scheduled',[0,0])==('scheduled',None)
assert E['outcome']('football','completed',[0,0])==('completed','draw')
# An unattended worker respects a stored rate limit and uses original cached times.
G=E['request'].__globals__
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);G['SOURCE_STATE']=root/'backoff.json';G['CACHE']=root;G['SOURCE_STATE'].write_text(json.dumps({'stats.betapilive.com':{'retryAfter':10**11}}))
 try:E['request']('https://stats.betapilive.com/badminton/2026-11-17');raise AssertionError('Rate limit bypassed')
 except TimeoutError:pass
 # Current-day prices/scores must not be trapped behind a one-day cache.
 import hashlib,os,time,io
 G['SOURCE_STATE'].write_text('{}');calls=[];real_open=G['urllib'].request.urlopen
 def open_fixture(*a,**kw):calls.append(a[0]);return io.BytesIO(b'fresh public page')
 G['urllib'].request.urlopen=open_fixture
 try:
  for offset,expect_fetch in [(0,True),(-4,False)]:
   day=(dt.datetime.now(dt.timezone.utc).date()+dt.timedelta(days=offset)).isoformat();url='https://stats.betapilive.com/football/'+day;path=root/(hashlib.sha256(url.encode()).hexdigest()+'.html.gz');path.write_bytes(gzip.compress(b'old public page'));os.utime(path,(time.time()-1900,time.time()-1900));before=len(calls);body,checked=E['request'](url);assert (len(calls)>before)==expect_fetch;assert body==(b'fresh public page' if expect_fetch else b'old public page')
 finally:G['urllib'].request.urlopen=real_open
 # Test pagination failure with independent fake data rather than a live API.
 G2=E['beta_fetch'].__globals__;G2['request']=lambda url:(b'page2' if '?page=2' in url else b'page1','2026-11-16T00:00:00+07:00');G2['SOURCE_ERRORS']={};G2['beta_extract']=lambda body,sport,day,page=1:{'pageCount':2,'gamesCount':0,'startIndex':page-1,'stages':[]};rows,report=E['beta_fetch']('football','2026-11-16');assert report['pagesLoaded']==2 and report['pagesExpected']==2
 # Volleyball follow-up requests are serial and retain actual page times.
 import threading
 owner=threading.get_ident();calls=[]
 def volleyball_request(url):
  assert threading.get_ident()==owner
  page=int(url.split('?page=')[-1]) if '?page=' in url else 1
  calls.append(page)
  if page==2:
   G2['SOURCE_ERRORS'][url]='Source returned HTTP 429; respecting Retry-After'
   return b'retained','2026-11-16T00:00:00+07:00'
  if page==3:
   raise TimeoutError('Source frequency limit; retry after provider deadline')
  return b'fresh','2026-11-16T01:00:00+07:00'
 G2['request']=volleyball_request;G2['SOURCE_ERRORS']={}
 G2['beta_extract']=lambda body,sport,day,page=1:{'pageCount':3,'gamesCount':67,'startIndex':(page-1)*50,'stages':[]}
 rows,report=E['beta_fetch']('volleyball','2026-11-16')
 assert calls==[1,2,3] and report['status']=='partial'
 assert report['pagesLoaded']==2 and report['missingPages']==[3] and report['retainedPages']==[2]
 assert report['missingPageCount']==1 and report['pageCoveragePct']==66.67
 assert report['checkedAt']=='2026-11-16T00:00:00+07:00' and report['retainedObservation']
 assert report['advertisedRowShortfall']==67 and report['pageCoveragePolicy']=='loaded_pages_not_worldwide_fixture_coverage'
 # Previous exact-date missing and retained pages take precedence.
 order=E['volleyball_followup_order']
 assert order(3,None)==[2,3]
 assert order(3,{'pagesExpected':4,'followupPageOrder':[3,2]})==[2,3]
 assert order(3,{'pagesExpected':3,'followupPageOrder':[2,3],'pageProofs':[{'page':2,'retainedObservation':False}]})==[3,2]
 assert order(3,{'pagesExpected':3,'followupPageOrder':[3,2],'pageProofs':[{'page':3,'retainedObservation':True}]})==[2,3]
 assert order(3,{'pagesExpected':3,'followupPageOrder':[2,3],'pageProofs':[]})==[3,2]
 assert order(4,{'pagesExpected':4,'followupPageOrder':[3,3,2]})==[2,3,4]
 assert order(1,{'pagesExpected':1,'followupPageOrder':[]})==[]
 calls.clear();G2['SOURCE_ERRORS']={}
 prior={'pagesExpected':3,'followupPageOrder':[2,3],'pageProofs':[{'page':2,'retainedObservation':False}]}
 rows,report=E['beta_fetch']('volleyball','2026-11-16',previous=prior)
 assert calls==[1,3,2] and report['followupPageOrder']==[3,2]
 assert report['missingPages']==[3] and report['retainedPages']==[2]
 # Retain only bounded exact-date pagination hints across deferred requests.
 hints=M['volleyball_page_hints'];day=dt.date(2026,11,16)
 now=dt.datetime.fromisoformat('2026-11-16T02:00:00+07:00')
 board={'provider':'Betapilive','status':'partial','date':day.isoformat(),'pagesExpected':3,'checkedAt':'2026-11-16T01:00:00+07:00','pageProofs':[{'page':1,'retainedObservation':False},{'page':2,'retainedObservation':False}],'followupPageOrder':[2,3]}
 saved=hints({},[board],day,now)
 assert saved[day.isoformat()]['followupPageOrder']==[2,3]
 failed={'provider':'Betapilive','status':'failed','date':day.isoformat(),'error':'quota deferred'}
 assert hints(saved,[failed],day,now)==saved
 assert E['volleyball_followup_order'](3,saved[day.isoformat()])==[3,2]
 assert hints(saved,[],day,now+dt.timedelta(hours=49))=={}
 assert hints({},[{**board,'checkedAt':'2026-11-16T03:00:00+07:00'}],day,now)=={}
 assert hints({},[{**board,'date':'2026-12-01'}],day,now)=={}
 assert hints({},[{**board,'pageProofs':[{'page':2}]}],day,now)=={}
 assert hints({},[{**board,'pageProofs':[{'page':1},{'page':1}]}],day,now)=={}
 assert hints({},[{**board,'provider':'Scores24'}],day,now)=={}
 assert hints(saved,[{**board,'checkedAt':'2026-11-16T00:00:00+07:00','followupPageOrder':[3,2]}],day,now)==saved
 # Volleyball: duplicate fixture IDs cannot silently replace identity,
 # scores or kickoff across separately observed pages.
 game={'id':'vb1','sportId':6,'slug':'alpha-beta','home':{'id':'a','title':'Alpha'},'away':{'id':'b','title':'Beta'},'startsAt':1794780000,'status':'scheduled'}
 stage={'title':'Example League'}
 def board(games,page):
  return {'pageCount':3,'gamesCount':3,'startIndex':(page-1)*50,'stages':[{'stage':stage,'games':games}]}
 G2['SOURCE_ERRORS']={}
 G2['request']=lambda url:(b'page','2026-11-16T0'+str(int(url.split('?page=')[-1]) if '?page=' in url else 1)+':00:00+07:00')
 distinct={**game,'id':'vb2','slug':'other','home':{'id':'c','title':'Gamma'}}
 changed={**game,'startsAt':game['startsAt']+60}
 boards={1:board([game,distinct],1),2:board([changed,{'id':'bad','sportId':6,'home':None,'away':{}}],2),3:board([game],3)}
 G2['beta_extract']=lambda body,sport,day,page=1:boards[page]
 rows,report=E['beta_fetch']('volleyball','2026-11-16')
 assert [r['id'] for r in rows]==['betapilive-volleyball-vb2']
 # Both the disputed valid ID and the malformed ID are quarantined.
 assert report['status']=='partial' and report['conflictingSourceIds']==2 and len(report['rejected'])==3
 boards[2]=board([game],2)
 rows,report=E['beta_fetch']('volleyball','2026-11-16')
 assert len(rows)==2 and report['conflictingSourceIds']==0
 assert next(r for r in rows if r['id'].endswith('vb1'))['checkedAt']=='2026-11-16T03:00:00+07:00'
 for bad in ({**game,'id':''},{**game,'home':{'id':True,'title':'Alpha'}},{**game,'away':{'id':'b','title':'TBD'}},{**game,'startsAt':True}):
  try:E['beta_normalize'](bad,stage,'volleyball','stamp');raise AssertionError('Malformed volleyball identity accepted')
  except ValueError:pass
print('PASS: three broad real lists, 24 future badminton fixtures, exact source sport/date/IDs, Bangkok rollover, all-page loading, reversed A/B, conflict preservation and rate-limit respect')


# Betapilive basketball: inspect existing accepted completed observations
# without exporting source payloads, dynamic fields or unverified quarters.
evidence=E['beta_basketball_period_evidence']
raw={'id-a':{'quarters':[{'scoreHome':22,'scoreAway':18}],'scoreHome':100,'statistics':{},'secretField':'not published'},
     'id-b':{'periodScores':None,'quarterScores':[],'scoresByPeriod':{'first':1}},
     'id-c':{'scoreHome':90,'scoreAway':80}}
summary=evidence(raw)
assert summary['completedRows']==3 and summary['candidateRows']==2 and summary['noCandidateRows']==1
assert summary['candidateFieldShapes']=={'quarters':{'list':1},'scoresByPeriod':{'object':1}}
assert summary['verifiedQuarterRows']==0 and summary['status']=='schema_review_only'
assert 'id-a' not in str(summary) and 'secretField' not in str(summary) and 'scoreHome' not in str(summary)
assert evidence({})['status']=='no_completed_observations'
assert evidence({'one':{'scoreHome':90}})['status']=='no_candidate_observed'
# Test the actual fetch path with a single already-decoded synthetic page.
calls=[]
def beta_board_request(url):
 calls.append(url);return b'page','2026-11-16T00:00:00+07:00'
G2['request']=beta_board_request;G2['SOURCE_ERRORS']={}
game={'id':'bb1','sportId':3,'slug':'alpha-beta','home':{'id':'a','title':'Alpha'},'away':{'id':'b','title':'Beta'},'startsAt':1794780000,'status':'finished','scoreHome':100,'scoreAway':90,'winner':1,'quarters':[{'a':20,'b':19}]}
scheduled={**game,'id':'bb2','status':'scheduled'}
no_candidate={k:v for k,v in {**game,'id':'bb3'}.items() if k!='quarters'}
G2['beta_extract']=lambda body,sport,day,page=1:{'pageCount':1,'gamesCount':3,'startIndex':0,'stages':[{'stage':{'title':'Example League'},'games':[game,scheduled,no_candidate]}]}
rows,report=E['beta_fetch']('basketball','2026-11-16')
assert len(calls)==1 and len(rows)==3
assert report['periodEvidence']['completedRows']==2 and report['periodEvidence']['candidateRows']==1
assert report['periodEvidence']['verifiedQuarterRows']==0
assert all(r['periodScores']==[[],[]] for r in rows)
# Rejected native duplicates cannot survive through an earlier or later
# valid page, and must not contribute to the period evidence counters.
broken={**game,'home':None}
for observations in ([game,broken,scheduled,no_candidate],[broken,game,scheduled,no_candidate]):
 G2['beta_extract']=lambda body,sport,day,page=1:{'pageCount':1,'gamesCount':3,'startIndex':0,'stages':[{'stage':{'title':'Example League'},'games':observations}]}
 rows,report=E['beta_fetch']('basketball','2026-11-16')
 assert {r['id'] for r in rows}=={'betapilive-basketball-bb2','betapilive-basketball-bb3'}
 assert report['status']=='partial' and report['conflictingSourceIds']==1
 assert report['periodEvidence']['completedRows']==1 and report['periodEvidence']['candidateRows']==0
for invalid in ({**game,'id':''},{**game,'home':{'id':True,'title':'Alpha'}},{**game,'away':{'id':'b','title':'TBD'}},{**game,'startsAt':True}):
 try:E['beta_normalize'](invalid,{'title':'Example League'},'basketball','stamp');raise AssertionError('Malformed basketball identity accepted')
 except ValueError:pass
G2['beta_extract']=lambda body,sport,day,page=1:{'pageCount':1,'gamesCount':3,'startIndex':0,'stages':[{'stage':{'title':'Example League'},'games':[game,scheduled,no_candidate]}]}
rows,report=E['beta_fetch']('basketball','2026-11-16')
assert len(rows)==3 and report['conflictingSourceIds']==0 and report['status']=='ok'
print('PASS: Betapilive basketball period evidence from existing board requests; unknown fields never become scores')


# Preserve all current-day, future and other-sport slots while assigning
# the existing recent basketball historical slots to measured period gaps.
with tempfile.TemporaryDirectory() as tmp:
 folder=pathlib.Path(tmp)
 today=dt.date(2026,12,8);yesterday=today-dt.timedelta(days=1);older=today-dt.timedelta(days=2)
 tomorrow=today+dt.timedelta(days=1)
 def job(sport,day):return ('beta',sport,None,None,day)
 jobs=[job('basketball',today),job('football',yesterday),job('basketball',yesterday),
       job('volleyball',older),job('basketball',tomorrow),job('basketball',older),
       ('scores24','basketball',None,None,older),job('badminton',older)]
 def row(mid,day,**extra):
  return {'id':mid,'provider':'Betapilive','date':day.isoformat(),'status':'completed',
          'score':['100','90'],'winner':1,'periodScores':[[],[]],**extra}
 def write(day,rows):
  M['save'](folder/(day.isoformat()+'.json.gz'),{'sport':'basketball','date':day.isoformat(),'matches':rows})
 priority=M['basketball_beta_history_priority']
 write(yesterday,[row('one',yesterday)])
 assert priority(jobs,today,folder)==jobs
 write(older,[row('two',older),row('three',older),row('four',older,provider='ESPN'),
              row('five',older,status='scheduled'),row('six',older,periodScoreConflict=True),
              row('seven',older,periodScores=[['25']*4,['20','20','25','25']])])
 expected=list(jobs);expected[2],expected[5]=expected[5],expected[2]
 assert priority(jobs,today,folder)==expected
 assert jobs[2][4]==yesterday and jobs[5][4]==older
 write(older,[row('dup',older),row('dup',older),row('one',older)])
 assert priority(jobs,today,folder)==jobs
print('PASS: basketball history priority only reorders two existing measured historical slots; no extra requests or other-sport changes')


# Overdue fixtures in the previous two days have priority over incomplete
# quarter fields. An unknown, future or disputed kickoff is not overdue.
with tempfile.TemporaryDirectory() as tmp:
 folder=pathlib.Path(tmp)
 now=dt.datetime.fromisoformat('2026-12-08T19:40:00+07:00')
 today=now.date();yesterday=today-dt.timedelta(days=1);older=today-dt.timedelta(days=2)
 jobs=[('beta','basketball',None,None,today),('beta','basketball',None,None,older),
       ('beta','football',None,None,yesterday),('beta','basketball',None,None,yesterday)]
 def match(mid,day,**extra):
  return {'id':mid,'provider':'Betapilive','date':day.isoformat(),'status':'scheduled',
          'start':day.isoformat()+'T12:00:00+07:00',**extra}
 def write(day,rows):
  M['save'](folder/(day.isoformat()+'.json.gz'),{'sport':'basketball','date':day.isoformat(),'matches':rows})
 write(older,[match('one',older,status='completed',score=['100','90'],winner=1,periodScores=[[],[]]),
              match('two',older,status='completed',score=['101','90'],winner=1,periodScores=[[],[]])])
 write(yesterday,[match('three',yesterday)])
 expected=list(jobs);expected[1],expected[3]=expected[3],expected[1]
 assert M['basketball_beta_history_priority'](jobs,today,folder,now)==expected
 write(yesterday,[match('invalid',yesterday,start=None),match('wrong-date',yesterday,start='2026-12-08T20:00:00+07:00'),
                  match('conflict',yesterday,sourceConflicts=[{}]),match('duplicate',yesterday),match('duplicate',yesterday),
                  match('other',yesterday,provider='ESPN')])
 assert M['basketball_beta_history_priority'](jobs,today,folder,now)==jobs
print('PASS: overdue status demand precedes quarter gaps only in existing basketball historical slots')


# Basketball uses the same bounded page rotation, original observation
# timestamps and missing/retained page distinctions as the other boards.
calls=[];G2['SOURCE_ERRORS']={}
day='2026-12-08'
base='https://stats.betapilive.com/basketball/'+day
first={**game,'id':'basketball-page-test','status':'finished','scoreHome':100,'scoreAway':90}
other={**first,'id':'basketball-page-other'}
def page_request(url):
 assert threading.get_ident()==owner
 page=int(url.split('?page=')[-1]) if '?page=' in url else 1
 calls.append(page)
 if page==2:raise TimeoutError('Deferred to next hourly update')
 if page==3:G2['SOURCE_ERRORS'][url]='Source frequency limit; retained observation'
 return b'page','2026-12-08T0'+str(page)+':00:00+07:00'
boards={1:board([first],1),3:board([other],3)}
G2['request']=page_request;G2['beta_extract']=lambda body,sport,day,page=1:boards[page]
hint={'pagesExpected':3,'followupPageOrder':[2,3],'pageProofs':[{'page':1,'retainedObservation':False},{'page':2,'retainedObservation':False}]}
rows,report=E['beta_fetch']('basketball',day,previous=hint)
assert calls==[1,3,2]
assert report['missingPages']==[2] and report['retainedPages']==[3]
assert report['pageCoveragePct']==66.67 and report['checkedAt']=='2026-12-08T01:00:00+07:00'
assert report['periodEvidence']['completedRows']==2
assert report['conflictingSourceIds']==0
hints=M['volleyball_page_hints'];today=dt.date.fromisoformat(day)
now=dt.datetime.fromisoformat('2026-12-08T04:00:00+07:00')
saved=hints({},[report],today,now)
assert saved[day]['followupPageOrder']==[3,2]
assert hints(saved,[{'provider':'Betapilive','date':day,'status':'failed'}],today,now)==saved
# A duplicate source ID with inconsistent scores must be quarantined, not
# counted as a completed observation with invented field provenance.
calls.clear();G2['SOURCE_ERRORS']={}
boards[3]=board([{**first,'scoreHome':101}],3)
rows,report=E['beta_fetch']('basketball',day,previous=hint)
assert rows==[] and report['conflictingSourceIds']==1
assert report['periodEvidence']['completedRows']==0
print('PASS: basketball page rotation, quota deferral hint retention and conflicting source ID quarantine')


# A different day's board must not advertise today's source as available.
health=M['basketball_day_health'];day='2026-12-08'
reports=[{'provider':'ESPN','feed':'basketball/nba','date':'2026-12-09','status':'ok','accepted':8},
         {'provider':'Betapilive','date':day,'status':'failed','error':'budget'},
         {'provider':'AiScore','date':None,'status':'ok','events':20}]
status,errors,sources=health(day,reports,[])
assert status=='unavailable' and len(errors)==1
assert next(r for r in sources if r['provider']=='AiScore')['status']=='no_date_observation'
assert next(r for r in sources if r['feed']=='basketball/nba')['status']=='not_checked'
reports.append({'provider':'ESPN','feed':'basketball/nba','date':day,'status':'ok','accepted':0})
status,errors,sources=health(day,reports,[])
assert status=='partial'
assert next(r for r in sources if r['feed']=='basketball/nba')['reportedRows']==0
status,errors,sources=health(day,reports,[{'provider':'AiScore','date':day}])
assert next(r for r in sources if r['provider']=='AiScore')['reportedRows']==1
reports.append(dict(reports[-1]))
status,errors,sources=health(day,reports,[])
assert status=='unavailable'
assert next(r for r in sources if r['feed']=='basketball/nba')['status']=='ambiguous_attempt'
all_ok=[{'provider':p,'feed':f,'date':None if p=='AiScore' else day,'status':'ok','matches':1} for p,f in [(r['provider'],r['feed']) for r in sources]]
assert health(day,all_ok,[{'provider':'AiScore','date':day}])[0]=='ok'
print('PASS: basketball exact-date source availability, empty valid board, missing/ambiguous observations and rolling board scope')


# Basketball: a measured source-advertised gap survives a deferred board
# attempt, expires after 48 hours and is not a global missing fixture count.
now=dt.datetime.fromisoformat('2026-12-08T20:05:00+07:00')
today=now.date();d1=(today-dt.timedelta(days=1)).isoformat();d2=(today-dt.timedelta(days=2)).isoformat()
demand=M['basketball_page_demand']
def source_report(day,n,c):
 return {'provider':'Betapilive','date':day,'status':'partial','checkedAt':now.isoformat(),
         'pagesExpected':3,'pagesLoaded':1,'pageProofs':[{'page':1,'retainedObservation':False}],
         'followupPageOrder':[2,3],'advertisedMatches':n,'matches':c}
reports=[source_report(d1,100,50),source_report(d2,125,50)]
saved=demand({},reports,today,now)
assert saved[d1]['advertisedShortfall']==50 and saved[d2]['advertisedShortfall']==75
assert demand(saved,[{'provider':'Betapilive','date':d1,'status':'failed'}],today,now)==saved
assert demand(saved,[],today,now+dt.timedelta(hours=49))=={}
assert 'advertisedShortfall' not in demand({},[source_report(d1,True,0)],today,now)[d1]
assert 'advertisedShortfall' not in demand({},[source_report(d1,100,50),source_report(d1,100,49)],today,now)[d1]
with tempfile.TemporaryDirectory() as tmp:
 folder=pathlib.Path(tmp)
 a=dt.date.fromisoformat(d1);b=dt.date.fromisoformat(d2)
 jobs=[('beta','basketball',None,None,today),('beta','basketball',None,None,a),
       ('beta','football',None,None,a),('beta','basketball',None,None,b)]
 for day in (a,b):
  M['save'](folder/(day.isoformat()+'.json.gz'),{'sport':'basketball','date':day.isoformat(),'matches':[]})
 expected=list(jobs);expected[1],expected[3]=expected[3],expected[1]
 priority=M['basketball_beta_history_priority']
 assert priority(jobs,today,folder,now,saved)==expected
 assert priority(jobs,today,folder,now,{d1:saved[d1]})==jobs
 # Confirmed overdue status takes priority over source shortfall.
 M['save'](folder/(d1+'.json.gz'),{'sport':'basketball','date':d1,'matches':[{'id':'pending','provider':'Betapilive','date':d1,'status':'scheduled','start':d1+'T12:00:00+07:00'}]})
 assert priority(jobs,today,folder,now,saved)==jobs
print('PASS: measured basketball source shortfall retention, expiration, safe comparison and existing-slot priority')


# Volleyball set schema discovery uses the existing board request only.
evidence=E['beta_volleyball_period_evidence']
summary=evidence({'private-id':{'sets':[{'home':25,'away':20}],'secret':'not published'},
                  'two':{'setScores':{},'scoresBySet':{'1':25}},'three':{'scoreHome':3}})
assert summary['completedRows']==3 and summary['candidateRows']==2 and summary['noCandidateRows']==1
assert summary['candidateFieldShapes']=={'sets':{'list':1},'scoresBySet':{'object':1}}
assert summary['verifiedSetRows']==0 and summary['status']=='schema_review_only'
assert 'private-id' not in str(summary) and 'secret' not in str(summary)
assert evidence({})['status']=='no_completed_observations'
assert evidence({'one':{'scoreHome':3}})['status']=='no_candidate_observed'
calls=[];G2['SOURCE_ERRORS']={}
def vb_request(url):
 calls.append(url);return b'page','2026-11-16T00:00:00+07:00'
G2['request']=vb_request
vb={'id':'vb-period-1','sportId':6,'slug':'alpha-beta','home':{'id':'a','title':'Alpha'},'away':{'id':'b','title':'Beta'},'startsAt':1794780000,'status':'finished','scoreHome':3,'scoreAway':1,'winner':1,'sets':[[25,20]]}
vb2={**vb,'id':'vb-period-2','status':'scheduled'}
vb3={k:v for k,v in {**vb,'id':'vb-period-3'}.items() if k!='sets'}
G2['beta_extract']=lambda body,sport,day,page=1:{'pageCount':1,'gamesCount':3,'startIndex':0,'stages':[{'stage':{'title':'Example League'},'games':[vb,vb2,vb3]}]}
rows,report=E['beta_fetch']('volleyball','2026-11-16')
assert len(calls)==1 and len(rows)==3
assert report['periodEvidence']['completedRows']==2 and report['periodEvidence']['candidateRows']==1
assert report['periodEvidence']['verifiedSetRows']==0
assert all(r['periodScores']==[[],[]] for r in rows)
print('PASS: Betapilive volleyball set field evidence; no extra requests or unverified score projection')


# Missing volleyball gender: both native participant fields must agree.
native={**vb,'home':{**vb['home'],'gender':'female'},'away':{**vb['away'],'gender':'F'}}
row=E['beta_normalize'](native,{'title':'Example League'},'volleyball','2026-11-16T00:00:00+07:00')
assert row['gender']=='women' and row['genderBasis']=='both_explicit_native_team_gender_fields'
for value in ('male',None,True,'unknown'):
 other={**native,'away':{**native['away'],'gender':value}}
 assert E['beta_normalize'](other,{'title':'Example League'},'volleyball','stamp')['gender']==''
other={**native,'away':{**native['away'],'title':'Beta (M)'}}
assert E['beta_normalize'](other,{'title':'Example League'},'volleyball','stamp')['gender']==''
assert E['beta_volleyball_native_gender'](native['home'],native['away'],'League Mixed') is None
assert E['beta_volleyball_native_gender'](native['home'],native['away'],'League Men') is None
other={**native,'sportId':3}
assert E['beta_normalize'](other,{'title':'Example League'},'basketball','stamp')['gender']==''
print('PASS: explicit Betapilive volleyball gender, conflict guards and other sport isolation')


# A round is distinct from a group, tier, or season number.
round_for=E['beta_volleyball_numbered_round']
for label,expected in [('League - Round 12','Round 12'),('League (Round 3)','Round 3'),('League: Round 1','Round 1'),('League (Round 3',None),('League - Round 3)',None),('League 2026',None),('League - Group 2',None),('League - Round 1 - Round 2',None),('League - Round 0',None),('League - Round 12 playoffs',None)]:
 assert round_for({'title':label},label)==expected,(label,expected)
assert round_for({'title':'League - Round 12'},'Different league') is None
row=E['beta_normalize'](vb,{'title':'League - Round 12'},'volleyball','stamp')
assert row['round']=='Round 12' and row['roundBasis']=='explicit_numbered_native_stage_title'
assert 'round' not in E['beta_normalize']({**vb,'sportId':3},{'title':'League - Round 12'},'basketball','stamp')
print('PASS: explicit numbered volleyball round extraction without other-sport changes')


# A malformed duplicate must invalidate a native event regardless of order.
calls=[];G2['SOURCE_ERRORS']={}
bad={**vb,'away':{'id':'b','title':''}}
independent={**vb,'id':'independent-vb'}
for games in ([vb,bad,independent],[bad,vb,independent],[vb,bad,vb,independent]):
 calls.clear()
 G2['request']=vb_request
 G2['beta_extract']=lambda body,sport,day,page=1:{'pageCount':1,'gamesCount':len(games),'startIndex':0,'stages':[{'stage':{'title':'Example League'},'games':games}]}
 rows,report=E['beta_fetch']('volleyball','2026-11-16')
 assert len(calls)==1 and [r['id'] for r in rows]==['betapilive-volleyball-independent-vb']
 assert report['conflictingSourceIds']==1 and report['status']=='partial'
 assert report['periodEvidence']['completedRows']==1 and report['periodEvidence']['candidateRows']==1
print('PASS: malformed duplicate volleyball identity quarantine and independent fixture preservation')

# Badminton category diagnostics must reuse the single existing page request.
calls=[];G2['SOURCE_ERRORS']={}
g={'id':'test-evidence','sportId':16,'slug':'test-match','home':{'id':'a','title':'Alpha'},'away':{'id':'b','title':'Beta'},
   'startsAt':dt.datetime.fromisoformat('2026-11-16T20:00:00+07:00').timestamp(),'status':'scheduled'}
stage={'id':'stage','title':'Example Open','tournament':{'id':'event','category':'WS'}}
g['stage']=stage
G2['request']=lambda url:(calls.append(url) or b'page','2026-11-16T12:00:00+07:00')
G2['beta_extract']=lambda body,sport,day,page=1:{'pageCount':1,'gamesCount':1,'startIndex':0,'stages':[{'stage':stage,'games':[g]}]}
rows,report=E['beta_fetch']('badminton','2026-11-16')
assert len(calls)==1 and len(rows)==1
assert report['tournamentCategoryEvidence']['candidateCategories']=={'WS':1}
assert report['tournamentCategoryEvidence']['requestsAttempted']==0
assert rows[0]['gender']=='' and rows[0]['discipline']==''
print('PASS: automatic badminton refresh reuses one existing request for tournament review; no category writes')

# AiScore badminton uses a non-navigating pair label, unlike its linked
# singles identities. The two player IDs are in the same match's Nuxt data.
def badminton_ai_fixture(change=None,*,singles=False,tie=False,visible=None):
 mid='0123456789abcde';lid='9gklz8c021et37x' if tie else 'abcde0123456789'
 team_ids=['aa0123456789abc','bb0123456789abc']
 doubles=not (singles or tie)
 names=['Alpha/Beta','Gamma/Delta'] if doubles else ['Alpha','Gamma']
 teams=[dict(id=i,sportId=24,name=n,isDouble=doubles) for i,n in zip(team_ids,names)]
 competition=dict(id=lid,sportId=24,name='China Badminton Super League'+('' if tie else ', Singles' if singles else ', Mixed Doubles'),matches=[{'id':mid}])
 match=dict(id=mid,sportId=24,competition={'id':lid},matchTime=1798263000,matchStatus=3,statusId=100,
            homeTeam={'id':team_ids[0]},awayTeam={'id':team_ids[1]},bmScores=dict(ft=[0,2],p1=[6,15],p2=[3,15]))
 if doubles:
  for side,letters in zip(('homeTeam','awayTeam'),('ab','cd')):
   match[side]['doubleTeams']=[{'id':letter+'0123456789abcd'} for letter in letters]
 data=dict(matches=[match],competitions=[competition],teams=teams,countries=[])
 if change:change(match,teams,competition,data)
 def player(k):
  href='javascript:;' if doubles else '/badminton/player-test/'+team_ids[k]
  return '<a href="'+href+'">'+names[k]+'</a>'
 board=('<div><div class="home">'+player(0)+'</div><div class="status">FT</div>'
        '<a href="/badminton/match-test/'+mid+'"><span class="t1">0</span><span class="t1 on">2</span></a>'
        '<div class="away">'+player(1)+'</div></div>')
 if visible:board=visible(board)
 raw=json.dumps(dict(data=[dict(matchesData=data)]))
 page=('<title>Badminton</title><p>Total: '+str(len(data['matches']))+' Matches</p>'+board+
       '<script>window.__NUXT__=(function(){return '+raw+'}());</script>')
 return E['aiscore_extract'](page.encode(),'badminton','2026-12-26T14:07:28+07:00')

rows,receipt=badminton_ai_fixture()
assert receipt['receivedByDay']=={'2026-12-26':1} and receipt['sourceSportId']==24 and receipt['matches']==1
row=rows[0]
assert row['gender']=='mixed' and row['discipline']=='doubles' and row['time']=='12:30'
assert row['sourceLeagueId']=='abcde0123456789' and len(set(row['aMemberIds']+row['bMemberIds']))==4
assert row['score']==['0','2'] and row['periodScores']==[[6,3],[15,15]] and row['winner']==2
assert row['gamePointTarget']==15 and row['bestOf']==3
rows,receipt=badminton_ai_fixture(singles=True)
assert rows[0]['discipline']=='singles' and rows[0]['gender']=='' and 'aMemberIds' not in rows[0]
rows,receipt=badminton_ai_fixture(tie=True)
assert not rows and receipt['teamTies'][0]['discipline']=='teams' and receipt['status']=='partial'
for change in [lambda m,t,c,d:m.update(sportId=1),lambda m,t,c,d:c.update(sportId=3),
               lambda m,t,c,d:c.update(matches=[]),lambda m,t,c,d:c.update(name='Mixed Singles Doubles'),
               lambda m,t,c,d:t[1].update(isDouble=False),lambda m,t,c,d:m['homeTeam'].pop('doubleTeams'),
               lambda m,t,c,d:m['awayTeam']['doubleTeams'].pop(),lambda m,t,c,d:d['matches'].append(m),
               lambda m,t,c,d:m['awayTeam']['doubleTeams'].__setitem__(0,m['homeTeam']['doubleTeams'][1]),
               lambda m,t,c,d:t.append(dict(id=m['homeTeam']['doubleTeams'][0]['id'],name='Mismatch',sportId=24))]:
 rows,receipt=badminton_ai_fixture(change)
 assert not rows and receipt['rejected'] and receipt['receivedByDay']['2026-12-26']==receipt['received']
for before,after in [('Alpha/Beta','Beta/Alpha'),('Gamma/Delta','Gamma/Other'),('badminton/match-','football/match-')]:
 assert not badminton_ai_fixture(visible=lambda board:board.replace(before,after))[0]
for change in [lambda m,t,c,d:m.update(statusId=23),lambda m,t,c,d:m['bmScores'].update(ft=[2,0]),
               lambda m,t,c,d:m['bmScores'].update(p1=[15,12]),lambda m,t,c,d:m['bmScores'].pop('p2'),
               lambda m,t,c,d:c.update(name='Other Mixed Doubles')]:
 row=badminton_ai_fixture(change)[0][0]
 assert row['status']=='unconfirmed' and row['winner'] is None and row['score']==[None,None]
row=badminton_ai_fixture(visible=lambda board:board.replace('FT','P2-Walkover'))[0][0]
assert row['status']=='unconfirmed' and not row['winner'] and row['periodScores']==[[],[]]
row=badminton_ai_fixture(lambda m,t,c,d:m.update(matchTime=1798270200))[0][0]
assert row['time']=='14:30' and row['status']=='unconfirmed' and row['score']==[None,None]
rows,receipt=badminton_ai_fixture(lambda m,t,c,d:m.update(matchTime=1798304400,sportId=2))
assert not rows and receipt['receivedByDay']=={'2026-12-27':1}
row=badminton_ai_fixture(lambda m,t,c,d:m.update(bmScores=dict(ft=[0,3],p1=[16,21],p2=[17,21],p3=[19,21])),
                         visible=lambda board:board.replace('>2</span>','>3</span>'))[0][0]
assert row['bestOf']==5 and row['winner']==2 and row['gamePointTarget']==21
print('PASS: public badminton native sport, team tie exclusion, both partner IDs, FT proof and walkover quarantine')
