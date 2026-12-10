import copy,json,pathlib,runpy,gzip
ROOT=pathlib.Path(__file__).resolve().parents[1];P=runpy.run_path(str(ROOT/'scripts/scores24-markets.py'));fixture=json.loads((ROOT/'data/scores24-market-fixture.json').read_bytes());q=P['quote'](fixture['raw'],fixture['sport'],fixture['context'],'2026-11-16T09:00:00+07:00');assert q and q['bookmakerStatus']=='not_disclosed'and q['sameBookmaker']is None and q['identityVerified'];assert q['sides'][0]['price']>1
ctx=copy.deepcopy(fixture['context']);ctx['teamIds']=ctx['teamIds'][::-1];r=P['quote'](fixture['raw'],fixture['sport'],ctx,'2026-11-16T09:00:00+07:00');assert [s['price']for s in r['sides']]==[s['price']for s in q['sides']][::-1]
for field,value in [('id','wrong'),('sport_slug','wrong'),('slug','wrong')]:
 raw={**fixture['raw'],field:value}
 try:P['quote'](raw,fixture['sport'],fixture['context'],'stamp');raise AssertionError('Wrong quote identity accepted')
 except ValueError:pass
url=P['request_url'](fixture['sport'],['test-slug']);assert 'slugs%5Bbasketball%5D%5B0%5D=test-slug'in url and 'token'not in url
print('PASS: real public quote, exact sport/slug/event ID, source-proven reversed A/B, undisclosed bookmaker stays unknown, authenticated secrets unnecessary')


import datetime as dt
raw=fixture['raw'];ctx=fixture['context'];slug=raw['slug'];sport=fixture['sport'];stamp='2026-11-16T09:00:00+07:00'
row={'id':'canonical-1','start':'2026-11-17T00:00:00Z','date':'2026-11-17','status':'scheduled'}
targets={slug:[(row,ctx)]}
resolve=P['resolve_batch'];conflicts=P['target_conflicts']
assert conflicts(targets)==set()
assert resolve([raw],sport,[slug],targets,stamp)[0][3]['status']=='ok'
assert resolve([],sport,[slug],targets,stamp)[0][3]['status']=='missing_response'
assert resolve([{**raw,'markets':[]}],sport,[slug],targets,stamp)[0][3]['status']=='no_price'
assert resolve([{**raw,'id':'different'}],sport,[slug],targets,stamp)[0][3]['status']=='invalid_identity_or_market'
assert resolve([raw,{**raw,'markets':[]}],sport,[slug],targets,stamp)[0][3]['status']=='conflicting_response'
assert resolve([raw,raw],sport,[slug],targets,stamp)[0][3]['status']=='ok'
assert len(resolve([raw],sport,[slug],{slug:[(row,ctx),(row,ctx)]},stamp))==1
duplicate={slug:[(row,ctx),({**row,'id':'other'},ctx)]}
assert conflicts(duplicate)=={slug}
assert all(q is None and check['status']=='ambiguous_identity' for _,_,q,check in resolve([raw],sport,[slug],duplicate,stamp,conflicts(duplicate)))
alternate={slug:[(row,ctx)],'other-slug':[(row,ctx)]}
assert conflicts(alternate)=={slug,'other-slug'}
reversed_ctx={**ctx,'teamIds':ctx['teamIds'][::-1]}
assert conflicts({slug:[(row,ctx),(row,reversed_ctx)]})=={slug}
broken={**raw,'markets':raw['markets']+[{'name':'w1','value':8.5}]}
assert resolve([broken],sport,[slug],targets,stamp)[0][3]['status']=='invalid_identity_or_market'
assert resolve([{**raw,'markets':[{'name':'w1','value':3.1,'bookmaker':'bad'},{'name':'w2','value':1.37}]}],sport,[slug],targets,stamp)[0][2]['bookmakerStatus']=='not_disclosed'
priority=P['market_priority'];today=dt.date(2026,11,17);state={'marketChecks':{'canonical-1':{'attemptedAt':stamp}}}
unpriced=priority([(row,ctx)],today,state)
priced=priority([({**row,'priceInfo':{'checkedAt':stamp}},ctx)],today,state)
finished=priority([({**row,'status':'completed'},ctx)],today,state)
tomorrow=priority([({**row,'date':'2026-11-18'},ctx)],today,state)
assert unpriced<priced<finished<tomorrow
assert priority([({**row,'id':'never-checked'},ctx)],today,state)<unpriced
for name in ('scores24-markets.py','refresh-sports-context.py'):
 p=ROOT/'scripts'/name;compile(p.read_text(),str(p),'exec')
print('PASS: missing response is not success; exact identity, duplicate/conflicting markets, bookmaker evidence, priority and Python syntax.')

assert conflicts({slug:[(row,ctx)],'different-slug':[(row,{**ctx,'providerMatchId':'different'})]})=={slug,'different-slug'}
queue={'gap-a':[(row,ctx)],'gap-b':[(dict(row,id='gap-b'),ctx)],'priced-a':[(dict(row,id='priced-a',priceInfo={'checkedAt':stamp}),ctx)],'priced-b':[(dict(row,id='priced-b',priceInfo={'checkedAt':stamp}),ctx)],'next-day':[(dict(row,id='next-day',date='2026-11-18'),ctx)]}
assert P['ordered_slugs'](queue,today,state)==['gap-b','priced-a','gap-a','priced-b','next-day']

