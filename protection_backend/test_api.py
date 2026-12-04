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

    def call(self,path,user=None,method="GET",data=None,origin="https://example.invalid"):
        body=json.dumps(data).encode() if data is not None else b""
        env={"PATH_INFO":path,"REQUEST_METHOD":method,"CONTENT_TYPE":"application/json","CONTENT_LENGTH":str(len(body)),"HTTP_ORIGIN":origin,"wsgi.input":io.BytesIO(body)}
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

if __name__=="__main__":
    unittest.main()
