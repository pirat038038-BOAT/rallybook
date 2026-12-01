"""Offline checks of badminton credential aliases and explicit permission gates."""
import datetime as dt,os,pathlib,runpy
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
workflow=(ROOT/'.github/workflows/hourly-tennis-data.yml').read_text()
assert 'secrets.SPORTSAPI_BADMINTON_KEY || secrets.SPORTSAPI' in workflow
assert 'secrets.BADMINTONAPI_FREE_KEY || secrets.BADMINTONAPI' in workflow
assert 'SPORTSAPI_BADMINTON_PUBLICATION_APPROVED: ${{ vars.SPORTSAPI_BADMINTON_PUBLICATION_APPROVED }}' in workflow
assert 'BADMINTONAPI_PUBLICATION_APPROVED: ${{ vars.BADMINTONAPI_PUBLICATION_APPROVED }}' in workflow
assert 'data/badminton-ranking-inbox/*.json' in workflow
SA=runpy.run_path(str(ROOT/'scripts/badminton-sportsapi.py'))
BA=runpy.run_path(str(ROOT/'scripts/badminton-yesterday-results.py'))
def never(*args):raise AssertionError('Disabled source must not make a request')
for has_key,approved in ((False,False),(True,False),(False,True)):
 env={'SPORTSAPI_BADMINTON_KEY':'test-only' if has_key else '', 'BADMINTONAPI_FREE_KEY':'test-only' if has_key else '', 'SPORTSAPI_BADMINTON_PUBLICATION_APPROVED':'true' if approved else '', 'BADMINTONAPI_PUBLICATION_APPROVED':'true' if approved else ''}
 with patch.dict(os.environ,env,clear=True):
  rows,reports=SA['collect'](['2026-12-01'],fetch=never)
  result,report=BA['collect'](dt.datetime(2026,12,1,tzinfo=dt.timezone.utc),{'2026-12-01'},fetch=never)
  for health in (reports[0],report):
   assert health['status']=='not_configured'
   assert health['configuration']=={'credentialPresent':has_key,'publicationApproved':approved}
   assert 'test-only' not in str(health)
  assert rows==result==[]
print('PASS: existing secret aliases and credential/permission gates; no network requests')