# Strict fresh named-bookmaker recovery, independent of provider request budget.
clock=dt.datetime(2026,11,17,1,tzinfo=dt.timezone.utc)
valid={'market':'match_winner','source':'https://scores24.live/','identityVerified':True,'phase':'source_display','checkedAt':'2026-11-17T00:30:00Z','sides':[{'price':1.8,'bookmaker':'Book A'},{'price':2.1,'bookmaker':'book a'}]}
gap=P['winner_coverage_gap']
def withq(q):return {**row,'priceQuotes':[q]}
def basketball_q(q):return dict(withq(q),start='2026-11-17T02:00:00Z')
assert gap(withq(valid),'basketball',clock)==2  # scheduled kickoff already passed
assert gap(dict(withq(valid),start='2026-11-17T02:00:00Z'),'basketball',clock)==0
assert gap(withq(valid),'football',clock)==2
football={**valid,'draw':3.4,'drawBookmaker':'Book A'}
assert gap(withq(football),'football',clock)==0
assert gap(withq({**football,'drawBookmaker':'Other'}),'football',clock)==2
assert gap(dict(withq({**valid,'checkedAt':'2026-11-16T23:59:59Z'}),start='2026-11-17T02:00:00Z'),'volleyball',clock)==1
assert gap(dict(withq({**valid,'checkedAt':'2026-11-17T00:00:00Z'}),start='2026-11-17T02:00:00Z'),'badminton',clock)==0
assert gap(withq(valid),'badminton',clock)==2  # scheduled kickoff already passed
assert gap(basketball_q({**valid,'checkedAt':'2026-11-17T01:00:01Z'}),'basketball',clock)==2
assert gap(basketball_q({**valid,'checkedAt':'2026-11-17T00:30:00'}),'basketball',clock)==2
assert gap(basketball_q({**valid,'phase':'opening'}),'basketball',clock)==2
assert gap(basketball_q({**valid,'observationBasis':'last_price_change'}),'basketball',clock)==2
assert gap(basketball_q({**valid,'identityVerified':False}),'basketball',clock)==2
assert gap(basketball_q({**valid,'sides':[{'price':1.8,'bookmaker':'Unknown'},{'price':2.1,'bookmaker':'Unknown'}]}),'basketball',clock)==2
assert gap(basketball_q({**valid,'sides':[{'price':1.8,'bookmaker':'A'},{'price':2.1,'bookmaker':'B'}]}),'basketball',clock)==2
assert gap({**row,'priceInfo':{'checkedAt':stamp}},'basketball',clock)==2
def entry(mid,quote=None,**kw):
 r={**row,'id':mid,**kw}
 if quote:r['priceQuotes']=[quote]
 return [(r,ctx)]
strict={'gap1':entry('gap1'),'gap2':entry('gap2'),'gap3':entry('gap3'),'fresh1':entry('fresh1',valid),'fresh2':entry('fresh2',valid),'terminal':entry('terminal',status='completed'),'future':entry('future',date='2026-11-18')}
strict={slug:[(dict(r,start=r['date']+'T02:00:00Z'),c) for r,c in entries] for slug,entries in strict.items()}
ordered=P['ordered_recovery_slugs'](strict,today,{'marketChecks':{'gap1':{'attemptedAt':stamp}}},'basketball',clock)
assert ordered==['gap2','gap3','fresh1','gap1','fresh2','future','terminal']
assert set(ordered)==set(strict) and len(ordered)==len(strict)
print('PASS: strict same-bookmaker complete fresh winner gap, timestamps, missing draw, unknown books, stale evidence and bounded 2:1 recovery fairness.')

# Keep gap eligibility consistent with GoldEdge for explicit bookmaker rejection.
assert gap(basketball_q({**valid,'sameBookmaker':False}),'basketball',clock)==2
assert gap(basketball_q({**valid,'observationBasis':' last_price_change '}),'basketball',clock)==2
for placeholder in ('not_disclosed','n/a','-',' '):
 assert gap(basketball_q({**valid,'sides':[{'price':1.8,'bookmaker':placeholder},{'price':2.1,'bookmaker':placeholder}]}),'basketball',clock)==2
print('PASS: explicit bookmaker rejection, placeholder names and normalized observation basis.')
# Basketball recovery must not skip an actual gap because a stale, wrong
# fixture, or incompatible-phase observation happens to carry two prices.
future_row=dict(withq(valid),start='2026-11-17T02:00:00Z',aId='team-a',bId='team-b')
assert gap(future_row,'basketball',clock)==0
for patch in ({'sourceConflicts':True},{'kickoffConfirmed':False},{'status':'completed'},{'start':'2026-11-17T01:00:00Z'},{'start':'invalid'}):
 assert gap({**future_row,**patch},'basketball',clock)==2,patch
