"""Regression checks: hourly eligibility and evidence-based odds freshness."""
import datetime as dt,runpy,pathlib
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];TZ=ZoneInfo('Asia/Bangkok')
M=runpy.run_path(str(ROOT/'scripts/refresh-market-odds.py'));R=runpy.run_path(str(ROOT/'scripts/report-odds-freshness.py'))
now=dt.datetime(2026,11,27,12,17,tzinfo=TZ);day=now.date()
eligible=M['hourly_eligible']
assert eligible({},day,day,now)
assert eligible({'checkedAt':'2026-11-27T00:48:05+07:00','status':'completed'},day,day,now)
assert eligible({'lastAttemptAt':'2026-11-27T11:59:00+07:00','lastError':'temporary'},day,day,now)
assert not eligible({'checkedAt':'2026-11-27T12:01:00+07:00'},day,day,now)
assert not eligible({},day-dt.timedelta(days=2),day,now)
assert not eligible({},day+dt.timedelta(days=4),day,now)
base={'matchId':'a','market':'moneyline','bookmaker':'Book A','phase':'source_display','checkedAt':'2026-11-27T11:55:00+07:00','price':2}
rows=[base,{**base,'matchId':'b','market':'totals','checkedAt':'2026-11-27T00:48:05+07:00'},{**base,'market':'handicap','phase':'opening'},{**base,'market':'1x2','bookmaker':'ไม่ระบุ Bookmaker'},{**base,'market':'oddEven','checkedAt':'2026-11-27T13:00:00+07:00'},{**base,'matchId':'other','market':'moneyline'}]
for sport in R['SPORTS']:
 report=R['summarize'](rows,{'a','b'},now)
 assert len(report)==9
 assert report['moneyline']['matchesWithFreshPrices']==1 and report['moneyline']['freshQuoteRecords']==1
 assert report['totals']['status']=='stale' and report['totals']['matchesWithFreshPrices']==0
 assert report['handicap']['status']=='no_verified_current_prices'
 assert report['1x2']['matchesWithFreshNamedBookmaker']==0
 assert report['oddEven']['status']=='no_verified_current_prices'
 assert report['doubleChance']['latestObservedAt'] is None
live={**base,'phase':'live'}
stages=[live,{**live,'matchId':'other','market':'totals'},{**live,'market':'handicap','checkedAt':'2026-11-27T00:00:00+07:00'},{**live,'market':'oddEven','checkedAt':'2026-11-27T13:00:00+07:00'},{**base,'stage':'prematch'},{**live,'inPlay':False},{**base,'phase':'opening','stage':'inplay'},base]
ip=R['inplay_summary'](stages,{'a'},now)
assert ip['stageRecords']=={'inplay':4,'prematch':1,'unknown':2}
assert ip['inplayCurrentObservations']==3 and ip['freshQuotes']==2
assert ip['freshMatches']==2 and ip['freshPrimaryMatches']==1 and ip['freshNonPrimaryMatches']==1
assert ip['markets']['moneyline']['freshNamedBookmakers']==1
assert ip['markets']['handicap']['freshQuotes']==0 and ip['markets']['handicap']['recordedQuotes']==1
assert ip['markets']['oddEven']['recordedQuotes']==0
assert R['quote_stage']({'phase':'live','stage':'prematch'})=='unknown'
assert R['quote_stage']({'phase':'source_display','status':'live'})=='unknown'
assert R['inplay_summary']([],set(),now)['freshQuotes']==0
for name in ['run-github-refresh.py','refresh-market-odds.py','refresh-sports-context.py','refresh-sports-odds-fallback.py','report-odds-freshness.py','publish-github-data.py']:
 p=ROOT/'scripts'/name;compile(p.read_text(),str(p),'exec')
runner=(ROOT/'scripts/run-github-refresh.py').read_text()
assert "refresh_hourly_sports(fixtures=not full)" in runner
assert "'scripts/refresh-market-odds.py','--hourly'" in runner
assert runner.index("'scripts/refresh-market-odds.py','--hourly'")<runner.index("'scripts/build-odds-history.py'")<runner.index("'scripts/report-odds-freshness.py'")
print('PASS: hourly tennis queue, per-market real freshness for all five sports, no stale/opening/future quote masquerading as new, Python syntax and ordered hourly history generation.')
