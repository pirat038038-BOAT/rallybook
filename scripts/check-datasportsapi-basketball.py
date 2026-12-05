"""Synthetic offline tests: no credentials and no network."""
import json,pathlib,runpy,unittest,copy
from urllib.error import HTTPError
P=runpy.run_path(str(pathlib.Path(__file__).with_name('datasportsapi-basketball-check.py')))
DAY='2026-12-05'
def fixture():
    return {'id':1,'sport':'basketball','home':{'id':2,'name':'Alpha'},'away':{'id':3,'name':'Beta'},'league':{'id':4,'name':'League'},'startTime':'2026-12-04T18:00:00Z','status':'finished','homeScore':80,'awayScore':70}
def local():
    return {'id':'x','date':DAY,'a':'Beta','b':'Alpha','competition':'League','start':'2026-12-05T01:00:00+07:00','status':'completed','score':['70','80'],'winner':2}
def page(rows,**kw):
    return {'data':rows,'meta':dict(dict(sport='basketball',date=DAY,tz='Asia/Bangkok',count=len(rows),complete=True,hasNextPage=False,nextCursor=None),**kw)}
class Probe(unittest.TestCase):
    def test_review(self):
        out=P['report'](page([fixture()]),DAY,[local()],[local()])
        self.assertTrue(out['completePage'])
        self.assertEqual(out['validFinishedTotals'],1)
        self.assertEqual(out['canonicalComparison']['counts'],{'equalFinal':1})
        self.assertEqual(out['apiBasketballComparison']['uniqueExactCandidates'],1)
        self.assertNotIn('Alpha',json.dumps(out))
        self.assertFalse(out['publicationEnabled'])
        self.assertIsNone(out['worldwideCoveragePct'])
        for field,value,reason in [('score',['71','80'],'finalConflict'),('winner',1,'finalConflict'),('sourceConflicts',True,'blocked'),('competition','League Women','noExactCandidate')]:
            c=P['report'](page([fixture()]),DAY,[dict(local(),**{field:value})],None)
            self.assertEqual(c['canonicalComparison']['counts'],{reason:1})
        c=P['report'](page([fixture()]),DAY,[dict(local(),status='scheduled',score=[None,None])],None)
        self.assertEqual(c['canonicalComparison']['counts'],{'staleScheduledReview':1})
        self.assertEqual(P['report'](page([fixture()]),DAY,[local(),dict(local(),id='y')],None)['canonicalComparison']['counts'],{'ambiguous':1})
    def test_scope(self):
        for field,value in [('id',True),('sport','volleyball'),('startTime','2026-12-05T18:00:00Z'),('stale',True),('status',[])]:
            self.assertEqual(P['report'](page([dict(fixture(),**{field:value})]),DAY,[],[])['validUnique'],0)
        d=P['report'](page([fixture(),{'id':1}]),DAY,[local()],[])
        self.assertEqual(d['validUnique'],0);self.assertEqual(d['duplicateRows'],2)
        self.assertFalse(d['completePage'])
        d=P['report'](page([fixture(),dict(fixture(),id=5)]),DAY,[local()],[])
        self.assertEqual(d['canonicalComparison']['counts'],{'ambiguous':2})
        self.assertFalse(P['report'](page([fixture()],hasNextPage=True,nextCursor='cursor'),DAY,[],[])['completePage'])
        for bad in [page([fixture()],count=2),page([fixture()],sport='football'),page([fixture()],tz='UTC')]:
            with self.assertRaises(ValueError):P['report'](bad,DAY,[],[])
        for score in [None,True,80,-1]:
            row=dict(fixture(),awayScore=score)
            self.assertEqual(P['report'](page([row]),DAY,[],[])['validFinishedTotals'],0)
    def test_one_request(self):
        class Response:
            headers={'RateLimit-Remaining':'99','RateLimit-Limit':'100','X-RateLimit-Limit':'unknown'}
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,n):return json.dumps(page([fixture()])).encode()
        class Opener:
            calls=0
            def open(self,req,timeout):
                self.calls+=1
                assert req.full_url.startswith(P['BASE']+'?') and 'sport=basketball' in req.full_url
                return Response()
        o=Opener()
        out=P['probe']('synthetic',DAY,[local()],None,o)
        self.assertEqual(out['status'],'connected')
        self.assertEqual(out['quotaHeaders'],{'limit':100,'remaining':99})
        self.assertEqual(o.calls,1)
        self.assertEqual(P['probe']('',DAY,[],[],o)['requests'],0)
        self.assertEqual(o.calls,1)
        class Denied:
            calls=0
            def open(self,req,timeout):
                self.calls+=1
                raise HTTPError(req.full_url,429,'limit',{},None)
        d=Denied()
        self.assertEqual(P['probe']('synthetic',DAY,[],[],d)['status'],'quota_or_rate_limited')
        self.assertEqual(d.calls,1)
if __name__=='__main__':unittest.main()