for patch in ({'conflict':True},{'sourceConflicts':True},{'bookmakerStatus':'not_disclosed'},{'period':'quarter-1'},{'phase':'historical'},{'phase':'live'},{'stage':'live','inPlay':False},{'rowBinding':{'id':'wrong'}},{'period':'match-inplay'}):
 assert gap({**future_row,'priceQuotes':[{**valid,**patch}]},'basketball',clock)==2,patch
binding={k:future_row[k] for k in ('id','aId','bId','start')}
assert gap({**future_row,'priceQuotes':[{**valid,'rowBinding':binding}]},'basketball',clock)==0
assert gap({**future_row,'priceQuotes':[{**valid,'rowBinding':{**binding,'aId':'other'}}]},'basketball',clock)==2
live_row={**future_row,'status':'live','start':'2026-11-17T00:20:00Z'}
assert gap(live_row,'basketball',clock)==2
assert gap({**live_row,'priceQuotes':[{**valid,'phase':'live'}]},'basketball',clock)==0
assert gap({**live_row,'start':'2026-11-17T00:40:00Z','priceQuotes':[{**valid,'phase':'live'}]},'basketball',clock)==2
for placeholder in ('none','null','tbd','undefined','ไม่ระบุ','ไม่มีข้อมูล'):
 q={**valid,'sides':[{'price':1.8,'bookmaker':placeholder},{'price':2.1,'bookmaker':placeholder}]}
 assert gap({**future_row,'priceQuotes':[q]},'basketball',clock)==2,placeholder
print('PASS basketball recovery priority checks phase, kickoff, binding and conflicting evidence without changing quota')


# Badminton: new next-day schedules outrank terminal/historical records.
future_queue={'today-gap':entry('today-gap'),'today-fresh':entry('today-fresh',valid),'tomorrow-gap':entry('tomorrow-gap',date='2026-11-18'),'tomorrow-fresh':entry('tomorrow-fresh',valid,date='2026-11-18'),'day2-gap':entry('day2-gap',date='2026-11-19'),'terminal':entry('terminal',status='completed'),'yesterday':entry('yesterday',date='2026-11-16',status='completed')}
badminton_queue={slug:[(dict(r,start=r['date']+'T02:00:00Z'),c) for r,c in entries] for slug,entries in future_queue.items()}
assert P['ordered_recovery_slugs'](badminton_queue,today,{},'badminton',clock)==['today-gap','today-fresh','tomorrow-gap','day2-gap','tomorrow-fresh','terminal','yesterday']
assert gap(dict(withq({k:v for k,v in valid.items() if k!='identityVerified'}),start='2026-11-17T02:00:00Z'),'badminton',clock)==2
assert gap(dict(withq(valid),status='live'),'badminton',clock)==2
assert gap(dict(withq(dict(valid,phase='live')),status='live'),'badminton',clock)==0
assert gap(dict(withq(dict(valid,phase='live')),start='2026-11-17T02:00:00Z'),'badminton',clock)==2
print('PASS: upcoming badminton priority and strict live/identity coverage gaps')

# Volleyball: prioritize upcoming matches without sacrificing same-day freshness.
volley_queue={slug:[(dict(r,start=r['date']+'T02:00:00Z'),c) for r,c in entries] for slug,entries in future_queue.items()}
assert P['ordered_recovery_slugs'](volley_queue,today,{},'volleyball',clock)==['today-gap','today-fresh','tomorrow-gap','day2-gap','tomorrow-fresh','terminal','yesterday']
defer=P['deferred_market_check'];src=ctx['source'];at='2026-11-17T01:00:00Z'
prior={'status':'ok','source':src,'attemptedAt':stamp,'checkedAt':stamp}
d=defer(prior,src,at,'source_backoff')
assert d=={'status':'deferred','source':src,'attemptedAt':stamp,'checkedAt':stamp,'deferredAt':at,'priceGapReason':'source_backoff'}
assert defer(None,src,at,'time_budget')=={'status':'deferred','source':src,'deferredAt':at,'priceGapReason':'time_budget'}
assert 'attemptedAt' not in defer(prior,'other-source',at,'source_backoff')
assert defer(d,src,'2026-11-17T02:00:00Z','source_backoff')['attemptedAt']==stamp
two={'a':entry('a'),'b':entry('b')}
assert P['ordered_recovery_slugs'](two,today,{'marketChecks':{'a':{'status':'deferred','attemptedAt':at},'b':{'status':'ok','attemptedAt':stamp}}},'volleyball',clock)==['a','b']
assert P['ordered_recovery_slugs'](two,today,{'marketChecks':{'a':d,'b':{'status':'ok','attemptedAt':'2026-11-15T01:00:00Z'}}},'volleyball',clock)==['b','a']
print('PASS: volleyball near-term recovery and genuine attempt timestamps across source cooldowns')

# Proactive refresh before the 60-minute reporting deadline, without
# relabeling a still-current quote as stale in the ordinary coverage rule.
def deadline_row(mid,minutes):
 return entry(mid,dict(valid,checkedAt=(clock-dt.timedelta(minutes=minutes)).isoformat()),start='2026-11-17T02:00:00Z')
