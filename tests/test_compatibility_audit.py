"""Conservative tree-screen tests; no historical code execution."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

SPEC=spec_from_file_location("audit_compatibility",Path(__file__).resolve().parents[1]/"scripts"/"audit_compatibility.py")
audit=module_from_spec(SPEC)
SPEC.loader.exec_module(audit)
A=("100644","blob","a"*40)
B=("100644","blob","b"*40)


class CompatibilityTests(unittest.TestCase):
    def test_support_only(self):
        before={"uv.lock":A,"src/laserbench/runner.py":A}
        after={**before,"scripts/review_optical.py":B}
        self.assertEqual(audit.compare(before,after)[0]["classification"],"review_support")

    def test_protected_and_unknown_paths(self):
        for name in ("src/laserbench/runner.py","uv.lock","pyproject.toml",
                     "scripts/new_measurement.py","docs/new.md","README.md"):
            with self.subTest(name=name):
                self.assertEqual(audit.compare({name:A},{name:B})[0]["classification"],
                                 "manual_review_required")

    def test_symlink_or_executable_support_path(self):
        name="docs/scientific_review.md"
        for mode in ("120000","100755"):
            self.assertEqual(audit.compare({name:A},{name:(mode,"blob","a"*40)})[0]["classification"],
                             "manual_review_required")

    def test_rename_not_hidden(self):
        changes=audit.compare({"scripts/review_optical.py":A},{"src/laserbench/new.py":A})
        self.assertEqual(len(changes),2)
        self.assertIn("manual_review_required",[x["classification"] for x in changes])

    def test_real_git_trees(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):
                return subprocess.check_output(["git","-C",d,*args],stderr=subprocess.PIPE).decode().strip()
            git("init")
            git("config","user.name","Fixture")
            git("config","user.email","fixture@example.invalid")
            git("config","commit.gpgsign","false")
            (root/"uv.lock").write_text("lock\n",encoding="utf-8")
            git("add",".")
            git("commit","-m","base")
            base=git("rev-parse","HEAD")
            (root/"docs").mkdir()
            (root/"docs"/"scientific_review.md").write_text("review\n",encoding="utf-8")
            git("add",".")
            git("commit","-m","support")
            head=git("rev-parse","HEAD")
            result=audit.audit(root,base,head)
            self.assertTrue(result["screen_passed"])
            self.assertFalse(result["approved"])
            (root/"uv.lock").write_text("different\n",encoding="utf-8")
            git("add",".")
            git("commit","-m","lock")
            end=git("rev-parse","HEAD")
            result=audit.audit(root,base,end)
            self.assertFalse(result["screen_passed"])
            self.assertIn("uv.lock",result["manual_review_paths"])
            self.assertNotEqual(result["lock_sha256"]["base"],result["lock_sha256"]["head"])
            with self.assertRaises(ValueError):
                audit.audit(root,end,base)
            with self.assertRaises(ValueError):
                audit.audit(root,"HEAD",end)


if __name__=="__main__":
    unittest.main()
