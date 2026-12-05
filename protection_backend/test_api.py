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

    def configure_admin(self):
        from protection_backend.backup_catalog import BackupCatalog
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        store=ProtectionStore(root/"source.sqlite3")
        catalog=BackupCatalog(root/"catalog.sqlite3")
        catalog.create(root/"source.sqlite3",root/"private-backup.sqlite3")
        self.app=create_app(store,"https://example.invalid",backup_catalog=catalog,admin_users=("admin-example",))
        return catalog

    def test_admin_monitoring_authorization(self):
        self.configure_admin()
        path="/api/protection/admin/backup-summary"
        for user,expected in ((None,"401"),("ordinary","403"),("ADMIN-EXAMPLE","403"),("admin-example","200")):
            (status,headers),data=self.call(path,user)
            self.assertTrue(status.startswith(expected))
            self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertEqual(data["success"],1)
        self.assertNotIn("private-backup.sqlite3",json.dumps(data))

    def test_admin_monitoring_disabled_default(self):
        (status,_),_=self.call("/api/protection/admin/backup-summary","admin-example")
        self.assertTrue(status.startswith("404"))

    def test_admin_monitoring_read_only(self):
        catalog=self.configure_admin()
        before=catalog.history()
        for method in ("POST","PUT","DELETE"):
            (status,_),_=self.call("/api/protection/admin/backup-summary","admin-example",method,{})
            self.assertTrue(status.startswith("405"))
        self.assertEqual(catalog.history(),before)

    def test_admin_monitoring_query_validation(self):
        self.configure_admin()
        path="/api/protection/admin/backup-summary"
        for query in ("stale_hours=0","stale_hours=8761","stale_hours=","stale_hours=1&stale_hours=2","user_id=admin-example"):
            (status,_),_=self.call(path,"admin-example",query=query)
            self.assertTrue(status.startswith("400"))
        (status,_),data=self.call(path,"admin-example",query="stale_hours=12")
        self.assertTrue(status.startswith("200"))
        self.assertEqual(data["stale_hours"],12)

    def test_admin_header_cannot_grant_access(self):
        self.configure_admin()
        env={"PATH_INFO":"/api/protection/admin/backup-summary","REQUEST_METHOD":"GET",
             "REMOTE_USER":"ordinary","HTTP_REMOTE_USER":"admin-example","HTTP_X_ROLE":"admin"}
        result=[]
        self.app(env,lambda code,headers:result.append(code))
        self.assertTrue(result[0].startswith("403"))

    def test_admin_series_authorization(self):
        path="/api/protection/admin/backup-series"
        self.configure_admin()
        query="start=2026-12-01&end=2026-12-03"
        for user,expected in ((None,"401"),("ordinary","403"),("admin-example","200")):
            (status,headers),data=self.call(path,user,query=query)
            self.assertTrue(status.startswith(expected))
            self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertEqual(data["timezone"],"Asia/Bangkok")
        self.assertEqual(len(data["records"]),3)
        self.assertNotIn("private-backup.sqlite3",json.dumps(data))

    def test_admin_series_read_only_and_disabled(self):
        path="/api/protection/admin/backup-series"
        (status,_),_=self.call(path,"admin-example")
        self.assertTrue(status.startswith("404"))
        catalog=self.configure_admin()
        before=catalog.history()
        for method in ("POST","PUT","DELETE"):
            (status,_),_=self.call(path,"admin-example",method,{})
            self.assertTrue(status.startswith("405"))
        self.assertEqual(catalog.history(),before)

    def test_admin_series_filters_and_validation(self):
        self.configure_admin()
        path="/api/protection/admin/backup-series"
        base="start=2026-12-01&end=2026-12-03"
        for extra in ("&period=hourly","&kind=unknown","&start=2026-12-02","&user_id=admin-example"):
            (status,_),_=self.call(path,"admin-example",query=base+extra)
            self.assertTrue(status.startswith("400"))
        for query in ("", "start=2026-12-01", "start=2026-12-03&end=2026-12-01"):
            (status,_),_=self.call(path,"admin-example",query=query)
            self.assertTrue(status.startswith("400"))
        (status,_),data=self.call(path,"admin-example",query=base+"&period=weekly&kind=manual")
        self.assertTrue(status.startswith("200"))
        self.assertEqual(data["kind"],"manual")
        self.assertEqual(data["records"][0]["period"],"2026-11-30")

if __name__=="__main__":
    unittest.main()
