"""Synthetic archives and real temporary Git history for local preflight."""
import hashlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from test_leaderboard import make_bundle

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
try:
    import preflight_ranking as check
finally:
    sys.path.pop(0)


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.repo=self.root/"repo"
        self.repo.mkdir()
        self.git("init")
        self.git("config","user.name","Fixture")
        self.git("config","user.email","fixture@example.invalid")
        self.git("config","commit.gpgsign","false")
        (self.repo/"uv.lock").write_bytes(b"lock\n")
        self.commit("base")
        self.base=self.git("rev-parse","HEAD")
        self.lock=hashlib.sha256(b"lock\n").hexdigest()
        (self.repo/"docs").mkdir()
        (self.repo/"docs"/"scientific_review.md").write_text("review\n")
        self.commit("review")
        self.head=self.git("rev-parse","HEAD")

    def git(self,*args):
        return subprocess.check_output(["git","-C",str(self.repo),*args],stderr=subprocess.PIPE).decode().strip()

    def commit(self,message):
        self.git("add",".")
        self.git("commit","-m",message)

    def bundle(self,alias,scale=1.,commit=None,lock=None,mutate=None):
        p=self.root/(alias+".zip")
        def patch(m,o):
            for env in (m["environment"],m["environment_after"],o["core.json"]["environment"],
                        o["parallel.json"]["environment"]):
                env["git"]["commit"]=commit or self.base
            m["lock_sha256"]=lock or self.lock
            if mutate:
                mutate(m,o)
        return alias,p,make_bundle(p,scale,patch)

    def test_exact_pair_and_compatible_source(self):
        ref=self.bundle("Ref")
        candidate=self.bundle("Other",2.)
        result=check.preflight(self.repo,self.head,ref,[candidate])
        self.assertTrue(result["preflight_passed"])
        self.assertTrue(result["exact_pair_rehearsal_ready"])
        self.assertFalse(result["approved"])
        self.assertFalse(result["official"])
        self.assertEqual(result["entries"][1]["core_cases"],16)
        self.assertNotIn(str(self.root),str(result))

    def test_cross_commit_not_auto_approved(self):
        result=check.preflight(self.repo,self.head,self.bundle("Ref"),
                               [self.bundle("Other",2.,commit=self.head)])
        self.assertFalse(result["preflight_passed"])
        self.assertTrue(result["entries"][1]["source_screen"]["screen_passed"])
        self.assertEqual(result["entries"][1]["pair_status"],"cross_commit_explicit_review_required")
        self.assertFalse(result["exact_pair_rehearsal_ready"])

    def test_recorded_lock_mismatch_and_source_change(self):
        ref=self.bundle("Ref")
        bad=self.bundle("Bad",2.,lock="c"*64)
        result=check.preflight(self.repo,self.head,ref,[bad])
        self.assertIn("recorded_lock_differs_from_historical_git_lock",result["entries"][1]["issues"])
        self.assertFalse(result["exact_pair_rehearsal_ready"])
        (self.repo/"runner.py").write_text("changed\n")
        self.commit("production")
        result=check.preflight(self.repo,self.git("rev-parse","HEAD"),ref,[self.bundle("Other",2.)])
        self.assertFalse(result["preflight_passed"])
        self.assertIn("runner.py",result["entries"][0]["source_screen"]["manual_review_paths"])
        self.assertTrue(result["exact_pair_rehearsal_ready"])
        # A changed target lock does not change the verified historical pair.
        (self.repo/"uv.lock").write_bytes(b"new lock\\n")
        self.commit("target dependency change")
        result=check.preflight(self.repo,self.git("rev-parse","HEAD"),ref,[self.bundle("Other",2.)])
        self.assertFalse(result["preflight_passed"])
        self.assertTrue(result["exact_pair_rehearsal_ready"])

    def test_invalid_digest_and_duplicate(self):
        ref=self.bundle("Ref")
        result=check.preflight(self.repo,self.head,ref,[("Bad",ref[1],"0"*64)])
        self.assertFalse(result["entries"][1]["archive_valid"])
        self.assertFalse(result["exact_pair_rehearsal_ready"])
        result=check.preflight(self.repo,self.head,ref,[("Other",ref[1],ref[2])])
        self.assertIn("duplicate_canonical_bundle",result["entries"][1]["issues"])
        self.assertFalse(result["exact_pair_rehearsal_ready"])
        self.assertFalse(result["preflight_passed"])

    def test_wrapper_explicit_and_unchanged(self):
        ref=self.bundle("Ref")
        alias,path,_=self.bundle("Other",2.)
        with ZipFile(path,"a") as z:
            z.writestr("extended-NL02-r2.json","{}")
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        entry=(alias,path,digest)
        self.assertFalse(check.preflight(self.repo,self.head,ref,[entry])["preflight_passed"])
        result=check.preflight(self.repo,self.head,ref,[entry],True)
        self.assertTrue(result["preflight_passed"])
        row=result["entries"][1]
        self.assertIn("derived_rehearsal_input_only",row["warnings"])
        self.assertNotEqual(row["source"]["input_sha256"],digest)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),digest)

    def test_unknown_history(self):
        result=check.preflight(self.repo,self.head,self.bundle("Ref"),
                               [self.bundle("Other",2.,commit="f"*40)])
        self.assertTrue(result["entries"][1]["archive_valid"])
        self.assertIn("source_history_unavailable_or_not_ancestor",result["entries"][1]["issues"])
        self.assertFalse(result["exact_pair_rehearsal_ready"])
        self.assertFalse(result["preflight_passed"])


if __name__=="__main__":
    unittest.main()
