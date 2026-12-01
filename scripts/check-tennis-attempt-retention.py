"""No network: ensure idle hourly runs preserve timestamped source diagnostics."""
import ast,pathlib,datetime as dt
ROOT=pathlib.Path(__file__).resolve().parents[1]
p=ROOT/'scripts/refresh-market-odds.py'
tree=ast.parse(p.read_text())
ns={'dt':dt};helpers=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('latest_nonempty_hourly_attempt','latest_hourly_attempts_by_date')]
exec(compile(ast.Module(body=helpers,type_ignores=[]),str(p),'exec'),ns)
retain=ns['latest_nonempty_hourly_attempt']
old={'refreshMode':'hourly','lastAttemptAt':'2026-11-30T15:15:00+07:00','finishedAt':'2026-11-30T15:19:00+07:00','attemptedThisRun':433,'failedThisRun':2,'attemptedByDate':{'2026-11-30':{'attempted':433,'winnerSourceOutcomes':{'complete_ab':206,'source_reports_zero':225,'identity_rejected':2}}}}
idle={'refreshMode':'hourly','lastAttemptAt':'2026-11-30T16:01:00+07:00','finishedAt':'2026-11-30T16:02:00+07:00','attemptedThisRun':0,'attemptedByDate':{}}
saved=retain(old,idle)
assert saved['attemptedThisRun']==433 and saved['finishedAt']==old['finishedAt']
assert saved['attemptedByDate']==old['attemptedByDate']
assert retain({**idle,'lastNonemptyHourlyAttempt':saved},idle)==saved
assert retain({**idle,'lastNonemptyHourlyAttempt':saved},{**old,'refreshMode':'archive'})==saved
assert retain({},idle) is None
assert retain({}, {**old,'attemptedThisRun':True}) is None
assert retain({}, {**old,'attemptedByDate':None}) is None
new={**old,'lastAttemptAt':'2026-11-30T17:00:00+07:00','finishedAt':'2026-11-30T17:02:00+07:00','attemptedThisRun':10,'attemptedByDate':{'2026-11-30':{'attempted':10}}}
assert retain({'lastNonemptyHourlyAttempt':saved},new)['attemptedThisRun']==10
assert 'lastNonemptyHourlyAttempt' not in retain({'lastNonemptyHourlyAttempt':saved},new)
print('PASS: idle/archive retention, legacy migration, invalid data and replacement by actual hourly source attempts.')

# A tomorrow-only actual batch must not erase today's last source diagnostics.
dated=ns['latest_hourly_attempts_by_date'];today=dt.date(2026,11,30)
tomorrow={**new,'attemptedByDate':{'2026-12-01':{'attempted':10,'winnerSourceOutcomes':{'complete_ab':10}}}}
both=dated(old,tomorrow,today)
assert both['2026-11-30']['audit']['attempted']==433
assert both['2026-12-01']['audit']['attempted']==10
assert both['2026-11-30']['finishedAt']==old['finishedAt']
prior={'lastHourlyAttemptByFixtureDate':both,'lastNonemptyHourlyAttempt':tomorrow}
assert dated(prior,idle,today)==both
assert dated(prior,{**new,'refreshMode':'archive'},today)==both
updated=dated(prior,new,today)
assert updated['2026-11-30']['audit']['attempted']==10
assert updated['2026-12-01']==both['2026-12-01']
assert dated(prior,old,today)==both
assert '2026-11-30' not in dated(prior,idle,today+dt.timedelta(days=2))
invalid={**old,'attemptedByDate':{'2026-11-30':{'attempted':0},'2026-12-01':{'attempted':True},'2026-12-99':{'attempted':5},'2026-12-04':{'attempted':5}}}
assert dated({},invalid,today)=={}
assert dated({}, {**old,'finishedAt':'invalid'},today)=={}
assert dated({}, {**old,'finishedAt':'2026-11-30T14:00:00+07:00'},today)=={}
print('PASS: fixture-date retention, batch replacement, idle/archive safety, chronology and bounded rollover.')

# Audit source-only pairs without network or archive fallback.
helpers=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in
 ('complete_winner','winner_source_outcome','market_source_outcomes','tally_market_outcomes')]
helpers += [n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PAIR_MARKETS' for t in n.targets)]
exec(compile(ast.Module(body=helpers,type_ignores=[]),str(p),'exec'),ns)
audit=ns['market_source_outcomes']
def g(unit,selections,period='match',line='2.5',book='Book A'):
    return {'unit':unit,'period':period,'line':line,'bookmakers':[{'name':book,'selections':{k:{'price':v} for k,v in selections.items()}}]}
sample={'markets':{'moneyline':[g('winner',{'A':1.8,'B':2.1})],
    'totals':[g('games',{'Over':1.9,'Under':1.9})],
    'handicap':[g('sets',{'A':1.9,'B':2.1}),g('games',{'A':1.9})],
    'correctScore':[g('score',{'2:0':2.1})]},
    'marketStatus':{'oddEven':{'reportedOffers':0}}}
assert audit(sample)=={'moneyline':'complete_pair','totals':'complete_pair','setHandicap':'complete_pair','gameHandicap':'partial_or_unnamed_pair','oddEven':'source_reports_zero','correctScore':'quoted_outcomes'}
assert audit({'markets':{'handicap':[g('sets',{'A':1.9,'B':2.1},period='set-1')]}})['setHandicap']=='other_scope_or_unconfirmed_unit'
assert audit({'markets':{'totals':[g('games',{'Over':True,'Under':2.1})]}})['totals']=='partial_or_unnamed_pair'
assert audit({'markets':{'moneyline':[g('winner',{'A':1.9,'B':2.1},book='unknown')]}})['moneyline']=='partial_or_unnamed_pair'
assert audit({'markets':{},'marketStatus':{'totals':{'reportedOffers':8}}})['totals']=='advertised_but_unparsed'
assert set(audit(None,{'error':'HTTP Error 429'}).values())=={'rate_limited'}
assert set(audit(None,{'error':'participant identity mismatch'}).values())=={'identity_rejected'}
counts={}
ns['tally_market_outcomes'](counts,'men-singles','scheduled',audit(sample))
ns['tally_market_outcomes'](counts,'men-singles','scheduled',audit(None,{'error':'HTTP Error 429'}))
assert all(sum(v.values())==2 for v in counts['marketSourceOutcomes'].values())
assert counts['marketByCategory']['men-singles']==counts['marketSourceOutcomes']==counts['marketByFixtureStatus']['scheduled']
print('PASS: source-only market pair availability, scope, zero offers, errors and partition counts.')
