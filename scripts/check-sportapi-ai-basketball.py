"""Offline regression using synthetic documented basketball responses."""
import datetime as dt,json,pathlib,runpy,unittest
from urllib.error import HTTPError
P=runpy.run_path(str(pathlib.Path(__file__).with_name('sportapi-ai-basketball-check.py')))
DAY='2026-12-05';NOW=dt.datetime(2026,12,5,6,tzinfo=dt.timezone.utc)
def row():
    return dict(id=1,league=dict(id=1,name='NBA',slug='nba'),season='2026-27',start='2026-12-04T18:00:00Z',status='FT',live=False,home=dict(id=2,name='Alpha',score=80,periods=[20]*4),away=dict(id=3,name='Beta',score=60,periods=[15]*4),updated_at='2026-12-04T20:00:00Z',has_boxscore=True)
def payload(rows,**kw):return dict(dict(success=True,date=DAY,tz='Asia/Bangkok',count=len(rows),data=rows),**kw)
def local():return dict(id='x',date=DAY,a='Beta',b='Alpha',competition='NBA',start='2026-12-05T01:00:00+07:00',status='completed',score=['60','80'],winner=2)
class Tests(unittest.TestCase):
    def test_review(self):
        d=P['report'](payload([row()]),DAY,NOW,[local()],None)
        self.assertEqual(d['canonicalComparison']['counts'],{'equalFinal':1})
        self.assertEqual(d['periodFormatCounts'],{'verified_quarter_slots':1})
        self.assertEqual(d['validFinalTotals'],1)
        self.assertEqual(d['boxscoreAdvertised'],1)
        self.assertNotIn('Alpha',json.dumps(d))
        self.assertFalse(d['publicationEnabled'])
        self.assertIsNone(d['worldwideCoveragePct'])
        for bad in (dict(row(),id=True),dict(row(),live=True),dict(row(),start='2026-12-05T18:00:00Z'),dict(row(),start='2026-12-05T07:00:00Z'),dict(row(),status=[])):
            self.assertEqual(P['report'](payload([bad]),DAY,NOW,[],[])['validUnique'],0)
        for update in (None,'2026-12-04T17:00:00Z','2026-12-06T00:00:00Z'):
            self.assertEqual(P['report'](payload([dict(row(),updated_at=update)]),DAY,NOW,[],[])['validFinalTotals'],0)
        self.assertEqual(P['report'](payload([row(),{'id':1}]),DAY,NOW,[],[])['duplicateRows'],2)
        self.assertEqual(P['report'](payload([row(),{'id':1}]),DAY,NOW,[],[])['validUnique'],0)
        for kw in ({'count':2},{'tz':'UTC'},{'date':'2026-12-04'},{'success':False}):
            with self.assertRaises(ValueError):P['report'](payload([row()],**kw),DAY,NOW,[],[])
    def test_periods(self):
        f=P['period_format']
        h={'periods':[40,40]};a={'periods':[30,30]}
        self.assertEqual(f(h,a,'ncaa-men','FT',[80,60]),'verified_reported_halves')
        self.assertEqual(f(h,a,'nba','FT',[80,60]),'inconsistent')
        self.assertEqual(f(h,a,'unknown','FT',[80,60]),'consistent_unknown_format')
        self.assertEqual(f({'periods':[20]*4},{'periods':[15]*4},'ncaa-men','FT',[80,60]),'inconsistent')
        self.assertEqual(f({'periods':[40,40,5,8]},{'periods':[30,50,5,4]},'ncaa-men','AOT',[93,89]),'verified_reported_halves')
        self.assertEqual(f({'periods':[40,40,5,8]},{'periods':[30,50,4,5]},'ncaa-men','AOT',[93,89]),'inconsistent')
        self.assertEqual(f(h,{'periods':[30,31]},'ncaa-men','FT',[80,60]),'inconsistent')
    def test_request(self):
        class Response:
            headers={'X-RateLimit-Limit':'1000','X-RateLimit-Remaining':'99','X-RateLimit-Month-Limit':'7000','X-RateLimit-Month-Remaining':'999'}
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,n):return json.dumps(payload([row()])).encode()
        class Opener:
            calls=0
            def open(self,req,timeout):
                self.calls+=1
                assert req.full_url==P['BASE']+DAY+'?tz=Asia%2FBangkok'
                return Response()
        o=Opener()
        d=P['probe']('sk_live_synthetic',DAY,NOW,[local()],None,o)
        self.assertTrue(d['freePlanHeadersVerified'])
        self.assertEqual(d['status'],'connected')
        self.assertEqual(o.calls,1)
        self.assertEqual(P['probe']('',DAY,NOW,[],[],o)['requests'],0)
        self.assertEqual(P['probe']('sk_live_synthetic','2026-12-04',NOW,[],[],o)['requests'],0)
        self.assertEqual(o.calls,1)
        class Denied:
            calls=0
            def open(self,req,timeout):
                self.calls+=1
                raise HTTPError(req.full_url,429,'limit',{},None)
        o=Denied()
        self.assertEqual(P['probe']('sk_live_synthetic',DAY,NOW,[],[],o)['status'],'quota_or_rate_limited')
        self.assertEqual(o.calls,1)
if __name__=='__main__':unittest.main()
