"""Journal export, independent replay and rejection of contradictory evidence."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from laserbench.parallel import run_parallel
from laserbench.registry import get_case
from laserbench.process_evidence import metric
from adaptive_fixture import make_archive


class ProcessEvidenceTests(unittest.TestCase):
    def test_real_fixed_worker(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"trial.json"
            raw=run_parallel("endurance",get_case("QD02","quick"),["1"],.01,60,path,
                             engine="warm",evidence=True)
            row=raw["configurations"][0]
            rate,n,reason=metric(raw,row)
            self.assertIsNone(reason,row)
            self.assertEqual(n,1)
            self.assertGreater(rate,0)
            self.assertEqual(row["job_evidence"]["state"],"complete")
            self.assertTrue(path.with_suffix(".json.sqlite3").is_file())
            self.assertEqual(json.loads(path.read_text()),raw)

    def test_replay_checks_counts_and_timing(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"fixture"
            make_archive(root)
            path=root/"process"/"screen-2-1.json"
            raw=json.loads(path.read_text())
            row=raw["configurations"][0]
            self.assertIsNotNone(metric(raw,row)[0])
            batches=row["job_evidence"]["batches"]
            first=batches[0]["jobs"][0]
            first[0]=first[1]*2
            self.assertIsNone(metric(raw,row)[0])
            first[0]=.1
            batches.pop()
            self.assertIsNone(metric(raw,row)[0])