deadline={'a-recent':deadline_row('a-recent',15),'z-expiring':deadline_row('z-expiring',50)}
assert gap(deadline['z-expiring'][0][0],'volleyball',clock)==0
assert gap(deadline['z-expiring'][0][0],'volleyball',clock,fresh_seconds=2700)==1
assert gap(deadline_row('boundary',45)[0][0],'volleyball',clock,fresh_seconds=2700)==0
assert gap(deadline_row('expired',61)[0][0],'volleyball',clock)==1
assert P['ordered_recovery_slugs'](deadline,today,{},'volleyball',clock)==['z-expiring','a-recent']
assert gap(deadline['z-expiring'][0][0],'basketball',clock)==0
assert gap(deadline['z-expiring'][0][0],'basketball',clock,fresh_seconds=2700)==1
assert gap(deadline_row('boundary',45)[0][0],'basketball',clock,fresh_seconds=2700)==0
assert gap(deadline_row('expired',61)[0][0],'basketball',clock)==1
assert P['ordered_recovery_slugs'](deadline,today,{},'basketball',clock)==['z-expiring','a-recent']
assert P['ordered_recovery_slugs'](deadline,today,{},'football',clock)==['a-recent','z-expiring']
print('PASS volleyball proactive freshness deadline priority without changing published freshness')

# A busy current day must leave early ordering positions for upcoming gaps.
rolling={f'current-{i:02}':entry(f'current-{i:02}',date='2026-11-17') for i in range(24)}
rolling.update({k:future_queue[k] for k in ('tomorrow-gap','day2-gap','terminal')})
rolling={k:[(dict(r,start=r['date']+'T23:00:00Z'),c) for r,c in v] for k,v in rolling.items()}
order=P['ordered_recovery_slugs'](rolling,today,{},'volleyball',clock)
assert order[8]=='tomorrow-gap' and order[17]=='day2-gap'
assert len(order)==len(set(order))==len(rolling) and set(order)==set(rolling)
checks={'marketChecks':{'tomorrow-gap':{'attemptedAt':'2026-11-17T00:00:00Z'}}}
assert P['ordered_recovery_slugs'](rolling,today,checks,'volleyball',clock)[8]=='day2-gap'
nextday=today+dt.timedelta(days=1);nextclock=clock+dt.timedelta(days=1)
nextorder=P['ordered_recovery_slugs'](rolling,nextday,{},'volleyball',nextclock)
assert nextorder[0]=='tomorrow-gap' and nextorder[1]=='day2-gap'
basket_order=P['ordered_recovery_slugs'](rolling,today,{},'basketball',clock)
assert basket_order[8]=='tomorrow-gap' and basket_order[17]=='day2-gap'
assert len(basket_order)==len(set(basket_order))==len(rolling) and set(basket_order)==set(rolling)
assert P['ordered_recovery_slugs'](rolling,today,checks,'basketball',clock)[8]=='day2-gap'
assert P['ordered_recovery_slugs'](rolling,nextday,{},'basketball',nextclock)[:2]==['tomorrow-gap','day2-gap']
assert P['ordered_recovery_slugs'](two,today,{'marketChecks':{'a':{'status':'deferred','attemptedAt':at},'b':{'status':'ok','attemptedAt':stamp}}},'basketball',clock)==['a','b']
assert P['ordered_recovery_slugs'](two,today,{'marketChecks':{'a':d,'b':{'status':'ok','attemptedAt':'2026-11-15T01:00:00Z'}}},'basketball',clock)==['b','a']
assert P['ordered_recovery_slugs'](rolling,today,{},'football',clock).index('tomorrow-gap')>=24
print('PASS automatic volleyball rolling recovery, bounded future ordering, date rollover and sport isolation')

# Volleyball gap diagnostics must not convert incomplete market evidence to a
# complete current-price result, nor count repeated bindings as new matches.
vraw={**raw,'sport_slug':'volleyball','markets':[{'name':'w1','value':1.8,'bookmaker':{'name':'Book'}},{'name':'w2','value':2.1,'bookmaker':{'name':'Book'}}]}
vctx={**ctx,'source':'https://scores24.live/en/volleyball/m-'+slug}
vtargets={slug:[(row,vctx)]}
def why(payload,conflicts=None):
 return resolve(payload,'volleyball',[slug],vtargets,stamp,conflicts)[0][3]['priceGapReason']
