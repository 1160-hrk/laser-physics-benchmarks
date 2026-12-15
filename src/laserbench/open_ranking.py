"""Opt-in, unauthenticated lab ranking over the existing bounded HTTPS adapter.

No participant identity is asserted. Administrator operations remain local.
New aliases use a disabled internal ownership record to preserve the existing
database schema and ownership trigger. No credential for that record is issued.
"""
import json
import sqlite3
from hashlib import sha256
from secrets import token_urlsafe
from time import monotonic
from urllib.parse import parse_qs, urlsplit
from zipfile import BadZipFile
import zlib

from . import participant_store as members, ranking_store as store
from .comparison import require
from .leaderboard import MAX_ZIP, checked_alias, inspect_bundle_bytes
from .local_web import dashboard, detail, page, METRICS
from .managed_api import TTL, MAX_PENDING

# Reserved internal identifier; never authenticate or issue a plaintext token.
OPEN_OWNER = "00000000000000000000000000000000"


def check_owner(db, alias):
    row = db.execute("SELECT alias FROM machine_owners WHERE alias=?", (alias,)).fetchone()
    if row is not None:
        require(row[0] == alias, "alias spelling differs")
        return True
    require(db.execute("SELECT count(*) FROM machine_owners").fetchone()[0] < members.MAX_ALIASES,
            "alias capacity reached")
    owner = db.execute("SELECT active FROM participants WHERE participant_id=?", (OPEN_OWNER,)).fetchone()
    if owner is None:
        require(db.execute("SELECT count(*) FROM participants").fetchone()[0] < members.MAX_ACCOUNTS,
                "ownership capacity reached")
    else:
        require(owner == (0,), "reserved owner must be disabled")
    return False


def ensure_owner(db, alias):
    if check_owner(db, alias):
        return
    db.execute("INSERT OR IGNORE INTO participants VALUES(?,?,0,?)",
               (OPEN_OWNER, sha256(token_urlsafe(32).encode("ascii")).hexdigest(), members.now()))
    db.execute("INSERT INTO machine_owners VALUES(?,?)", (alias, OPEN_OWNER))


class OpenPending:
    def __init__(self, db_path):
        self.db_path = db_path
        self.items = {}

    def expire(self):
        now = monotonic()
        for ticket in list(self.items):
            if self.items[ticket]["deadline"] <= now:
                del self.items[ticket]

    def preview(self, raw, alias):
        self.expire()
        require(len(self.items) < MAX_PENDING, "preview capacity reached")
        item = inspect_bundle_bytes(raw, alias)
        with store.database(self.db_path) as db:
            cfg = members.managed(db)
            result = store.preview_checked(db, cfg, item)
            check_owner(db, alias)
        ticket = token_urlsafe(32)
        self.items[ticket] = {"raw": raw, "alias": alias, "preview": result,
                              "deadline": monotonic() + TTL}
        return {**result, "ticket": ticket}

    def confirm(self, ticket):
        self.expire()
        require(isinstance(ticket, str) and members.TOKEN.fullmatch(ticket), "invalid ticket")
        item = self.items.pop(ticket, None)
        require(item is not None, "preview unavailable")
        p = item["preview"]
        projection = inspect_bundle_bytes(item["raw"], item["alias"])
        require(projection == p["projection"], "preview changed")
        with store.database(self.db_path, write=True) as db:
            cfg = members.managed(db)
            # Ownership creation and insertion commit or roll back together.
            store.check_add(db, cfg, projection)
            ensure_owner(db, item["alias"])
            return store.insert_checked(db, cfg, projection,
                                        (p["reference_bundle_sha256"], p["series_sha256"]))


def dispatch(db_path, pending, method, path, read_body):
    try:
        require(len(path) <= 1024 and path.startswith("/") and not path.startswith("//"),
                "invalid path")
        url = urlsplit(path)
        require(not url.fragment, "invalid path")
        q = parse_qs(url.query, keep_blank_values=True, max_num_fields=1, strict_parsing=True)
        if method == "GET" and url.path == "/v1/board":
            require(not q, "unexpected query")
            result = store.board(db_path)
        elif method == "GET" and url.path == "/v1/history":
            require(set(q) == {"alias"} and len(q["alias"]) == 1, "invalid query")
            result = {"history": store.history(db_path, checked_alias(q["alias"][0]))}
        elif method == "GET" and url.path == "/v1/aliases":
            require(not q, "unexpected query")
            with store.database(db_path) as db:
                members.managed(db)
                result = {"aliases": [r[0] for r in db.execute(
                    "SELECT alias FROM machine_owners ORDER BY alias")]}
        elif method == "POST" and url.path == "/v1/preview":
            require(set(q) == {"alias"} and len(q["alias"]) == 1, "invalid query")
            result = pending.preview(read_body(MAX_ZIP, "application/zip"), checked_alias(q["alias"][0]))
        elif method == "POST" and url.path == "/v1/confirm":
            require(not q, "unexpected query")
            def unique(pairs):
                obj = {}
                for k, v in pairs:
                    require(k not in obj, "duplicate key")
                    obj[k] = v
                return obj
            obj = json.loads(read_body(1024, "application/json"), object_pairs_hook=unique)
            require(isinstance(obj, dict) and set(obj) == {"ticket", "consent"}
                    and obj["consent"] is True, "consent required")
            result = pending.confirm(obj["ticket"])
        else:
            # No remote deletion, mutation of accounts or administrative endpoints.
            return 404, {"error": "unknown endpoint"}
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError,
            RecursionError, BadZipFile, EOFError, zlib.error, RuntimeError):
        return 400, {"error": "invalid or incompatible operation"}
    except (sqlite3.Error, OSError):
        return 503, {"error": "database or request unavailable"}
    return 200, result


class OpenBrowser:
    def __init__(self, db_path, host):
        self.db_path = db_path
        self.origin = "https://" + host

    def expire(self):
        pass

    def handle(self, environ, method, path, query, read_body):
        def error(status, message):
            return status, page("Request unavailable", "<h1>" + message + "</h1>", open_lab=True), None
        if (environ.get("HTTP_ORIGIN") not in (None, self.origin)
                or environ.get("HTTP_SEC_FETCH_SITE") not in (None, "none", "same-origin")):
            return error(403, "Same-origin browser requests only")
        if path not in ("/", "/machine"):
            return error(404, "Page not found")
        if method != "GET":
            return error(405, "Read-only rankings")
        try:
            q = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=1)
            if path == "/":
                require(set(q) <= {"metric"} and all(len(v) == 1 for v in q.values()), "invalid query")
                metric = q.get("metric", ["core"])[0]
                require(metric in METRICS, "unknown metric")
                return 200, dashboard(store.board(self.db_path), metric, open_lab=True), None
            require(set(q) == {"alias"} and len(q["alias"]) == 1, "invalid query")
            alias = checked_alias(q["alias"][0])
            body = detail(store.board(self.db_path), alias, store.history(self.db_path, alias),
                          open_lab=True)
            return (200, body, None) if body is not None else error(404, "Machine not found")
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
            return error(400, "Invalid request")
        except (OSError, sqlite3.Error):
            return error(503, "Ranking database unavailable")
