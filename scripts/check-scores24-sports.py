import runpy,pathlib,json,copy
ROOT=pathlib.Path(__file__).resolve().parents[1];S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'));R=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'))
for sport in ['badminton','volleyball','basketball']:
 q=json.loads((ROOT/'data/scores24-fixtures'/(sport+'.json')).read_text());wrapped='window.__REACT_QUERY_STATE__=JSON.parse('+json.dumps(json.dumps({'queries':[q]}))+');'
 groups=S['extract'](wrapped,sport,'2026-11-15');assert groups
 for g in groups:
  for row in g['matches']:
   m=S['normalize'](row,g['league'],sport,'2026-11-16T00:00:00+07:00');assert m['a']==row['teams'][0]['name'] and m['b']==row['teams'][1]['name'];assert m['source'].startswith('https://scores24.live/');assert m['countryBasis']=='league'
 try:S['extract'](wrapped,sport,'2026-11-14');raise AssertionError('Mismatched page date accepted')
 except ValueError:pass
q=json.loads((ROOT/'data/scores24-fixtures/badminton.json').read_text());g=q['state']['data']['data'][0];row=copy.deepcopy(g['matches'][0]);row['isFinished']=False;row['isLive']=False;row['status']={'code':'0','name':'not started'};row['resultScore']='0:0';m=S['normalize'](row,g['league'],'badminton','stamp');assert m['score']==[None,None] and m['winner'] is None
row['isFinished']=True;row['status']['name']='ended';row['resultScore']='1:0';assert S['normalize'](row,g['league'],'badminton','stamp')['status']=='unconfirmed'
a={'id':'a','date':'2026-11-15','time':'12:00','competition':'NBA','a':'Boston Celtics','b':'New York Knicks','provider':'ESPN','source':'one','checkedAt':'now','status':'completed','score':['100','90']};b={**a,'id':'b','provider':'Scores24','source':'two'};assert len(R['deduplicate']([a,b]))==1;assert len(R['deduplicate']([a,{**b,'competition':'Other League'}]))==1;assert len(R['deduplicate']([a,{**b,'a':'Another Team'}]))==2
print('PASS: three real public source fixtures; exact sport/date/participant proof; no page-script execution; terminal-score guards; conservative cross-provider deduplication')

# Volleyball numbered set records must retain their original positions.
sets=S['volleyball_board_sets']
raw=[{'type':'3','value':'25:23'},{'type':'1','value':'25:17'},{'type':'2','value':'25:21'},{'type':'FT','value':'3:0'}]
expected=[['25','25','25'],['17','21','23']]
assert sets(raw,'completed',[3,0],1)==(expected,False)
assert sets(raw+[raw[0]],'completed',[3,0],1)==(expected,False)
assert sets(raw+[{'type':'1','value':'20:25'}],'completed',[3,0],1)==([[],[]],True)
assert sets(raw[:2],'completed',[3,0],1)==([[],[]],False)
assert sets(raw,'completed',[2,1],1)==([[],[]],True)
assert sets(raw,'scheduled',[None,None],None)==([[],[]],False)
assert sets([{'type':'1','value':'20:19'}],'live',[0,0],None)==([['20'],['19']],False)
assert sets([{'type':'2','value':'20:19'}],'live',[1,0],None)==([[],[]],False)
assert sets([{'type':'1','value':'30:29'}],'completed',[1,0],1)==([[],[]],True)
q=json.loads((ROOT/'data/scores24-fixtures/volleyball.json').read_text())
g=q['state']['data']['data'][0];row=copy.deepcopy(g['matches'][0])
assert S['normalize'](row,g['league'],'volleyball','stamp')['periodScores']==expected
row['resultScores']=raw+[{'type':'1','value':'20:25'}]
m=S['normalize'](row,g['league'],'volleyball','stamp')
assert m['periodScoreConflict'] and m['periodScores']==[[],[]]
print('PASS: explicit volleyball set order, gaps, duplicates, final reconciliation and retained public source fixture')

# Volleyball: malformed set containers do not discard valid fixture identity.
original=copy.deepcopy(g['matches'][0])
for invalid in (None,{},[None,42]):
    malformed=copy.deepcopy(original);malformed['resultScores']=invalid
    normalized=S['normalize'](malformed,g['league'],'volleyball','stamp')
    assert normalized['id']=='scores24-volleyball-'+str(original['id']) and normalized['periodScores']==[[],[]]