assert why([vraw])=='named_same_bookmaker_pair'
assert why([])=='missing_response'
assert why([vraw],{slug})=='ambiguous_identity'
assert why([{**vraw,'markets':[]}])=='no_markets'
assert why([{**vraw,'markets':[vraw['markets'][0]]}])=='missing_winner_side'
assert why([{**vraw,'markets':[{**vraw['markets'][0],'value':0},vraw['markets'][1]]}])=='invalid_winner_price'
assert why([{**vraw,'markets':[{**vraw['markets'][0],'bookmaker':None},vraw['markets'][1]]}])=='bookmaker_not_disclosed'
assert why([{**vraw,'markets':[{**vraw['markets'][0],'bookmaker':{'name':'Other'}},vraw['markets'][1]]}])=='different_bookmakers'
assert why([{**vraw,'id':'other'}])=='invalid_identity_or_market'
assert why([vraw,{**vraw,'markets':[]}])=='conflicting_response'
# Isolated function test: no network or dependency initialization.
import ast
path=ROOT/'scripts/refresh-sports-context.py'
tree=ast.parse(path.read_text())
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='badminton_exact_market_scope')
ns={}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),ns)
day=today.isoformat()
docs={('volleyball',day):(None,{'matches':[row,dict(row,id='live',status='live'),dict(row,id='untargeted'),dict(row,id='finished',status='completed')]}),('badminton',day):(None,{'matches':[row]})}
obs={(day,row['id']):{'missing_winner_side','different_bookmakers'},(day,'live'):{'source_backoff'}}
scope=ns['badminton_exact_market_scope'](docs,today,obs,'volleyball')['dates'][day]['byStatus']
assert scope['scheduled']=={'fixtures':2,'withExactTarget':1,'reasonCounts':{'multiple_binding_outcomes':1,'not_targeted':1}}
assert scope['live']=={'fixtures':1,'withExactTarget':1,'reasonCounts':{'source_backoff':1}}
assert scope['other']['fixtures']==1
assert ns['badminton_exact_market_scope'](docs,today,{})['dates'][day]['byStatus']['scheduled']['fixtures']==1
print('PASS volleyball exact-market reason diagnostics and unique daily fixture scope')

# Volleyball: a price from the wrong phase or an already passed scheduled
# kickoff is not current coverage for recovery ordering.
scheduled=dict(row,start='2026-11-17T02:00:00Z',priceQuotes=[valid])
assert gap(scheduled,'volleyball',clock)==0
for change in (dict(phase='live'),dict(stage='historical'),dict(stage='history'),dict(sourceConflicts=['disputed']),dict(conflict=True),dict(observationBasis='last-price-change'),dict(inPlay=True)):
 assert gap(dict(scheduled,priceQuotes=[dict(valid,**change)]),'volleyball',clock)==2
for change in (dict(start='2026-11-17T00:00:00Z'),dict(start='2026-11-17T02:00:00'),dict(start=None),dict(sourceConflicts=['disputed'])):
 assert gap(dict(scheduled,**change),'volleyball',clock)==2
active=dict(row,status='live',start='2026-11-17T00:00:00Z')
assert gap(dict(active,priceQuotes=[valid]),'volleyball',clock)==2
live=dict(valid,phase='live')
assert gap(dict(active,priceQuotes=[live]),'volleyball',clock)==0
assert gap(dict(active,priceQuotes=[dict(live,inPlay=False)]),'volleyball',clock)==2
assert gap(dict(active,priceQuotes=[dict(live,checkedAt='2026-11-16T23:59:59Z')]),'volleyball',clock)==2
assert gap(dict(active,priceQuotes=[dict(live,sides=[dict(price=1.8,bookmaker='null'),dict(price=2.1,bookmaker='null')])]),'volleyball',clock)==2
print('PASS volleyball recovery priority rejects wrong phase, conflicting evidence, invalid kickoff and non-current quotes')

# Scope and binding gaps must remain eligible for recovery, not appear fresh.
bound_row=dict(scheduled,aId='a',bId='b',provider='Scores24')
binding={k:bound_row[k] for k in ('id','aId','bId','start','provider')}
bound_quote=dict(valid,rowBinding=binding,period='match')
assert gap(dict(bound_row,priceQuotes=[bound_quote]),'volleyball',clock)==0
for change in (dict(period='set-1'),dict(period='match-inplay'),dict(bookmakerStatus='not_disclosed'),dict(rowBinding=None),dict(rowBinding={'id':bound_row['id']}),dict(rowBinding=dict(binding,aId='wrong')),dict(rowBinding=dict(binding,provider='Other'))):
 assert gap(dict(bound_row,priceQuotes=[dict(bound_quote,**change)]),'volleyball',clock)==2
for placeholder in ('undefined','—','not   disclosed','ไม่ระบุ','ไม่มีข้อมูล'):
 assert gap(dict(bound_row,priceQuotes=[dict(bound_quote,sides=[dict(price=1.8,bookmaker=placeholder),dict(price=2.1,bookmaker=placeholder)])]),'volleyball',clock)==2
assert gap(dict(bound_row,priceQuotes=True),'volleyball',clock)==2
assert gap(dict(bound_row,priceQuotes=True,priceInfo=bound_quote),'volleyball',clock)==0
assert gap(dict(active,priceQuotes=[dict(live,period='match-inplay')]),'volleyball',clock)==0
print('PASS volleyball recovery priority respects exact market scope and optional canonical binding')


