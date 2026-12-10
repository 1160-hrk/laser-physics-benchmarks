"""Archive integrity, fresh-reference coverage and search replay checks."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile, ZIP_DEFLATED

from laserbench.adaptive_validation import (
    compare_projections, inspect_archive, pack_directory, read_archive, replay_search)
from laserbench.registry import cases
from laserbench.measurement_policy import FFT_CASES, SUITE_REVISION
from laserbench.native_capacity import NATIVE_PROTOCOL
from laserbench.process_evidence import PROCESS_PROTOCOL
from adaptive_fixture import make_archive
from laserbench.release_review import PACKAGE_PINS

COMMIT = "a"*40
LOCK = "b"*64


def fixture(root):
    env = {"system": "Linux", "architecture": "x86_64", "cpu_model": "test",
           "logical_cpus": 1, "physical_cpus": 1, "ram_bytes": 2**32,
           "python": "3.12.1", "wsl": False, "packages": PACKAGE_PINS,
           "git": {"commit": COMMIT, "dirty": False}}
    core = [c for c in cases() if c.profile == "standard"
            and c.category not in ("quantum-chemistry", "infrastructure")]
    rows = []
    for c in core:
        row = {"case": c.metadata(), "status": "passed", "timeout_s": 1800,
               "requested_native_threads": 1, "requested_repeats": 3,
               "requested_fft_workers":1 if c.id in FFT_CASES else None,
               "requested_warmup": True, "times_s": [2., 2., 2.], "median_s": 2.,
               "checks": [{"passed": True, "warmup": i == 0} for i in range(4)]}
        rows.append({"result": row, "median_s": 999})  # summary is ignored
    rows[0]["result"]["status"] = "invalid"
    raw = json.dumps({"schema_version": 1, "environment": env, "cases": rows}).encode()
    (root/"core.json").write_bytes(raw)
    m = {"schema_version": 1, "kind": "adaptive-suite-candidate", "suite_revision": SUITE_REVISION,
         "scored": False, "state": "partial", "environment": env,
         "environment_after": env, "environment_unchanged": True,
         "lock_sha256": LOCK, "cpu_scope": {"search_cpu_limit": 1},
         "stages": [{"name": n} for n in ("core", "process", "native-standard",
                    "memory-standard", "native-extended", "memory-extended")],
         "plan": {"core_cases": [c.metadata() for c in core], "core_threads": 1,
                  "core_repeats": 3, "core_warmup": True,
                  "native_profiles": ["standard", "extended"], "native_protocol": NATIVE_PROTOCOL,
                  "memory_profiles": ["standard", "extended"], "process_case": "QD02/quick",
                  "process_evidence_protocol":PROCESS_PROTOCOL,
                  "core_native_timeout_s": 1800, "process_worker_timeout_s": 1800,
                  "memory_trial_timeout_s": 300},
         "files": {"core.json": sha256(raw).hexdigest()}}
    (root/"manifest.json").write_text(json.dumps(m), encoding="utf-8")
    return core


class AdaptiveValidationTests(unittest.TestCase):
    def test_partial_core_and_provenance(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            core = fixture(root)
            path = root/"bundle.zip"
            pack_directory(root, path)
            raw = path.read_bytes()
            projection = inspect_archive(raw, approved_commit=COMMIT, approved_lock=LOCK)
            self.assertEqual(projection["expected"], 25)
            self.assertEqual(projection["valid"], 15)
            self.assertIsNone(projection["metrics"]["core/"+core[0].id]["value"])
            self.assertEqual(projection["metrics"]["core/"+core[1].id]["value"], 2.)
            scores = compare_projections(projection, projection)
            self.assertEqual(scores["indices"]["core/"+core[1].id], 1000.)
            self.assertIsNone(scores["groups"]["core"]["index"])
            with self.assertRaises(ValueError):
                inspect_archive(raw, approved_commit="c"*40, approved_lock=LOCK)

    def test_archive_path_and_digest_checks(self):
        buffer = BytesIO()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as z:
            z.writestr("manifest.json", "{}")
            z.writestr("../bad.json", "{}")
        with self.assertRaises(ValueError):
            read_archive(buffer.getvalue())
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            (root/"core.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(ValueError):
                pack_directory(root, root/"bad.zip")
            self.assertFalse((root/"bad.zip").exists())

    def test_archive_rejects_inconsistent_execution(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"fixture"
            archive,lock,p=make_archive(root)
            self.assertEqual(p["valid"],25)
            manifest=json.loads((root/"manifest.json").read_text())
            def mutate(name,fn):
                path=root/name
                obj=json.loads(path.read_text())
                fn(obj)
                data=json.dumps(obj).encode()
                path.write_bytes(data)
                manifest["files"][name]=sha256(data).hexdigest()
            def core(obj):
                row=next(x["result"] for x in obj["cases"] if x["result"]["case"]["id"]=="NM01")
                row["native_threadpools"]=[{"num_threads":2}]
            mutate("core.json",core)
            for name in list(manifest["files"]):
                if name.startswith("native-standard/NM01-confirm-2-"):
                    mutate(name,lambda obj:obj.update(native_threadpools=[{"num_threads":1}]))
                if name.startswith("native-standard/NM04-confirm-2-"):
                    mutate(name,lambda obj:obj.update(requested_fft_workers=1))
            (root/"manifest.json").write_text(json.dumps(manifest),encoding="utf-8")
            out=root/"mutated.zip"
            pack_directory(root,out)
            result=inspect_archive(out.read_bytes(),approved_commit=COMMIT,approved_lock=lock)
            self.assertEqual(result["metrics"]["core/NM01"]["state"],"unavailable")
            self.assertEqual(result["metrics"]["native-standard/NM01"]["parallelism"],1)
            self.assertEqual(result["metrics"]["native-standard/NM04"]["parallelism"],1)
            self.assertEqual(result["valid"],24)

    def test_replay_rejects_bad_job_even_with_valid_summary(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"fixture"
            _,lock,_=make_archive(root)
            manifest=json.loads((root/"manifest.json").read_text())
            for name in list(manifest["files"]):
                if name.startswith("process/confirm-2-"):
                    path=root/name
                    obj=json.loads(path.read_text())
                    obj["configurations"][0]["job_evidence"]["batches"][0]["jobs"][0][2]=1.
                    data=json.dumps(obj).encode()
                    path.write_bytes(data)
                    manifest["files"][name]=sha256(data).hexdigest()
            (root/"manifest.json").write_text(json.dumps(manifest),encoding="utf-8")
            out=root/"bad-job.zip"
            pack_directory(root,out)
            result=inspect_archive(out.read_bytes(),approved_commit=COMMIT,approved_lock=lock)
            self.assertEqual(result["metrics"]["process/QD02"]["parallelism"],1)
            self.assertEqual(result["valid"],25)

    def test_replay_selects_confirmed_median(self):
        calls = []
        def trial(n, phase, i):
            calls.append((n, phase, i))
            return 100 - abs(n - 8) if phase == "screen" else (20+i if n == 8 else 40+i)
        row = replay_search([1, 2, 4, 8, 16], 16, 8, trial)
        self.assertEqual(row["value"], 42)
        self.assertNotEqual(row["parallelism"], 8)
        self.assertIn((16, "screen", 1), calls)
        with self.assertRaises(ValueError):
            replay_search([1, 2, 4], 16, 8, trial)


if __name__ == "__main__":
    unittest.main()
