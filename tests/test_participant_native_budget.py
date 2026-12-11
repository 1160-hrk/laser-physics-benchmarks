"""Deterministic regression for incomplete native screening despite unused time."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from participant_fixture import make_archive
from laserbench.participant_pilot import stage_deadline, BUDGET, FINAL_RESERVE, NATIVE_SLOT


class NativeBudgetTests(unittest.TestCase):
    def test_credit_is_bounded_and_not_double_counted(self):
        self.assertEqual(stage_deadline(0,100,130,60,native=True),190)
        self.assertEqual(stage_deadline(0,100,250,60,native=True),220)
        self.assertEqual(stage_deadline(0,100,90,60,native=True),160)
        self.assertEqual(stage_deadline(0,100,250,60),160)
        # Once spent, previous credit is no longer available.
        self.assertEqual(stage_deadline(0,190,190,60,native=True),250)
        self.assertEqual(stage_deadline(0,560,560,60,native=True),BUDGET-FINAL_RESERVE)
        self.assertEqual(stage_deadline(1000,1560,560,60,native=True),1000+BUDGET-FINAL_RESERVE)

    def test_complete_slow_native_screen_and_confirmation(self):
        with TemporaryDirectory() as d:
            root=Path(d)/"candidate"
            _,_,projection=make_archive(root,cpus=36,native_limit=24,simulate_wall=True)
            manifest=json.loads((root/"participant-pilot.json").read_text())
            row=manifest["metrics"]["native/NM02-standard"]
            # Seven launches (including the clamped maximum probe) at 4.5 s
            # cannot fit the original 27 s screening window.
            self.assertGreater(7*4.5,NATIVE_SLOT*.45)
            self.assertGreaterEqual(row["allocated_wall_s"]*.45,7*4.5)
            self.assertEqual(row["native_search_limit"],24)
            self.assertEqual(len(row["screening"]),6)
            self.assertTrue(row["search_complete"])
            self.assertEqual(projection["valid"],12)
            self.assertEqual(projection["metrics"]["native/NM02-standard"]["state"],"valid")
            self.assertTrue((root/"native-NM02-standard"/"screen-9-1.json").is_file())
            self.assertLess(manifest["wall_s"],BUDGET-FINAL_RESERVE)
            self.assertEqual(manifest["metrics"]["process/QD02-quick"]["allocated_wall_s"],140)
            self.assertEqual(manifest["metrics"]["memory/standard"]["allocated_wall_s"],55)


if __name__=="__main__":
    unittest.main()