# Volleyball odds-board parsing and binding: offline source fixture with
# synthetic named bookmaker quotes, never a new published price.
import runpy
S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'))
C=runpy.run_path(str(ROOT/'scripts/sports-context.py'))
board=json.loads((ROOT/'data/scores24-fixtures/volleyball.json').read_text())
group=board['state']['data']['data'][0]
event=copy.deepcopy(group['matches'][0])
event.update(isFinished=False,isLive=False,status={'name':'not started','code':'0'},markets=[
 {'name':'w1','value':1.8,'bookmaker':{'name':'One'}},
 {'name':'w2','value':2.1,'bookmaker':{'name':'One'}},
 {'name':'w1','value':1.7,'bookmaker':{'name':'Two'}},
 {'name':'w2','value':2.3,'bookmaker':{'name':'Two'}}])
m=S['normalize'](event,group['league'],'volleyball',stamp)
url='https://scores24.live/en/volleyball/odds'
quotes=S['badminton_board_quotes'](event,m,url,stamp,sport='volleyball')
assert len(quotes)==2 and all(q['identityVerified'] and q['sourceMatchId']==str(event['id']) for q in quotes)
assert not S['badminton_board_quotes'](dict(event,markets=[event['markets'][0],event['markets'][3]]),m,url,stamp,sport='volleyball')
conflicted=dict(event,markets=event['markets'][:2]+[dict(event['markets'][0],value=1.9)])
assert not S['badminton_board_quotes'](conflicted,m,url,stamp,sport='volleyball')
m['priceQuotes']=quotes
tree=ast.parse((ROOT/'scripts/refresh-sports-context.py').read_text())
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('signature','merge_badminton_board','merge_volleyball_board','odds_page','queries')]
env={'C':C,'S':S,'dt':dt,'json':json,'re':__import__('re'),'VOLLEYBALL_FILL':runpy.run_path(str(ROOT/'scripts/volleyball-native-board-fill.py'))}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'volleyball-board-test','exec'),env)
signature=env['signature']; merge=env['merge_volleyball_board']
def attempt(rows):
 state={'offers':{}}
 doc={'sport':'volleyball','matches':rows}
 index={}
 for item in rows:index.setdefault(signature(item),[]).append(item)
 result=merge(m,{('volleyball',m['date']):(None,doc)},index,state)
 return result,state
bound=copy.deepcopy(m);bound['priceQuotes']=[]
result,state=attempt([bound])
assert result=='quotes_recovered' and len(state['offers'][bound['id']])==2
assert all(q['rowBinding']['id']==bound['id'] for q in state['offers'][bound['id']])
unbound=dict(bound,id='another-provider',sourceContexts=[],priceQuotes=[])
assert attempt([unbound])==('unbound_alias',{'offers':{}})
assert attempt([])==('unbound_fixture',{'offers':{}})
assert attempt([bound,copy.deepcopy(bound)])==('identity_conflict',{'offers':{}})
assert attempt([dict(bound,status='live')])==('stage_mismatch',{'offers':{}})
assert attempt([dict(bound,aId='wrong')])==('identity_conflict',{'offers':{}})
rev=dict(bound,id='bound-cross-provider',a=m['b'],b=m['a'],aId='other-b',bId='other-a',priceQuotes=[],sourceContexts=[dict(m['sourceContexts'][0],teamIds=[m['bId'],m['aId']])])
result,state=attempt([rev])
assert result=='quotes_recovered'
assert state['offers'][rev['id']][0]['sides']==quotes[0]['sides'][::-1]
assert state['offers'][rev['id']][0]['teamIds']==[m['bId'],m['aId']]
other=copy.deepcopy(event);other['id']=str(event['id'])+'1'
collision=copy.deepcopy(event);collision['teams'][0]['name']='Conflicting team'
testboard=copy.deepcopy(board)
testboard['state']['data']['data']=[dict(group,matches=[event,other,None,collision,event,other])]
payload=('window.__REACT_QUERY_STATE__=JSON.parse('+json.dumps(json.dumps({'queries':[testboard]}))+');').encode()
rejected=[];audit={}
rows=env['odds_page'](payload,'volleyball','2026-11-15',url,stamp,rejected,audit)
assert len(rows)==1 and rows[0]['id']=='scores24-volleyball-'+str(other['id'])
assert len(rejected)==3 and audit['conflictingFixtureIds']==1 and audit['acceptedFixtures']==1
print('PASS volleyball board same-bookmaker quotes, exact source binding, reverse orientation, ambiguity quarantine and malformed-row isolation')

# Retain the independently observed named pair when a subsequent exact
# response contains no bookmaker; do not fabricate a combined observation.
keep=C['merge_volleyball_exact_offer']
fixture=dict(bound,status='scheduled',start='2026-12-05T15:00:00+07:00')
binding={k:fixture.get(k) for k in ('id','provider','aId','bId','start')}
named=dict(quotes[0],rowBinding=binding,checkedAt='2026-12-05T11:30:00+07:00')
unknown=dict(named,source='https://scores24.live/en/volleyball/m-example',checkedAt='2026-12-05T11:45:00+07:00',bookmakerStatus='not_disclosed',sameBookmaker=None,sides=[{'price':1.81,'bookmaker':None},{'price':2.09,'bookmaker':None}])
unknown.pop('rowBinding',None)
def try_keep(old=named,new=unknown,row=fixture):
 state={'offers':{row['id']:[copy.deepcopy(old)]}}
 result=keep(state,row,copy.deepcopy(new))
 return result,state['offers'][row['id']]
