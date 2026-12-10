"""Synthetic fresh-series guided launcher tests, without live network."""
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
import unittest

from laserbench.adaptive_client import AdaptiveClient
from test_adaptive_store import projection

spec = spec_from_file_location("adaptive_lab_measure", Path(__file__).resolve().parents[1]/"scripts/lab_measure.py")
lab = module_from_spec(spec)
spec.loader.exec_module(lab)


class AdaptiveLauncherTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.raw = b"synthetic"
        self.archive = self.root/"adaptive.zip"
        self.archive.write_bytes(self.raw)
        self.local = projection(self.raw, 15)
        self.cfg = {"server": "https://192.0.2.10:18443", "network_name": "Test lab",
                    "reference_archive_sha256": "c"*64, "series_sha256": "d"*64,
                    "measurement_commit": self.local["commit"], "lock_sha256": self.local["lock_sha256"]}
        self.board = {"kind": "adaptive-ranking", "revision": 1,
                      "reference_archive_sha256": "c"*64, "series_sha256": "d"*64,
                      "commit": self.local["commit"], "lock_sha256": self.local["lock_sha256"],
                      "reference_alias": "Reference", "entries": []}
        self.client = Mock()
        self.client.board.return_value = self.board
        self.client.preview.return_value = {"projection": self.local, "alias": "Machine",
                    "ticket": "ticket", "series_sha256": "d"*64,
                    "comparison": {"reference_archive_sha256": "c"*64}}
        self.client.confirm.return_value = {"added": True, "alias": "Machine",
                    "archive_sha256": self.local["archive_sha256"]}
        self.prepare = Mock(return_value=self.root)
        self.execute = Mock(return_value=self.archive)

    def flow(self, answer="START"):
        with patch.object(lab, "adaptive_project", return_value=self.local), patch.object(lab, "show_ranking"):
            return lab.workflow(self.cfg,self.client,self.root,alias="Machine",
                   ask=lambda _: answer,prepare=self.prepare,execute=self.execute)

    def test_partial_success(self):
        self.assertEqual(self.flow(), 0)
        self.client.preview.assert_called_once_with(self.raw, "Machine")
        self.client.confirm.assert_called_once_with("ticket")
        self.assertTrue((self.root/"workload-guidance.html").is_file())

    def test_cancel_and_mismatch(self):
        self.assertEqual(self.flow(""), 0)
        self.prepare.assert_not_called()
        self.client.preview.assert_not_called()
        self.client.preview.return_value["projection"] = {}
        with self.assertRaises(ValueError):
            self.flow()
        self.client.confirm.assert_not_called()

    def test_zero_metrics_no_transfer(self):
        self.local["valid"] = 0
        with self.assertRaises(ValueError):
            self.flow()
        self.client.preview.assert_not_called()

    def test_measure_commands(self):
        run = Mock()
        directory = self.root/"result"
        self.assertEqual(lab.measure(self.cfg,self.root,directory,run),directory/"adaptive.zip")
        self.assertIn("adaptive-benchmark",run.call_args_list[0].args[0])
        self.assertIn("adaptive-pack",run.call_args_list[1].args[0])

    def test_v2_routes(self):
        client = AdaptiveClient("https://192.0.2.10")
        with patch.object(client,"request") as request:
            client.board()
            request.assert_called_with("GET","/v2/board")
            client.preview(self.raw,"Machine")
            request.assert_called_with("POST","/v2/preview?alias=Machine",self.raw,"application/zip")


if __name__ == "__main__":
    unittest.main()
