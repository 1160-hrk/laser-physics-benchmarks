"""Synthetic storage and API tests; real archive inspection tested separately."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from laserbench import adaptive_store as store
from laserbench.adaptive_api import Pending, dispatch

COMMIT = "a"*40
LOCK = "b"*64


def projection(raw, valid=25):
    metrics = {f"core/M{i}": {"state": "valid" if i < valid else "unavailable",
               "value": 2. if i < valid else None, "unit": "s", "direction": "lower"}
               for i in range(25)}
    return {"kind": "adaptive-metric-projection", "revision": 1, "scored": False,
            "commit": COMMIT, "lock_sha256": LOCK, "archive_sha256": sha256(raw).hexdigest(),
            "cpu_scope": {"search_cpu_limit": 1},
            "machine": {"system": "Linux", "architecture": "x86_64", "cpu_model": "test",
                        "logical_cpus": 1, "physical_cpus": 1, "ram_bytes": 2**32, "wsl": False},
            "valid": valid, "expected": 25, "metrics": metrics}


class AdaptiveStoreTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "adaptive.sqlite3"
        patcher = patch("laserbench.adaptive_store.inspect_archive",
                        side_effect=lambda raw, **kw: projection(raw, 25 if raw == b"ref" else 15))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.init()

    def init(self):
        return store.initialize(self.db, b"ref", "Reference", commit=COMMIT, lock=LOCK,
                                expected_digest=sha256(b"ref").hexdigest())

    def test_fresh_partial_and_latest(self):
        first = store.preview(self.db, b"one", "Machine")
        self.assertEqual(first["projection"]["valid"], 15)
        self.assertIsNone(first["comparison"]["groups"]["core"]["index"])
        self.assertTrue(store.confirm_checked(self.db, first)["added"])
        self.assertFalse(store.confirm_checked(self.db, first)["added"])
        second = store.preview(self.db, b"two", "Machine")
        store.confirm_checked(self.db, second)
        board = store.board(self.db)
        self.assertEqual(board["submission_count"], 2)
        self.assertEqual(len(board["entries"]), 2)
        self.assertEqual(board["entries"][1]["archive_sha256"], sha256(b"two").hexdigest())

    def test_reject_reference_and_alias_conflicts(self):
        with self.assertRaises(ValueError):
            self.init()
        with self.assertRaises(ValueError):
            store.preview(self.db, b"ref", "Other")
        with self.assertRaises(ValueError):
            store.preview(self.db, b"one", "reference")
        store.confirm_checked(self.db, store.preview(self.db, b"one", "Machine"))
        with self.assertRaises(ValueError):
            store.preview(self.db, b"one", "Other")
        with self.assertRaises(ValueError):
            store.preview(self.db, b"two", "machine")

    def test_consent_and_ticket_replay(self):
        pending = Pending(self.db)
        status, preview = dispatch(self.db, pending, "POST", "/v2/preview?alias=Machine",
                                   lambda limit, typ: b"one")
        self.assertEqual(status, 200)
        self.assertEqual(store.board(self.db)["submission_count"], 0)
        def confirm(consent):
            return dispatch(self.db, pending, "POST", "/v2/confirm",
                            lambda limit, typ: json.dumps({"ticket": preview["ticket"],
                                                          "consent": consent}).encode())
        self.assertEqual(confirm(False)[0], 400)
        self.assertTrue(confirm(True)[1]["added"])
        self.assertEqual(confirm(True)[0], 400)
        self.assertEqual(dispatch(self.db, pending, "DELETE", "/v2/board", None)[0], 404)

    def test_no_valid_metric_or_incomplete_reference(self):
        with patch("laserbench.adaptive_store.inspect_archive",
                   return_value=projection(b"bad", 0)):
            with self.assertRaises(ValueError):
                store.preview(self.db, b"bad", "Other")
            with self.assertRaises(ValueError):
                store.initialize(self.db.with_name("other.sqlite3"), b"bad", "Reference",
                                 commit=COMMIT, lock=LOCK, expected_digest=sha256(b"bad").hexdigest())


if __name__ == "__main__":
    unittest.main()
