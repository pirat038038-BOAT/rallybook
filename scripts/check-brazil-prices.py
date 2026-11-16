"""Reported Brazilian prices: exact pair/time/result and explicit scoped aliases."""
import copy,json,gzip,pathlib,runpy
ROOT=pathlib.Path(__file__).resolve().parents[1];G=runpy.run_path(str(ROOT/'scripts/goldedge-sports.py'));fixtures=json.loads(gzip.decompress((ROOT/'data/brazil-price-fixtures.json.gz').read_bytes()));assert len(fixtures)==3
rows=json.loads(gzip.decompress((ROOT/'dist/sports-daily/football/2026-11-16.json.gz').read_bytes()))['matches']
for f in fixtures:
 row,e=f['row'],f['event'];m=G['associate'](e,[row]);assert m and m[2]['finalScoreVerified'];assert len(G['quotes'](e,*m,'2026-11-16T11:17:00+07:00'))>=8
 for field,value in [('b','Another Club'),('country','Japan'),('score',['99','0'])]:assert not G['associate'](e,[{**row,field:value}])
 assert not G['associate'](e,[row,{**row,'id':'ambiguous'}])
 assert not G['associate'](e,[{**row,'country':'Japan','competition':e['leagueSlug']}])
 if row['a']=='Petrolina PE':
  assert m[2]['approvedAliasEvidence'];assert not G['associate'](e,[{**row,'aId':'another-team'}]);assert not G['associate'](e,[{**row,'status':'scheduled'}]);assert not G['associate']({**e,'leagueSlug':'another-league'},[row])
 current=next(r for r in rows if r['id']==row['id']);assert all(p>1 for p in current['prices']);assert current['priceInfo']['provider']=='GoldEdge';assert current['priceInfo']['phase']=='close';assert all(s['bookmaker']for s in current['priceInfo']['sides'])
report=json.loads((ROOT/'dist/sports-daily/fallback-odds-health.json').read_text());assert report['catalogues']['football']['leagues']>500 and report['catalogues']['basketball']['leagues']>200
print('PASS: all three Brazilian examples have named bookmaker prices; scoped team aliases require exact IDs, league, country, kickoff and result; both complete source league directories discovered')