assert try_keep()==(1,[unknown,named])
for patch in (dict(checkedAt='2026-12-05T10:44:59+07:00'),dict(checkedAt='2026-12-05T11:46:00+07:00'),dict(rowBinding=dict(binding,aId='wrong')),dict(sourceMatchId='other'),dict(teamIds=named['teamIds'][::-1]),dict(sourceTeamIds=named['sourceTeamIds'][::-1]),dict(identityVerified=False),dict(source='https://example.com/odds'),dict(phase='closing'),dict(stage='live'),dict(inPlay=True),dict(sides=[{'price':1.8,'bookmaker':'unknown'},{'price':2.1,'bookmaker':'unknown'}])):
 assert try_keep(dict(named,**patch))==(0,[unknown])
for patch in (dict(bookmakerStatus='confirmed'),dict(sourceMatchId='other'),dict(identityVerified=False),dict(checkedAt='2026-12-05T15:00:00+07:00')):
 q=dict(unknown,**patch)
 assert try_keep(new=q)==(0,[q])
for patch in (dict(status='live'),dict(status='completed'),dict(sourceConflicts=['disputed']),dict(aId='changed')):
 assert try_keep(row=dict(fixture,**patch))==(0,[unknown])
print('PASS volleyball independently verified named board evidence survives unnamed detail without timestamp or bookmaker inference')

# A newer unnamed detail must not replace the selected fresh named board
# quote. Preserve the old timestamp and reject mismatched fixture proof.
choose=C['select_price'];check=C['volleyball_named_current']
now=dt.datetime.fromisoformat('2026-12-05T11:46:00+07:00')
vrow=dict(fixture,sourceContexts=[dict(m['sourceContexts'][0],provider='Scores24',providerMatchId=named['sourceMatchId'],teamIds=named['teamIds'],sourceTeamIds=named['sourceTeamIds'])],priceQuotes=[copy.deepcopy(unknown),copy.deepcopy(named)])
assert check(vrow,named,now)
chosen=choose(copy.deepcopy(vrow),now)
assert chosen['priceInfo']==named and chosen['prices']==[s['price'] for s in named['sides']]
assert chosen['priceQuotes']==vrow['priceQuotes']
for patch in (dict(checkedAt='2026-12-05T10:45:59+07:00'),dict(sourceMatchId='other'),dict(rowBinding=dict(binding,aId='wrong')),dict(stage='live'),dict(identityVerified=False),dict(bookmakerStatus='not_disclosed'),dict(sides=[{'price':1.8,'bookmaker':'null'},{'price':2.1,'bookmaker':'null'}])):
 assert not check(vrow,dict(named,**patch),now)
assert not check(dict(vrow,sourceContexts=[]),named,now)
assert not check(dict(vrow,sourceConflicts=['disputed']),named,now)
assert not check(dict(vrow,status='live'),named,now)
assert not check(dict(vrow,start='2026-12-05T11:00:00+07:00'),named,now)
# Without a fresh verified alternative, existing selection behavior is unchanged.
stale=dict(named,checkedAt='2026-12-05T10:00:00+07:00')
assert choose(dict(vrow,priceQuotes=[stale,unknown]),now)['priceInfo']==unknown
print('PASS volleyball preferred named current price preserves original observation and exact source identity')

# Volleyball per-selection market phase: never combine a prematch price
# with a live price, even if both are listed by the same bookmaker.
def volleyball_board_pair(status,patch_a=None,patch_b=None):
 a=dict(event['markets'][0],**(patch_a or {}))
 b=dict(event['markets'][1],**(patch_b or {}))
 return S['badminton_board_quotes'](dict(event,markets=[a,b]),dict(m,status=status),url,stamp,sport='volleyball')
assert len(volleyball_board_pair('scheduled'))==1
assert not volleyball_board_pair('live')
assert not volleyball_board_pair('live',dict(phase='live'))
assert not volleyball_board_pair('scheduled',dict(phase='live'))
assert not volleyball_board_pair('live',dict(phase='live'),dict(phase='prematch'))
assert not volleyball_board_pair('live',dict(phase='live',inPlay=False),dict(phase='live'))
for patch in (dict(phase=' Opening '),dict(stage='historical'),dict(observationBasis='Last-Price-Change'),dict(period='set-1'),dict(period='match-inplay'),dict(unit='points'),dict(line=2.5),dict(identityVerified=False),dict(conflict=True),dict(bookmakerStatus='not_disclosed')):
 assert not volleyball_board_pair('scheduled',patch),patch
for name in ('—','undefined','ไม่ระบุ bookmaker','ไม่ระบุ','ไม่มีข้อมูล'):
 assert not volleyball_board_pair('scheduled',dict(bookmaker={'name':name}),dict(bookmaker={'name':name}))
v_live=volleyball_board_pair('live',dict(phase='live',period='match-inplay'),dict(stage='in play'))
assert len(v_live)==1 and v_live[0]['phase']=='live' and v_live[0]['stage']=='live' and v_live[0]['inPlay'] is True
assert v_live[0]['checkedAt']==stamp and v_live[0]['sourceMatchId']==str(event['id'])
print('PASS volleyball board requires both live selections and rejects conflicting market scope')

