"""Synthetic regression fixture; no claims about live ESPN coverage."""
import pathlib,runpy,copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
C=runpy.run_path(str(ROOT/'scripts/sports-context.py'))
stamp='2026-11-27T12:17:00+07:00';source='https://www.espn.com/game'
book={'provider':{'name':'Example'},'spread':-2.5,'overUnder':221.5,'overOdds':-110,'underOdds':105,'homeTeamOdds':{'favorite':False,'spreadOdds':-105},'awayTeamOdds':{'favorite':True,'spreadOdds':-115}}
q=C['espn_quotes']({'odds':[book]},source,stamp,'basketball')
assert len(q)==2
h=next(x for x in q if x['market']=='handicap');t=next(x for x in q if x['market']=='totals')
assert h['line']==2.5 and t['line']==221.5 and h['unit']==t['unit']=='points'
assert h['sides'][0]['price']==C['american'](-105) and t['sides'][1]['price']==2.05
rev=C['reverse_quote'](copy.deepcopy(h));assert rev['line']==-2.5 and rev['sides']==h['sides'][::-1]
assert C['reverse_quote'](copy.deepcopy(t))==t
assert not C['espn_quotes']({'odds':[{'provider':{'name':'Example'},'spread':-2.5}]},source,stamp,'basketball')
assert not C['espn_quotes']({'odds':[book]},source,stamp,'badminton')
nested={'provider':{'name':'Example'},'pointSpread':{'home':{'current':{'line':'-1.5','odds':'-110'}},'away':{'current':{'line':'+1.5','odds':'+105'}}},'total':{'over':{'current':{'line':'2.5','odds':'-115'}},'under':{'current':{'line':'2.5','odds':'+100'}}}}
q=C['espn_quotes']({'odds':[nested]},source,stamp,'football')
assert len(q)==2 and all(x['unit']=='goals' and x['phase']=='current' for x in q)
assert next(x for x in q if x['market']=='handicap')['line']==-1.5
bad=copy.deepcopy(nested);bad['pointSpread']['away']['current']['line']='2.5'
assert not any(x['market']=='handicap' for x in C['espn_quotes']({'odds':[bad]},source,stamp,'football'))
for p in ['sports-context.py','refresh-sports-daily.py','build-odds-history.py','scores24-markets.py','goldedge-sports.py']:
 path=ROOT/'scripts'/p;compile(path.read_text(),str(path),'exec')
print('PASS: explicit ESPN market prices, signed line, same-phase checks, reversal, missing and unknown fields.')
