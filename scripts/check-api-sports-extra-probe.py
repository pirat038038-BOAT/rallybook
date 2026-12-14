"""Offline checks for private capability probes. No real API calls or credentials."""
import datetime as dt,os,pathlib,runpy
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/api-sports-extra-probe.py'))
stamp=dt.datetime(2026,11,28,1,tzinfo=dt.timezone.utc)
ledger={'days':{}}
assert M['plan'](ledger,stamp,[])==[]
assert M['plan'](ledger,stamp,['basketball'])==['basketball']
assert M['plan'](ledger,stamp,['basketball','volleyball'])==['volleyball']
assert M['plan'](ledger,stamp,['basketball','volleyball'])==[]
assert ledger['days']['2026-11-28']=={'basketball':2,'volleyball':2}
assert M['plan'](ledger,stamp+dt.timedelta(days=1),['volleyball'])==['volleyball']
with patch.dict(os.environ,{},clear=True):
 assert M['active']()==[]
with patch.dict(os.environ,{'API_SPORTS_FREE_KEY':'offline-test','API_BASKETBALL_FREE_PROBE_APPROVED':'yes'},clear=True):
 assert M['active']()==['basketball']
assert M['upcoming_game']([{'id':1,'status':{'short':'FT'}},{'id':2,'status':{'short':'NS'}}])==2
assert M['upcoming_game']([{'id':True,'status':{'short':'NS'}},{'id':3,'status':None}]) is None
shape=M['odds_shape']([{'bookmakers':[{'name':'private','bets':[{'values':[{'odd':'2.0'}]}]}],'update':'2026-11-28'},{}])
assert shape=={'oddsEntries':2,'entriesWithBookmakers':1,'entriesWithSourceUpdateField':1}
g=M['collect_one'].__globals__
with patch.dict(g,{'fetch':lambda *a: []}):
 assert M['collect_one']('volleyball',stamp)['status']=='no_upcoming_game'
def fake_fetch(sport,path,params,report,day):
 report['requests']+=1
 return [{'id':2,'status':{'short':'NS'}}] if path=='/games' else [{'bookmakers':[{}]}]
with patch.dict(g,{'fetch':fake_fetch}):
 r=M['collect_one']('basketball',stamp)
 assert r['status']=='ok' and r['requests']==2 and r['entriesWithSourceUpdateField']==0
 assert 'bookmakers' not in r and 'gameId' not in r
for name in ('api-sports-extra-probe.py','run-github-refresh.py'):
 p=ROOT/'scripts'/name;compile(p.read_text(),str(p),'exec')
print('PASS: daily quota, explicit opt-in, upcoming-game selection, sanitized private metadata, no real network calls.')


# Shared quota cap, no automatic activation and deterministic rotation.
l={'days':{'2026-11-28':{'basketball':2}}}
for hour in range(24):
 t=stamp.replace(hour=hour)
 M['reserve_import_slots'](l,t,['basketball','volleyball'])
 assert M['reserve_import_slots'](l,t,['basketball','volleyball'])==[]
assert sum(v.get('basketball',0) for v in l['importSlots'].values())==46
assert sum(v.get('volleyball',0) for v in l['importSlots'].values())==48
assert M['plan'](l,stamp,['volleyball'])==[]
with patch.dict(os.environ,{'API_SPORTS_FREE_KEY':'offline-test','API_BASKETBALL_FREE_PROBE_APPROVED':'yes'},clear=True):
 assert M['public_sports']()==[]
with patch.dict(os.environ,{'API_SPORTS_FREE_KEY':'offline-test','API_BASKETBALL_FREE_AND_PUBLICATION_APPROVED':'yes'},clear=True):
 assert M['public_sports']()==['basketball']
links={'1':({'leagueId':'8','season':'2026'},{}),'2':({'leagueId':'8','season':'2026'},{}),'3':({'leagueId':'9','season':'2026'}, {})}
day='2026-11-28'
key,params,seen=M['choose_target'](links,'basketball',{},day)
assert key==('8','2026') and params=={'league':'8','season':'2026'}
assert M['choose_target'](links,'basketball',{'date':day,'keys':['8|2026']},day)[0]==('9','2026')
assert M['choose_target'](links,'volleyball',{},day)[1]=={'game':'1'}
priority_links={sid:(source,{'id':'vb-'+sid}) for sid,(source,row) in links.items()}
assert M['choose_target'](priority_links,'volleyball',{},day,{'vb-1'})[1]=={'game':'2'}
assert M['choose_target'](priority_links,'volleyball',{'date':day,'keys':['2']},day,{'vb-1'})[1]=={'game':'3'}
# Synthetic contract tests; no claim about real account or source shape.
import tempfile
I=runpy.run_path(str(ROOT/'scripts/api-sports-extra-import.py'))
game={'id':1,'date':'2026-11-28T12:00:00Z','league':{'id':8,'name':'Test League','season':'2026'},'teams':{'home':{'name':'Team A'},'away':{'name':'Team B'}},'status':{'short':'NS'}}
row={'id':'m1','a':'Team B','b':'Team A','start':game['date'],'competition':'Test League','date':day,'status':'scheduled'}
odds={'game':{'id':1},'league':{'id':8,'season':'2026'},'update':'2026-11-28T00:30:00Z','bookmakers':[{'name':'Example','bets':[{'id':1,'name':'Home/Away','values':[{'value':'Home','odd':'1.8'},{'value':'Away','odd':'2.0'}]},{'id':2,'name':'Total Points','values':[{'value':'Over 155.5','odd':'1.9'},{'value':'Under 155.5','odd':'1.9'}]}]}]}
for sport in ('basketball','volleyball'):
 link=I['eligible_links']([game],[row],sport)
 assert list(link)==['1'] and link['1'][1]['_movioddsReversed']
 assert I['eligible_links']([game,game],[row],sport)=={}
 assert I['eligible_links']([game],[{**row,'status':'completed'}],sport)=={}
 assert I['eligible_links']([game],[{**row,'competition':'Other'}],sport)=={}
 with tempfile.TemporaryDirectory() as tmp:
  d=pathlib.Path(tmp)
  assert I['import_rows']([{**odds,'update':None}],link,sport,stamp,d)['unconfirmedUpdate']==1
  assert I['import_rows']([{**odds,'league':{'id':99}}],link,sport,stamp,d)['identityConflict']==1
  assert I['import_rows']([odds],link,sport,stamp,d)['newRecords']==4
  p=d/'odds-history'/sport/(day+'.json.gz');saved=I['read'](p,{})['records']
  assert all(r['checkedAt']=='2026-11-28T00:30:00+00:00' and r['provider']==I['SPORTS'][sport] and r['quotedAt'] is None for r in saved)
  assert next(r for r in saved if r['market']=='moneyline' and r['selection']=='B')['price']==1.8
  assert I['import_rows']([odds],link,sport,stamp,d).get('newRecords',0)==0
  assert I['import_rows']([odds],link,sport,stamp.replace(hour=13),d)['unconfirmedUpdate']==1
  assert len(I['read'](p,{})['records'])==4
 source,bound=link['1']
 assert I['quote']({'name':'1st Quarter Winner'},{'value':'Home','odd':'1.8'},source,bound,'Example',sport,stamp,stamp) is None
 assert I['quote']({'name':'Home/Away'},{'value':'Home','odd':'1.8','suspended':True},source,bound,'Example',sport,stamp,stamp) is None
print('PASS: opt-in public adapter quota, basketball league batching, volleyball game rotation, strict matching, timestamp rejection, A/B reversal and archive idempotence.')

# Basketball gaps prioritize actual full-match completeness and future fixtures
# without increasing the reserved request count or enabling the optional API.
P=runpy.run_path(str(ROOT/'scripts/basketball-api-gap-priority.py'))
d='2026-11-28';d2='2026-11-29'
def bb(mid,day):
 return {'id':mid,'date':day,'status':'scheduled','start':day+'T18:00:00+07:00','a':'A','b':'B'}
t=dt.datetime.fromisoformat(d+'T10:00:00+07:00')
b=[bb('one',d),bb('two',d)]
def bq(sel,**kw):
 return dict({'matchId':'one','a':'A','b':'B','market':'moneyline','period':'match','unit':'winner','line':'','selection':sel,'price':1.9,'provider':'MoviOdds','bookmaker':'Book','source':'https://moviodds.com/','phase':'source_display','checkedAt':d+'T09:45:00+07:00','observationBasis':'market_polled_at'},**kw)
pair=[bq('A'),bq('B')]