# Badminton proactive refresh and upcoming fairness under the same batches.
bd_deadline={'a-recent':deadline_row('a-recent',15),'z-expiring':deadline_row('z-expiring',50)}
assert gap(bd_deadline['z-expiring'][0][0],'badminton',clock)==0
assert gap(bd_deadline['z-expiring'][0][0],'badminton',clock,fresh_seconds=2700)==1
assert gap(deadline_row('boundary',45)[0][0],'badminton',clock,fresh_seconds=2700)==0
assert P['ordered_recovery_slugs'](bd_deadline,today,{},'badminton',clock)==['z-expiring','a-recent']
bd_order=P['ordered_recovery_slugs'](rolling,today,{},'badminton',clock)
assert bd_order[8]=='tomorrow-gap' and bd_order[17]=='day2-gap'
assert len(bd_order)==len(set(bd_order))==len(rolling) and set(bd_order)==set(rolling)
assert P['ordered_recovery_slugs'](rolling,today,checks,'badminton',clock)[8]=='day2-gap'
assert P['ordered_recovery_slugs'](rolling,nextday,{},'badminton',nextclock)[:2]==['tomorrow-gap','day2-gap']
print('PASS: badminton proactive price observation deadline, future rotation and unchanged target inventory')

# Ambiguous identities cannot yield verified quotes. Avoid network requests
# for these targets while keeping unique fixture-date audit counts.
quarantine=P['badminton_market_quarantine']
qrow={'id':'match-a','date':'2026-12-08','start':'2026-12-08T09:00:00Z'}
qctx={'providerMatchId':'100','teamIds':['a','b'],'sourceTeamIds':['a','b']}
qtargets={'disputed':[(qrow,qctx),(dict(qrow,id='match-b'),qctx),(qrow,qctx)],
 'valid':[(dict(qrow,id='match-c'),dict(qctx,providerMatchId='101'))]}
blocked=P['target_conflicts'](qtargets)
safe,affected,audit=quarantine(qtargets,['disputed','valid'],blocked)
assert blocked=={'disputed'} and safe==['valid']
assert affected=={('2026-12-08','match-a'),('2026-12-08','match-b')}
assert audit['blockedSlugs']==1 and audit['affectedFixtures']==2 and audit['details'][0]['fixtureCount']==2
fixed={'disputed':[(qrow,qctx)],'valid':qtargets['valid']}
assert quarantine(fixed,['disputed','valid'],P['target_conflicts'](fixed))[0]==['disputed','valid']
assert quarantine({},[],set())[2]['blockedSlugs']==0
print('PASS: locally ambiguous badminton targets excluded, audit preserved and automatic re-entry after identity correction')

# Football strict triplet proof: no cross-book, phase, or event inference.
football_ctx=dict(provider='Scores24',providerMatchId='101',source='https://scores24.live/en/soccer/m-test-football',teamIds=['11','22'],sourceTeamIds=['11','22'])
football_row=dict(id='scores24-football-101',provider='Scores24',date='2026-11-17',status='scheduled',start='2026-11-17T15:00:00+07:00',aId='11',bId='22',source=football_ctx['source'],sourceContexts=[football_ctx])
legs=[dict(name=k,value=v,bookmaker={'name':'Book A','id':1},stage='prematch',phase='source_display',period='match',unit='winner',observationBasis='market_polled_at') for k,v in [('w1',2.1),('x',3.2),('w2',3.0)]]
football_raw=dict(id=101,sport_slug='soccer',slug='test-football',markets=legs)
other=[dict(m,bookmaker={'name':'Other','id':2}) for m in legs[:2]]
def triplet(payload=football_raw,row=football_row):
 return resolve([payload],'football',['test-football'],{'test-football':[(row,football_ctx)]},'2026-11-17T12:00:00+07:00')[0][2]
q=triplet(dict(football_raw,markets=legs+other))
assert q['verifiedFootballTriplet'] and q['stage']=='prematch' and q['draw']==3.2
assert q['rowBinding']['start']==football_row['start']
assert [x['price'] for x in q['sides']]==[2.1,3.0]
for patch in ({'stage':None},{'phase':'opening'},{'period':'half-1'},{'observationBasis':'last_price_change'},{'bookmaker':{'name':'Book A','id':3}},{'value':True}):
 bad=[dict(legs[0],**patch),*legs[1:]]
 assert P['football_named_triplet'](bad) is None,patch
assert P['football_named_triplet'](legs+[dict(legs[0],value=3.5)]) is None
assert P['football_named_triplet'](legs+[dict(m,bookmaker={'name':'Other','id':2}) for m in legs]) is None
for patch in ({'aId':'wrong'},{'sourceContexts':[]},{'status':'live'},{'start':'2026-11-17T11:00:00+07:00'},{'sourceConflicts':True}):
 assert triplet(row=dict(football_row,**patch)) is None
print('PASS football explicit full 1X2 triplet: source stage, named bookmaker ID, exact native orientation and clock')
