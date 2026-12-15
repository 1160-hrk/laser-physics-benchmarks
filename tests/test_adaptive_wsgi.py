"""Synthetic WSGI tests of fresh-series transport and read-only views."""
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

from laserbench import adaptive_store as store
from laserbench.adaptive_validation import MAX_ARCHIVE
from laserbench.adaptive_wsgi import create_app
from test_adaptive_store import projection, COMMIT, LOCK


class AdaptiveWSGITests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/"new.sqlite3"
        p = patch("laserbench.adaptive_store.inspect_archive",
                  side_effect=lambda raw, **kw: projection(raw, 25 if raw == b"ref" else 15))
        p.start()
        self.addCleanup(p.stop)
        store.initialize(self.db, b"ref", "Reference", commit=COMMIT, lock=LOCK,
                         expected_digest=sha256(b"ref").hexdigest())
        self.app = create_app(self.db, "bench.example.invalid")

    def request(self, method, path, query="", body=b"", kind="", **overrides):
        env = {}
        setup_testing_defaults(env)
        env.update({"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": query,
                    "HTTP_HOST": "bench.example.invalid", "wsgi.url_scheme": "https",
                    "wsgi.multiprocess": False, "wsgi.input": BytesIO(body),
                    "wsgi.errors": StringIO(), "CONTENT_LENGTH": str(len(body)), "CONTENT_TYPE": kind})
        env.update(overrides)
        seen = []
        def start(status, headers, exc_info=None):
            seen.append((int(status.split()[0]), dict(headers)))
            return lambda _: None
        result = validator(self.app)(env, start)
        try:
            data = b"".join(result)
        finally:
            result.close()
        status, headers = seen[0]
        self.assertEqual(int(headers["Content-Length"]), len(data))
        self.assertEqual(headers["Cache-Control"], "no-store")
        return status, data.decode(), headers

    def test_full_flow_and_views(self):
        status, data, _ = self.request("POST", "/v2/preview", "alias=Machine", b"one", "application/zip")
        self.assertEqual(status, 200)
        ticket = json.loads(data)["ticket"]
        self.assertEqual(store.board(self.db)["submission_count"], 0)
        body = json.dumps({"ticket": ticket, "consent": True}).encode()
        self.assertEqual(self.request("POST", "/v2/confirm", body=body, kind="application/json")[0], 200)
        self.assertEqual(self.request("POST", "/v2/confirm", body=body, kind="application/json")[0], 400)
        for path, query in (("/", ""), ("/", "metric=core%2FM0"),
                            ("/machine", "alias=Machine"), ("/compare", "a=Reference&b=Machine")):
            status, data, headers = self.request("GET", path, query)
            self.assertEqual(status, 200)
            self.assertIn("Machine", data)
            self.assertIn("text/html", headers["Content-Type"])
            self.assertIn("frame-ancestors", headers["Content-Security-Policy"])
        self.assertIn("Workload-specific operating guidance", self.request("GET", "/machine", "alias=Machine")[1])
        self.assertIn("Not ranked", self.request("GET", "/")[1])
        self.assertEqual(self.request("GET", "/machine", "alias=Missing")[0], 404)
        self.assertEqual(self.request("GET", "/compare", "a=Missing&b=Machine")[0], 404)
        self.assertEqual(self.request("GET", "/", "metric=wrong")[0], 400)
        self.assertEqual(self.request("POST", "/")[0], 405)

    def test_transport_rejections(self):
        for overrides in ({"wsgi.url_scheme": "http", "HTTP_X_FORWARDED_PROTO": "https"},
                          {"HTTP_HOST": "other.invalid"}, {"SCRIPT_NAME": "/prefix"},
                          {"HTTP_ORIGIN": "https://other.invalid"}):
            self.assertEqual(self.request("GET", "/v2/board", **overrides)[0], 403)
        self.assertEqual(self.request("GET", "/v2/board", **{"wsgi.multiprocess": True})[0], 503)
        self.assertEqual(self.request("POST", "/v2/preview", "alias=M", kind="application/zip",
                         CONTENT_LENGTH=str(MAX_ARCHIVE+1))[0], 400)
        self.assertEqual(self.request("POST", "/v2/preview", "alias=M", body=b"x", kind="application/zip",
                         CONTENT_LENGTH="2")[0], 400)
        self.assertEqual(self.request("GET", "/", body=b"x")[0], 400)
        self.assertEqual(self.request("GET", "/v1/board")[0], 404)

    def test_rate_limit(self):
        with patch("laserbench.adaptive_wsgi.MAX_REQUESTS", 1):
            self.assertEqual(self.request("GET", "/v2/board")[0], 200)
            status, _, headers = self.request("GET", "/")
            self.assertEqual(status, 429)
            self.assertEqual(headers["Retry-After"], "60")


if __name__ == "__main__":
    unittest.main()