# API handicap stores the A-oriented line, with each original signed side.
def api_spread(sel,label,**kw):
 return bq(sel,**dict({'market':'handicap','unit':'points','line':-5.5,'provider':'API-Basketball','source':'https://api-sports.io/sports/basketball','sourceMatchId':'1','sourceSelectionId':label,'observationBasis':'provider_snapshot_update'},**kw))
def spread_grade(records):
 return P['grades'](b,records,d,t)['one']['handicap']
ha=api_spread('A','12:Home -5.5')
hb=api_spread('B','12:Away +5.5')
assert spread_grade([ha,hb])==0
assert spread_grade([api_spread('A','12:Away -5.5'),api_spread('B','12:Home +5.5')])==0
for label in ('12:Away -5.5','12:Home +5.5','13:Away +5.5','12:Away +6.5','12:Away','',None):
 assert spread_grade([ha,dict(hb,sourceSelectionId=label)])==2
assert spread_grade([ha,dict(hb,bookmaker='Other')])==2
assert spread_grade([ha,dict(hb,checkedAt=d+'T09:46:00+07:00')])==2
assert spread_grade([ha,dict(hb,line=5.5)])==2
assert spread_grade([ha,dict(hb,period='quarter-1')])==2
assert spread_grade([ha,hb,dict(ha,price=2.1)])==2
assert spread_grade([dict(q,checkedAt=d+'T08:30:00+07:00') for q in (ha,hb)])==1
assert spread_grade([bq(sel,market='handicap',unit='points',line=-5.5) for sel in ('A','B')])==0
print('PASS API basketball signed handicap pairing, reversal, market identity, source time and conflicting price rejection')

# Totals require the exact same unsigned point line and native market ID.
def api_total(sel,label,**kw):
 return bq(sel,**dict({'market':'totals','unit':'points','line':155.5,'provider':'API-Basketball','source':'https://api-sports.io/sports/basketball','sourceMatchId':'1','sourceSelectionId':label,'observationBasis':'provider_snapshot_update'},**kw))
def total_grade(records):
 return P['grades'](b,records,d,t)['one']['totals']
over=api_total('Over','15:Over 155.5')
under=api_total('Under','15:Under 155.5')
assert total_grade([over,under])==0
for raw in ('15:Under 156.5','15:Over 155.5','16:Under 155.5','15:Under -155.5','15:Under','',None):
 assert total_grade([over,dict(under,sourceSelectionId=raw)])==2
for patch in ({'line':156.5},{'unit':'sets'},{'bookmaker':'Other'},{'period':'quarter-1'},{'checkedAt':d+'T09:46:00+07:00'},{'sourceMatchId':'2'}):
 assert total_grade([over,dict(under,**patch)])==2
assert total_grade([over,under,dict(over,price=2.1)])==2
assert total_grade([dict(q,checkedAt=d+'T08:30:00+07:00') for q in (over,under)])==1
assert total_grade([bq(sel,market='totals',unit='points',line=155.5) for sel in ('Over','Under')])==0
print('PASS API basketball native totals pairing, threshold and selection binding, scope and conflicting price rejection')


assert P['weights'](b,[],d,t)=={'one':8,'two':8}
assert P['weights'](b,pair,d,t)=={'one':6,'two':8}
assert P['weights'](b,pair+[bq('A',price=2.1)],d,t)['one']==8
assert P['weights'](b,[dict(x,observationBasis='last_price_change') for x in pair],d,t)['one']==7
assert P['weights'](b,[dict(x,period='quarter-1') for x in pair],d,t)['one']==8
assert P['weights'](b,[dict(x,inPlay=True) for x in pair],d,t)['one']==8
assert P['weights'](b+[b[0]],pair,d,t)=={'two':8}
# An exact local date and unambiguous team/fixture identity are prerequisites.
wrong_bangkok_day={**b[0],'start':d2+'T00:01:00+07:00'}
assert set(P['upcoming']([wrong_bangkok_day,b[1]],d,t))=={'two'}
utc_same_day={**b[0],'start':d+'T11:00:00Z'}
assert set(P['upcoming']([utc_same_day,b[1]],d,t))=={'one','two'}
for malformed in ({'a':'  '},{'a':['A']},{'b':' a '}):
 assert set(P['upcoming']([{**b[0],**malformed},b[1]],d,t))=={'two'}
assert not P['upcoming']([{**b[0],'id':123},{**b[1],'id':'123'}],d,t)
assert not P['upcoming']([{**b[0],'id':'  ' }],d,t)

boards={d:b,d2:[bb('three',d2)]}
assert P['choose_date'](boards,t)==d
assert P['choose_date'](boards,t.replace(hour=11))==d2
assert P['choose_date'](boards,t.replace(hour=23))==d2
assert P['choose_date']({},t) is None
cursor=P['update_cursor']({'date':d,'keys':['8|2026']},d2,[],'9|2026',d)
assert P['cursor_for'](cursor,d)['keys']==['8|2026']
assert P['cursor_for'](cursor,d2)['keys']==['9|2026']
assert P['cursor_for'](P['update_cursor'](cursor,d2,['9|2026'],'10|2026',d2),d)=={}
weighted_links={'1':({'leagueId':'8','season':'2026'},{'id':'one'}),'2':({'leagueId':'9','season':'2026'},{'id':'two'})}
assert M['choose_target'](weighted_links,'basketball',{},d,gap_weights={'one':4,'two':6})[0]==('9','2026')
assert M['choose_target'](weighted_links,'basketball',{'date':d,'keys':['9|2026']},d,gap_weights={'one':4,'two':6})[0]==('8','2026')
print('PASS: basketball full-match gap priority, today/tomorrow rotation, duplicate exclusion and independent date cursors.')

assert P['choose_date'](boards,t,{d:{'one':0,'two':0},d2:{'three':5}})==d2
assert P['choose_date'](boards,t,{d:{'one':0,'two':0},d2:{'three':0}}) is None
assert P['cursor_for'](cursor,d2,d)['keys']==['9|2026']
assert P['cursor_for'](cursor,d2,d2)=={}
new_cursor=P['update_cursor'](cursor,d2,[],'9|2026',d2)
assert P['cursor_for'](new_cursor,d2,d2)['keys']==['9|2026']
# Do not narrow the candidate index before association: an ineligible nearby
# fixture must veto the otherwise apparently unique source mapping.
ambiguous=[row,{**row,'id':'m2','status':'completed','start':'2026-11-28T12:20:00Z'}]
assert I['eligible_links']([game],ambiguous,'basketball')=={}
print('PASS: no unnecessary requests, same-day cursor reset, full identity index ambiguity guard.')

# Same-day odds refresh after the first pass: bounded by the existing second
# request slot, a four-hour scope cooldown, and the upstream denial filter.
r1=P['update_cursor']({},d,[],'8|2026',d,t)
r2=P['update_cursor'](r1,d,['8|2026'],'9|2026',d,t+dt.timedelta(hours=1))
entry=P['cursor_for'](r2,d,d)
retry=M['basketball_retry_target']
weights={'one':4,'two':6}
assert retry(weighted_links,entry,d,weights,P,t+dt.timedelta(hours=3,minutes=59))[0] is None
assert retry(weighted_links,entry,d,weights,P,t+dt.timedelta(hours=4))==(('8','2026'),{'league':'8','season':'2026'},['8|2026','9|2026'])
assert retry(weighted_links,entry,d,weights,P,t+dt.timedelta(hours=5))[0]==('9','2026')
assert retry(weighted_links,entry,d,{'one':0,'two':0},P,t+dt.timedelta(hours=6))[0] is None
assert retry({},entry,d,weights,P,t+dt.timedelta(hours=6))[0] is None
assert retry(weighted_links,{'date':d,'keys':['8|2026','9|2026']},d,weights,P,t+dt.timedelta(hours=6))[0] is None
bad={**entry,'attemptedAt':{'8|2026':'bad','9|2026':(t+dt.timedelta(hours=9)).isoformat()}}
assert retry(weighted_links,bad,d,weights,P,t+dt.timedelta(hours=6))[0] is None
renew=P['update_cursor'](r2,d,entry['keys'],'8|2026',d,t+dt.timedelta(hours=4))
assert P['retry_keys'](P['cursor_for'](renew,d,d),t+dt.timedelta(hours=5))=={'9|2026'}
assert P['cursor_for'](renew,d,d2)=={}
print('PASS: four-hour basketball scope retry, preserved cursor and no retries of complete or cooldown-filtered fixtures.')


