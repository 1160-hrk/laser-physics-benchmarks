"""HTTPS-only WSGI adapter for the isolated adaptive ranking candidate."""
from collections import deque
import os
from pathlib import Path
import sqlite3
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs

from . import adaptive_store as store, adaptive_web as web
from .adaptive_api import Pending, dispatch
from .comparison import require
from .leaderboard import checked_alias
from .rank_wsgi import Application as LegacyTransport, checked_host

WINDOW_SECONDS = 60
MAX_REQUESTS = 120
BROWSER_ROUTES = {"/", "/machine", "/compare"}


class Application:
    # Share only the bounded response writers, not the legacy DB or routing.
    response = LegacyTransport.response
    html_response = LegacyTransport.html_response

    def __init__(self, db_path, host, *, backend=store, default_metric="core"):
        self.db_path = Path(db_path).resolve()
        self.host = checked_host(host)
        self.backend=backend
        self.default_metric=default_metric
        with backend.database(self.db_path) as db:
            backend.config(db)
        self.pending = Pending(self.db_path,backend=backend)
        self.lock = Lock()
        self.requests = deque()

    def __call__(self, environ, start_response):
        def respond(status, obj):
            return self.response(start_response, status, obj)

        if (environ.get("wsgi.url_scheme") != "https"
                or environ.get("HTTP_HOST", "").lower() != self.host
                or environ.get("SCRIPT_NAME", "") != ""):
            return respond(403, {"error": "HTTPS and configured host required"})
        if environ.get("wsgi.multiprocess") is not False:
            return respond(503, {"error": "single process required"})
        if not self.lock.acquire(blocking=False):
            return respond(503, {"error": "service busy"})
        try:
            self.pending.expire()
            now = monotonic()
            while self.requests and self.requests[0] <= now-WINDOW_SECONDS:
                self.requests.popleft()
            if len(self.requests) >= MAX_REQUESTS:
                return respond(429, {"error": "service request limit reached"})
            self.requests.append(now)
            method = environ.get("REQUEST_METHOD")
            path = environ.get("PATH_INFO", "")
            query = environ.get("QUERY_STRING", "")
            if (not isinstance(path, str) or not isinstance(query, str)
                    or not path.startswith("/") or path.startswith("//")
                    or "?" in path or "#" in path or len(path)+len(query)>1023):
                return respond(400, {"error": "invalid path"})
            if ("HTTP_TRANSFER_ENCODING" in environ or
                    (method == "GET" and environ.get("CONTENT_LENGTH", "") not in ("", "0"))):
                return respond(400, {"error": "unsupported request framing"})

            def read_body(limit, content_type):
                length = environ.get("CONTENT_LENGTH", "")
                require(isinstance(length, str) and length.isascii() and length.isdecimal()
                        and len(length) <= 10, "invalid content length")
                require(environ.get("CONTENT_TYPE") == content_type, "invalid content type")
                n = int(length)
                require(0 < n <= limit, "body too large")
                data = environ["wsgi.input"].read(n)
                require(isinstance(data, bytes) and len(data) == n, "incomplete body")
                return data

            if path in BROWSER_ROUTES:
                if method != "GET":
                    return respond(405, {"error": "read-only browser"})
                if environ.get("HTTP_ORIGIN") not in (None, "https://" + self.host):
                    return respond(403, {"error": "cross-origin request"})
                try:
                    q = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=2)
                    require(all(len(v) == 1 for v in q.values()), "duplicate query")
                    board = self.backend.board(self.db_path)
                    if path == "/":
                        require(set(q) <= {"metric"}, "unknown query")
                        body = web.dashboard(board, q.get("metric", [self.default_metric])[0])
                    elif path == "/machine":
                        require(set(q) == {"alias"}, "invalid query")
                        body = web.machine(board, checked_alias(q["alias"][0]))
                    else:
                        require(set(q) == {"a", "b"}, "invalid query")
                        body = web.compare(board, checked_alias(q["a"][0]), checked_alias(q["b"][0]))
                    if body is None:
                        return self.html_response(start_response, 404,
                            web.page("Not found", "<h1>Machine not found</h1>"), None)
                    return self.html_response(start_response, 200, body, None)
                except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
                    return respond(400, {"error": "invalid browser request"})
                except (sqlite3.Error, OSError):
                    return respond(503, {"error": "database unavailable"})
            if "HTTP_ORIGIN" in environ or "HTTP_SEC_FETCH_SITE" in environ:
                return respond(403, {"error": "CLI API only"})
            status, result = dispatch(self.db_path, self.pending, method,
                                      path + ("?" + query if query else ""), read_body)
            return respond(status, result)
        finally:
            self.lock.release()


def create_app(db_path, host):
    return Application(db_path, host)


def from_environment():
    path = os.environ.get("LASERBENCH_ADAPTIVE_DB", "")
    host = os.environ.get("LASERBENCH_ADAPTIVE_HOST", "")
    require(path and Path(path).is_absolute(), "configure absolute adaptive database path")
    return create_app(path, host)
