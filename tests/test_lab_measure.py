"""Synthetic guided workflow tests: no real benchmark or external network."""
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
import ssl
import unittest

from laserbench.managed_client import Client
from laserbench import ranking_store as store
from laserbench.leaderboard import inspect_bundle_bytes
from test_leaderboard import make_bundle

spec=spec_from_file_location("lab_measure",Path(__file__).resolve().parents[1]/"scripts"/"lab_measure.py")
lab=module_from_spec(spec)
spec.loader.exec_module(lab)


class LabMeasureTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.zip=self.root/"benchmark.zip"
        make_bundle(self.zip)
        self.local=inspect_bundle_bytes(self.zip.read_bytes(),"Machine")
        self.cfg={"server":"https://192.0.2.10:18443","network_name":"Example lab",
                  "measurement_commit":self.local["commit"],"lock_sha256":self.local["lock_sha256"],
                  "reference_bundle_sha256":"a"*64,"series_sha256":"b"*64}
        db=self.root/"ranking.sqlite3"
        store.initialize(db,self.zip,self.local["bundle_sha256"],"Reference")
        self.board=store.board(db)
        self.board.update(reference_bundle_sha256="a"*64,series_sha256="b"*64)
        self.client=Mock()
        self.client.board.return_value=self.board
        self.client.preview.return_value={"projection":self.local,"ticket":"ticket",
                   "reference_bundle_sha256":"a"*64,"series_sha256":"b"*64}
        self.client.confirm.return_value={"added":True}
        self.prepare=Mock(return_value=self.root)
        self.execute=Mock(return_value=self.zip)
        self.browser=Mock()

    def run_flow(self,answer="START"):
        return lab.workflow(self.cfg,self.client,self.root,alias="Machine",
                            ask=Mock(return_value=answer),prepare=self.prepare,
                            execute=self.execute,open_browser=self.browser)

    def test_cancel(self):
        self.assertEqual(self.run_flow(""),0)
        self.prepare.assert_not_called()
        self.execute.assert_not_called()
        self.client.preview.assert_not_called()
        self.client.confirm.assert_not_called()

    def test_incompatible_before_measurement(self):
        self.board["approved_commits"]=[]
        with self.assertRaises(ValueError):
            self.run_flow()
        self.prepare.assert_not_called()
        self.execute.assert_not_called()

    def test_network_lost_after_measurement(self):
        self.client.board.side_effect=[self.board,self.board,self.board,ValueError("network lost")]
        with self.assertRaises(ValueError):
            self.run_flow()
        self.execute.assert_called_once()
        self.client.preview.assert_not_called()
        self.assertTrue(self.zip.exists())

    def test_preview_mismatch_no_registration(self):
        self.client.preview.return_value["projection"]={}
        with self.assertRaises(ValueError):
            self.run_flow()
        self.client.confirm.assert_not_called()

    def test_success(self):
        self.assertEqual(self.run_flow(),0)
        self.client.preview.assert_called_once_with(self.zip.read_bytes(),"Machine")
        self.client.confirm.assert_called_once_with("ticket")
        snapshots=list(self.root.glob("ranking-*/ranking.html"))
        self.assertEqual(len(snapshots),1)
        self.browser.assert_called_once_with(snapshots[0].resolve().as_uri())
        self.assertIn("Snapshot retrieved",snapshots[0].read_text(encoding="utf-8"))
        self.assertTrue(self.zip.exists())

    def test_view_only_does_not_write_to_server(self):
        self.board["entries"][0]["alias"]="<script>alert(1)</script>"
        path=lab.show_ranking(self.cfg,self.client,self.root,open_browser=self.browser)
        html=path.read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;",html)
        self.assertNotIn("<script>",html)
        self.assertIn("Content-Security-Policy",html)
        self.assertNotIn(self.cfg["server"],html)
        self.browser.assert_called_once_with(path.resolve().as_uri())
        self.client.preview.assert_not_called()
        self.client.confirm.assert_not_called()
        self.prepare.assert_not_called()
        self.execute.assert_not_called()

    def test_display_failure_does_not_repeat_registration(self):
        self.client.board.side_effect=[self.board,self.board,self.board,self.board,ValueError("network lost")]
        self.assertEqual(self.run_flow(),0)
        self.client.confirm.assert_called_once_with("ticket")
        self.browser.assert_not_called()
        self.assertTrue(self.zip.exists())

    def test_client_rejects_source_before_request(self):
        conn=Mock()
        conn.sock.getsockname.return_value=("198.51.100.10",12345)
        with patch("laserbench.managed_client.HTTPSConnection",return_value=conn):
            client=Client(self.cfg["server"],source_networks=["192.0.2.0/24"])
            with self.assertRaises(ValueError):
                client.board()
        conn.connect.assert_called_once()
        conn.request.assert_not_called()
        conn.close.assert_called_once()
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname=False
        context.verify_mode=ssl.CERT_NONE
        with self.assertRaises(ValueError):
            Client(self.cfg["server"],context=context)


if __name__=="__main__":
    unittest.main()