# Odd/even is a separate explicit full-match pair, not a winner or a quarter.
odd=[bq(k,market='oddEven',unit='winner') for k in ('Odd','Even')]
assert P['weights'](b,pair+odd,d,t)=={'one':4,'two':8}
assert P['weights'](b,pair+odd[:1],d,t)['one']==6
assert P['weights'](b,pair+[dict(q,unit='points') for q in odd],d,t)['one']==4
assert P['weights'](b,pair+[dict(q,period='quarter-1') for q in odd],d,t)['one']==6
assert P['weights'](b,pair+[dict(q,line=1) for q in odd],d,t)['one']==6
summary=P['summarize'](P['grades'](b,pair+odd,d,t))
assert summary['moneyline']==summary['oddEven']=={'missing':1,'stale':0,'fresh':1}
assert summary['totals']==summary['handicap']=={'missing':2,'stale':0,'fresh':0}
assert P['summarize'](P['grades'](b,[dict(q,observationBasis='last_price_change') for q in odd],d,t))['oddEven']=={'missing':1,'stale':1,'fresh':0}
print('PASS: explicit full-match odd/even priority and per-market missing/stale/fresh report.')
# The live selector uses a separate weighted policy; raw coverage is unchanged.
graded={'one':{'moneyline':2,'handicap':0,'totals':0,'oddEven':0},
        'two':{'moneyline':0,'handicap':2,'totals':2,'oddEven':2}}
weighted=P['recovery_weights'](graded)
assert weighted=={'one':8,'two':6}
assert M['choose_target'](weighted_links,'basketball',{},d,gap_weights=weighted)[0]==('8','2026')
assert M['choose_target'](weighted_links,'basketball',{'date':d,'keys':['8|2026']},d,gap_weights=weighted)[0]==('9','2026')
# Equal weighted basketball scopes select earliest remaining scope first.
timed={sid:(src,{**row,'start':d+('T15:00:00+07:00' if sid=='1' else 'T11:00:00+07:00')}) for sid,(src,row) in weighted_links.items()}
select=M['choose_target']
assert select(timed,'basketball',{},d,gap_weights={'one':8,'two':8})[0]==('9','2026')
assert select(timed,'basketball',{},d,gap_weights={'one':9,'two':8})[0]==('8','2026')
assert select(timed,'basketball',{'date':d,'keys':['9|2026']},d,gap_weights={'one':8,'two':8})[0]==('8','2026')
for invalid in ('invalid',d+'T09:00:00',None):
 bad={**timed,'2':(timed['2'][0],{**timed['2'][1],'start':invalid})}
 assert select(bad,'basketball',{},d,gap_weights={'one':8,'two':8})[0]==('8','2026')
print('PASS basketball equal-weight earliest kickoff tie-break, existing priority and cursor preserved')
assert P['recovery_weights']({'one':dict.fromkeys(P['EXPECTED'],0)})=={'one':0}
assert P['recovery_weights']({'one':{'moneyline':1,'handicap':0,'totals':0,'oddEven':0}})=={'one':4}
assert P['summarize'](graded)['moneyline']=={'missing':1,'stale':0,'fresh':1}
assert P['recovery_weights'](P['grades'](b,pair,d,t))=={'one':6,'two':14}
# Boost only upcoming missing/stale winner pairs near kickoff.
near=[{**b[0],'start':d+'T10:59:00+07:00'},b[1]]
assert P['deadline_weights'](graded,near,d,t)=={'one':16,'two':6}
within3=[{**b[0],'start':d+'T13:00:00+07:00'},b[1]]
assert P['deadline_weights'](graded,within3,d,t)=={'one':12,'two':6}
after3=[{**b[0],'start':d+'T13:00:01+07:00'},b[1]]
assert P['deadline_weights'](graded,after3,d,t)==weighted
assert P['deadline_weights'](P['grades'](near,pair,d,t),near,d,t)['one']==6
assert P['deadline_weights'](P['grades'](near,[],d,t),near,d,t)['one']==22
assert P['deadline_weights'](graded,[{**b[0],'start':t.isoformat()},b[1]],d,t)==weighted
assert P['summarize'](graded)['moneyline']=={'missing':1,'stale':0,'fresh':1}

# A single malformed upstream record cannot halt all subsequent league requests.
for field in ['matchId','market','selection','stage','sourceMatchId','observationBasis','phase']:
 assert P['weights'](b,[dict(pair[0],**{field:[]}),pair[1]],d,t)=={'one':8,'two':8},field
assert P['weights'](b+[None,[],{'id':[]}],pair,d,t)=={'one':6,'two':8}
assert P['weights'](b,[dict(x,stage='In Play') for x in pair],d,t)=={'one':8,'two':8}
assert P['weights'](b,[dict(x,stage=' LIVE ') for x in pair],d,t)=={'one':8,'two':8}
print('PASS: malformed archive row isolation and normalized in-play rejection.')

# A prior no-price response must not permanently block a scheduled match.
# Revisit only missing-price fixtures after the first rotation is exhausted.
checked={'date':day,'keys':['1','2','3']}
key,params,seen,restarted=M['volleyball_retry_target'](priority_links,checked,day,{'vb-1','vb-2'})
assert (key,params,seen,restarted)==(('3',),{'game':'3'},['1','2'],True)
assert M['volleyball_retry_target'](priority_links,checked,day,{'vb-1','vb-2','vb-3'})[0] is None
assert M['volleyball_retry_target'](priority_links,{'date':day,'keys':['1']},day,{'vb-1'})[0]==('2',)
assert M['volleyball_retry_target']({},checked,day,set())[0] is None
print('PASS volleyball retry rotation after missing price response; existing reservation cap unchanged')
# Keep the ordinary archive validity window unchanged; only selection is proactive.
refresh_scope=M['volleyball_archive_refresh_scope']
pairs={k:{'checkedAt':(stamp-dt.timedelta(seconds=age)).isoformat()} for k,age in [('vb-1',2700),('vb-2',2701),('vb-3',3600),('old',3601),('future',-1)]}
pairs.update(bad={'checkedAt':'bad'},naive={'checkedAt':'2026-11-28T00:00:00'},empty={})
covered,expiring=refresh_scope(pairs,stamp)
assert covered=={'vb-1'} and expiring=={'vb-2','vb-3'}
assert M['volleyball_retry_target'](priority_links,{'date':day,'keys':['1']},day,covered)[0]==('2',)
assert refresh_scope({},stamp)==(set(),set())
# The formerly future timestamp is now 3599 seconds old; time advances.
assert refresh_scope(pairs,stamp+dt.timedelta(hours=1))==(set(),{'future'})
assert refresh_scope(pairs,stamp+dt.timedelta(hours=1,seconds=2))==(set(),set())
print('PASS volleyball API archive near-expiry priority, invalid timestamps, unchanged rotation and no additional quota')

# Reject stale or unconfirmed canonical targets before a reserved odds call.
V=runpy.run_path(str(ROOT/'scripts/volleyball-column-audit.py'))
filter_vb=M['volleyball_current_odds_links']
vb_source={'kickoff_utc':'2026-11-28T03:00:20Z','status':'NS'}
vb_row={'id':'vb-1','aId':'1','bId':'2','date':day,'start':'2026-11-28T10:00:00+07:00','status':'scheduled'}
vb_cases={'good':(vb_source,vb_row),
 'past':(dict(vb_source,kickoff_utc='2026-11-28T00:59:20Z'),dict(vb_row,start='2026-11-28T00:59:00Z')),
 'unconfirmed':(vb_source,dict(vb_row,kickoffConfirmed=False)),
 'conflict':(vb_source,dict(vb_row,sourceConflicts=['disputed'])),
 'placeholder':(vb_source,dict(vb_row,aId='-1')),
 'same':(vb_source,dict(vb_row,bId='1')),
 'naive':(vb_source,dict(vb_row,start='2026-11-28T03:00:00')),
 'wrongday':(vb_source,dict(vb_row,date='2026-11-29')),
 'wrongkickoff':(dict(vb_source,kickoff_utc='2026-11-28T03:01:00Z'),vb_row),
 'live':(vb_source,dict(vb_row,status='live')),
 'started':(dict(vb_source,status='FT'),vb_row)}
valid,excluded=filter_vb(vb_cases,day,stamp,V['valid_team_id'])
assert list(valid)==['good']
assert excluded=={'pastKickoff':1,'unconfirmedFixture':2,'invalidTeamIdentity':2,'invalidKickoff':1,'dateMismatch':1,'kickoffMismatch':1,'notPrematch':2}
assert M['volleyball_retry_target'](valid,{},day,set())[0]==('good',)
assert filter_vb({'good':(vb_source,vb_row)},day,stamp+dt.timedelta(hours=2),V['valid_team_id'])==({}, {'pastKickoff':1})
assert filter_vb({},day,stamp,V['valid_team_id'])==({}, {})
print('PASS volleyball odds target preflight excludes overdue, ambiguous and invalid fixtures; no additional API calls')

