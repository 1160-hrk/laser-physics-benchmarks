"""A draft cannot be used as an approved ranking-series policy."""
import hashlib
import json
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

import test_ranking_preflight as fixtures
from laserbench.leaderboard import read_series

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
try:
    from propose_series import propose
finally:
    sys.path.pop(0)


class SeriesDraftTests(unittest.TestCase):
    setUp=fixtures.PreflightTests.setUp
    git=fixtures.PreflightTests.git
    commit=fixtures.PreflightTests.commit
    bundle=fixtures.PreflightTests.bundle

    def test_draft_not_activatable(self):
        alias,path,digest=self.bundle("Ref")
        result=propose(self.repo,path,digest,alias,self.head)
        self.assertEqual(result["proposed_commits"],sorted([self.base,self.head]))
        self.assertFalse(result["approved"])
        self.assertFalse(result["official"])
        self.assertEqual(result["core_case_count"],16)
        self.assertNotIn(str(self.root),str(result))
        self.assertNotIn("approved_commits",result)
        p=self.root/"draft.json"
        raw=json.dumps(result).encode()
        p.write_bytes(raw)
        with self.assertRaises(ValueError):
            read_series(p,hashlib.sha256(raw).hexdigest())

    def test_bad_pin_and_changed_lock(self):
        alias,path,digest=self.bundle("Ref")
        with self.assertRaises(ValueError):
            propose(self.repo,path,"0"*64,alias,self.head)
        (self.repo/"uv.lock").write_bytes(b"new lock")
        self.commit("dependency change")
        with self.assertRaisesRegex(ValueError,"locks must match"):
            propose(self.repo,path,digest,alias,self.git("rev-parse","HEAD"))

    def test_manual_review_retained(self):
        alias,path,digest=self.bundle("Ref")
        (self.repo/"runner.py").write_text("changed")
        self.commit("production change")
        result=propose(self.repo,path,digest,alias,self.git("rev-parse","HEAD"))
        self.assertFalse(result["source_screen"]["screen_passed"])
        self.assertIn("source_changes_require_semantic_review",result["warnings"])
        self.assertFalse(result["approved"])

    def test_wrapper_rejected(self):
        alias,path,_=self.bundle("Ref")
        with ZipFile(path,"a") as z:
            z.writestr("extended-NL02-r2.json","{}")
        with self.assertRaises(ValueError):
            propose(self.repo,path,hashlib.sha256(path.read_bytes()).hexdigest(),alias,self.head)


if __name__=="__main__":
    unittest.main()
