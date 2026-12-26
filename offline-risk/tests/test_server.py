"""Only temporary databases and synthetic entries."""
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from threading import Thread

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import studio_server
from store import Store, parse, encode

EMPTY={"version":1, "nextId":1, "accounts":[], "transactions":[]}


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        server=studio_server.create(0,self.folder)
        thread=Thread(target=server.serve_forever,args=(0.03,),daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join,3)
        self.addCleanup(server.shutdown)
        self.port=server.server_port
        self.h={"Origin":f"http://127.0.0.1:{self.port}","Content-Type":"application/json"}

    def call(self,path="/local/portfolio",data=None,headers=None):
        with closing(HTTPConnection("127.0.0.1",self.port,timeout=15)) as conn:
            conn.request("PUT" if data else "GET",path,data,headers=headers if headers is not None else self.h)
            r=conn.getresponse()
            return r.status,r.read()

    def test_packaged_navigation(self):
        from workspace_ui import NAV
        from package_offline import sources
        assets = dict(sources())
        self.assertNotIn("dist/runtime-data.js", assets)
        for name, raw in assets.items():
            if name.endswith(".html"):
                self.assertNotIn(b"runtime-data.js", raw)
                self.assertNotIn(b'href="https://', raw)
        for _, _, links in NAV:
            for link, label in links:
                page, _, fragment = link.partition("#")
                status, html = self.call("/" + page)
                self.assertEqual(status, 200, label)
                if fragment:
                    self.assertIn(('id="' + fragment + '"').encode(), html, label)

    def test_permissions_and_allowlist(self):
        for headers in ({"Host":"wrong"}, {"Origin":"null"},{"Sec-Fetch-Site":"cross-site"}):
            self.assertEqual(self.call(headers=headers)[0],403)
        for path in ("/../store.py","/studio65.sqlite3","/runtime-data.js","/local/unknown","/api/data/league.json","/local/portfolio/previous"):
            self.assertEqual(self.call(path)[0],404)
        self.assertEqual(self.call(data=b"{}",headers={})[0],403)
        self.assertEqual(self.call(data=b"{}",headers={"Origin":self.h["Origin"]})[0],415)
        self.assertEqual(self.call("/deep-risk-control-catalog.json")[0],200)

    def test_bad_write_keeps_snapshot(self):
        self.assertEqual(self.call(data=encode({"revision":0,"data":EMPTY}))[0],200)
        original=self.call()
        for bad in (b'{"a":1,"a":2}', b'{"data":null,"revision":1}',b'invalid',
                    encode({"revision":1,"data":dict(EMPTY,version=2)}),
                    encode({"revision":1,"data":dict(EMPTY,transactions=[{"id":1}])}),
                    encode({"revision":True,"data":EMPTY})):
            self.assertEqual(self.call(data=bad)[0],400)
        self.assertEqual(original,self.call())

    def test_competing_writes_and_restart(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:self.call(data=encode({"data":EMPTY,"revision":0}))[0], range(2)))
        self.assertEqual(sorted(results),[200,409])
        for revision in (1,2):
            self.assertEqual(self.call(data=encode({"data":dict(EMPTY,nextId=revision+1),"revision":revision}))[0],200)
        self.assertEqual(parse(self.call('/local/portfolio/previous')[1])['revision'],2)
        self.assertEqual(Store(self.folder).read('portfolio')['revision'],3)
        self.assertEqual(len(parse(self.call('/local/log')[1])),3)

    def test_foreign_database_unchanged(self):
        sub=self.folder/'foreign'
        sub.mkdir()
        path=sub/'studio65.sqlite3'
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE keep_this(k INTEGER)")
        original=path.read_bytes()
        with self.assertRaises(ValueError):
            Store(sub)
        self.assertEqual(path.read_bytes(),original)


if __name__=="__main__":
    unittest.main()