# A strictly bound selected quote from another provider can already meet
# the active-price requirement. It should not consume the next odds slot.
native_scope=M['volleyball_native_refresh_scope']
validate=runpy.run_path(str(ROOT/'scripts/sports-context.py'))['volleyball_named_current']
native_row=dict(vb_row,provider='Betapilive',id='betapilive-volleyball-native',prices=[1.8,2.0])
binding={k:native_row[k] for k in ('id','provider','aId','bId','start')}
native_quote={'provider':'MoviOdds','source':'https://example.org/odds','market':'match_winner','phase':'prematch','checkedAt':(stamp-dt.timedelta(seconds=2700)).isoformat(),'sameBookmaker':True,'identityVerified':True,'rowBinding':binding,'sides':[{'price':1.8,'bookmaker':'Book'},{'price':2.0,'bookmaker':'Book'}]}
native_row['priceInfo']=native_quote
assert native_scope({'native':(vb_source,native_row)},stamp,validate)==({native_row['id']},set())
assert native_scope({'native':(vb_source,native_row)},stamp+dt.timedelta(seconds=1),validate)==(set(),{native_row['id']})
assert native_scope({'native':(vb_source,native_row)},stamp+dt.timedelta(seconds=901),validate)==(set(),set())
for patch in ({'rowBinding':None},{'identityVerified':False},{'sameBookmaker':False},{'bookmakerStatus':'not_disclosed'},{'conflict':True},{'phase':'opening'},{'checkedAt':(stamp+dt.timedelta(seconds=1)).isoformat()},{'sides':[None,None]}):
 bad=dict(native_row,priceInfo=dict(native_quote,**patch))
 assert native_scope({'bad':(vb_source,bad)},stamp,validate)==(set(),set()),patch
assert native_scope({'bad':(vb_source,dict(native_row,prices=[2.0,1.8]))},stamp,validate)==(set(),set())
assert native_scope({'bad':(vb_source,dict(native_row,status='live'))},stamp,validate)==(set(),set())
both={'native':(vb_source,native_row),'missing':(vb_source,dict(vb_row,id='missing'))}
covered,expiring=native_scope(both,stamp,validate)
assert M['volleyball_retry_target'](both,{},day,covered)[0]==('missing',)
print('PASS volleyball verified native price coverage preserves quota for uncovered mapped fixtures')




# Distinguish missing and non-free quota headers without exposing arbitrary values.
for headers,reason,limit in [({},'free_plan_headers_unconfirmed','missing'),({'x-ratelimit-requests-limit':'999','x-ratelimit-requests-remaining':'93'},'free_plan_headers_unconfirmed','not_free_100'),({'x-ratelimit-requests-limit':'100','x-ratelimit-requests-remaining':'-1'},'invalid_quota_header','free_100')]:
 report={}
 try:M['check_quota'](headers,report,'/odds');raise AssertionError('unsafe quota header accepted')
 except M['Stop'] as e:assert str(e)==reason
 assert report['quotaChecks'][0]['limit']==limit and 'remaining' not in report
report={};M['check_quota']({'x-ratelimit-requests-limit':'100','x-ratelimit-requests-remaining':'93'},report,'/games')
assert report['remaining']==93 and report['quotaChecks'][0]['remaining']=='valid'
print('PASS: free quota header diagnostics remain fail closed')

# Basketball denial survives date/cursor rotation. Endpoint failures leave other
# endpoints and other sports available; a later retry still checks quota.
cstamp=dt.datetime.fromisoformat('2026-12-01T10:10:00+00:00')
candidates={'1':({'leagueId':'12','season':'2026-2027'},{'id':'one'}),'2':({'leagueId':'14','season':'2026'},{'id':'two'})}
state=M['record_odds_stop']({},('12','2026-2027'),'provider_plan_restricted',cstamp)
assert set(M['available_odds_links'](candidates,state,cstamp+dt.timedelta(days=1)))=={'2'}
assert set(M['available_odds_links'](candidates,state,cstamp+dt.timedelta(days=7)))=={'1','2'}
state=M['record_odds_stop'](state,('14','2026'),'free_plan_headers_unconfirmed',cstamp)
assert M['available_odds_links'](candidates,state,cstamp+dt.timedelta(hours=5))=={}
assert set(M['available_odds_links'](candidates,state,cstamp+dt.timedelta(hours=6)))=={'2'}
assert set(M['available_odds_links'](candidates,{'scopes':{'12|2026-2027':{'checkedAt':'invalid','reason':'provider_plan_restricted'}}},cstamp))=={'1','2'}
assert M['record_odds_stop'](state,('12','2026-2027'),'ignored',cstamp+dt.timedelta(days=8))=={'scopes':{}}
assert M['CAP']==2 and M['PUBLIC_DAY_CAP']==48
# Fake HTTP responses: explicit plan denial must be classified even when headers
# are absent; successful data with identical absent headers is still rejected.
import json as _json
from unittest.mock import patch as _patch
class _Reply:
 def __init__(self,payload):self.payload=payload;self.headers={}
 def __enter__(self):return self
 def __exit__(self,*args):return False
 def read(self,n):return _json.dumps(self.payload).encode()
class _Opener:
 def __init__(self,payload):self.payload=payload
 def open(self,*a,**k):return _Reply(self.payload)
fg=M['fetch'].__globals__
for payload,reason in [({'errors':{'plan':'not available'},'response':[]},'provider_plan_restricted'),({'errors':[],'response':[{'id':1}]},'free_plan_headers_unconfirmed')]:
 report={'requests':0,'mode':'approved_supplement','reservedHour':'2026-12-01T10'}
 with _patch.dict(fg,{'now':lambda:cstamp}),_patch.dict(os.environ,{'API_SPORTS_FREE_KEY':'offline-test'}),_patch.object(fg['urllib'].request,'build_opener',return_value=_Opener(payload)):
  try:M['fetch']('basketball','/odds',{'league':'12','season':'2026-2027'},report,'2026-12-01');raise AssertionError('unconfirmed data accepted')
  except M['Stop'] as e:assert str(e)==reason
 assert report['requests']==1 and report['quotaChecks'][0]['limit']=='missing'
print('PASS basketball persistent scope cooldown, endpoint recovery and explicit denial classification')

# The same two-call budget also gives metadata a chance while odds are pending.
orders=[M['basketball_metadata_order'](h,True) for h in range(24)]
assert sum(bool(x) for x in orders)==6
assert sum('teams' in x for x in orders)==3
assert sum('standings' in x for x in orders)==3
assert M['basketball_metadata_order'](3,True)==()
assert M['basketball_metadata_order'](2,False)==('leagues','standings','teams')
assert M['basketball_metadata_order'](1,False)==('leagues',)
assert M['CAP']==2 and M['PUBLIC_DAY_CAP']==48
# Mock collectors: a selected metadata request uses precisely one second call;
# an already-fresh catalogue and no eligible team scope permit odds fallback.
mg=M['basketball_metadata'].__globals__
calls=[];mp={'league':'12','season':'2026-2027'}
def fake_meta_fetch(sport,path,params,report,day):
 calls.append((sport,path,params));report['requests']+=1;return []
fake_module={'endpoint_pause':lambda *a:None,'choose':lambda *a:mp,'store':lambda *a,**k:{'status':'ok'}}
fake_leagues={'due':lambda *a:False}
# 09:00 UTC = 16:00 Bangkok: dedicated team slot.
with _patch.dict(mg,{'now':lambda:cstamp.replace(hour=9,minute=0),'fetch':fake_meta_fetch}),_patch.object(mg['runpy'],'run_path',return_value=fake_module):
 report={'requests':1}
 assert M['basketball_metadata']([],report,'2026-12-01',True,fake_leagues)
 assert report['requests']==2 and calls==[('basketball','/teams',mp)]
 assert report['status']=='games_and_team_directory'
with _patch.dict(mg,{'now':lambda:cstamp.replace(hour=9,minute=0),'fetch':fake_meta_fetch}),_patch.object(mg['runpy'],'run_path',return_value={'endpoint_pause':lambda *a:None,'choose':lambda *a:None}):
 report={'requests':1}
 assert not M['basketball_metadata']([],report,'2026-12-01',True,fake_leagues)
 assert report['requests']==1
