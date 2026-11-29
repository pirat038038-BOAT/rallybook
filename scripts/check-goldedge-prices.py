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

# Recovery classification must not treat a mixed or unidentified bookmaker as a complete winner market.
F=runpy.run_path(str(ROOT/'scripts/refresh-sports-odds-fallback.py'));now=dt.datetime.fromisoformat('2026-11-29T07:00:00+07:00')
q={'market':'match_winner','sides':[{'price':2.1,'bookmaker':'Example'},{'price':2.2,'bookmaker':' example '}],'draw':3.2,'drawBookmaker':'EXAMPLE','checkedAt':now.isoformat(),'sameBookmaker':True,'identityVerified':True}
cases=[('complete',q,'football','scheduled',0),('mixed A/B',{**q,'sides':[q['sides'][0],{'price':2.2,'bookmaker':'Other'}]},'football','scheduled',2),('mixed draw',{**q,'drawBookmaker':'Other'},'football','scheduled',2),('unknown',{**q,'sides':[{'price':2.1,'bookmaker':'unknown'},{'price':2.2,'bookmaker':'unknown'}]},'basketball','scheduled',2),('identity false',{**q,'identityVerified':False},'football','scheduled',2),('same book false',{**q,'sameBookmaker':False},'football','scheduled',2),('stale',{**q,'checkedAt':(now-dt.timedelta(minutes=61)).isoformat()},'football','scheduled',1),('future',{**q,'checkedAt':(now+dt.timedelta(seconds=1)).isoformat()},'football','scheduled',2),('opening',{**q,'phase':'opening'},'football','scheduled',2),('two way',{**q,'draw':None,'drawBookmaker':None},'basketball','scheduled',0),('football missing draw',{**q,'draw':None},'football','scheduled',2),('finished',q,'football','finished',0),('malformed sides',{**q,'sides':5},'football','scheduled',2),('last price change',{**q,'observationBasis':'last_price_change'},'football','scheduled',2)]
for label,quote,sport,status,want in cases:
 assert F['winner_gap']({'status':status,'priceQuotes':[quote]},sport,now)==want,label
print(f'PASS {len(cases)} winner-gap cases')
