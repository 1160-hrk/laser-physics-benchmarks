"""Separate ranking series, complete coverage, transactional registration."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from laserbench import participant_ranking_store as store,adaptive_store
from laserbench.participant_pilot import PROTOCOL
from laserbench.participant_validation import KIND

COMMIT="a"*40
LOCK="b"*64


def projection(raw,*,approved_commit,approved_lock):
    factor=1. if raw==b"reference" else 2.
    metrics={}
    for key in store.KEYS:
        higher=key.startswith(("process/","memory/"))
        missing=raw==b"partial" and key=="memory/standard"
        metrics[key]={"state":"unavailable" if missing else "valid",
                      "value":None if missing else (factor if higher else 1/factor),
                      "direction":"higher" if higher else "lower",
                      "unit":"jobs/s" if key.startswith("process/") else "bytes/s" if higher else "s"}
    return {"kind":KIND,"revision":1,"protocol":PROTOCOL,"scored":False,
            "commit":approved_commit,"lock_sha256":approved_lock,
            "archive_sha256":sha256(raw).hexdigest(),"expected":12,
            "valid":sum(r["state"]=="valid" for r in metrics.values()),"metrics":metrics,
            "machine":{"system":"Linux","architecture":"x86_64","cpu_model":"Test CPU",
                       "logical_cpus":4,"physical_cpus":4,"ram_bytes":2**34,"wsl":False},
            "cpu_scope":{"search_cpu_limit":4}}


class ParticipantStoreTests(unittest.TestCase):
    def test_comparison(self):
        a=projection(b"reference",approved_commit=COMMIT,approved_lock=LOCK)
        b=projection(b"candidate",approved_commit=COMMIT,approved_lock=LOCK)
        c=store.compare_projections(a,b)
        self.assertAlmostEqual(c["groups"]["overall"]["index"],2000)
        b["metrics"]["memory/standard"]["value"]=16.
        # Four equally weighted groups: 2,2,2,16.
        self.assertAlmostEqual(store.compare_projections(a,b)["groups"]["overall"]["index"],1000*128**.25)
        b["protocol"]="old"
        with self.assertRaises(ValueError):
            store.compare_projections(a,b)

    def test_transaction_and_isolation(self):
        # Exercise real storage, injecting only the raw archive inspector.
        contract=adaptive_store.StoreContract(store.APPLICATION_ID,"participant-ranking",12,
                                               projection,store.compare_projections)
        with TemporaryDirectory() as tmp:
            db=Path(tmp)/"participant.sqlite3"
            init=lambda raw:adaptive_store.initialize(db,raw,"Reference",commit=COMMIT,lock=LOCK,
                               expected_digest=sha256(raw).hexdigest(),contract=contract)
            with self.assertRaises(ValueError):
                init(b"partial")
            init(b"reference")
            with self.assertRaises(ValueError):
                adaptive_store.board(db)
            p=adaptive_store.preview(db,b"candidate","Machine",contract=contract)
            self.assertTrue(adaptive_store.confirm_checked(db,p,contract=contract)["added"])
            self.assertFalse(adaptive_store.confirm_checked(db,p,contract=contract)["added"])
            board=store.board(db)
            self.assertEqual(board["kind"],"participant-ranking")
            self.assertAlmostEqual(board["entries"][1]["groups"]["overall"]["index"],2000)
            p=adaptive_store.preview(db,b"partial","Machine",contract=contract)
            adaptive_store.confirm_checked(db,p,contract=contract)
            entry=store.board(db)["entries"][1]
            self.assertEqual(entry["valid"],11)
            self.assertIsNone(entry["groups"]["overall"]["index"])
            self.assertAlmostEqual(entry["groups"]["core"]["index"],2000)
