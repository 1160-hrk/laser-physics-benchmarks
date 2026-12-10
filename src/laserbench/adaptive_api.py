"""Transport-independent fresh-series preview/confirmation API, no listener."""
from secrets import token_urlsafe
from time import monotonic
from urllib.parse import parse_qs, urlsplit
from zipfile import BadZipFile
import sqlite3
import zlib

from . import adaptive_store as store
from .adaptive_validation import MAX_ARCHIVE, parse_json
from .comparison import require
from .leaderboard import checked_alias

TTL = 600
MAX_PENDING = 4


class Pending:
    """Caller must serialize requests; tickets are process-local, short lived."""
    def __init__(self, path, *, backend=store):
        self.path = path
        self.backend = backend
        self.items = {}

    def expire(self):
        now = monotonic()
        for key in list(self.items):
            if self.items[key][0] <= now:
                del self.items[key]

    def preview(self, raw, alias):
        self.expire()
        require(len(self.items) < MAX_PENDING, "preview capacity reached")
        result = self.backend.preview(self.path, raw, alias)
        ticket = token_urlsafe(32)
        # Retain server-derived projection only, not the large raw upload.
        self.items[ticket] = (monotonic() + TTL, result)
        return {**result, "ticket": ticket}

    def confirm(self, ticket):
        self.expire()
        require(isinstance(ticket, str) and len(ticket) == 43 and ticket.isascii(),
                "invalid ticket")
        item = self.items.pop(ticket, None)
        require(item is not None, "preview unavailable")
        return self.backend.confirm_checked(self.path, item[1])


def dispatch(path, pending, method, target, read_body):
    try:
        require(isinstance(target, str) and len(target) <= 1024
                and target.startswith("/") and not target.startswith("//"), "invalid target")
        url = urlsplit(target)
        require(not url.fragment, "invalid target")
        q = parse_qs(url.query, keep_blank_values=True, strict_parsing=True, max_num_fields=1)
        if method == "GET" and url.path == "/v2/board":
            require(not q, "unexpected query")
            result = pending.backend.board(path)
        elif method == "POST" and url.path == "/v2/preview":
            require(set(q) == {"alias"} and len(q["alias"]) == 1, "invalid query")
            alias = checked_alias(q["alias"][0])
            result = pending.preview(read_body(MAX_ARCHIVE, "application/zip"), alias)
        elif method == "POST" and url.path == "/v2/confirm":
            require(not q, "unexpected query")
            obj = parse_json(read_body(1024, "application/json"))
            require(set(obj) == {"ticket", "consent"} and obj["consent"] is True, "consent required")
            result = pending.confirm(obj["ticket"])
        else:
            return 404, {"error": "unknown endpoint"}
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError,
            RecursionError, BadZipFile, EOFError, zlib.error, RuntimeError):
        return 400, {"error": "invalid or incompatible operation"}
    except (sqlite3.Error, OSError):
        return 503, {"error": "database or request unavailable"}
    return 200, result
