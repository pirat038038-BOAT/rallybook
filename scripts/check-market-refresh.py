"""Offline regression checks for resumable market import and lossless migration."""
import copy,datetime as dt,gzip,io,json,pathlib,runpy,tempfile,types
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];R=runpy.run_path(str(ROOT/'scripts/refresh-market-odds.py'));G=R['refresh'].__globals__;now=dt.datetime.now(ZoneInfo('Asia/Bangkok'));today=now.date();old=(now-dt.timedelta(days=8)).isoformat();row=['te-1',None,'e','a','b','completed',1,'6-2 6-2',[None,None],None,'singles']
assert R['eligible']({'checkedAt':old,'quotes':1,'markets':{'moneyline':1}},row,today-dt.timedelta(days=20),today,now)
assert not R['eligible']({'checkedAt':now.isoformat(),'quotes':1,'markets':{k:1 for k in R['CORE']}},row,today,today,now)
assert R['eligible'](None,row,today,today,now)
# Coverage hints are scoped to the same date and canonical eligible IDs.
audit={'auditState':'checked','date':today.isoformat(),'generatedAt':now.isoformat(),
       'days':[{'date':today.isoformat(),'state':'checked','columns':{
           'round':{'state':'below_target','eligibleMatchIds':['te-1','te-2'],'missingMatchIds':['te-1','te-3']},
           'careerHighA':{'state':'below_target','eligibleMatchIds':['te-1'],'missingMatchIds':['te-1']},
           'surface':{'state':'met','eligibleMatchIds':['te-1'],'missingMatchIds':['te-1']}}}]}
hints=R['column_audit_hints'](audit,today,now)
assert hints=={(today,'te-1'):{'round'}}
assert R['column_audit_hints']({**audit,'generatedAt':(now-dt.timedelta(hours=3)).isoformat()},today,now)=={}
assert R['column_audit_hints']({**audit,'generatedAt':(now+dt.timedelta(seconds=1)).isoformat()},today,now)=={}
detailrow=copy.deepcopy(row);detailrow[5]='scheduled'
assert R['column_audit_priority'](hints,{},detailrow,{},today,today,now)==3
assert R['column_audit_priority'](hints,{'lastError':'failure'},detailrow,{},today,today,now)==0
assert R['column_audit_priority'](hints,{},detailrow,{},today+dt.timedelta(days=1),today,now)==0

# V2.6: audited missing pairs receive one bounded bonus only while eligible.
priceaudit=copy.deepcopy(audit)
priceaudit['days'][0]['columns']['priceAB']={'state':'below_target','eligibleMatchIds':['te-1'],'missingMatchIds':['te-1']}
pricehints=R['column_audit_hints'](priceaudit,today,now)
assert pricehints[(today,'te-1')]=={'round','priceAB'}
bonus=R['audited_price_gap_priority']
assert bonus(pricehints,{},detailrow,today,today,now)==6
assert bonus(pricehints,{'winnerComplete':True},detailrow,today,today,now)==0
assert bonus(pricehints,{'lastError':'failure'},detailrow,today,today,now)==0
assert bonus(pricehints,{},detailrow,today+dt.timedelta(days=1),today,now)==0
filled=copy.deepcopy(detailrow);filled[8]=[1.5,2.5]
assert bonus(pricehints,{},filled,today,today,now)==0
terminal=copy.deepcopy(detailrow);terminal[5]='completed'
assert bonus(pricehints,{},terminal,today,today,now)==0

