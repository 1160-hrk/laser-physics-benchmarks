"""Persistent ranking tests use synthetic measurements only."""
import json
from hashlib import sha256
from pathlib import Path
import sqlite3
from contextlib import closing
import tempfile
import unittest
from unittest.mock import patch

from laserbench import ranking_store as store
from laserbench.cli import main
from test_leaderboard import make_bundle


class RankingStoreTests(unittest.TestCase):
    def test_history_best_run_duplicate_and_removal(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref,slow,fast,db=[root/n for n in ("ref.zip","slow.zip","fast.zip","rank.db")]
            h=make_bundle(ref)
            sh=make_bundle(slow,2.)
            fh=make_bundle(fast,1.5)
            store.initialize(db,ref,h,"Reference")
            self.assertTrue(store.add(db,slow,"Desktop")["added"])
            self.assertFalse(store.add(db,slow,"Desktop")["added"])
            with self.assertRaises(ValueError):
                store.add(db,slow,"Another")
            with self.assertRaises(ValueError):
                store.add(db,fast,"reference")
            with self.assertRaises(ValueError):
                store.add(db,fast,"desktop")
            store.add(db,fast,"Desktop")
            self.assertEqual(len(store.history(db,"Desktop")),2)
            b=store.board(db)
            self.assertEqual(b["submission_count"],2)
            self.assertEqual(len(b["entries"]),2)
            self.assertEqual(b["entries"][1]["bundle_sha256"],fh)
            self.assertAlmostEqual(b["entries"][1]["core_index"],1000/1.5)
            self.assertAlmostEqual(b["entries"][1]["auto_index"],1000/1.5)
            self.assertFalse(b["official"])
            # Input ZIPs are not required for ordinary ranking after intake.
            slow.unlink()
            fast.unlink()
            ref.unlink()
            self.assertEqual(store.board(db)["entries"][1]["bundle_sha256"],fh)
            with self.assertRaises(ValueError):
                store.remove(db,h)
            store.remove(db,fh)
            self.assertEqual(store.board(db)["entries"][1]["bundle_sha256"],sh)
            store.remove(db,sh)
            self.assertEqual(len(store.board(db)["entries"]),1)
            with self.assertRaises(ValueError):
                store.remove(db,sh)

    def test_policy_pinning_and_machine_consistency(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref,p,db,policy=[root/n for n in ("ref.zip","other.zip","rank.db","policy.json")]
            h=make_bundle(ref)
            def commit(m,o):
                for env in (m["environment"],m["environment_after"],
                            o["core.json"]["environment"],o["parallel.json"]["environment"]):
                    env["git"]["commit"]="c"*40
            make_bundle(p,2.,commit)
            policy.write_text(json.dumps({"schema_version":1,"kind":"leaderboard-series",
                "series_id":"local-v1","reference_bundle_sha256":h,"lock_sha256":"b"*64,
                "approved_commits":["a"*40,"c"*40]}),encoding="utf-8")
            ph=sha256(policy.read_bytes()).hexdigest()
            store.initialize(db,ref,h,"Reference",series_path=policy,series_sha256=ph)
            store.add(db,p,"Desktop")
            policy.unlink()
            self.assertEqual(store.board(db)["series_sha256"],ph)
            with self.assertRaises(ValueError):
                store.initialize(db,ref,h,"Reference")
            def machine(m,o):
                for env in (m["environment"],m["environment_after"],
                            o["core.json"]["environment"],o["parallel.json"]["environment"]):
                    env["cpu_model"]="different CPU"
            make_bundle(p,3.,machine)
            with self.assertRaises(ValueError):
                store.add(db,p,"Desktop")
            self.assertEqual(len(store.history(db)),1)
            with patch.object(store,"contract_sha256",return_value="0"*64):
                with self.assertRaises(ValueError):
                    store.board(db)

    def test_privacy_and_checksum(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref,p,db=[root/n for n in ("ref.zip","other.zip","rank.db")]
            h=make_bundle(ref)
            make_bundle(p,2.,lambda m,o:o["guidance.json"].update(secret="UNTRUSTED_RAW_CONTENT"))
            store.initialize(db,ref,h,"Reference")
            store.add(db,p,"Desktop")
            self.assertNotIn(b"UNTRUSTED_RAW_CONTENT",db.read_bytes())
            self.assertNotIn("UNTRUSTED_RAW_CONTENT",json.dumps(store.history(db)))
            with closing(sqlite3.connect(db)) as conn, conn:
                conn.execute("UPDATE submissions SET data=data || ' '")
            with self.assertRaises(ValueError):
                store.board(db)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref,p,db,html=[root/n for n in ("ref.zip","other.zip","rank.db","board.html")]
            h=make_bundle(ref)
            ph=make_bundle(p,2.)
            base=["rank-store","--db",str(db)]
            self.assertEqual(main(base+["init","--reference",str(ref),
                "--reference-sha256",h,"--reference-alias","Reference"]),0)
            self.assertEqual(main(base+["add",str(p),"--alias","Desktop"]),0)
            self.assertEqual(main(base+["history","--alias","Desktop"]),0)
            self.assertEqual(main(base+["board","--output",str(html)]),0)
            self.assertIn("Desktop",html.read_text(encoding="utf-8"))
            with self.assertRaises(SystemExit):
                main(base+["board","--output",str(html)])
            self.assertEqual(main(base+["remove",ph]),0)
