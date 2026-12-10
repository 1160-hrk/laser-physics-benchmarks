"""Repeat calibration, partial coverage, identity and local evidence packaging."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from zipfile import ZipFile
from laserbench.runner import save_json
from laserbench.participant_pilot import PROTOCOL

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
            r=cal.calibrate(out,commit,root=checkout,check=check,execute=execute)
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
