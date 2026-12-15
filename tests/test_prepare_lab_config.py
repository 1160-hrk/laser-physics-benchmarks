"""Synthetic admin configuration tests; no live server or filesystem secrets."""
from hashlib import sha256
from importlib.util import spec_from_file_location,module_from_spec
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock
import unittest

SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
sys.path.insert(0,str(SCRIPTS))
try:
    spec=spec_from_file_location("prepare_lab_config",SCRIPTS/"prepare_lab_config.py")
    admin=module_from_spec(spec)
    spec.loader.exec_module(admin)
finally:
    sys.path.pop(0)


class PrepareConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.pem=b"-----BEGIN CERTIFICATE-----\nfixture\n-----END CERTIFICATE-----\n"
        self.cert=self.root/"certificate.pem"
        self.cert.write_bytes(self.pem)
        self.output=self.root/"lab-config.json"
        self.commit="a"*40
        self.lock="b"*64
        self.client=Mock()
        self.client.board.return_value={
            "kind":"leaderboard-preview","policy_version":2,
            "reference_bundle_sha256":"c"*64,"series_sha256":"d"*64,
            "approved_commits":[self.commit],"lock_sha256":self.lock,
        }
        self.factory=Mock(return_value=self.client)
        self.lookup=Mock(return_value=self.lock)

    def prepare(self,digest=None):
        return admin.prepare("https://192.0.2.10:18443",self.cert,
            digest or sha256(self.pem).hexdigest(),"Example lab",["192.0.2.0/24"],
            "https://example.invalid/bench.git",self.commit,self.output,
            root=self.root,lock_lookup=self.lookup,client_factory=self.factory)

    def test_create_read_only(self):
        self.assertEqual(self.prepare(),self.output.resolve())
        cfg=json.loads(self.output.read_text(encoding="utf-8"))
        self.assertEqual(cfg["measurement_commit"],self.commit)
        self.assertEqual(cfg["lock_sha256"],self.lock)
        self.assertEqual(cfg["series_sha256"],"d"*64)
        self.assertEqual(cfg["reference_bundle_sha256"],"c"*64)
        self.client.board.assert_called_once_with()
        self.client.preview.assert_not_called()
        self.client.confirm.assert_not_called()
        before=self.output.read_bytes()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertEqual(self.output.read_bytes(),before)

    def test_wrong_certificate_stops_before_network(self):
        with self.assertRaises(ValueError):
            self.prepare("0"*64)
        self.factory.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_server_mismatch_never_writes(self):
        board=self.client.board.return_value
        for field,value in (("approved_commits",["e"*40]),("lock_sha256","e"*64),
                            ("series_sha256",None),("kind","other")):
            with self.subTest(field=field):
                old=board[field]
                board[field]=value
                with self.assertRaises(ValueError):
                    self.prepare()
                self.assertFalse(self.output.exists())
                board[field]=old

    def test_private_key_rejected(self):
        self.pem+=b"-----BEGIN PRIVATE KEY-----"
        self.cert.write_bytes(self.pem)
        with self.assertRaises(ValueError):
            self.prepare()
        self.factory.assert_not_called()


if __name__=="__main__":
    unittest.main()
