"""First-run orchestration tests without timing scientific workloads."""
from contextlib import redirect_stdout
from importlib.util import spec_from_file_location,module_from_spec
from io import StringIO
import json
from pathlib import Path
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