print('PASS basketball metadata reserved rotation, budget and fallback')
# Verify a high-volume league cannot starve unchecked smaller scopes.
for filename,folder,hours in [('api-basketball-team-directory.py','teams',168),('api-basketball-standings.py','standings',6)]:
 mod=runpy.run_path(str(ROOT/'scripts'/filename))
 with tempfile.TemporaryDirectory() as tmp:
  root=pathlib.Path(tmp);games=[{'id':i+1,'league':{'id':12,'season':'2026-2027'}} for i in range(20)]+[{'id':21,'league':{'id':14,'season':'2026-2027'}}]
  target=mod['choose'](root,games,cstamp);assert target['league']=='12'
  # Create a real valid observed cache; an incomplete envelope is not evidence.
  stamp=cstamp-dt.timedelta(hours=hours+1)
  rows=[{'id':1,'name':'Example'}] if folder=='teams' else [[{'position':1,'stage':'Regular Season','group':{'name':'East'},'team':{'id':1,'name':'Example'},'league':{'id':12,'season':'2026-2027'}}]]
  mod['store'](root,target,rows,stamp)
  assert mod['choose'](root,games,cstamp)['league']=='14'
  # Invalid cached envelopes must not suppress a new lookup.
  mod['M']['save'](mod['path'](root,'12','2026-2027'),{'provider':'API-Basketball','leagueId':'12','season':'2026-2027','status':'ok','attemptedAt':cstamp.isoformat()})
  assert mod['choose'](root,games,cstamp)['league']=='12'
print('PASS unchecked league scopes outrank already-observed high-volume leagues')

# Fresh covered fixtures must not consume the remaining free game query,
# even if not yet seen in today's rotation. Expired evidence re-enters.
assert M['volleyball_retry_target'](priority_links,{},day,{'vb-1','vb-2','vb-3'})[0] is None
key,params,seen,restarted=M['volleyball_retry_target'](priority_links,{'date':day,'keys':['3']},day,{'vb-1','vb-2'})
assert (key,params,seen,restarted)==(('3',),{'game':'3'},['1','2'],True)
assert M['volleyball_retry_target'](priority_links,checked,day,{'vb-1','vb-3'})[0]==('2',)
assert M['volleyball_retry_target'](priority_links,{},day,{'vb-1','vb-3'})[0]==('2',)
print('PASS skip already covered volleyball games even before rotation ends; expired prices re-enter')

# Basketball date inputs fail independently before the authorized request.
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp)/'board.json.gz'
 assert P['read_input'](I['M']['read'],p,d,'matches')==({},'missing')
 p.write_bytes(b'bad gzip')
 assert P['read_input'](I['M']['read'],p,d,'matches')==({},'unreadable')
 I['M']['save'](p,None)
 assert P['read_input'](I['M']['read'],p,d,'matches')==({},'wrong_scope')
 I['M']['save'](p,{'sport':'basketball','date':d2,'matches':[]})
 assert P['read_input'](I['M']['read'],p,d,'matches')==({},'wrong_scope')
 I['M']['save'](p,{'sport':'basketball','date':d,'matches':[None]})
 assert P['read_input'](I['M']['read'],p,d,'matches')==({},'invalid_rows')
 I['M']['save'](p,{'sport':'basketball','date':d,'records':{}})
 assert P['read_input'](I['M']['read'],p,d,'records')==({},'invalid_rows')
 I['M']['save'](p,{'sport':'basketball','date':d,'matches':[]})
 assert P['read_input'](I['M']['read'],p,d,'matches')[1]=='ok'
print('PASS basketball corrupt-date isolation and canonical input validation')

# All basketball consumers reject the same malformed or conflicting /games IDs.
assert I['eligible_links']([game,{'id':1}],[row],'basketball')=={}
assert I['eligible_links']([{**game,'timestamp':1}],[row],'basketball')=={}
assert I['eligible_links']([game],[row],'basketball','2026-11-29')=={}
assert I['eligible_links']([game],[{**row,'date':'2026-11-29'}],'basketball')=={}
same_team={**game,'teams':{'home':{'name':'Team A','id':5},'away':{'name':'Team B','id':5}}}
assert I['eligible_links']([same_team],[row],'basketball')=={}
assert I['eligible_links']([game],[row],'basketball',row['date'])
print('PASS basketball shared fixture validation and date-scoped odds eligibility')

# Private basketball reservation evidence distinguishes a quota reservation from
# an actual collector result. No requests, credentials or prices in the marker.
marker=M['basketball_reservation_status'](stamp,stamp,'reserved_not_confirmed')
assert marker['reserved']==2 and 'requests' not in marker and marker['status']=='reserved_not_confirmed'
expired=M['basketball_reservation_status'](stamp,stamp+dt.timedelta(hours=1),'expired_before_collection')
assert expired['requests']==0 and expired['reservedHour']==marker['reservedHour']
completed=M['basketball_reservation_status'](stamp,stamp,'collector_returned',{'status':'stopped','requests':1,'reason':'provider_plan_restricted','secret':'ignore','raw':{'prices':[2]}})
assert completed['collectorStatus']=='stopped' and completed['requests']==1 and completed['reason']=='provider_plan_restricted'
assert 'secret' not in completed and 'raw' not in completed
print('PASS basketball reservation marker distinguishes unconfirmed, expired and returned attempts')

# Spare history is subordinate to the existing reserved request, metadata and odds paths.
# Confirm the fallback remains inside the two-call collector, not a new network loop.
source=(ROOT/'scripts/api-sports-extra-probe.py').read_text()
assert source.index("if basketball_metadata(games,report,day,bool(key),L):return report") < source.index("history=B['spare_history_date']")
assert source.index("  if not key:\n   if sport=='basketball':") < source.index("history=B['spare_history_date']") < source.index("  try:odds=fetch(sport,'/odds'")
assert M['CAP']==2 and M['PUBLIC_DAY_CAP']==48
assert "history=B['spare_history_date'](D,target_date,local_now,calendar_attempts,blocked)" in source
assert source.index("blocked=read_games_date_backoff(local_now)") < source.index("history=B['spare_history_date']")
assert source.index("history=None\n     retry=None\n    if history:report['spareHistoricalDate']=history") > source.index("history=B['spare_history_date']")
assert "retry=None if history else B['recent_result_retry_date'](D,target_date,local_now,calendar_attempts,blocked)" in source
assert "second=history or retry or B['secondary_date'](target_date,local_now)" in source
assert source.index("history=B['spare_history_date']") < source.index("retry=None if history else B['recent_result_retry_date']") < source.index("second_games=secondary_basketball_games(sport,second")
assert "if retry:report['automaticResultRetryDate']=retry" in source
assert "calendar_date=B['reserved_calendar_date'](D,target_date,local_now,calendar_attempts,calendar_blocked)" in source
assert source.index("calendar_blocked=read_games_date_backoff(local_now)") < source.index("calendar_date=B['reserved_calendar_date']")
assert "if calendar_pause and extended_future_date(calendar_date,local_now):calendar_date=None" in source
assert "if calendar_date and calendar_date not in read_games_date_backoff(now()):" in source
print('PASS basketball spare history preserves metadata and odds priority and existing quota')

# A rejected reservation push must never become a provider request.
import subprocess
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);marker_path=root/'marker.json';ledger_path=root/'ledger.json'
 env=M['persist_reservation'].__globals__
 with _patch.dict(env,{'ROOT':root,'LEDGER':ledger_path,'BASKETBALL_RESERVATION_STATUS':marker_path,'now':lambda:cstamp}):
  for failure,stage in [('commit','commit'),('push','push')]:
   calls=[]
   def rejected(*args):
    calls.append(args[0])
    if args[0]==failure:raise subprocess.CalledProcessError(1,['git',failure])
   try:M['persist_reservation'](rejected,cstamp,True)
   except subprocess.CalledProcessError:pass
   else:raise AssertionError('reservation failure swallowed')
   marker=M['read'](marker_path,{})
   assert marker['status']=='reservation_git_failed' and marker['requests']==0 and marker['failedStage']==stage
   assert calls[-1]==failure
  marker_path.unlink()
  calls=[]
  M['persist_reservation'](lambda *args:calls.append(args[0]),cstamp,True)
  assert calls==['config','config','add','add','commit','push'] and not marker_path.exists()
  try:M['persist_reservation'](lambda *args:(_ for _ in ()).throw(OSError('test')),cstamp,False)
  except OSError:pass
  else:raise AssertionError('reservation failure swallowed')
  assert not marker_path.exists()
print('PASS basketball failed Git reservation stage evidence without retrying or spending quota')

# Distinct plan denials are actual provider evidence, not proof all scopes are
# unavailable. Pause endpoint probing temporarily while preserving scope cooldown.
start=dt.datetime.fromisoformat('2026-12-01T12:04:00+00:00')
state={}
for i,(league,hour) in enumerate((('409',0),('12',6),('20',12))):
 t=start+dt.timedelta(hours=hour)
 state=M['record_odds_stop'](state,(league,'2026-2027'),'provider_plan_restricted',t)
 if i<2:assert M['repeated_plan_denial_pause'](state,t) is None
