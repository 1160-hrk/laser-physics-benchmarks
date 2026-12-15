"""Repeat calibration, partial coverage, identity and local evidence packaging."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import json
import unittest
from zipfile import ZipFile
from laserbench.runner import save_json
from laserbench.participant_pilot import PROTOCOL
from participant_fixture import make_archive, COMMIT

scripts=Path(__file__).resolve().parents[1]/"scripts"
sys.path.insert(0,str(scripts))
try:
    spec=spec_from_file_location("calibrate_participant",scripts/"calibrate_participant.py")
    cal=module_from_spec(spec)
    spec.loader.exec_module(cal)
finally:
    sys.path.pop(0)


class ParticipantCalibrationTests(unittest.TestCase):
    def test_repeat_and_bundle(self):
        commit="a"*40
        def check(*_):
            return {"commit":commit,"lock_sha256":"b"*64}
        def execute(path):
            path.mkdir()
            second=path.name=="run-02"
            rows={k:{"state":"complete","value":2. if second else 1.,"wall_s":.1} for k in cal.KEYS}
            if second:
                rows[cal.KEYS[-1]]["state"]="partial"
            r={"protocol":PROTOCOL,"expected":len(rows),"valid":len(rows)-int(second),
               "state":"partial" if second else "complete","metrics":rows,
               "wall_s":1.,"environment_unchanged":True}
            save_json(r,path/"participant-pilot.json")
            (path/"local.sqlite3").write_bytes(b"local only")
            return r
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            checkout=root/"checkout"
            checkout.mkdir()
            out=root/"out"
            r=cal.calibrate(out,commit,root=checkout,check=check,execute=execute,
                            verify=lambda *_: {"archive_sha256":"c"*64})
            self.assertEqual(r["state"],"partial")
            self.assertEqual(r["metrics"][cal.KEYS[0]]["max_to_min_ratio"],2.)
            self.assertEqual(r["metrics"][cal.KEYS[-1]]["valid_runs"],1)
            self.assertFalse(r["reference_selected"])
            with ZipFile(out/"calibration-evidence.zip") as z:
                self.assertIn("calibration.json",z.namelist())
                self.assertFalse(any(n.endswith(".sqlite3") for n in z.namelist()))
                self.assertIsNone(z.testzip())
            self.assertTrue((out/"calibration-evidence.sha256").is_file())

    def test_drift_or_partial_never_contributes(self):
        k=cal.KEYS[0]
        row={"state":"complete","value":2.,"wall_s":1.}
        r=cal.summarize([{"state":"environment_changed","environment_unchanged":False,"metrics":{k:row}},
                         {"state":"partial","environment_unchanged":True,"metrics":{k:{**row,"state":"partial"}}}])
        self.assertEqual(r[k]["valid_runs"],0)

    def test_replay_matches_and_retains_exact_archive(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            run=root/"run-01"
            _,lock,_=make_archive(run)
            report=json.loads((run/"participant-pilot.json").read_text(encoding="utf-8"))
            projection=cal.replay_run(run,report,COMMIT,lock)
            self.assertEqual(projection["valid"],len(cal.KEYS))
            self.assertTrue((run/"participant-projection.json").is_file())
            bundle=cal.collect_bundle(root)
            with ZipFile(bundle) as z:
                self.assertEqual(z.read("run-01/participant-submission.zip"),
                                 (run/"participant-submission.zip").read_bytes())
                self.assertNotIn("run-01/participant.zip",z.namelist())

    def test_replay_rejects_changed_local_value(self):
        with TemporaryDirectory() as tmp:
            run=Path(tmp)/"run-01"
            _,lock,_=make_archive(run)
            report=json.loads((run/"participant-pilot.json").read_text(encoding="utf-8"))
            report["metrics"][cal.KEYS[0]]["value"]*=2
            with self.assertRaisesRegex(ValueError,"replay metric value mismatch"):
                cal.replay_run(run,report,COMMIT,lock)

    def test_rejected_replay_cannot_qualify_calibration(self):
        commit="a"*40
        def check(*_):
            return {"commit":commit,"lock_sha256":"b"*64}
        def execute(path):
            path.mkdir()
            rows={k:{"state":"complete","value":1.,"wall_s":.1} for k in cal.KEYS}
            report={"protocol":PROTOCOL,"expected":len(rows),"valid":len(rows),
                    "state":"complete","metrics":rows,"wall_s":1.,
                    "environment_unchanged":True}
            save_json(report,path/"participant-pilot.json")
            return report
        def reject(*_):
            raise ValueError("replay mismatch")
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            checkout=root/"checkout"
            checkout.mkdir()
            out=root/"out"
            report=cal.calibrate(out,commit,root=checkout,check=check,
                                 execute=execute,verify=reject)
            self.assertEqual(report["state"],"partial")
            self.assertTrue(all(r["replay_state"]=="rejected" for r in report["runs"]))
            self.assertTrue(all(r["valid_runs"]==0 for r in report["metrics"].values()))
            with ZipFile(out/"calibration-evidence.zip") as z:
                self.assertIn("run-01/participant-pilot.json",z.namelist())

    def test_repeatability_review_uses_common_confirmed_choices(self):
        def report(value, near, chosen):
            rows={}
            for key in cal.KEYS:
                row={"state":"complete","value":value,"wall_s":.1}
                if not key.startswith("core/"):
                    row["choice"]={"fastest":{"value":value,"parallelism":chosen},
                                   "recommended":{"parallelism":chosen},
                                   "near_best_settings":near}
                rows[key]=row
            return {"state":"complete","environment_unchanged":True,"metrics":rows}
        key="process/QD02-quick"
        a=report(1.,[2,4],2)
        b=report(1.03,[4,8],4)
        review=cal.review_repeatability(cal.summarize([a,b]),2)
        self.assertFalse(review["review_required"])
        self.assertFalse(review["release_approved"])
        self.assertEqual(review["metrics"][key]["common_confirmed_near_best_settings"],[4])
        self.assertFalse(review["metrics"][key]["recommended_setting_identical"])
        c=report(1.06,[8],8)
        review=cal.review_repeatability(cal.summarize([a,c]),2)
        self.assertTrue(review["review_required"])
        self.assertEqual(review["metrics"][key]["performance"],"review")
        self.assertEqual(review["metrics"][key]["parallel_settings"],"review")
        self.assertEqual(review["metrics"][key]["common_confirmed_near_best_settings"],[])
        review=cal.review_repeatability(cal.summarize([a]),1)
        self.assertTrue(review["review_required"])
        self.assertEqual(review["metrics"][key]["performance"],"insufficient")
        self.assertIsNone(review["metrics"][key]["common_confirmed_near_best_settings"])
        b["metrics"][key]["state"]="partial"
        review=cal.review_repeatability(cal.summarize([a,b]),2)
        self.assertEqual(review["metrics"][key]["parallel_settings"],"insufficient")
        self.assertTrue(review["review_required"])
