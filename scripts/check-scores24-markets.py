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
assert gap(withq(valid),'basketball',clock)==0
assert gap(withq(valid),'football',clock)==2
football={**valid,'draw':3.4,'drawBookmaker':'Book A'}
assert gap(withq(football),'football',clock)==0
assert gap(withq({**football,'drawBookmaker':'Other'}),'football',clock)==2
assert gap(dict(withq({**valid,'checkedAt':'2026-11-16T23:59:59Z'}),start='2026-11-17T02:00:00Z'),'volleyball',clock)==1
assert gap(dict(withq({**valid,'checkedAt':'2026-11-17T00:00:00Z'}),start='2026-11-17T02:00:00Z'),'badminton',clock)==0
assert gap(withq(valid),'badminton',clock)==2  # scheduled kickoff already passed
assert gap(withq({**valid,'checkedAt':'2026-11-17T01:00:01Z'}),'basketball',clock)==2
assert gap(withq({**valid,'checkedAt':'2026-11-17T00:30:00'}),'basketball',clock)==2
assert gap(withq({**valid,'phase':'opening'}),'basketball',clock)==2
assert gap(withq({**valid,'observationBasis':'last_price_change'}),'basketball',clock)==2
assert gap(withq({**valid,'identityVerified':False}),'basketball',clock)==2
assert gap(withq({**valid,'sides':[{'price':1.8,'bookmaker':'Unknown'},{'price':2.1,'bookmaker':'Unknown'}]}),'basketball',clock)==2
assert gap(withq({**valid,'sides':[{'price':1.8,'bookmaker':'A'},{'price':2.1,'bookmaker':'B'}]}),'basketball',clock)==2
assert gap({**row,'priceInfo':{'checkedAt':stamp}},'basketball',clock)==2
def entry(mid,quote=None,**kw):
 r={**row,'id':mid,**kw}
 if quote:r['priceQuotes']=[quote]
 return [(r,ctx)]
strict={'gap1':entry('gap1'),'gap2':entry('gap2'),'gap3':entry('gap3'),'fresh1':entry('fresh1',valid),'fresh2':entry('fresh2',valid),'terminal':entry('terminal',status='completed'),'future':entry('future',date='2026-11-18')}
ordered=P['ordered_recovery_slugs'](strict,today,{'marketChecks':{'gap1':{'attemptedAt':stamp}}},'basketball',clock)
assert ordered==['gap2','gap3','fresh1','gap1','fresh2','terminal','future']
assert set(ordered)==set(strict) and len(ordered)==len(strict)
print('PASS: strict same-bookmaker complete fresh winner gap, timestamps, missing draw, unknown books, stale evidence and bounded 2:1 recovery fairness.')

# Keep gap eligibility consistent with GoldEdge for explicit bookmaker rejection.
assert gap(withq({**valid,'sameBookmaker':False}),'basketball',clock)==2
assert gap(withq({**valid,'observationBasis':' last_price_change '}),'basketball',clock)==2
for placeholder in ('not_disclosed','n/a','-',' '):
 assert gap(withq({**valid,'sides':[{'price':1.8,'bookmaker':placeholder},{'price':2.1,'bookmaker':placeholder}]}),'basketball',clock)==2
print('PASS: explicit bookmaker rejection, placeholder names and normalized observation basis.')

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
