import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from serve_offline import make_handler

class LocalServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        f = self.root / "sports-daily/football/2026-12-03.json.gz"
        f.parent.mkdir(parents=True)
        f.write_bytes(b'{"sport":"football","date":"2026-12-03","matches":[]}')
        (self.root / "secret.txt").write_text("private")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.root))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.tmp.cleanup()
    def read(self, p, **kwargs):
        with urlopen(Request(self.url + p, **kwargs), timeout=5) as r:
            return r.read()
    def test_assets(self):
        self.assertIn(b"Standalone Offline Edition", self.read("/"))
        for name in ("odds-profit-core.js", "odds-profit-import.js", "excel-export.js", "hub-core.js"):
            self.assertTrue(self.read("/api/data/" + name))
        self.assertTrue(self.read("/runtime-data.js?v=github-20261127"))
    def test_local_archive(self):
        self.assertIn(b'"football"', self.read("/api/data/sports-daily/football/2026-12-03.json.gz"))
    def test_isolation(self):
        for p in ("/api/data/secret.txt", "/api/data/../secret.txt", "/api/data/%2e%2e/secret.txt",
                  "/api/data/odds-history/football/2026-12-03.parts/manifest.json", "/README.md", "/"):
            with self.assertRaises(HTTPError) as cm:
                if p == "/":
                    self.read(p, headers={"Host": "example.com"})
                else:
                    self.read(p)
            self.assertIn(cm.exception.code, (403, 404))
        with self.assertRaises(HTTPError) as cm:
            self.read("/", method="POST", data=b"no")
        self.assertEqual(cm.exception.code, 501)
        with self.assertRaises(HTTPError) as cm:
            self.read("/", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(cm.exception.code, 403)

if __name__ == "__main__":
    unittest.main()
