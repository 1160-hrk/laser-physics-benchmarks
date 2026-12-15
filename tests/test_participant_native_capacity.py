"""Regression for high-core Windows OpenBLAS clamp; synthetic timings only."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import json
import unittest

from participant_fixture import make_archive, COMMIT
from laserbench.participant_pilot import native_cap, native_grid, NATIVE_REPEATS
from laserbench.participant_validation import pack,inspect
from laserbench.registry import get_case
from laserbench.runner import save_json


class NativeCapacityTests(unittest.TestCase):
    def test_full_replay_with_clamp(self):
        with TemporaryDirectory() as d:
            root=Path(d)/"candidate"
            archive,lock,p=make_archive(root,cpus=36,native_limit=24)
            self.assertEqual(p["valid"],12)
            for key in ("native/NM01-quick","native/NM01-standard","native/NM02-standard"):
                row=p["metrics"][key]
                self.assertEqual(row["native_search_limit"],24)
                self.assertEqual(row["grid"],[1,24,18,2,4,9])
                self.assertEqual(row["parallelism"],24)
                self.assertTrue((root/key.replace("/","-")/"screen-24-1.json").is_file())
            self.assertEqual(p["metrics"]["native/NM04-standard"]["native_search_limit"],36)
            self.assertEqual(p["metrics"]["process/QD02-quick"]["parallelism"],36)
            self.assertEqual(p["metrics"]["memory/standard"]["parallelism"],36)
            folder=root/"native-NM01-quick"
            probe=json.loads((folder/"screen-36-1.json").read_text())
            case=get_case("NM01","quick")
            self.assertEqual(native_cap(case,probe,36),24)
            for changed in ("unequal","invalid","wrong_library","wrong_request","missing_observation"):
                row=deepcopy(probe)
                if changed=="unequal":
                    row["native_threadpools"][0]["num_threads"]=18
                elif changed=="invalid":
                    row["checks"][0]["passed"]=False
                elif changed=="wrong_library":
                    row["native_threadpools"][0]["internal_api"]="mkl"
                elif changed=="wrong_request":
                    row["requested_native_threads"]=35
                else:
                    row.pop("native_observation")
                self.assertEqual(native_cap(case,row,36),36,changed)
            # A valid clamp is not a replacement for a real exact-cap trial.
            (folder/"screen-24-1.json").unlink()
            out=root/"missing.zip"
            pack(root,out)
            invalid=inspect(out.read_bytes(),approved_commit=COMMIT,approved_lock=lock)
            self.assertEqual(invalid["valid"],11)
            self.assertIsNone(invalid["metrics"]["native/NM01-quick"]["value"])

    def test_grid_preserves_existing_feasible_settings(self):
        self.assertEqual(native_grid(36,18,24),[1,24,18,2,4,9])
        self.assertEqual(native_grid(16,8,16),[1,16,8,2,4])


if __name__=="__main__":
    unittest.main()
