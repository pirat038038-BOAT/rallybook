"""Five reported missing-price fixtures; conservative event joins, cache identity and real bookmakers."""
import copy,json,gzip,pathlib,runpy,datetime as dt
ROOT=pathlib.Path(__file__).resolve().parents[1];G=runpy.run_path(str(ROOT/'scripts/goldedge-sports.py'));C=runpy.run_path(str(ROOT/'scripts/sports-context.py'));fixtures=json.loads(gzip.decompress((ROOT/'data/goldedge-price-fixtures.json.gz').read_bytes()));stamp='2026-11-16T10:44:00+07:00'
for f in fixtures:
 row,event=f['row'],f['event'];match=G['associate'](event,[row]);assert match;quotes=G['quotes'](event,*match,stamp);assert quotes and all(q['sameBookmaker']and all(s['bookmaker']and s['price']>1 for s in q['sides'])for q in quotes)
 assert all(q['source'].startswith('https://www.goldedge.net/odds/football/mexico/liga-tdp/')for q in quotes)
 state={'offers':{row['id']:quotes},'eventMetadata':{row['id']:{'rowBinding':quotes[0]['rowBinding'],'competition':'Liga TDP','source':quotes[0]['source'],'checkedAt':stamp}}};result=C['apply']({**copy.deepcopy(row),'prices':[None,None]},state,'football');assert all(p>1 for p in result['prices'])and result['competition']=='Liga TDP';assert len({s['bookmaker']for q in result['priceQuotes']for s in q['sides']})==len(quotes)
 fresh={**copy.deepcopy(row),'bId':'different-opponent','prices':[None,None]};C['apply'](fresh,state,'football');assert fresh['prices']==[None,None] and fresh['competition']!= 'Liga TDP'
 reverse={**row,'a':row['b'],'b':row['a'],'aId':row['bId'],'bId':row['aId'],'score':row['score'][::-1]};m=G['associate'](event,[reverse]);assert m and m[1];rq=G['quotes'](event,*m,stamp);assert [s['price']for s in rq[0]['sides']]==[s['price']for s in quotes[0]['sides']][::-1]
 assert G['associate'](event,[row,{**row,'id':'ambiguous'}])is None
 assert G['associate'](event,[{**row,'b':'Unrelated club'}])is None
 assert G['associate'](event,[{**row,'country':'Japan'}])is None
 assert G['associate'](event,[{**row,'score':['99','99']}])is None
 far={**row,'start':(dt.datetime.fromisoformat(row['start'])+dt.timedelta(hours=1)).isoformat()};assert G['associate'](event,[far])is None
 if 'Guerreros'in row['a']:assert match[2]['kickoffDifferenceSeconds']==600 and match[2]['finalScoreVerified']
 if 'Tlapa'in row['a']:assert match[2]['canonicalNameEvidence']
# Published data must actually contain every reported match's quote, not only a change in empty-state text.
rows=json.loads(gzip.decompress((ROOT/'dist/sports-daily/football/2026-11-16.json.gz').read_bytes()))['matches']
for f in fixtures:
 r=next(r for r in rows if r['id']==f['row']['id']);assert r['priceInfo']['provider']=='GoldEdge'and all(p>1 for p in r['prices'])and r['competition']=='Liga TDP'
print('PASS: all five missing-price fixtures now have real bookmaker quotes; canonical aliases, disclosed 10-minute kickoff discrepancy with score proof, reverse A/B, ambiguity/country/result rejection, recycled-opponent cache guard and league corrections')
