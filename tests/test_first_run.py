"""First-run orchestration tests without timing scientific workloads."""
from contextlib import redirect_stdout
from importlib.util import spec_from_file_location,module_from_spec
from io import StringIO
import json
from pathlib import Path
import hashlib
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch

SPEC=spec_from_file_location("first_run",Path(__file__).resolve().parents[1]/"scripts"/"first_run.py")
first_run=module_from_spec(SPEC)
SPEC.loader.exec_module(first_run)


class FirstRunTests(unittest.TestCase):
    def test_setup_only_never_executes_workload(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            check=Mock(return_value={"commit":"a"*40})
            run=Mock()
            with redirect_stdout(StringIO()):
                self.assertEqual(first_run.main(["--setup-only"],root=root,check=check,run=run),0)
            check.assert_called_once_with(root,False)
            run.assert_not_called()
            self.assertFalse((root/"results").exists())

    def test_standard_and_partial_results(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            check=Mock(return_value={"commit":"a"*40})
            browser=Mock()
            def run(profile,directory,chemistry,ac,power_mode,timeout):
                self.assertEqual((profile,chemistry,ac,power_mode,timeout),
                                 ("standard",True,"yes","normal",1800))
                directory.mkdir(parents=True)
                (directory/"manifest.json").write_text(json.dumps({
                    "state":"completed_with_issues","profile":profile}),encoding="utf-8")
                (directory/"core.html").write_text("report",encoding="utf-8")
                (directory/"benchmark.zip").write_bytes(b"fixture")
                return 1
            with redirect_stdout(StringIO()):
                code=first_run.main(["--chemistry","--ac","yes","--power-mode","normal","--open"],
                                     root=root,check=check,run=run,open_report=browser)
            self.assertEqual(code,1)
            dirs=list((root/"results").iterdir())
            self.assertEqual(len(dirs),1)
            body=(dirs[0]/"index.html").read_text(encoding="utf-8")
            self.assertIn("completed_with_issues",body)
            self.assertIn('href="core.html"',body)
            self.assertIn('href="benchmark.zip"',body)
            self.assertNotIn('href="guidance.html"',body)
            browser.assert_called_once_with((dirs[0]/"index.html").resolve().as_uri())

    def test_bad_options_and_dirty_checkout(self):
        check=Mock()
        for args in (["--profile","extended","--chemistry"],["--setup-only","--open"]):
            with self.assertRaises(SystemExit):
                first_run.main(args,check=check)
        check.assert_not_called()
        with TemporaryDirectory() as d:
            root=Path(d)
            (root/"uv.lock").write_text("fixture",encoding="utf-8")
            with patch.object(first_run,"git",side_effect=["a"*40," M file"]):
                with self.assertRaisesRegex(ValueError,"checkout is not clean"):
                    first_run.preflight(root,False)

    def test_committed_lock_checks_raw_bytes(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            def git(*args):
                return subprocess.check_output(["git","-C",d,*args],stderr=subprocess.PIPE).strip().decode()
            git("init")
            git("config","user.name","Fixture")
            git("config","user.email","fixture@example.invalid")
            git("config","commit.gpgsign","false")
            (root/".gitattributes").write_text("uv.lock text eol=lf\n",encoding="utf-8")
            raw=b"lock\n"
            (root/"uv.lock").write_bytes(raw)
            git("add",".")
            git("commit","-m","fixture")
            commit=git("rev-parse","HEAD")
            self.assertEqual(first_run.committed_lock(root,commit),hashlib.sha256(raw).hexdigest())
            (root/"uv.lock").write_bytes(b"lock\r\n")
            with self.assertRaisesRegex(ValueError,"lock bytes differ"):
                first_run.committed_lock(root,commit)

    def test_package_pins_and_optional_chemistry(self):
        from laserbench import __version__
        from laserbench.release_review import PACKAGE_PINS
        import tomllib
        project=tomllib.loads((first_run.ROOT/"pyproject.toml").read_text(encoding="utf-8"))["project"]
        env={"packages":{**PACKAGE_PINS,"laserbench":__version__}}
        self.assertEqual(first_run.package_check(first_run.ROOT,env,False),env["packages"])
        with self.assertRaisesRegex(ValueError,"package versions differ"):
            first_run.package_check(first_run.ROOT,env,True)
        env["packages"].update(dict(x.split("==") for x in project["optional-dependencies"]["chemistry"]))
        self.assertEqual(first_run.package_check(first_run.ROOT,env,True),env["packages"])
        env["packages"]["numpy"]="0.0"
        with self.assertRaisesRegex(ValueError,"package versions differ"):
            first_run.package_check(first_run.ROOT,env,False)

    def test_report_escapes_and_never_overwrites(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            (root/"manifest.json").write_text(json.dumps({
                "state":"interrupted","profile":"<script>"}),encoding="utf-8")
            path=first_run.write_index(root)
            self.assertIn("&lt;script&gt;",path.read_text(encoding="utf-8"))
            self.assertNotIn("<script>",path.read_text(encoding="utf-8"))
            with self.assertRaises(FileExistsError):
                first_run.write_index(root)
