"""Short pilot replay ignores supplied scores and rejects incompatible evidence."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from laserbench.participant_validation import pack,inspect,expected_plan,replay
from laserbench.participant_pilot import PROTOCOL,BUDGET,CORE,NATIVE,CORE_REPEATS,NATIVE_REPEATS
from laserbench.registry import get_case
from laserbench.release_review import PACKAGE_PINS
from laserbench.runner import save_json

COMMIT="a"*40
LOCK="b"*64


def fixture(root):
    root.mkdir()
    env={"system":"Linux","architecture":"x86_64","cpu_model":"test",
         "logical_cpus":2,"physical_cpus":2,"ram_bytes":2**34,"wsl":False,
         "python":"3.12.1","packages":PACKAGE_PINS,"git":{"commit":COMMIT,"dirty":False}}
    m={"kind":"participant-pilot-calibration","protocol":PROTOCOL,"scored":False,
       "state":"complete","environment":env,"environment_after":env,"environment_unchanged":True,
       "cpu_scope":{"search_cpu_limit":2},"cpu_limit":2,"lock_sha256":LOCK,
       "target_wall_s":BUDGET,"wall_s":300.,"plan":expected_plan(),"expected":12,"valid":12,
       "metrics":{"core/QD01-standard":{"value":1e-10,"state":"complete"}}}
    save_json(m,root/"participant-pilot.json")
    def serial(c,n,r):
        return {"case":c.metadata(),"status":"passed","requested_native_threads":n,
                "requested_repeats":r,"requested_warmup":True,"timeout_s":10,
                "times_s":[2./n]*r,"median_s":2./n,
                "checks":[{"passed":True,"warmup":i==0} for i in range(r+1)]}
    folder=root/"core-QD01-standard"
    folder.mkdir()
    save_json(serial(get_case("QD01","standard"),1,CORE_REPEATS),folder/"raw.json")
    folder=root/"native-NM01-quick"
    folder.mkdir()
    for n in (1,2):
        raw=serial(get_case("NM01","quick"),n,NATIVE_REPEATS)
        save_json(raw,folder/f"screen-{n}-1.json")
        for i in range(1,4):
            save_json(raw,folder/f"confirm-{n}-{i}.json")
    return m


class ParticipantValidationTests(unittest.TestCase):
    def test_replay_and_missing_confirmation(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"run"
            fixture(root)
            archive=Path(tmp)/"pilot.zip"
            pack(root,archive)
            p=inspect(archive.read_bytes(),approved_commit=COMMIT,approved_lock=LOCK)
            self.assertEqual(p["valid"],2)
            self.assertEqual(p["expected"],12)
            self.assertEqual(p["metrics"]["core/QD01-standard"]["value"],2.)
            self.assertEqual(p["metrics"]["native/NM01-quick"]["parallelism"],2)
            (root/"native-NM01-quick"/"confirm-2-3.json").unlink()
            out=Path(tmp)/"partial.zip"
            pack(root,out)
            p=inspect(out.read_bytes(),approved_commit=COMMIT,approved_lock=LOCK)
            self.assertEqual(p["valid"],1)
            self.assertIsNone(p["metrics"]["native/NM01-quick"]["value"])
            with self.assertRaises(ValueError):
                inspect(out.read_bytes(),approved_commit="c"*40,approved_lock=LOCK)

    def test_timeout_only_retry(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"run"
            fixture(root)
            folder=root/"core-QD01-standard"
            import json
            valid=json.loads((folder/"raw.json").read_text())
            save_json(valid,folder/"retry.json")
            save_json({**valid,"status":"timeout"},folder/"raw.json")
            out=Path(tmp)/"retry.zip"
            pack(root,out)
            p=inspect(out.read_bytes(),approved_commit=COMMIT,approved_lock=LOCK)
            self.assertEqual(p["metrics"]["core/QD01-standard"]["value"],2.)
            save_json({**valid,"status":"invalid"},folder/"raw.json")
            out=Path(tmp)/"invalid.zip"
            pack(root,out)
            p=inspect(out.read_bytes(),approved_commit=COMMIT,approved_lock=LOCK)
            self.assertIsNone(p["metrics"]["core/QD01-standard"]["value"])

    def test_wrong_paths_and_legacy_archive(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"run"
            fixture(root)
            archive=Path(tmp)/"pilot.zip"
            (root/"native-NM01-quick"/"screen-0-1.json").write_text("{}")
            with self.assertRaises(ValueError):
                pack(root,archive)
            self.assertFalse(archive.exists())

    def test_replay_selects_top_two(self):
        row=replay([1,4,8],lambda n,phase,i:float(n),True)
        self.assertEqual(row["finalists"],[8,4])
        self.assertEqual(row["value"],8.)
        self.assertTrue(row["search_complete"])