for change in ({'id':True},{'slug':'bad/slug'},{'matchDate':'2026-11-15T12:00:00'},{'teams':[None,None]}):
    try:S['normalize']({**original,**change},g['league'],'volleyball','stamp')
    except (ValueError,TypeError):pass
    else:raise AssertionError('Invalid volleyball identity accepted')
badwinner=dict(original,winner=True)
assert S['normalize'](badwinner,g['league'],'volleyball','stamp')['status']=='unconfirmed'
# Exercise the actual fetch path using retained hydration and a fake HTTP response.
from unittest.mock import patch
import io
second=copy.deepcopy(original);second['id']=str(original['id'])+'1'
conflict=copy.deepcopy(original);conflict['teams'][0]['name']='Conflicting team'
testquery=copy.deepcopy(q);testquery['state']['data']['data']=[dict(g,matches=[original,second,None,conflict,original,second])]
wrapped='window.__REACT_QUERY_STATE__=JSON.parse('+json.dumps(json.dumps({'queries':[testquery]}))+');'
with patch('urllib.request.urlopen',return_value=io.BytesIO(wrapped.encode())):
    rows,report=S['fetch']('volleyball','2026-11-15','stamp')
assert [r['id'] for r in rows]==['scores24-volleyball-'+str(second['id'])]
assert report['status']=='partial' and report['conflictingSourceIds']==1 and len(report['rejected'])==3
print('PASS malformed volleyball rows isolated, duplicate conflicts quarantined, valid adjacent rows retained')


# Retained real basketball hydration: numbered quarters plus reported FT.
q=json.loads((ROOT/'data/scores24-fixtures/basketball.json').read_text())
g=q['state']['data']['data'][0]
game=next(row for row in g['matches'] if row.get('isFinished') and row.get('resultScore')=='84:86')
raw=game['resultScores']
native=S['basketball_board_regulation']
expected=([['20','26','25','13'],['25','16','23','22']],[[46,41],[38,45]])
assert native(raw,'completed',[84,86],2,g['league'])==expected
assert native(list(reversed(raw)),'completed',[84,86],2,g['league'])==expected
assert native(raw+[raw[0]],'completed',[84,86],2,g['league'])==expected
for bad in (raw[:-1],raw[1:],raw+[{'type':'1','value':'20:26'}],raw+[{'type':'5','value':'0:0'}],raw+[{'type':'HT','value':'46:41'}],None,[None]):
 assert native(bad,'completed',[84,86],2,g['league']) is None
assert native(raw,'completed',[84,85],2,g['league']) is None
assert native(raw,'completed',[84,86],True,g['league']) is None
assert native(raw,'live',[84,86],2,g['league']) is None
assert native(raw,'completed',[84,86],2,{'name':'NCAA Men','slug':'ncaa'}) is None
row=S['normalize'](game,g['league'],'basketball','2026-11-16T00:00:00+07:00')
assert row['periodScores']==expected[0] and row['halfScores']==expected[1]
assert row['fieldEvidence']['halfScores']['basis']=='explicit_numbered_regulation_and_final'
assert row['fieldEvidence']['halfScores']['sourceMatchId']==row['id']
# Generic slots (including live observations) must remain ordered and
# must not turn duplicate or missing numeric labels into extra periods.
numbered=S['basketball_numbered_periods']
assert numbered(list(reversed(raw)),'completed',[84,86])==(expected[0],False)
assert numbered(raw+[raw[0]],'completed',[84,86])==(expected[0],False)
for invalid in (raw+[{'type':'1','value':'20:26'}], [r for r in raw if r['type']!='2'],raw+[{'type':'FT','value':'84:85'}],raw+[{'type':'5','value':'bad'}]):
 assert numbered(invalid,'completed',[84,86])==([[],[]],True)
assert numbered(raw,'scheduled',[None,None])==([[],[]],False)
assert numbered([{'type':'2','value':'25:19'}],'live',[25,19])==([[],[]],True)
assert numbered([{'type':'1','value':'25:19'}],'live',[24,19])==([[],[]],True)
for live_game in (m for m in g['matches'] if m.get('isLive')):
 live_row=S['normalize'](live_game,g['league'],'basketball','2026-11-16T00:00:00+07:00')
 assert not live_row.get('periodScoreConflict')
 assert live_row['periodScores'][0]
