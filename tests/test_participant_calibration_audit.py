"""Offline audit tests using full orchestration with synthetic timing evidence."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile, ZIP_DEFLATED

from participant_fixture import make_archive, COMMIT

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
try:
    import calibrate_participant as cal
    import audit_participant_calibration as audit
finally:
    sys.path.pop(0)


class CalibrationAuditTests(unittest.TestCase):
    def evidence(self, root, partial=False):
        checkout=root/"checkout"
        checkout.mkdir()
        lock=sha256((cal.ROOT/"uv.lock").read_bytes()).hexdigest()
        def check(*_):
            return {"commit":COMMIT,"lock_sha256":lock}
        def execute(path):
            make_archive(path,partial=partial)
            return json.loads((path/"participant-pilot.json").read_text(encoding="utf-8"))
        out=root/"evidence"
        cal.calibrate(out,COMMIT,root=checkout,check=check,execute=execute)
        return out/"calibration-evidence.zip",lock

    def review(self, path, lock):
        return audit.audit(path,commit=COMMIT,lock=lock,digest=audit.digest_file(path))

    def test_complete_and_partial(self):
        for partial in (False,True):
            with self.subTest(partial=partial), TemporaryDirectory() as tmp:
                path,lock=self.evidence(Path(tmp),partial)
                result=self.review(path,lock)
                self.assertEqual(result["complete"],not partial)
                self.assertFalse(result["release_approved"])
                self.assertFalse(result["reference_selected"])
                self.assertEqual(result["runs"][0]["valid"],10 if partial else 12)
                self.assertEqual(result["repeatability_review"]["review_required"],partial)

    def rewrite(self, source, dest, transform):
        with ZipFile(source) as src, ZipFile(dest,"w",ZIP_DEFLATED) as dst:
            for name in src.namelist():
                dst.writestr(name,transform(name,src.read(name)))

    def test_reject_summary_and_raw_trial_tampering(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            path,lock=self.evidence(root)
            def summary(name,raw):
                if name=="calibration.json":
                    obj=json.loads(raw)
                    obj["metrics"][cal.KEYS[0]]["median"]*=2
                    return json.dumps(obj).encode()
                return raw
            changed=root/"summary.zip"
            self.rewrite(path,changed,summary)
            with self.assertRaisesRegex(ValueError,"stored calibration summary"):
                self.review(changed,lock)
            changed=root/"trial.zip"
            self.rewrite(path,changed,lambda n,b:b+b" " if
                         n=="run-01/core-QD01-standard/raw.json" else b)
            with self.assertRaisesRegex(ValueError,"inner and outer raw trial differs"):
                self.review(changed,lock)

    def test_reject_wrong_digest_and_member(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            path,lock=self.evidence(root)
            with self.assertRaisesRegex(ValueError,"archive digest mismatch"):
                audit.audit(path,commit=COMMIT,lock=lock,digest="0"*64)
            with ZipFile(path,"a") as z:
                z.writestr("../escape.json","{}")
            with self.assertRaisesRegex(ValueError,"member list"):
                self.review(path,lock)
