import unittest
from io import BytesIO
import json
from urllib.error import HTTPError
from volleyball_feed import validate, fetch

def fixture(**kw):
    return dict(dict(id="provider:1",source="provider",home_id="A",away_id="B",start_at="2026-12-01T10:00:00Z",status="scheduled"),**kw)

class FeedTests(unittest.TestCase):
    def test_valid(self):
        data={"fixtures":[fixture()]}
        self.assertIs(validate(data),data)
    def test_empty(self):
        with self.assertRaises(ValueError): validate({"fixtures":[]})
    def test_duplicate(self):
        with self.assertRaises(ValueError): validate({"fixtures":[fixture(),fixture()]})
    def test_invalid_timezone(self):
        with self.assertRaises(ValueError): validate({"fixtures":[fixture(start_at="2026-12-01T10:00:00")]})
    def test_invalid_score(self):
        with self.assertRaises(ValueError): validate({"fixtures":[fixture(sets=[[25,-1]])]})
    def test_retry(self):
        calls=[]
        def opener(req,timeout):
            calls.append(req)
            if len(calls)==1: raise HTTPError(req.full_url,503,"Unavailable",{},None)
            return BytesIO(json.dumps({"fixtures":[fixture()]}).encode())
        self.assertEqual(len(fetch("https://example.invalid/feed",opener=opener,sleep=lambda _:None)["fixtures"]),1)
        self.assertEqual(len(calls),2)
    def test_quota_no_retry(self):
        calls=[]
        def opener(req,timeout):
            calls.append(req)
            raise HTTPError(req.full_url,429,"Quota",{},None)
        with self.assertRaisesRegex(RuntimeError,"429"):
            fetch("https://example.invalid/feed",opener=opener,sleep=lambda _:None)
        self.assertEqual(len(calls),1)

    def test_redirect_not_followed(self):
        from urllib.request import Request
        from volleyball_feed import NoRedirect
        req=Request("https://example.invalid/feed",headers={"Authorization":"Bearer test"})
        self.assertIsNone(NoRedirect().redirect_request(req,None,302,"Found",{},"https://other.invalid/feed"))
    def test_redirect_no_retry(self):
        calls=[]
        def opener(req,timeout):
            calls.append(req)
            raise HTTPError(req.full_url,302,"Found",{"Location":"https://other.invalid/feed"},None)
        with self.assertRaisesRegex(RuntimeError,"302"):
            fetch("https://example.invalid/feed",token="test",opener=opener,sleep=lambda _:None)
        self.assertEqual(len(calls),1)