assert S['normalize']({**game,'resultScores':raw+[{'type':'1','value':'20:26'}]},g['league'],'basketball','2026-11-16T00:00:00+07:00')['periodScoreConflict']
print('PASS: real Scores24 basketball numbered regulation quarters, halftime sums and final reconciliation')

# A scheduled canonical fixture in opposite order may be replaced by the final.
opposite={**copy.deepcopy(row),'id':'espn-basketball-123','provider':'ESPN','source':'https://www.espn.com/test',
 'a':row['b'],'b':row['a'],'aId':row['bId'],'bId':row['aId'],'status':'scheduled','score':[None,None],
 'winner':None,'periodScores':[[],[]],'halfScores':None,'fieldEvidence':{},'sourceContexts':[]}
merged=R['deduplicate']([opposite,row])
assert len(merged)==1 and merged[0]['a']==row['b']
assert merged[0]['halfScores']==[[41,46],[45,38]]
assert merged[0]['fieldEvidence']['halfScores']['sourceSidesReversed'] is True
assert row['halfScores']==expected[1]


# Carry the original native observation through later incomplete refreshes.
F=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
prior=copy.deepcopy(row)
prior['checkedAt']='2026-11-16T00:00:00+07:00'
proof=prior['fieldEvidence']['halfScores']
assert F['instant'](proof['checkedAt'])>F['instant'](prior['start'])
fresh={**copy.deepcopy(prior),'checkedAt':'2026-11-17T00:00:00+07:00','halfScores':None,'fieldEvidence':{}}
assert 'halfScores' in F['fill'](fresh,prior)
assert fresh['halfScores']==prior['halfScores'] and fresh['fieldEvidence']['halfScores']==proof
assert F['fill'](fresh,prior)==[]
for change in ({'score':['85','86']},{'periodScores':[['21','25','25','13'],['25','16','23','22']]},{'halfScoreConflict':True},{'a':'Different team'},{'start':'2026-11-15T01:00:00+07:00'}):
 target={**copy.deepcopy(prior),'halfScores':None,'fieldEvidence':{},**change}
 assert not F['retained_scores24_halves'](target,prior)
 assert target['halfScores'] is None
bad=copy.deepcopy(prior);bad['fieldEvidence']['halfScores']['sourceMatchId']='scores24-basketball-wrong'
target={**copy.deepcopy(prior),'halfScores':None,'fieldEvidence':{}}
assert not F['retained_scores24_halves'](target,bad)
target={**copy.deepcopy(prior),'halfScores':[[45,41],[39,45]],'fieldEvidence':{}}
assert not F['retained_scores24_halves'](target,prior)
assert target['halfScores']==[[45,41],[39,45]]
print('PASS: retain original Scores24 half evidence across exact refreshes without overwriting conflicting values')
# Recover a missing half value only from retained native regulation proof.
native_restore=F['native_scores24_regulation_halves']
now=F['instant']('2026-11-17T00:00:00+07:00')
lost={**copy.deepcopy(prior),'halfScores':None}
before=copy.deepcopy(lost)
assert native_restore(lost,now)
assert lost['halfScores']==prior['halfScores'] and lost['fieldEvidence']==before['fieldEvidence']
assert not native_restore(lost,now)
for change in ({'sourceConflicts':True},{'halfScoreConflict':True},{'periodScoreConflict':True},{'sourceContexts':[]},{'competition':'NCAA Men'},{'fieldEvidence':{}},{'halfScoreBasis':'reported_halves'},{'checkedAt':'2026-12-01T00:00:00Z'},{'score':['85','86']}):
 candidate={**copy.deepcopy(before),**change}
 old=copy.deepcopy(candidate)
 assert not native_restore(candidate,now),change
 assert candidate==old
candidate=copy.deepcopy(before);candidate['fieldEvidence']['halfScores']['basis']='explicit_numbered_slots_and_final'
assert not native_restore(candidate,now)
print('PASS: exact native Scores24 retained regulation proof restores missing halves without a new request')


