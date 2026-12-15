"""Synthetic repeatability and orchestration; no real benchmark or upload."""
from importlib.util import spec_from_file_location, module_from_spec
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from adaptive_fixture import make_archive, COMMIT

scripts = Path(__file__).resolve().parents[1]/"scripts"
sys.path.insert(0, str(scripts))
try:
    spec = spec_from_file_location("calibrate_adaptive", scripts/"calibrate_adaptive.py")
    cal = module_from_spec(spec)
    spec.loader.exec_module(cal)
finally:
    sys.path.pop(0)


class CalibrationTests(unittest.TestCase):
    def test_full_partial_repeats(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            checkout = root/"checkout"
            checkout.mkdir()
            from hashlib import sha256
            lock = sha256((scripts.parent/"uv.lock").read_bytes()).hexdigest()
            def check(*_):
                return {"commit": COMMIT, "lock_sha256": lock}
            def execute(path):
                partial = path.name=="run-02"
                archive, _, _ = make_archive(path, partial=partial, factor=2. if partial else 1.)
                archive.unlink()
                return json.loads((path/"manifest.json").read_text())
            out = root/"results"
            r = cal.calibrate(out, COMMIT, root=checkout, check=check, execute=execute)
            self.assertEqual(r["state"], "partial")
            self.assertEqual([x["valid"] for x in r["runs"]],[25,23])
            self.assertEqual([x["reference_candidate"] for x in r["runs"]],[True,False])
            self.assertFalse(r["reference_selected"])
            self.assertEqual(r["metrics"]["process/QD02"]["max_to_min_ratio"],2.)
            self.assertEqual(r["metrics"]["memory-extended/triad"]["valid_runs"],1)
            self.assertIsNone(r["metrics"]["memory-extended/triad"]["max_to_min_ratio"])
            self.assertTrue((out/"run-01/adaptive.zip").is_file())
            self.assertTrue((out/"calibration.json").is_file())
            with self.assertRaises(FileExistsError):
                cal.calibrate(out, COMMIT, root=checkout, check=check, execute=execute)

    def test_reject_dirty_identity_and_inside_output(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                cal.calibrate(root/"results", COMMIT, root=root)
            with self.assertRaises(ValueError):
                cal.calibrate(root.parent/"unused-test-output", COMMIT, root=root,
                              check=lambda *_: {"commit":"b"*40})
