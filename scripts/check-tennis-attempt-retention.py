"""No network: ensure idle hourly runs preserve timestamped source diagnostics."""
import ast,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
p=ROOT/'scripts/refresh-market-odds.py'
tree=ast.parse(p.read_text())
ns={};helpers=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='latest_nonempty_hourly_attempt']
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