with tempfile.TemporaryDirectory() as temp:
 root=pathlib.Path(temp);D=root/'dist';OUT=D/'markets';state=root/'data/state.json.gz';cache=root/'cache';cache.mkdir();G.update(D=D,OUT=OUT,STATE=state,CACHE=cache)
 def save(p,o):R['save'](p,o)
 day=today.isoformat();matches=[];players={'a':{'url':'https://www.tennisexplorer.com/player/a/','name':'A'},'b':{'url':'https://www.tennisexplorer.com/player/b/','name':'B'}}
 players.update({'ab':{'url':'https://www.tennisexplorer.com/doubles-team/a/b/','members':[players['a'],players['b']]},'cd':{'url':'https://www.tennisexplorer.com/doubles-team/c/d/','members':[{'url':'https://www.tennisexplorer.com/player/c/'},{'url':'https://www.tennisexplorer.com/player/d/'}]}})
 cats=[('men','singles'),('women','singles'),('men','doubles'),('women','doubles'),('mixed','doubles')]
 for n,(gender,discipline) in enumerate(cats,1):
  r=copy.deepcopy(row);r[0]='te-'+str(n);r[5]='scheduled';r[10]=discipline;r.extend(['source',day,[],[],gender,{}]);matches.append(r)
  if discipline=='doubles':r[3:5]=['ab','cd']
 save(D/'daily/dates'/(day+'.json.gz'),{'date':day,'matches':matches,'players':players,'events':{'e':{'gender':'men'}}})
 original={'id':'te-1','day':day,'category':'men-singles','discipline':'singles','participantProof':[[players['a']['url']],[players['b']['url']]],'source':'https://www.tennisexplorer.com/match-detail/?id=1','checkedAt':old,'sourceHash':'original-proof','markets':{k:[] for k in R['CORE']+['oddEven']}};original['markets']['moneyline']=[{'id':'one','period':'match','unit':'winner','line':'','outcomes':['A','B'],'bookmakers':[{'name':'Source','selections':{'A':{'price':2},'B':{'price':2}}}]}]
 save(OUT/'matches/te-1.json.gz',original);save(OUT/'index.json',{'matches':{'te-1':{'day':day,'category':'men-singles','checkedAt':old,'quotes':1,'markets':{'moneyline':1}}}})
 def parse(body,people,mid,checked):return {'id':mid,'participantProof':[sorted(original_parser['expected_members'](p)) for p in people],'checkedAt':checked,'sourceHash':'new-proof','markets':{k:[] for k in R['CORE']+['oddEven']},'marketStatus':{k:{'state':'not_offered'} for k in R['CORE']}}
 original_parser=G['M'];G['M']={**original_parser,'parse':parse};calls=[]
 def source(req,timeout):calls.append(req.full_url);return io.BytesIO(b'public verified fixture')
 real=G['urllib'].request.urlopen;G['urllib'].request.urlopen=source
 try:
  result=R['refresh'](limit=5,seconds=20)
  assert result['checkedMatches']==5 and result['archiveMatches']==5 and len(calls)==5
  assert len(result['categories'])==5 and not (OUT/'matches/te-1.json.gz').exists()
  d=R['read'](OUT/'dates'/(day+'.json.gz'));retained=d['matches']['te-1'];assert retained['markets']['moneyline']==original['markets']['moneyline'];assert retained['retainedMarkets']['moneyline']['checkedAt']==old
  persisted=R['read'](state);assert len(persisted['matches'])==5
  assert R['refresh'](limit=5,seconds=0)['attemptedThisRun']==0
  assert R['read'](OUT/'dates'/(day+'.json.gz'))==d
  # A failed retry preserves evidence and records an actionable failure separately.
  for f in cache.glob('*'):f.unlink()
  def failed(req,timeout):raise OSError('fixture outage')
  G['urllib'].request.urlopen=failed
  before=copy.deepcopy(d);r=R['refresh'](limit=5,seconds=20,force=True);assert r['errors'];after=R['read'](OUT/'dates'/(day+'.json.gz'));assert after['matches']['te-1']['markets']==before['matches']['te-1']['markets'];assert after['matches']['te-1']['checkedAt']==before['matches']['te-1']['checkedAt'];assert after['matches']['te-1']['lastError']=='fixture outage'
 finally:
  G['urllib'].request.urlopen=real
  G['M']=original_parser
print('All five disciplines without aggregate prices, migration, durable progress, missing-market retention and provider failure preservation passed')


# V7: round-gap reservation is part of the existing urgent half, not a
# new request allowance. Preserve the untimed and future lanes and cooldown.
roundrow=['te-900','08:00','e','a','b','scheduled',None,None,[1.5,2.5],None,'singles','Thailand',today.isoformat(),[1,2],[],'men',{}]
round_eligible=R['round_gap_recovery_eligible']
assert round_eligible({},roundrow,today,today,now)
assert not round_eligible({'checkedAt':now.isoformat()},roundrow,today,today,now)
assert not round_eligible({'lastError':'source failed'},roundrow,today,today,now)
assert not round_eligible({},roundrow,today+dt.timedelta(days=1),today,now)
for label in ('R16','Q-R16','unsupported label'):
    changed=copy.deepcopy(roundrow);changed[9]=label
    assert not round_eligible({},changed,today,today,now)