latest=start+dt.timedelta(hours=12);until=latest+dt.timedelta(hours=24)
assert M['repeated_plan_denial_pause'](state,latest)==until
assert M['repeated_plan_denial_pause'](state,until-dt.timedelta(seconds=1))==until
assert M['available_odds_links'](candidates,state,until-dt.timedelta(seconds=1))=={}
assert M['repeated_plan_denial_pause'](state,until) is None
assert set(M['available_odds_links'](candidates,state,until))=={'2'}
assert M['repeated_plan_denial_pause'](state,start) is None
for invalid in (None,[],{'scopes':None},{'scopes':{'bad':{'reason':'provider_plan_restricted','checkedAt':latest.isoformat()}}}):
 assert M['repeated_plan_denial_pause'](invalid,latest) is None
# Repeated failures in the same scope do not count as distinct observations.
single={}
for i in range(3):single=M['record_odds_stop'](single,('12','2026-2027'),'provider_plan_restricted',start+dt.timedelta(hours=i))
assert M['repeated_plan_denial_pause'](single,start+dt.timedelta(hours=2)) is None
print('PASS basketball temporary odds backoff after three distinct recent scope denials')

# Real local Git repositories: no network or providers. A dirty independent
# data file survives a remote advance, but overlapping edits and divergent
# commits fail closed. Quota is read after the fast-forward.
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);origin=root/'origin.git';writer=root/'writer';runner=root/'runner'
 def g(cwd,*args,check=True):
  return subprocess.run(['git',*args],cwd=cwd,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=check)
 g(root,'init','--bare','--initial-branch=main',str(origin))
 g(root,'clone',str(origin),str(writer))
 for who in (writer,):
  g(who,'config','user.name','Test');g(who,'config','user.email','test@example.invalid')
 ledger_rel=M['LEDGER'].relative_to(ROOT);marker_rel=M['BASKETBALL_RESERVATION_STATUS'].relative_to(ROOT)
 (writer/ledger_rel).parent.mkdir(parents=True)
 (writer/ledger_rel).write_text('{"days":{}}')
 (writer/marker_rel).write_text('{}')
 (writer/'independent.txt').write_text('old')
 g(writer,'add','.');g(writer,'commit','-m','base');g(writer,'push','origin','main')
 # Match a shallow Actions checkout and a detached HEAD.
 g(root,'clone','--depth=1',origin.as_uri(),str(runner))
 g(runner,'checkout','--detach')
 g(runner,'config','user.name','Test');g(runner,'config','user.email','test@example.invalid')
 assert M['reservation_preflight'](runner)=='current'
 (runner/'independent.txt').write_text('verified local data')
 (writer/ledger_rel).write_text('{"days":{"2026-11-28":{"basketball":2}}}')
 g(writer,'add','.');g(writer,'commit','-m','remote quota');g(writer,'push','origin','main')
 assert M['reservation_preflight'](runner)=='fast_forwarded'
 assert (runner/'independent.txt').read_text()=='verified local data'
 remote_ledger=M['read'](runner/ledger_rel,{})
 reservation_stamp=dt.datetime(2026,11,28,1,tzinfo=dt.timezone.utc)
 assert remote_ledger['days']['2026-11-28']['basketball']==2
 assert M['plan'](remote_ledger,reservation_stamp,['basketball'])==[]
 assert M['reserve_import_slots'](remote_ledger,reservation_stamp,['basketball'])==['basketball']
 assert M['reserve_import_slots'](remote_ledger,reservation_stamp,['basketball'])==[]
 # A concurrent change to the dirty data file must not be overwritten.
 (writer/'independent.txt').write_text('remote data')
 g(writer,'add','.');g(writer,'commit','-m','overlap');g(writer,'push','origin','main')
 before=g(runner,'rev-parse','HEAD').stdout
 try:M['reservation_preflight'](runner)
 except subprocess.CalledProcessError as exc:assert exc.preflightStage=='fast_forward'
 else:raise AssertionError('dirty overlap must stop')
 assert g(runner,'rev-parse','HEAD').stdout==before
 assert (runner/'independent.txt').read_text()=='verified local data'
 # A stale/divergent local reservation must not be automatically rebased.
 g(runner,'add','independent.txt');g(runner,'commit','-m','local divergence')
 before=g(runner,'rev-parse','HEAD').stdout
 try:M['reservation_preflight'](runner)
 except subprocess.CalledProcessError as exc:assert exc.preflightStage=='ancestor_check'
 else:raise AssertionError('divergent reservation must stop')
 assert g(runner,'rev-parse','HEAD').stdout==before
# Diagnostic stage is a fixed label even when subprocess output contains
# arbitrary confidential information.
preflight_globals=M['reservation_preflight'].__globals__
def fail_git(*args,**kwargs):
 raise subprocess.CalledProcessError(1,args[0],output='PRIVATE_OUTPUT',stderr='PRIVATE_ERROR')
with _patch.object(preflight_globals['subprocess'],'run',side_effect=fail_git):
 try:M['reservation_preflight'](ROOT)
 except subprocess.CalledProcessError as exc:assert exc.preflightStage=='index_clean'
 else:raise AssertionError('preflight accepted failed index')
# Simulate a shallow runner whose first fetch does not expose ancestry.
# Only the fixed, bounded deepen is permitted and a second ancestry check
# must pass before merging. Full clones and changed remote heads fail closed.
def exercise_shallow_preflight(shallow,second_ancestor=True,changed=False):
 calls=[];local='a'*40;target='b'*40;head=local;checks=0;fetches=0
 def git_mock(args,**kwargs):
  nonlocal head,checks,fetches
  cmd=tuple(args[1:]);calls.append(cmd);out=''
  if cmd==('rev-parse','HEAD'):out=head
  elif cmd==('ls-remote','--exit-code','origin','refs/heads/main'):out=target+' refs/heads/main'
  elif cmd[0]=='fetch':fetches+=1
  elif cmd==('rev-parse','FETCH_HEAD'):out='c'*40 if changed and fetches==2 else target
  elif cmd==('rev-parse','--is-shallow-repository'):out='true' if shallow else 'false'
  elif cmd[0]=='merge-base':
   checks+=1
   if checks==1 or not second_ancestor:raise subprocess.CalledProcessError(1,args)
  elif cmd[0]=='merge':head=target
  return subprocess.CompletedProcess(args,0,stdout=out,stderr='')
 with _patch.object(preflight_globals['subprocess'],'run',side_effect=git_mock):
  if shallow and second_ancestor and not changed:
   assert M['reservation_preflight'](ROOT)=='fast_forwarded'
   assert head==target and checks==2
  else:
   try:M['reservation_preflight'](ROOT)
   except (subprocess.CalledProcessError,RuntimeError) as exc:
    assert exc.preflightStage==('main_changed_during_deepen' if changed else 'ancestor_check')
   else:raise AssertionError('unproven ancestry accepted')
   assert head==local and not any(c[0]=='merge' for c in calls)
 assert sum(c[0]=='fetch' and '--deepen=64' in c for c in calls)==int(shallow)
exercise_shallow_preflight(True)
exercise_shallow_preflight(False)
exercise_shallow_preflight(True,False)
exercise_shallow_preflight(True,changed=True)
print('PASS API-Sports reservation fast-forward before quota planning; dirty overlap and divergence fail closed')

# Extended calendar denials are recorded only for actual requests and distinct
# D+2..30 dates. Never infer that today, tomorrow, history or metadata is denied.
t=dt.datetime.fromisoformat('2026-12-02T04:00:00+00:00')
record=M['calendar_denial_result'];pause=M['calendar_denial_pause']
state=record({},'2026-12-07',t,'provider_plan_restricted')
assert pause(state,t) is None
assert pause(record(state,'2026-12-07',t+dt.timedelta(hours=1),'provider_plan_restricted'),t+dt.timedelta(hours=1)) is None
for d in ('2026-12-01','2026-12-02','2026-12-03','2027-01-02'):
 assert record(state,d,t,'provider_plan_restricted')==state
