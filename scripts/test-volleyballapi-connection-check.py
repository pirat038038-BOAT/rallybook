import io
import json
import runpy
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

M=runpy.run_path(str(Path(__file__).with_name("volleyballapi-connection-check.py")))

def response(**kw):
    return {"data":dict({"plan":"Free key","key":"sensitive-fragment","calls":{"today":3,"this_month":12},"limits":{"quota":50,"quota_period":"day","per_minute":10},"live":False,"points":False,"players":False},**kw)}

class Opener:
    def __init__(self, body=None, error=None):
        self.body=body
        self.error=error
        self.requests=[]
    def open(self, request, timeout):
        self.requests.append(request)
        if self.error: raise self.error
        return io.BytesIO(self.body)

class Tests(unittest.TestCase):
    def test_free_and_sanitized(self):
        o=Opener(json.dumps(response()).encode())
        r=M["probe"]("offline-token",o)
        self.assertEqual(r["status"],"free_key_verified")
        self.assertEqual(r["remaining"],47)
        self.assertNotIn("sensitive-fragment",json.dumps(r))
        self.assertNotIn("offline-token",json.dumps(r))
        self.assertEqual(len(o.requests),1)
        self.assertEqual(o.requests[0].full_url,M["URL"])
        self.assertEqual(o.requests[0].get_header("Authorization"),"Bearer offline-token")
    def test_missing_key(self):
        o=Opener()
        self.assertEqual(M["probe"]("",o)["status"],"missing_secret")
        self.assertEqual(o.requests,[])
    def test_nonfree(self):
        self.assertEqual(M["safe_report"](response(plan="Complete"))["status"],"not_verified_free_plan")
    def test_http_status(self):
        for status,label in [(401,"unauthorized"),(403,"forbidden"),(429,"rate_limited"),(302,"http_error")]:
            o=Opener(error=HTTPError(M["URL"],status,"secret detail",{},None))
            self.assertEqual(M["probe"]("test",o),{"status":label,"httpStatus":status})
            self.assertEqual(len(o.requests),1)
    def test_malformed(self):
        for body in (b"not json",b"{}",b"null",json.dumps(response(calls={"today":True})).encode()):
            self.assertEqual(M["probe"]("test",Opener(body))["status"],"invalid_response")
    def test_size(self):
        self.assertEqual(M["probe"]("test",Opener(b"x"*65537))["status"],"response_too_large")
    def test_connection_failure(self):
        self.assertEqual(M["probe"]("test",Opener(error=URLError("private error")))["status"],"connection_failed")
    def test_exhausted(self):
        self.assertEqual(M["safe_report"](response(calls={"today":50,"this_month":50}))["remaining"],0)
    def test_private_main_context(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"event.json"
            env={"GITHUB_ACTIONS":"true","GITHUB_REF":"refs/heads/main",
                 "GITHUB_REPOSITORY":"pirat038038-BOAT/rallybook","GITHUB_EVENT_PATH":str(path)}
            context=M["private_main_context"]
            self.assertFalse(context(env))
            for repo,expected in [
                ({"full_name":env["GITHUB_REPOSITORY"],"private":True,"visibility":"private"},True),
                ({"full_name":env["GITHUB_REPOSITORY"],"private":True},True),
                ({"full_name":env["GITHUB_REPOSITORY"],"private":False,"visibility":"public"},False),
                ({"full_name":env["GITHUB_REPOSITORY"],"private":True,"visibility":"public"},False),
                ({"full_name":env["GITHUB_REPOSITORY"],"private":"true"},False),
                ({"full_name":"other/repo","private":True},False),
                ({},False)]:
                path.write_text(json.dumps({"repository":repo}),encoding="utf-8")
                self.assertEqual(context(env),expected)
            path.write_text(json.dumps({"repository":{"full_name":env["GITHUB_REPOSITORY"],"private":True}}),encoding="utf-8")
            self.assertFalse(context(dict(env,GITHUB_REF="refs/heads/test")))
            self.assertFalse(context(dict(env,GITHUB_ACTIONS="false")))
            path.write_text("not json",encoding="utf-8")
            self.assertFalse(context(env))
    def test_no_redirect(self):
        self.assertIsNone(M["NoRedirect"]().redirect_request(None,None,302,"",{},"https://other.invalid"))

if __name__=="__main__":
    unittest.main()