# Same-source cached statuses must not regress a newer exact observation.
guard=F['stale_same_source_observation']
newer={**copy.deepcopy(prior),'checkedAt':'2026-11-17T00:00:00+07:00','status':'postponed'}
older={**copy.deepcopy(newer),'checkedAt':'2026-11-16T00:00:00+07:00','status':'scheduled','score':[None,None],'winner':None}
assert guard(newer,older)
for state in ('completed','live','cancelled'):
 assert guard({**newer,'status':state},older)
for changes in ({'checkedAt':newer['checkedAt']},{'checkedAt':'2026-11-18T00:00:00+07:00'},{'checkedAt':None},{'aId':'different'},{'id':'different'},{'source':'https://scores24.live/other'},{'start':'2026-11-16T01:00:00+07:00'},{'status':'completed'}):
 assert not guard(newer,{**older,**changes})
assert not guard({**newer,'status':'scheduled'},older)
print('PASS: strictly older exact basketball source observations cannot regress newer retained statuses')


# Existing daily observations can promote a unique scheduled fixture to
# live; a cached, mismatched or ambiguous live observation cannot.
import datetime as dt
now=dt.datetime.now(dt.timezone.utc)
kickoff=now-dt.timedelta(minutes=30)
local=kickoff.astimezone(R['TZ'])
scheduled={**copy.deepcopy(prior),'id':'espn-basketball-98765','provider':'ESPN','source':'https://www.espn.com/game/_/gameId/98765',
 'date':local.date().isoformat(),'time':local.strftime('%H:%M'),'start':kickoff.isoformat(),
 'checkedAt':(kickoff-dt.timedelta(minutes=1)).isoformat(),'status':'scheduled','score':[None,None],'winner':None,
 'periodScores':[[],[]],'halfScores':None,'fieldEvidence':{},'sourceContexts':[],'priceQuotes':[],'alsoReportedBy':[]}
live={**copy.deepcopy(scheduled),'id':'scores24-basketball-98765','provider':'Scores24',
 'source':'https://scores24.live/en/basketball/m-example','checkedAt':(now-dt.timedelta(minutes=1)).isoformat(),
 'status':'live','score':['42','39'],'statusDetail':'live'}
fallback=F['exact_live_fallback']
assert fallback(scheduled,live,now)
for changes in ({'checkedAt':(now-dt.timedelta(hours=2)).isoformat()},{'checkedAt':(now+dt.timedelta(minutes=1)).isoformat()},
                {'competition':'Different league'},{'score':['42',None]},{'winner':1},{'aId':True},{'sourceConflicts':[{}]},
                {'source':'https://scores24.live.example/m'},{'status':'scheduled'}):
 assert not fallback(scheduled,{**live,**changes},now)
merged=R['deduplicate']([scheduled,live])
assert len(merged)==1 and merged[0]['status']=='live' and merged[0]['score']==['42','39']
assert merged[0]['id']==live['id'] and merged[0]['checkedAt']==live['checkedAt']
assert any(p['provider']=='ESPN' and p['checkedAt']==scheduled['checkedAt'] for p in merged[0]['alsoReportedBy'])
reverse={**copy.deepcopy(live),'a':live['b'],'b':live['a'],'aId':live['bId'],'bId':live['aId'],'score':['39','42']}
merged=R['deduplicate']([scheduled,reverse])
assert len(merged)==1 and merged[0]['score']==['42','39'] and merged[0]['status']=='live'
ambiguous={**copy.deepcopy(live),'id':'scores24-basketball-98766'}
merged=R['deduplicate']([scheduled,live,ambiguous])
assert any(m['id']==scheduled['id'] and m['status']=='scheduled' for m in merged)
assert scheduled['status']=='scheduled' and live['score']==['42','39']
print('PASS: unique newer observed basketball live state promotes scheduled fixture without fabricated scores or stale observations')


# Reuse native basketball result fields from a later observation of the
# same actual retained public event, without new source calls.
import datetime as dt
q=json.loads((ROOT/'data/scores24-fixtures/basketball.json').read_text())
g=q['state']['data']['data'][0]
source=S['normalize'](g['matches'][0],g['league'],'basketball','2026-11-17T00:00:00+07:00')
now=dt.datetime.fromisoformat('2026-11-17T01:00:00+07:00')
assert source['status']=='completed' and source['halfScores']
target={**copy.deepcopy(source),'checkedAt':'2026-11-15T00:00:00+07:00','status':'scheduled','statusDetail':'not started','score':[None,None],'winner':None,'periodScores':[[],[]],'halfScores':None,'fieldEvidence':{},'country':''}
target.pop('halfScoreBasis',None)
recover=R['BASKETBALL_FILL']['scores24_native_board_fields']
before=copy.deepcopy(target)
for changes in ({'id':'scores24-basketball-unknown'},{'aId':'unknown'},{'competition':'Different League'},{'source':'https://other.example/'},{'checkedAt':'2026-11-18T00:00:00Z'},{'sourceConflicts':[{}]},{'sourceContexts':[]}):
 trial=copy.deepcopy(target)
 assert recover(trial,{**source,**changes},now)==[] and trial==before
