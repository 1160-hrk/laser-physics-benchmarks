"""Fresh-series client using the existing verified, nonredirecting HTTPS transport."""
import json
from urllib.parse import urlencode

from .adaptive_validation import MAX_ARCHIVE
from .comparison import require
from .leaderboard import checked_alias
from .managed_client import Client
from .participant_store import TOKEN


class AdaptiveClient(Client):
    def board(self):
        return self.request("GET", "/v2/board")

    def preview(self, raw, alias):
        require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_ARCHIVE, "invalid adaptive archive size")
        return self.request("POST", "/v2/preview?" + urlencode({"alias": checked_alias(alias)}),
                            raw, "application/zip")

    def confirm(self, ticket):
        require(isinstance(ticket, str) and TOKEN.fullmatch(ticket), "invalid ticket")
        return self.request("POST", "/v2/confirm",
                            json.dumps({"ticket": ticket, "consent": True}).encode(),
                            "application/json")


def check_board(board, cfg, *, kind="adaptive-ranking"):
    require(board.get("kind") == kind and board.get("revision") == 1
            and board.get("reference_archive_sha256") == cfg["reference_archive_sha256"]
            and board.get("series_sha256") == cfg["series_sha256"]
            and board.get("commit") == cfg["measurement_commit"]
            and board.get("lock_sha256") == cfg["lock_sha256"],
            "server no longer matches the administrator-approved ranking series")
