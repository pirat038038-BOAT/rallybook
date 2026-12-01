"""Offline quota and calendar tests; no network requests."""
import datetime as dt
import pathlib
import runpy
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/sportapi-ai-private-fixtures.py'))
plan=M['plan_slots']; UTC=dt.timezone.utc
t=dt.datetime(2026,12,1,8,tzinfo=UTC)
ledger={'slots':{}}
assert plan(ledger,t)==2
assert plan(ledger,t)==0
assert plan(ledger,t+dt.timedelta(hours=1))==2
assert plan(ledger,t+dt.timedelta(days=1))==2
# Conservative caps hold even if ledger includes allocations from future shared collectors.
assert plan({'slots':{'2026-12-01T00':119}},t)==1
assert plan({'slots':{'2026-12-01T00':120}},t)==0
assert plan({'slots':{'2026-12-02T00':3599}},t)==1
assert plan({'slots':{'2026-12-02T00':3600}},t)==0
assert plan({'slots':{'2026-11-30T00':3600}},t)==2
q={'dailyLimit':1000,'monthlyLimit':7000,'dailyRemaining':998,'monthlyRemaining':6998}
assert M['quota_ok'](q)
assert not M['quota_ok']({**q,'dailyRemaining':20})
assert not M['quota_ok']({**q,'monthlyRemaining':100})
assert not M['quota_ok']({**q,'monthlyLimit':10000})
assert not M['quota_ok']({})
assert M['PROBE']['source_dates_for_bangkok']('2026-12-01')==['2026-11-30','2026-12-01']
assert M['CACHE'].parent==ROOT/'data'
print('PASS: private SportAPI.ai UTC reservation, free-plan quota safeguards and Bangkok date mapping')