fields=recover(target,source,now)
assert {'status','score','winner','country','periodScores','halfScores'}<=set(fields),fields
assert target['score']==source['score'] and target['halfScores']==source['halfScores']
assert target['checkedAt']==before['checkedAt'] and target['id']==before['id']
assert target['fieldEvidence']['halfScores']==source['fieldEvidence']['halfScores']
assert recover(target,source,now)==[]
trial=copy.deepcopy(before);trial['status']='postponed'
recover(trial,source,now)
assert trial['status']=='postponed' and trial['score']==[None,None]
trial=copy.deepcopy(before);trial['status']='completed';trial['score']=['100','90'];trial['winner']=1
recover(trial,source,now)
assert trial['score']==['100','90'] and trial['halfScores'] is None
print('PASS native basketball exact same-event result recovery with real retained Scores24 fixture, unchanged protected identity and original timestamps')

# One malformed basketball odds-board fixture must not discard independent
# valid matches; contradictory duplicates are quarantined, not selected.
context=runpy.run_path(str(ROOT/'scripts/refresh-sports-context.py'))
query=json.loads((ROOT/'data/scores24-fixtures/basketball.json').read_text())
group=query['state']['data']['data'][0]
first=copy.deepcopy(group['matches'][0])
second=copy.deepcopy(first);second['id']=str(first['id'])+'-independent'
second['slug']=first['slug']+'-independent'
malformed=copy.deepcopy(first);malformed['id']=str(first['id'])+'-malformed';malformed['teams']=[]
conflict=copy.deepcopy(first);conflict['teams'][0]['name']='Conflicting team'
query['state']['data']['data']=[{**group,'matches':[first,malformed,second,first]}]
def basketball_board(matches):
 query['state']['data']['data'][0]['matches']=matches
 body=('window.__REACT_QUERY_STATE__=JSON.parse('+json.dumps(json.dumps({'queries':[query]}))+');').encode()
 rejected=[]
 rows=context['odds_page'](body,'basketball','2026-11-15','https://scores24.live/en/basketball/odds?date=2026-11-15','2026-11-16T00:00:00+07:00',rejected)
 return rows,rejected
rows,rejected=basketball_board([first,malformed,second,first])
assert len(rows)==2 and len(rejected)==1
rows,rejected=basketball_board([first,conflict,first,second])
assert [r['id'] for r in rows]==['scores24-basketball-'+str(second['id'])]
assert len(rejected)==2
broken=copy.deepcopy(first);broken['teams']=[]
for matches in ([first,broken,second],[broken,first,second]):
 rows,rejected=basketball_board(matches)
 assert [r['id'] for r in rows]==['scores24-basketball-'+str(second['id'])]
 assert rejected
print('PASS basketball partial board: malformed rows isolated, identical duplicate deduplicated, conflicting identity quarantined')

# The dated daily collector must preserve the same valid fixtures even
# when the supplemental odds board is unavailable. No network needed.
def basketball_daily(matches):
 query['state']['data']['data'][0]['matches']=matches
 body='window.__REACT_QUERY_STATE__=JSON.parse('+json.dumps(json.dumps({'queries':[query]}))+');'
 return S['parse_daily_board'](body,'basketball','2026-11-15','2026-11-16T00:00:00+07:00','https://scores24.live/en/basketball/2026-11-15')
rows,report=basketball_daily([first,malformed,second,first])
assert len(rows)==2 and report['status']=='partial' and len(report['rejected'])==1
assert report['conflictingSourceIds']==1
for matches in ([first,conflict,second],[first,broken,second],[broken,first,second]):
 rows,report=basketball_daily(matches)
 assert [r['id'] for r in rows]==['scores24-basketball-'+str(second['id'])]
 assert report['status']=='partial' and report['conflictingSourceIds']==1
