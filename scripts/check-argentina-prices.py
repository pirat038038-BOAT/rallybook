"""Regression for reported Argentine fixtures and cross-provider price retention."""
import json,gzip,pathlib,runpy,copy
ROOT=pathlib.Path(__file__).resolve().parents[1];G=runpy.run_path(str(ROOT/'scripts/goldedge-sports.py'));C=runpy.run_path(str(ROOT/'scripts/sports-context.py'));fixtures=json.loads(gzip.decompress((ROOT/'data/argentina-price-fixtures.json.gz').read_bytes()));assert len(fixtures)==3
for f in fixtures:
 row,event=f['row'],f['event'];m=G['associate'](event,[row]);assert m and m[2]['finalScoreVerified'];qs=G['quotes'](event,*m,'2026-11-16T11:45:00+07:00');assert qs and all(q['sameBookmaker']and q['phase']=='close'for q in qs)
 assert not G['associate'](event,[{**row,'country':'Japan','competition':event['leagueSlug']}]);assert not G['associate'](event,[row,{**row,'id':'duplicate'}]);assert not G['associate'](event,[{**row,'score':['99','99']}])
 if row['a']=='All Boys (w)':assert not G['associate'](event,[{**row,'gender':'men'}])
 newer=copy.deepcopy(qs[0]);older=copy.deepcopy(qs[0]);newer['checkedAt']='2026-11-16T12:00:00+07:00';older['checkedAt']='2026-11-16T11:00:00+07:00';sample={**copy.deepcopy(row),'priceQuotes':[newer]};C['apply'](sample,{'offers':{row['id']:[older]}},'football');assert sample['priceInfo']['checkedAt']==newer['checkedAt']
 state={'offers':{row['id']:qs}};other={'provider':'Scores24','sides':[{'price':2.0},{'price':3.0}]};C['merge_offers'](state,row['id'],[other]);assert len(state['offers'][row['id']])==len(qs)+1;C['merge_offers'](state,row['id'],[]);assert len(state['offers'][row['id']])==len(qs)+1;C['merge_offers'](state,row['id'],qs);assert len(state['offers'][row['id']])==len(qs)+1
rows=json.loads(gzip.decompress((ROOT/'dist/sports-daily/football/2026-11-16.json.gz').read_bytes()))['matches']
for f in fixtures:
 r=next(r for r in rows if r['id']==f['row']['id']);assert all(p>1 for p in r['prices']);assert r['priceInfo']['provider']=='GoldEdge';assert all(s['bookmaker']for s in r['priceInfo']['sides'])
print('PASS: all three Argentine fixtures, exact names/time/result, scoped women aliases, ambiguity rejection, and empty or changed providers cannot erase other bookmaker prices')

state=C['read_state']();assert len(state['goldedge']['events'])>3000
for f in fixtures:
 e=f['event'];saved=state['goldedge']['events']['football|'+e['id']];assert saved['checkedAt'];assert G['associate'](saved['event'],[f['row']])
print('PASS: cached source events rejoin repaired aliases without new requests; older duplicate quotes cannot replace newer evidence times')
