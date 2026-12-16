"""Offline tests for opt-in historical BWF import. No network or production writes."""
import datetime as dt,json,pathlib,runpy,tempfile,ast
ROOT=pathlib.Path(__file__).resolve().parents[1]
I=runpy.run_path(str(ROOT/'scripts/badminton-order-of-play.py'))
today=dt.date(2026,12,16);now=dt.datetime(2026,12,16,12,tzinfo=I['TZ'])
base={today}
window={'from':'2026-10-01','to':'2026-10-31'}
raw=dict(eventId='event',matchId='m1',category='MS',source='https://bwfbadminton.com/tournament/event/info',checkedAt='2026-10-03T12:00:00+07:00',start='2026-10-02T09:00:00+07:00',status='completed',resultType='regular',winner=1,score=[2,0],periodScores=[[21,21],[18,19]],a={'playerIds':['1'],'names':['Test A']},b={'playerIds':['2'],'names':['Test B']},competition='Test Open',country='THA',round='Final')
row=I['normalize'](raw,now)
assert I['historical_days'](base,today,[row],None)==set()
assert I['historical_days'](base,today,[row],window)=={dt.date(2026,10,2)}
assert I['historical_days'](base,today,[dict(row,status='scheduled')],window)==set()
assert I['historical_days'](base,today,[dict(row,provider='Scores24')],window)==set()
for bad in ({'from':'2026-10-01','to':'2026-11-01'},{'from':'2026-12-01','to':'2026-12-16'},{'from':'2025-01-01','to':'2025-01-02'},{'from':'2026-10-03','to':'2026-10-02'},{'from':'2026-10-01'}):
 try:I['historical_window'](bad,today)
 except (ValueError,TypeError):pass
 else:raise AssertionError('Invalid window accepted')
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d)/'inbox.json'
 p.write_text(json.dumps({'schema':1,'authorized':True,'historicalWindow':window,'matches':[raw]}))
 rows,report=I['load'](p,now)
 assert rows==[row] and report['historicalWindow']==window
 selected,report=I['scope_rows']([row,dict(row,id='scheduled',status='scheduled')],{'2026-10-02'},{},report,{'2026-10-02'})
 assert selected==[row] and report['outsideRefreshWindow']==1
 old=pathlib.Path(d)/'2026-09-01.json.gz';old.touch()
 assert I['archive_scan_paths'](d,base,full=True)==[old]
 existing=I['archive_dates']({'sport':'badminton','date':'2026-09-01','matches':[{'date':'2026-09-01','provider':'Scores24','alsoReportedBy':[{'provider':'BWF import','sourceMatchId':row['id']}]}]},'2026-09-01',{})
 selected,report=I['scope_rows']([row],{'2026-10-02'},existing,report,{'2026-10-02'})
 assert not selected and report['rescheduleConflicts']==1
 p.write_text(json.dumps({'schema':1,'authorized':True,'historicalWindow':{'from':'2026-10-01','to':'2026-12-01'},'matches':[raw]}))
 assert I['load'](p,now)[1]['status']=='failed'
ast.parse((ROOT/'scripts/refresh-sports-daily.py').read_text())
print('PASS: authorized historical window, regular finals only, full archive alias scan, invalid scope and default behavior')