rows,report=basketball_daily([first,first,second])
assert len(rows)==2 and report['status']=='ok' and report['conflictingSourceIds']==0
print('PASS basketball dated daily board: partial observations, duplicate quarantine and clean observation recovery')

# Reuse a retained native result on a different canonical provider only
# when an exact Scores24 context already binds the fixture and orientation.
incoming={**copy.deepcopy(source),'country':'Example Country','competition':'Example League','gender':'men','discipline':'teams'}
canonical={**copy.deepcopy(incoming),'provider':'Betapilive','id':'betapilive-basketball-test','source':'https://stats.betapilive.com/basketball/match/example','aId':'beta-a','bId':'beta-b','periodScores':[[],[]],'halfScores':None,'fieldEvidence':{}}
canonical.pop('halfScoreBasis',None)
bind=context['basketball_board_target'];recover_bound=context['basketball_bound_result_fields']
clock=dt.datetime.fromisoformat('2026-11-17T01:00:00+07:00')
assert bind(incoming,[canonical])==(canonical,False)
for changes in ({'country':'Other Country'},{'competition':'Other League'},{'gender':'women'},{'sourceContexts':[]},{'sourceConflicts':True},{'start':'2026-11-15T00:00:00Z'}):
 assert bind(incoming,[{**canonical,**changes}]) is None,changes
assert bind(incoming,[canonical,copy.deepcopy(canonical)]) is None
before=copy.deepcopy(canonical)
assert set(recover_bound(canonical,incoming,False,clock))=={'periodScores','halfScores'}
assert canonical['periodScores']==incoming['periodScores'] and canonical['halfScores']==incoming['halfScores']
assert all(canonical[k]==before[k] for k in ('id','provider','source','score','status','checkedAt','aId','bId'))
assert recover_bound(canonical,incoming,False,clock)==[]
reversed_row={**copy.deepcopy(before),'a':before['b'],'b':before['a'],'aId':before['bId'],'bId':before['aId'],'score':before['score'][::-1],'winner':3-before['winner']}
for ctx in reversed_row['sourceContexts']:ctx['teamIds']=ctx['teamIds'][::-1]
assert bind(incoming,[reversed_row])==(reversed_row,True)
assert set(recover_bound(reversed_row,incoming,True,clock))=={'periodScores','halfScores'}
assert reversed_row['periodScores']==incoming['periodScores'][::-1]
assert reversed_row['halfScores']==[p[::-1] for p in incoming['halfScores']]
assert reversed_row['fieldEvidence']['halfScores']['sourceSidesReversed'] is True
trial={**copy.deepcopy(before),'score':['100','90'],'winner':1}
assert recover_bound(trial,incoming,False,clock)==[]
print('PASS basketball bound cross-provider period recovery: same fixture, reverse orientation, conflicting scores and ambiguous bindings')
# Numbered final slots are independent of a verified regulation format.
# Use the existing retained fixture but remove half evidence, so a source
# without confirmed Q/H/OT format can still supply the reconciled slots.
slots=copy.deepcopy(incoming)
slots.pop('halfScores',None);slots.pop('halfScoreBasis',None)
slots['fieldEvidence'].pop('halfScores',None)
assert slots['fieldEvidence']['periodScores']['basis']=='explicit_numbered_slots_and_final'
trial=copy.deepcopy(before)
assert recover_bound(trial,slots,False,clock)==['periodScores']
assert trial['periodScores']==slots['periodScores'] and not trial.get('halfScores')
assert trial['fieldEvidence']['periodScores']==slots['fieldEvidence']['periodScores']
native_blank={**copy.deepcopy(slots),'periodScores':[[],[]],'fieldEvidence':{}}
assert recover(native_blank,slots,clock)==['periodScores']
for patch in ({'sourceMatchId':'wrong'},{'source':'https://example.org/'},{'checkedAt':'2099-01-01T00:00:00Z'},{'basis':'unverified'}):
 bad=copy.deepcopy(slots);bad['fieldEvidence']['periodScores'].update(patch)
 assert recover_bound(copy.deepcopy(before),bad,False,clock)==[],patch
 invalid={**copy.deepcopy(slots),'periodScores':[['99'],['0']]}
 assert recover_bound(copy.deepcopy(before),invalid,False,clock)==[]