assert record(state,'2026-12-10',t,'http_429')==state
later=t+dt.timedelta(hours=8)
state=record(state,'2026-12-10',later,'provider_plan_restricted')
assert pause(state,later)==t+dt.timedelta(hours=24)
# Once the older evidence expires, two distinct recent denials no longer exist.
assert pause(state,t+dt.timedelta(hours=24)) is None
assert pause(record(state,'2026-12-10',later,'ok'),later) is None
assert pause({'2026-12-10':'bad','2026-12-11':(later+dt.timedelta(hours=1)).isoformat()},later) is None
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);attempt_path=root/'attempts.json';denial_path=root/'denials.json'
 globals_=M['secondary_basketball_games'].__globals__
 def reject(sport,path,params,report,day):
  report['requests']+=1
  raise M['Stop']('provider_plan_restricted')
 def expired(*args):raise M['Stop']('reservation_expired')
 B={'record_calendar_attempt':lambda attempts,date,stamp:{date:stamp.isoformat()}}
 with _patch.dict(globals_,{'now':lambda:t,'fetch':reject,'BASKETBALL_CALENDAR_ATTEMPTS':attempt_path,'BASKETBALL_CALENDAR_DENIALS':denial_path}):
  report={'requests':1}
  try:M['secondary_basketball_games']('basketball','2026-12-07',report,'2026-12-02',B,{}, {})
  except M['Stop']:pass
  assert report['requests']==2 and M['read'](denial_path,{})=={'2026-12-07':t.isoformat()}
  assert M['read'](attempt_path,{})=={'2026-12-07':t.isoformat()}
  with _patch.dict(globals_,{'fetch':expired}):
   report={'requests':1};prior=denial_path.read_bytes()
   try:M['secondary_basketball_games']('basketball','2026-12-10',report,'2026-12-02',B,{}, {})
   except M['Stop']:pass
   assert report['requests']==1 and denial_path.read_bytes()==prior
assert M['CAP']==2
print('PASS distinct extended calendar denials, rolling 24-hour evidence, successful recovery and no reservation-expired pseudo-attempts')

# Endpoint-specific backoff uses only validated existing cache observations.
# No new network calls, no permanent entitlement assumption or shared cooldown.
t=dt.datetime.fromisoformat('2026-12-03T05:00:00+00:00')
T=runpy.run_path(str(ROOT/'scripts/api-basketball-team-directory.py'))
S=runpy.run_path(str(ROOT/'scripts/api-basketball-standings.py'))
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp)
 for lid in ('116','360'):
  T['store'](root,{'league':lid,'season':'2026-2027'},[],t,denied=True)
  if lid=='116':assert T['endpoint_pause'](root,t) is None
 assert T['endpoint_pause'](root,t)==t+dt.timedelta(hours=24)
 assert S['endpoint_pause'](root,t) is None
 assert T['endpoint_pause'](root,t+dt.timedelta(hours=24)) is None
 assert T['endpoint_pause'](root,t-dt.timedelta(seconds=1)) is None
 # A successful subsequent team response resets the denial streak.
 T['store'](root,{'league':'423','season':'2026-2027'},[{'id':1,'name':'Verified team'}],t+dt.timedelta(hours=1))
 assert T['endpoint_pause'](root,t+dt.timedelta(hours=1)) is None
 for lid in ('116','423'):
  S['store'](root,{'league':lid,'season':'2026-2027'},[],t,denied=True)
 assert S['endpoint_pause'](root,t)==t+dt.timedelta(hours=24)
 # Same league across seasons is still a single denied league.
 other=root/'other'
 for season in ('2025-2026','2026-2027'):
  T['store'](other,{'league':'116','season':season},[],t,denied=True)
 assert T['endpoint_pause'](other,t) is None
 # Malformed and wrong-scope envelopes cannot trigger endpoint backoff.
 T['M']['save'](T['path'](other,'360','2026-2027'),{'provider':'API-Basketball','sourceOnly':True,'leagueId':'999','season':'2026-2027','status':'plan_restricted','attemptedAt':t.isoformat(),'teams':[]})
 assert T['endpoint_pause'](other,t) is None
 # A paused endpoint leaves the second call available to the existing fallback.
 calls.clear()
 paused={'endpoint_pause':lambda *a:t+dt.timedelta(hours=24),'choose':lambda *a:(_ for _ in ()).throw(AssertionError('paused scope selected'))}
 with _patch.dict(mg,{'now':lambda:t.replace(hour=9),'fetch':fake_meta_fetch}),_patch.object(mg['runpy'],'run_path',return_value=paused):
  report={'requests':1}
  assert not M['basketball_metadata']([],report,'2026-12-03',True,fake_leagues)
  assert report['requests']==1 and not calls
  assert 'teams' in report['metadataBackoff']
assert M['CAP']==2 and M['PUBLIC_DAY_CAP']==48
print('PASS distinct metadata endpoint denial backoff, success reset, independent endpoint scopes and no extra requests')

# Invalid /games response with confirmed free quota: short per-date cooldown.
# Never reinterpret it as missing fixtures or a permanent entitlement denial.
t=dt.datetime.fromisoformat('2026-12-07T08:20:00+07:00')
today='2026-12-07';tomorrow='2026-12-08'
bs={today:[bb('one',today)],tomorrow:[bb('two',tomorrow)]}
weights={today:{'one':8},tomorrow:{'two':8}}
entry={'reason':M['GAMES_DATE_ERROR'],'checkedAt':t.isoformat()}
state={tomorrow:entry}
assert M['choose_games_date'](P,bs,weights,t,{})==tomorrow
assert M['choose_games_date'](P,bs,weights,t,M['games_date_backoff'](state,t))==today
assert M['choose_games_date'](P,bs,weights,t,{today:entry,tomorrow:entry}) is None
assert M['choose_games_date'](P,{}, {},t,{today:entry})==tomorrow
assert M['games_date_backoff'](state,t+dt.timedelta(hours=3))=={}
assert M['games_date_backoff'](state,t-dt.timedelta(seconds=1))=={}
late=t.replace(hour=23)
assert M['games_date_backoff']({tomorrow:dict(entry,checkedAt=late.isoformat())},late+dt.timedelta(hours=1))=={}
assert M['games_date_backoff']({tomorrow:{'reason':'provider_plan_restricted','checkedAt':t.isoformat()}},t)=={}
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp);cool=root/'cooldown.json'
 gg=M['fetch_basketball_games'].__globals__;calls=[]
 def failed(sport,path,params,report,day):
  calls.append(params['date']);report['requests']+=1
  report.setdefault('quotaChecks',[]).append({'endpoint':'/games','limit':'free_100','remaining':'valid'})
  raise M['Stop'](M['GAMES_DATE_ERROR'])
 with _patch.dict(gg,{'now':lambda:t,'fetch':failed,'BASKETBALL_GAMES_DATE_COOLDOWN':cool}):
  report={'requests':0}
  try:M['fetch_basketball_games'](tomorrow,report,t.date().isoformat())
  except M['Stop'] as e:assert str(e)==M['GAMES_DATE_ERROR']
  else:raise AssertionError('invalid response accepted')
  assert report['requests']==1 and report['gamesDateFailure']['date']==tomorrow
  assert M['read_games_date_backoff'](t)==state and calls==[tomorrow]
  report={'requests':0}
  try:M['fetch_basketball_games'](tomorrow,report,t.date().isoformat())
  except M['Stop'] as e:assert str(e)=='games_date_cooldown'
  else:raise AssertionError('blocked date requested')
  assert report['requests']==0 and calls==[tomorrow]
  def success(sport,path,params,report,day):
   calls.append(params['date']);report['requests']+=1;return []
  with _patch.dict(gg,{'fetch':success}):
   assert M['fetch_basketball_games'](today,report,t.date().isoformat())==[]
   assert report['requests']==1 and calls==[tomorrow,today]
  def denied(sport,path,params,report,day):
   report['requests']+=1;raise M['Stop']('http_429')
  with _patch.dict(gg,{'fetch':denied}):
   prior=cool.read_bytes()
   try:M['fetch_basketball_games'](today,{'requests':0},t.date().isoformat())
   except M['Stop'] as e:assert str(e)=='http_429'
   assert cool.read_bytes()==prior
# Date-specific failures may use an existing reservation for independent
# league catalogue discovery, but unknown/account/quota failures must stop.
cg=M['basketball_cooldown_catalogue'].__globals__;catalogue_calls=[]
def catalogue_fetch(sport,path,params,report,day):
 catalogue_calls.append((sport,path,params));report['requests']+=1
 return [{'id':8}]
