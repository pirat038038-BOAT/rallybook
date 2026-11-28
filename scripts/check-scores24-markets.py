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