changed=copy.deepcopy(roundrow);changed[16]['matchFields']={'round':'Q1'}
assert not round_eligible({},changed,today,today,now)
changed=copy.deepcopy(roundrow);changed[16]['catalogueTournamentConflict']=True
assert not round_eligible({},changed,today,today,now)
jobs=[]
for i in range(40):
    day=today if i<35 else today+dt.timedelta(days=1)
    mid='te-'+str(1000+i)
    jobs.append((0 if i<35 else 1,'2026-12-01T00:00:00+07:00',mid,day.isoformat(),roundrow,{}, {},'men-singles',100 if i<30 else 1))
round_ids={'te-1030','te-1031','te-1032','te-1033'}
untimed={'te-1034'}
selected=R['hourly_order'](jobs,today,20,untimed,round_ids)
assert len(selected)==20 and len({x[0] for x in selected})==20
assert selected[0][0]=='te-1034' and selected[4][0]=='te-1030' and selected[14][0]=='te-1031'
assert selected[9][1]==selected[19][1]==(today+dt.timedelta(days=1)).isoformat()
assert len(R['hourly_order'](jobs,today,5,untimed,round_ids))==5
duplicate=tuple([*jobs[30][:-1],999])
assert 'te-1030' not in {x[0] for x in R['hourly_order'](jobs+[duplicate],today,20,untimed,round_ids)}
print('PASS: bounded round-gap reservation, unchanged request cap, cooldown, duplicate isolation and future/untimed reservations.')


# V8: missing specific surface uses existing requests; MIXED alone is
# not a specific court, and a verified court does not need another request.
surface_eligible=R['surface_gap_recovery_eligible']
assert surface_eligible({},roundrow,{'surface':'MIXED'},today,today,now)
assert surface_eligible({},roundrow,{'surface':'HARD','venue':'I'},today,today,now)
assert not surface_eligible({},roundrow,{'surface':'HARD','venue':'I','surfaceSource':'https://example.invalid'},today,today,now)
assert not surface_eligible({},roundrow,{'surface':'CLAY'},today,today,now)
assert not surface_eligible({'lastError':'failed'},roundrow,{},today,today,now)
assert not surface_eligible({'checkedAt':now.isoformat()},roundrow,{},today,today,now)
assert not surface_eligible({},roundrow,{},today+dt.timedelta(days=1),today,now)
bound=copy.deepcopy(roundrow)
bound[16]['matchFields']={'matchId':bound[0],'participants':bound[3:5],'sourceDate':bound[12],
    'discipline':bound[10],'source':'https://www.tennisexplorer.com/match-detail/?id=900','surface':'GRASS'}
assert not surface_eligible({},bound,{'surface':'MIXED'},today,today,now)
bound[16]['matchFields']['participants']=['a','c']
assert not surface_eligible({},bound,{},today,today,now)
surface_ids={'te-1030','te-1032','te-1033'}
selected=R['hourly_order'](jobs,today,20,untimed,round_ids,surface_ids)
assert len(selected)==20 and len({x[0] for x in selected})==20
assert selected[0][0]=='te-1034' and selected[4][0]=='te-1030' and selected[14][0]=='te-1031'
assert selected[6][0]=='te-1032' and selected[16][0]=='te-1033'
assert selected[9][1]==selected[19][1]==(today+dt.timedelta(days=1)).isoformat()
print('PASS: specific-court reservation, no duplicated round requests, unchanged budget and future allocation.')


# V10: protect tomorrow through D+3 even when today's board is large.
future_jobs=[]
for i in range(90):
    offset=0 if i<60 else 1+(i-60)//10
    day=today+dt.timedelta(days=offset)
    future_jobs.append((offset,'2026-12-01T00:00:00+07:00','te-'+str(5000+i),
        day.isoformat(),roundrow,{}, {},'men-singles',i%10))
planned=R['hourly_order'](future_jobs,today,30)
assert len(planned)==len({x[0] for x in planned})==30
assert [planned[i][1] for i in (3,9,13,19,23,29)]==[
    (today+dt.timedelta(days=n)).isoformat() for n in (1,2,3,1,2,3)]
assert planned[3][0]=='te-5069' and planned[9][0]=='te-5079' and planned[13][0]=='te-5089'
assert sum(x[1]==today.isoformat() for x in planned)==24
short=R['hourly_order'](future_jobs,today,5)
assert len(short)==5 and short[3][1]==(today+dt.timedelta(days=1)).isoformat()
only_today=R['hourly_order'](future_jobs[:60],today,30)
assert len(only_today)==30 and all(x[1]==today.isoformat() for x in only_today)
print('PASS V10: 20% upcoming reservation, early future slot, three-date rotation, unchanged cap and current-day fallback.')