assert not recover_bound(copy.deepcopy(before),{**slots,'fieldEvidence':{}},False,clock)
print('PASS basketball independently verified numbered final periods, no unsupported regulation or overtime labels')


# Basketball market parser: group W1/W2 by actual bookmaker, reject
# historical, mixed-book and conflicting selections, and preserve native IDs.
price_source={**copy.deepcopy(incoming),'status':'scheduled','score':[None,None],'winner':None}
book={'name':'Example Book','id':1}
w1={'name':'w1','value':1.8,'bookmaker':book}
w2={'name':'w2','value':2.1,'bookmaker':book}
raw_price={'id':price_source['id'].removeprefix('scores24-basketball-'),'teams':[{'id':price_source['aId']},{'id':price_source['bId']}],'markets':[w1,w2]}
parse=S['badminton_board_quotes']
audit={}
quotes=parse(raw_price,price_source,'https://scores24.live/en/basketball/odds?date=2026-11-15',price_source['checkedAt'],audit,sport='basketball')
assert len(quotes)==1 and quotes[0]['sameBookmaker'] is True and audit['fixturesWithVerifiedPairs']==1
for markets in ([w1,{**w2,'bookmaker':{'name':'Other Book'}}],[w1,{**w2,'phase':'opening'}],[w1,{**w2,'period':'quarter'}],[w1,w2,{**w1,'value':1.9}],[w1,{**w2,'bookmaker':{'name':'Example Book','id':2}}]):
 assert not parse({**raw_price,'markets':markets},price_source,'source',price_source['checkedAt'],sport='basketball'),markets
assert not parse(raw_price,{**price_source,'status':'live'},'source',price_source['checkedAt'],sport='basketball')
assert len(parse({**raw_price,'markets':[{**v,'inPlay':True} for v in (w1,w2)]},{**price_source,'status':'live'},'source',price_source['checkedAt'],sport='basketball'))==1
price_source['priceQuotes']=quotes
apply_quotes=context['basketball_bound_board_quotes']
fixture={**copy.deepcopy(before),'status':'scheduled','priceQuotes':[]}
state={}
assert apply_quotes(fixture,price_source,False,state,clock)==1
q=fixture['priceQuotes'][0]
assert q['rowBinding']['id']==fixture['id'] and q['sourceTeamIds']==q['teamIds']
assert [v['price'] for v in q['sides']]==[1.8,2.1]
reverse_fixture={**copy.deepcopy(reversed_row),'status':'scheduled','priceQuotes':[]}
assert apply_quotes(reverse_fixture,price_source,True,{},clock)==1
q=reverse_fixture['priceQuotes'][0]
assert q['teamIds']==q['sourceTeamIds'][::-1] and [v['price'] for v in q['sides']]==[2.1,1.8]
assert not apply_quotes({**fixture,'sourceContexts':[]},price_source,False,{},clock)
assert not apply_quotes({**fixture,'status':'live'},price_source,False,{},clock)
# Exact same native event can carry a price when gender was not disclosed.
# Missing gender remains missing, and explicit conflicts/cross-source gaps
# still fail closed.
native={**copy.deepcopy(price_source),'gender':'','priceQuotes':[]}
unknown={**copy.deepcopy(price_source),'gender':''}
assert bind(unknown,[native])==(native,False)
assert apply_quotes(native,unknown,False,{},clock)==1
assert native['gender']=='' and native['priceQuotes'][0]['rowBinding']['id']==native['id']
assert bind(unknown,[{**native,'gender':'men'}]) is not None
assert bind({**unknown,'gender':'women'},[{**native,'gender':'men'}]) is None
assert bind(unknown,[{**fixture,'gender':''}]) is None
assert bind(unknown,[fixture]) is None
for changes in ({'source':'https://scores24.live/en/basketball/m-wrong'},{'aId':'999999'},{'sourceContexts':[]},{'country':''},{'competition':'Other League'},{'discipline':''},{'sourceConflicts':True}):
 assert bind(unknown,[{**native,**changes}]) is None,changes
assert bind(unknown,[native,copy.deepcopy(native)]) is None
print('PASS basketball exact native binding with unknown gender; conflicting categories and cross-source gaps rejected')
print('PASS basketball verified named bookmaker pairs, exact binding, phase and reversed orientation')