catalogue={'due':lambda d,stamp:True,'publish':lambda d,rows,stamp:{'leagues':len(rows)}}
with _patch.dict(cg,{'now':lambda:t,'fetch':catalogue_fetch}):
 for issue in (None,'provider_error_key','provider_error_requests','provider_error_multiple_or_unknown','response_not_list'):
  report={'requests':0}
  bad={today:{**entry,'issue':issue},tomorrow:{**entry,'issue':'provider_error_date'}}
  assert not M['basketball_cooldown_catalogue'](bad,report,t.date().isoformat(),catalogue)
  assert report['requests']==0
 report={'requests':0}
 blocked={today:{**entry,'issue':'provider_error_date'},tomorrow:{**entry,'issue':'provider_error_timezone'}}
 assert M['basketball_cooldown_catalogue'](blocked,report,t.date().isoformat(),catalogue)
 assert report['requests']==1 and report['status']=='league_catalogue_during_games_cooldown'
 assert catalogue_calls==[('basketball','/leagues',{})]
 assert not M['basketball_cooldown_catalogue'](blocked,{'requests':0},t.date().isoformat(),{**catalogue,'due':lambda d,stamp:False})
assert M['CAP']==2 and M['PUBLIC_DAY_CAP']==48
# The first failed /games call may leave one independently usable
# reserved request. Only a verified parameter/date error can use it.
failure={'date':today,'reason':M['GAMES_DATE_ERROR'],'until':(t+dt.timedelta(hours=3)).isoformat()}
base_report={'mode':'approved_supplement','requests':1,'remaining':99,'targetDate':today,'gamesDateFailure':failure,'gamesResponseIssue':'provider_error_date','quotaChecks':[{'endpoint':'/games','limit':'free_100','remaining':'valid'}]}
blocked={today:{**entry,'issue':'provider_error_date'}}
catalogue_calls.clear()
with _patch.dict(cg,{'now':lambda:t,'fetch':catalogue_fetch,'read_games_date_backoff':lambda stamp:blocked}):
 import copy
 for patch in ({'mode':'private_probe'},{'requests':2},{'remaining':10},{'remaining':None},{'quotaChecks':[]},{'gamesResponseIssue':'provider_error_server'},{'gamesDateFailure':None},{'targetDate':tomorrow}):
  report={**copy.deepcopy(base_report),**patch}
  assert not M['basketball_failed_games_catalogue'](report,t.date().isoformat(),catalogue,M['GAMES_DATE_ERROR']),patch
 assert not M['basketball_failed_games_catalogue'](copy.deepcopy(base_report),t.date().isoformat(),catalogue,'provider_plan_restricted')
 assert not M['basketball_failed_games_catalogue'](copy.deepcopy(base_report),t.date().isoformat(),{**catalogue,'due':lambda *a:False},M['GAMES_DATE_ERROR'])
 assert not catalogue_calls
 report=copy.deepcopy(base_report)
 assert M['basketball_failed_games_catalogue'](report,t.date().isoformat(),catalogue,M['GAMES_DATE_ERROR'])
 assert report['requests']==2 and report['status']=='league_catalogue_after_games_date_error'
 assert catalogue_calls==[('basketball','/leagues',{})]
 assert report['gamesDateFailure']==failure
print('PASS basketball date-scoped invalid games backoff, alternate date selection, midnight expiry and quota isolation')

# Distinguish the actual upstream failure shape without recording provider text,
# arbitrary keys or payloads. Preserve all existing stop/quota behavior.
for payload,expected in [
 ([], 'envelope_not_object'),
 ({'errors':{'date':'private message'},'response':[]},'provider_error_date'),
 ({'errors':{'requests':'private message'},'response':[]},'provider_error_requests'),
 ({'errors':{'token':'private message'},'response':[]},'provider_error_token'),
 ({'errors':{'private unknown key':'private message'},'response':[]},'provider_error_multiple_or_unknown'),
 ({'errors':{'date':'private message','timezone':'private message'},'response':[]},'provider_error_multiple_or_unknown'),
 ({'errors':['private message'],'response':[]},'provider_error_list'),
 ({'errors':'private message','response':[]},'provider_error_other'),
 ({'errors':[],'response':{}},'response_not_list'),
 ({'errors':[],'response':[]},None),
]:
 assert M['basketball_games_response_issue'](payload)==expected
class _QuotaReply(_Reply):
 def __init__(self,payload):
  super().__init__(payload)
  self.headers={'x-ratelimit-requests-limit':'100','x-ratelimit-requests-remaining':'99'}
class _QuotaOpener(_Opener):
 def open(self,*args,**kwargs):return _QuotaReply(self.payload)
for sport,path,payload,reason,issue in [
 ('basketball','/games',{'errors':{'date':'private message'},'response':[]},'provider_error_or_invalid_schema','provider_error_date'),
 ('basketball','/games',{'errors':{'plan':'private message'},'response':[]},'provider_plan_restricted','provider_error_plan'),
 ('basketball','/games',{'errors':[],'response':{}},'provider_error_or_invalid_schema','response_not_list'),
 ('volleyball','/games',{'errors':{'date':'private message'},'response':[]},'provider_error_or_invalid_schema',None),
 ('basketball','/odds',{'errors':{'date':'private message'},'response':[]},'provider_error_or_invalid_schema',None),
]:
 report={'requests':0,'mode':'approved_supplement','reservedHour':'2026-12-01T10'}
 with _patch.dict(fg,{'now':lambda:cstamp}),_patch.dict(os.environ,{'API_SPORTS_FREE_KEY':'offline-test'}),_patch.object(fg['urllib'].request,'build_opener',return_value=_QuotaOpener(payload)):
  try:M['fetch'](sport,path,{},report,'2026-12-01')
  except M['Stop'] as e:assert str(e)==reason
  else:raise AssertionError('invalid response accepted')
 assert report['requests']==1 and report['remaining']==99
 assert report.get('gamesResponseIssue')==issue
 assert 'private message' not in _json.dumps(report)
print('PASS basketball games error category diagnostics, no raw provider messages, unchanged denial/quota behavior')

# Volleyball kickoff priority must survive rotations and repeated canonical IDs.
vb_chrono={sid:(source,dict(row,start=start)) for (sid,(source,row)),start in zip(priority_links.items(),('2026-11-28T18:00:00+07:00','2026-11-28T09:00:00Z','2026-11-28T08:00:00'))}
assert M['volleyball_retry_target'](vb_chrono,{},day,set())[0]==('2',)
assert M['volleyball_retry_target'](vb_chrono,{},day,{'vb-2'})[0]==('1',)
assert M['volleyball_retry_target'](vb_chrono,{'date':day,'keys':['2']},day,set())[0]==('1',)
assert M['volleyball_retry_target'](vb_chrono,{'date':day,'keys':list(vb_chrono)},day,set())[0]==('2',)
vb_repeat={sid:(source,dict(row,id='same')) for sid,(source,row) in vb_chrono.items()}
assert M['volleyball_retry_target'](vb_repeat,{},day,set())[0]==('2',)
assert M['volleyball_retry_target'](vb_repeat,{},day,{'same'})[0] is None
print('PASS volleyball chronological rotation, timestamp validation and source ID ranking')

# Volleyball cooldowns are game-specific for plan denials, endpoint-wide for quota errors.
vstamp=dt.datetime(2026,12,7,3,tzinfo=dt.timezone.utc)
vstate=M['record_volleyball_odds_stop']({},('1',),'provider_plan_restricted',vstamp)
assert set(M['available_volleyball_odds_links'](priority_links,vstate,vstamp))=={'2','3'}
assert M['available_volleyball_odds_links'](priority_links,vstate,vstamp+dt.timedelta(days=7))==priority_links
vstate=M['record_volleyball_odds_stop'](vstate,('2',),'http_429',vstamp)
assert M['available_volleyball_odds_links'](priority_links,vstate,vstamp)=={}
assert set(M['available_volleyball_odds_links'](priority_links,vstate,vstamp+dt.timedelta(hours=1)))=={'2','3'}
assert M['available_volleyball_odds_links'](priority_links,{'games':None},vstamp)==priority_links
assert M['VOLLEYBALL_ODDS_COOLDOWN']!=M['BASKETBALL_ODDS_COOLDOWN']
assert M['CAP']==2 and M['PUBLIC_DAY_CAP']==48
print('PASS volleyball game denial, endpoint quota cooldown, expiry and sport isolation')

# Check the actual on-disk JSON round trip, not just in-memory state.
with tempfile.TemporaryDirectory() as tmp:
 path=pathlib.Path(tmp)/'volleyball-cooldown.json'
 M['save'](path,vstate)
 assert M['read'](path,{})==vstate
 assert M['available_volleyball_odds_links'](priority_links,M['read'](path,{}),vstamp)=={}
 assert set(M['available_volleyball_odds_links'](priority_links,M['read'](path,{}),vstamp+dt.timedelta(hours=1)))=={'2','3'}
print('PASS volleyball cooldown JSON round trip and restart behavior')
