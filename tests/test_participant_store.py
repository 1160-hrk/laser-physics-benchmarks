"""Managed ownership and credential tests; all records are synthetic."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO
import json

from laserbench import ranking_store as store, participant_store as members
from laserbench.local_web import create_server
from laserbench.cli import main
from test_leaderboard import make_bundle


def submit(db,credential,raw,alias,p,consent=True):
    return members.submit(db,credential,raw,alias,
        expected_digest=p["projection"]["bundle_sha256"],
        expected_reference=p["reference_bundle_sha256"],
        expected_series=p["series_sha256"],consent=consent)


class ParticipantTests(unittest.TestCase):
    def test_ownership_credentials_and_bypass(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref,p,q,db=[root/n for n in ("ref.zip","p.zip","q.zip","rank.db")]
            h=make_bundle(ref)
            ph=make_bundle(p,2.)
            qh=make_bundle(q,3.)
            raw=p.read_bytes()
            other=q.read_bytes()
            store.initialize(db,ref,h,"Reference")
            members.enable(db)
            a,b=members.issue(db),members.issue(db)
            ta,tb=a["credential"],b["credential"]
            self.assertTrue(members.assign(db,a["participant_id"],"Desktop")["assigned"])
            self.assertFalse(members.assign(db,a["participant_id"],"Desktop")["assigned"])
            members.assign(db,b["participant_id"],"Laptop")
            self.assertEqual(members.aliases(db,ta),["Desktop"])
            self.assertEqual(members.aliases(db,tb),["Laptop"])
            for alias in ("Desktop","desktop","Reference"):
                with self.assertRaises(ValueError):
                    members.assign(db,b["participant_id"],alias)
            with self.assertRaises(ValueError):
                members.preview(db,tb,raw,"Desktop")
            with self.assertRaises(ValueError):
                members.preview(db,"bad",raw,"Desktop")
            with self.assertRaises(ValueError):
                store.preview_bytes(db,raw,"Desktop")
            with self.assertRaises(ValueError):
                store.add(db,p,"Desktop")
            with self.assertRaises(ValueError):
                create_server(db,0,allow_import=True)
            preview=members.preview(db,ta,raw,"Desktop")
            self.assertEqual(store.board(db)["submission_count"],0)
            with self.assertRaises(ValueError):
                submit(db,ta,raw,"Desktop",preview,False)
            with self.assertRaises(ValueError):
                submit(db,ta,other,"Desktop",preview)
            with self.assertRaises(ValueError):
                submit(db,tb,raw,"Desktop",preview)
            self.assertTrue(submit(db,ta,raw,"Desktop",preview)["added"])
            self.assertFalse(submit(db,ta,raw,"Desktop",preview)["added"])
            self.assertEqual(len(members.history(db,ta,"Desktop")),1)
            with self.assertRaises(ValueError):
                members.history(db,tb,"Desktop")
            with self.assertRaises(ValueError):
                members.remove(db,tb,ph)
            with self.assertRaises(ValueError):
                store.remove(db,ph)
            with self.assertRaises(ValueError):
                members.preview(db,tb,raw,"Laptop")
            bp=members.preview(db,tb,other,"Laptop")
            self.assertTrue(submit(db,tb,other,"Laptop",bp)["added"])
            self.assertEqual(store.board(db)["submission_count"],2)
            rotated=members.rotate(db,a["participant_id"])["credential"]
            with self.assertRaises(ValueError):
                members.remove(db,ta,ph)
            self.assertTrue(members.remove(db,rotated,ph)["removed"])
            members.revoke(db,b["participant_id"])
            with self.assertRaises(ValueError):
                submit(db,tb,other,"Laptop",bp)
            with self.assertRaises(ValueError):
                members.rotate(db,b["participant_id"])
            self.assertTrue(members.admin_remove(db,qh)["removed"])
            self.assertEqual(store.board(db)["submission_count"],0)
            self.assertNotIn(ta.encode(),db.read_bytes())
            self.assertNotIn(tb.encode(),db.read_bytes())
            self.assertNotIn(rotated.encode(),db.read_bytes())
            for result in (store.board(db),members.accounts(db)):
                self.assertNotIn("credential",json.dumps(result))
                self.assertNotIn(ta,json.dumps(result))
            self.assertNotIn(a["participant_id"],json.dumps(store.board(db)))

    def test_conversion_requires_empty_store_and_cli(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref,p,db=[root/n for n in ("ref.zip","p.zip","rank.db")]
            h=make_bundle(ref)
            ph=make_bundle(p,2.)
            store.initialize(db,ref,h,"Reference")
            store.add(db,p,"Desktop")
            with self.assertRaises(ValueError):
                members.enable(db)
            store.remove(db,ph)
            base=["rank-admin","--db",str(db)]
            with redirect_stdout(StringIO()):
                self.assertEqual(main(base+["enable"]),0)
            with self.assertRaises(ValueError):
                members.enable(db)
            out=StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(base+["issue"]),0)
            a=json.loads(out.getvalue())
            with redirect_stdout(StringIO()):
                self.assertEqual(main(base+["assign",a["participant_id"],"--alias","Desktop"]),0)
            member=["rank-member","--db",str(db)]
            out=StringIO()
            with patch("getpass.getpass",return_value=a["credential"]),redirect_stdout(out):
                self.assertEqual(main(member+["aliases"]),0)
            self.assertEqual(json.loads(out.getvalue()),["Desktop"])
            with patch("getpass.getpass",return_value=a["credential"]),patch("builtins.input",return_value="cancel"),redirect_stdout(StringIO()):
                self.assertEqual(main(member+["submit",str(p),"--alias","Desktop"]),1)
            self.assertEqual(store.board(db)["submission_count"],0)
            with patch("getpass.getpass",return_value=a["credential"]),patch("builtins.input",return_value="REGISTER"),redirect_stdout(StringIO()):
                self.assertEqual(main(member+["submit",str(p),"--alias","Desktop"]),0)
            self.assertEqual(store.board(db)["submission_count"],1)

    def test_revocation_between_validation_and_transaction(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref,p,db=[root/n for n in ("ref.zip","p.zip","rank.db")]
            h=make_bundle(ref)
            make_bundle(p,2.)
            store.initialize(db,ref,h,"Reference")
            members.enable(db)
            a=members.issue(db)
            members.assign(db,a["participant_id"],"Desktop")
            raw=p.read_bytes()
            preview=members.preview(db,a["credential"],raw,"Desktop")
            original=members.inspect_bundle_bytes
            def revoke_during_validation(*args):
                item=original(*args)
                members.revoke(db,a["participant_id"])
                return item
            with patch.object(members,"inspect_bundle_bytes",side_effect=revoke_during_validation):
                with self.assertRaises(ValueError):
                    submit(db,a["credential"],raw,"Desktop",preview)
            self.assertEqual(store.board(db)["submission_count"],0)
