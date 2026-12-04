import io
import json
import tempfile
import unittest
from pathlib import Path
from protection_backend.store import ProtectionStore
from protection_backend.api import create_app

class ApiTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app=create_app(ProtectionStore(Path(tmp.name)/"private.sqlite3"),"https://example.invalid")

    def call(self,path,user=None,method="GET",data=None,origin="https://example.invalid",query=""):
        body=json.dumps(data).encode() if data is not None else b""
        env={"QUERY_STRING":query,"PATH_INFO":path,"REQUEST_METHOD":method,"CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(body)),"HTTP_ORIGIN":origin,"wsgi.input":io.BytesIO(body)}
        if user is not None:
            env["REMOTE_USER"]=user
        result=[]
        response=self.app(env,lambda code,headers:result.append((code,dict(headers))))
        return result[0],json.loads(b"".join(response))

    def test_auth_required(self):
        (status,_),_=self.call("/api/protection/status")
        self.assertTrue(status.startswith("401"))

    def test_origin_rejected(self):
        (status,_),_=self.call("/api/protection/pause","a","POST",{"hours":24},"https://other.invalid")
        self.assertTrue(status.startswith("403"))

    def test_identity_from_server_only(self):
        (status,_),_=self.call("/api/protection/pause","a","POST",{"user_id":"b","hours":24})
        self.assertTrue(status.startswith("400"))

    def test_private_history_and_cooldown(self):
        (status,headers),data=self.call("/api/protection/assess","a","POST",{"answers":["no"]*6,"urge":9})
        self.assertTrue(status.startswith("200"))
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertEqual(data["status"],"stop")
        _,other=self.call("/api/protection/history","b")
        self.assertEqual(other["records"],[])
        _,mine=self.call("/api/protection/history","a")
        self.assertEqual(len(mine["records"]),1)

    def test_invalid_pause(self):
        (status,_),_=self.call("/api/protection/pause","a","POST",{"hours":0})
        self.assertTrue(status.startswith("400"))

    def test_commitment_round_trip_and_isolation(self):
        path="/api/protection/commitments"
        row={"date":"2026-01-01","done":[True,False,True,False,True,False],"note":"ทบทวน"}
        (status,headers),result=self.call(path,"a","POST",{"record":row,"revision":0})
        self.assertTrue(status.startswith("200"))
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertEqual(result["record"]["revision"],1)
        query="start=2026-01-01&end=2026-01-31"
        _,mine=self.call(path,"a",query=query)
        _,other=self.call(path,"b",query=query)
        self.assertEqual(mine["records"],[{**row,"revision":1}])
        self.assertEqual(other["records"],[])

    def test_commitment_stale_revision(self):
        path="/api/protection/commitments"
        row={"date":"2026-01-01","done":[False]*6,"note":"first"}
        self.call(path,"a","POST",{"record":row,"revision":0})
        (status,_),_=self.call(path,"a","POST",{"record":{**row,"note":"stale"},"revision":0})
        self.assertTrue(status.startswith("409"))
        _,data=self.call(path,"a",query="start=2026-01-01&end=2026-01-01")
        self.assertEqual(data["records"][0]["note"],"first")

    def test_commitment_invalid_values(self):
        path="/api/protection/commitments"
        row={"date":"2026-01-01","done":[False]*6,"note":""}
        for bad in [{**row,"date":"2026-02-30"},{**row,"done":[1]*6},{**row,"note":"x"*501},{**row,"date":"9999-01-01"}]:
            (status,_),_=self.call(path,"a","POST",{"record":bad,"revision":0})
            self.assertTrue(status.startswith("400"))

    def test_commitment_auth_origin_and_identity(self):
        path="/api/protection/commitments"
        row={"date":"2026-01-01","done":[False]*6,"note":""}
        for user,origin,body,expected in [(None,"https://example.invalid",{"record":row,"revision":0},"401"),("a","https://other.invalid",{"record":row,"revision":0},"403"),("a","https://example.invalid",{"record":row,"revision":0,"user_id":"b"},"400")]:
            (status,_),_=self.call(path,user,"POST",body,origin)
            self.assertTrue(status.startswith(expected))

if __name__=="__main__":
    unittest.main()
