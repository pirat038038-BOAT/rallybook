import unittest
from io import BytesIO
import json
from volleyball_provider_vba import normalize,fetch_dates

def row(i="1",**kwargs):
    return dict(dict(id=i,discipline="indoor",gender="women",status="finished",start_utc="2026-11-30T12:00:00Z",updated_utc="2026-11-30T14:00:00Z",competition=dict(id="L",name="Test",season=2026),team_a=dict(id="A",name="Alpha"),team_b=dict(id="B",name="Beta"),score=dict(a=3,b=0),sets_complete=True,sets=[dict(set=n,a=25,b=20) for n in (1,2,3)]),**kwargs)

class ProviderTests(unittest.TestCase):
    def test_normalization(self):
        m=normalize(row())
        self.assertEqual((m["id"],m["home_sets"],m["sets"]),("volleyballapi:1",3,[[25,20]]*3))
    def test_incomplete(self):
        self.assertEqual(normalize(row(sets_complete=False))["sets"],[])
    def test_pagination(self):
        calls=[]
        def opener(req,timeout):
            calls.append(req)
            n=len(calls)
            return BytesIO(json.dumps(dict(data=[row(str(n))],meta=dict(next_page=2 if n==1 else None))).encode())
        data=fetch_dates(["2026-11-30"],"test-key",opener=opener)
        self.assertEqual(len(data["fixtures"]),2)
        self.assertEqual(data["odds"],[])
        self.assertIn("page=2",calls[1].full_url)
    def test_budget(self):
        def opener(req,timeout):
            return BytesIO(json.dumps(dict(data=[row()],meta=dict(next_page=2))).encode())
        with self.assertRaisesRegex(RuntimeError,"budget"):
            fetch_dates(["2026-11-30"],"test-key",max_pages=1,opener=opener)
