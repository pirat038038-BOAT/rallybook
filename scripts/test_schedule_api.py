import io
import hashlib
import hmac
import json
import tempfile
import unittest
from pathlib import Path
from schedule_api import make_schedule_api
from schedule_store import ScheduleStore
from test_schedule_store import payload

class ScheduleApiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = ScheduleStore(Path(tmp.name) / "test.sqlite")
        # Fake verified sessions only for tests; never use these callbacks in production.
        self.app = make_schedule_api(self.store,
            lambda e: {"test-a": "owner-a", "test-b": "owner-b"}.get(e.get("test.session")),
            lambda e: e.get("test.csrf") is True, b"test-only-secret-not-for-production")

    def request(self, method="GET", session="test-a", csrf=True, data=None, **overrides):
        raw = json.dumps(data).encode() if data is not None else b""
        env = {"PATH_INFO": "/api/schedule", "REQUEST_METHOD": method,
               "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(raw)),
               "wsgi.input": io.BytesIO(raw), "test.session": session, "test.csrf": csrf}
        owner = {"test-a": "owner-a", "test-b": "owner-b"}.get(session)
        if owner:
            env["HTTP_X_SCHEDULE_SCOPE"] = hmac.new(b"test-only-secret-not-for-production", b"rallybook-schedule-v1:" + owner.encode(), hashlib.sha256).hexdigest()
        env.update(overrides)
        response = []
        result = b"".join(self.app(env, lambda status, headers: response.extend([status, dict(headers)])))
        self.assertEqual(response[1]["Cache-Control"], "no-store")
        return int(response[0].split()[0]), json.loads(result)

    def test_authentication(self):
        self.assertEqual(self.request(session=None)[0], 401)
        self.assertEqual(self.request("PUT", session=None, data={"revision": 0, "payload": payload()})[0], 401)

    def test_csrf(self):
        self.assertEqual(self.request("PUT", csrf=False, data={"revision": 0, "payload": payload()})[0], 403)
        self.assertEqual(self.store.load("owner-a")["revision"], 0)

    def test_isolation_and_conflict(self):
        a = payload()
        a["tasks"] = [{"id": "t1", "title": "แผนงาน"}]
        status, result = self.request("PUT", data={"revision": 0, "payload": a})
        self.assertEqual(status, 200)
        self.assertEqual(result["revision"], 1)
        self.assertEqual(result["scope"], self.request()[1]["scope"])
        self.assertEqual(self.request()[1]["payload"], a)
        self.assertIsNone(self.request(session="test-b")[1]["payload"])
        self.assertEqual(self.request("PUT", session="test-b", data={"revision": 0, "payload": payload()})[0], 200)
        self.assertEqual(self.request("PUT", data={"revision": 0, "payload": payload()})[0], 409)
        self.assertEqual(self.request()[1]["payload"], a)

    def test_owner_injection(self):
        self.assertEqual(self.request("PUT", data={"owner_id": "owner-b", "revision": 0, "payload": payload()})[0], 400)
        self.assertEqual(self.store.load("owner-b")["revision"], 0)

    def test_scope_switch(self):
        scope_a = self.request()[1]["scope"]
        scope_b = self.request(session="test-b")[1]["scope"]
        self.assertNotEqual(scope_a, scope_b)
        data = {"revision": 0, "payload": payload()}
        self.assertEqual(self.request("PUT", session="test-b", data=data, HTTP_X_SCHEDULE_SCOPE=scope_a)[0], 403)
        self.assertEqual(self.request("PUT", data=data, HTTP_X_SCHEDULE_SCOPE="")[0], 403)
        self.assertEqual(self.store.load("owner-b")["revision"], 0)
        self.assertEqual(self.request("PUT", session="test-b", data=data, HTTP_X_SCHEDULE_SCOPE=scope_b)[0], 200)

    def test_request_validation(self):
        for method, extra, expected in [
            ("POST", {}, 405), ("GET", {"PATH_INFO": "/other"}, 404),
            ("PUT", {"CONTENT_TYPE": "text/plain"}, 415),
            ("PUT", {"CONTENT_LENGTH": ""}, 411),
            ("PUT", {"CONTENT_LENGTH": "99999999"}, 413),
            ("PUT", {"CONTENT_LENGTH": "50", "wsgi.input": io.BytesIO(b"{}")}, 400),
            ("PUT", {"CONTENT_LENGTH": "1", "wsgi.input": io.BytesIO(b"{")}, 400),
        ]:
            with self.subTest(method=method, extra=extra):
                self.assertEqual(self.request(method, **extra)[0], expected)

if __name__ == "__main__":
    unittest.main()
