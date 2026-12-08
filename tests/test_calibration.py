import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

path=Path(__file__).resolve().parents[1]/"scripts"/"calibrate.py"
spec=importlib.util.spec_from_file_location("calibration_helper",path)
helper=importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)


class CalibrationTests(unittest.TestCase):
    def test_smoke_failure_stops_and_bundles(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"uv.lock").write_text("test fixture; not a real lock")
            calls=[]
            def invoke(argv):
                calls.append(argv)
                Path(argv[-1]).write_text('{"status":"invalid"}')
                return 1
            env=lambda:{"git":{"commit":"fixture","dirty":False},"logical_cpus":4}
            output=root/"out"
            code=helper.calibrate("quick",output,"yes","normal",invoke,env,root)
            self.assertEqual(code,1)
            self.assertEqual(len(calls),1)
            with ZipFile(output/"calibration.zip") as z:
                self.assertEqual(set(z.namelist()),{"manifest.json","smoke.json"})
                self.assertEqual(json.loads(z.read("manifest.json"))["state"],"smoke_failed")
            with self.assertRaises(FileExistsError):
                helper.calibrate("quick",output,"yes","normal",invoke,env,root)

    def test_complete_fixed_commands_and_no_journal_upload(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"uv.lock").write_text("fixture")
            env=lambda:{"git":{"commit":"fixture","dirty":False},"logical_cpus":4}
            calls=[]
            def invoke(argv):
                calls.append(argv)
                output=Path(argv[-1])
                output.write_text("{}")
                output.with_suffix(".json.sqlite3").write_text("private journal fixture")
                return 0
            out=root/"out"
            self.assertEqual(helper.calibrate("quick",out,"unknown","unknown",invoke,env,root),0)
            self.assertEqual(len(calls),4)
            self.assertIn("1,2,4,8,auto",calls[-1])
            with ZipFile(out/"calibration.zip") as z:
                self.assertEqual(set(z.namelist()),{"manifest.json","smoke.json","single.json","native4.json","sweep.json"})
            self.assertEqual(json.loads((out/"manifest.json").read_text())["state"],"completed")

    def test_reject_dirty_or_missing_lock(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            env=lambda:{"git":{"commit":"fixture","dirty":True}}
            with self.assertRaises(ValueError):
                helper.calibrate("smoke",root/"out","unknown","unknown",environment=env,root=root)
            (root/"uv.lock").write_text("fixture")
            with self.assertRaises(ValueError):
                helper.calibrate("smoke",root/"out","unknown","unknown",environment=env,root=root)
            self.assertFalse((root/"out").exists())


if __name__=="__main__":
    unittest.main()
