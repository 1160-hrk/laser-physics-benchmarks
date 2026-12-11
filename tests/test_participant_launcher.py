"""Short participant launcher: explicit consent, offline preservation, saved retry."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock,patch
import unittest
import json
import subprocess

from test_participant_ranking_store import projection,COMMIT,LOCK

spec=spec_from_file_location("participant_lab_measure",Path(__file__).resolve().parents[1]/"scripts/lab_measure.py")
lab=module_from_spec(spec)
spec.loader.exec_module(lab)


class ParticipantLauncherTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.cfg={"ranking_kind":"participant-ranking","reference_archive_sha256":"c"*64,
                  "series_sha256":"d"*64,"measurement_commit":COMMIT,"lock_sha256":LOCK,
                  "network_name":"Test"}
        self.raw=b"candidate"
        self.local=projection(self.raw,approved_commit=COMMIT,approved_lock=LOCK)
        self.client=Mock()
        self.client.board.return_value={"kind":"participant-ranking","revision":1,
                    "reference_archive_sha256":"c"*64,"series_sha256":"d"*64,
                    "commit":COMMIT,"lock_sha256":LOCK}
        self.client.preview.return_value={"projection":self.local,"alias":"Machine",
                    "ticket":"ticket","series_sha256":"d"*64,
                    "comparison":{"reference_archive_sha256":"c"*64}}
        self.client.confirm.return_value={"added":True,"alias":"Machine",
                    "archive_sha256":self.local["archive_sha256"]}
        self.prepare=Mock(return_value=self.root)
        self.browser=Mock(return_value=True)
        def execute(cfg,checkout,directory):
            directory.mkdir()
            self.archive=directory/"participant.zip"
            self.archive.write_bytes(self.raw)
            (directory/"results.html").write_text("<h1>Local</h1>")
            return self.archive
        self.execute=Mock(side_effect=execute)

    def flow(self,answers):
        with patch.object(lab,"participant_project",return_value=self.local),patch.object(lab,"show_ranking"):
            return lab.workflow(self.cfg,self.client,self.root,alias="Machine",
                          ask=lambda _:next(answers),prepare=self.prepare,execute=self.execute,
                          open_browser=self.browser)

    def test_local_only_and_retry(self):
        self.assertEqual(self.flow(iter(["START",""])),0)
        self.client.board.assert_not_called()
        self.client.preview.assert_not_called()
        self.browser.assert_called_once()
        self.assertTrue((self.archive.parent/"pending.json").is_file())
        with patch.object(lab,"participant_project",return_value=self.local),patch.object(lab,"show_ranking"):
            answers=iter(["1","REGISTER"])
            self.assertEqual(lab.retry_participant(self.cfg,self.client,self.root,
                             ask=lambda _:next(answers),open_browser=self.browser),0)
        self.execute.assert_called_once()
        self.client.confirm.assert_called_once_with("ticket")
        self.assertTrue((self.archive.parent/"registered.json").is_file())

    def test_offline_keeps_results(self):
        self.client.board.side_effect=OSError("offline")
        self.assertEqual(self.flow(iter(["START","REGISTER"])),2)
        self.assertTrue(self.archive.is_file())
        self.assertTrue((self.archive.parent/"pending.json").is_file())
        self.client.preview.assert_not_called()

    def test_measure_commands(self):
        run=Mock()
        directory=self.root/"run"
        self.assertEqual(lab.measure(self.cfg,self.root,directory,run),directory/"participant.zip")
        self.assertIn("participant-pilot",run.call_args_list[0].args[0])
        self.assertIn("participant-pack",run.call_args_list[1].args[0])

    def test_local_timing_excludes_environment_setup(self):
        with patch.object(lab,"perf_counter",side_effect=[0.,12.,15.,24.]):
            self.assertEqual(self.flow(iter(["START",""])),0)
        timing=json.loads((self.archive.parent/"launcher-timing.json").read_text())
        self.assertEqual(timing["checkout_setup_wall_s"],12.)
        self.assertEqual(timing["measurement_to_report_open_attempt_wall_s"],9.)
        self.assertTrue(timing["within_600s_target"])
        self.assertTrue(timing["includes_archive_preparation"])
        self.client.preview.assert_not_called()

    def test_failed_archive_preparation_opens_existing_report(self):
        def failed(cfg,checkout,directory):
            directory.mkdir()
            (directory/"results.html").write_text("<h1>Retained local results</h1>")
            raise subprocess.CalledProcessError(1,["participant-pack"])
        self.execute.side_effect=failed
        self.assertEqual(self.flow(iter(["START"])),2)
        self.browser.assert_called_once()
        self.client.board.assert_not_called()
        self.client.preview.assert_not_called()
        self.client.confirm.assert_not_called()
        run=next((self.root/"participant-runs").iterdir())
        self.assertTrue((run/"results.html").is_file())
        self.assertFalse((run/"registered.json").exists())
        self.assertFalse((run/"pending.json").exists())

    def test_browser_false_does_not_prevent_saved_registration(self):
        self.browser.return_value=False
        self.assertEqual(self.flow(iter(["START",""])),0)
        self.assertTrue((self.archive.parent/"pending.json").is_file())
        self.client.preview.assert_not_called()
