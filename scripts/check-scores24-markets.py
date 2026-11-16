import copy,json,pathlib,runpy,gzip
ROOT=pathlib.Path(__file__).resolve().parents[1];P=runpy.run_path(str(ROOT/'scripts/scores24-markets.py'));fixture=json.loads((ROOT/'data/scores24-market-fixture.json').read_bytes());q=P['quote'](fixture['raw'],fixture['sport'],fixture['context'],'2026-11-16T09:00:00+07:00');assert q and q['bookmakerStatus']=='not_disclosed'and q['sameBookmaker']is None and q['identityVerified'];assert q['sides'][0]['price']>1
ctx=copy.deepcopy(fixture['context']);ctx['teamIds']=ctx['teamIds'][::-1];r=P['quote'](fixture['raw'],fixture['sport'],ctx,'2026-11-16T09:00:00+07:00');assert [s['price']for s in r['sides']]==[s['price']for s in q['sides']][::-1]
for field,value in [('id','wrong'),('sport_slug','wrong'),('slug','wrong')]:
 raw={**fixture['raw'],field:value}
 try:P['quote'](raw,fixture['sport'],fixture['context'],'stamp');raise AssertionError('Wrong quote identity accepted')
 except ValueError:pass
url=P['request_url'](fixture['sport'],['test-slug']);assert 'slugs%5Bbasketball%5D%5B0%5D=test-slug'in url and 'token'not in url
print('PASS: real public quote, exact sport/slug/event ID, source-proven reversed A/B, undisclosed bookmaker stays unknown, authenticated secrets unnecessary')
