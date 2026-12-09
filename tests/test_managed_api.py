"""Loopback managed API integration tests using only synthetic data."""
from contextlib import contextmanager, redirect_stdout
from http.client import HTTPConnection
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
import json
import unittest

from laserbench import ranking_store as store, participant_store as members
from laserbench.managed_api import create_server, Pending
from laserbench.managed_client import Client, submit_interactive
from test_leaderboard import make_bundle


@contextmanager
def running(db):
    with create_server(db,0) as server:
        thread=Thread(target=server.serve_forever,kwargs={"poll_interval":0.05},daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join(timeout=5)
            if thread.is_alive():
                raise RuntimeError("API test server failed to stop")


class ManagedAPITests(unittest.TestCase):
    def test_http_and_client(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            ref,p,q,db=[root/n for n in ("ref.zip","p.zip","q.zip","rank.db")]
            h=make_bundle(ref)
            ph=make_bundle(p,2.)
            make_bundle(q,3.)
            store.initialize(db,ref,h,"Reference")
            members.enable(db)
            a,b=members.issue(db),members.issue(db)
            members.assign(db,a["participant_id"],"Desktop")
            members.assign(db,b["participant_id"],"Laptop")
            raw=p.read_bytes()
            with running(db) as port:
                base=f"http://127.0.0.1:{port}"
                ca,cb=Client(base,a["credential"]),Client(base,b["credential"])
                self.assertEqual(ca.aliases(),{"aliases":["Desktop"]})
                self.assertEqual(ca.board()["submission_count"],0)
                def req(method,path,body=None,headers=None):
                    conn=HTTPConnection("127.0.0.1",port,timeout=5)
                    try:
                        conn.request(method,path,body=body,headers=headers or {})
                        res=conn.getresponse()
                        return res.status,json.loads(res.read())
                    finally:
                        conn.close()
                self.assertEqual(req("GET","/v1/board")[0],401)
                headers={"Authorization":"Bearer "+a["credential"]}
                self.assertEqual(req("GET","/v1/board",headers={**headers,"Origin":base})[0],403)
                self.assertEqual(req("GET","/v1/board",headers={**headers,"Host":"other.invalid"})[0],403)
                self.assertEqual(req("GET","/v1/board?extra=1",headers=headers)[0],400)
                with self.assertRaises(ValueError):
                    cb.preview(raw,"Desktop")
                with self.assertRaises(ValueError):
                    cb.history("Desktop")
                with patch("builtins.input",return_value="cancel"),redirect_stdout(StringIO()),patch.object(ca,"preview") as send:
                    self.assertIsNone(submit_interactive(ca,p,"Desktop"))
                    send.assert_not_called()
                preview=ca.preview(raw,"Desktop")
                self.assertEqual(preview["projection"]["bundle_sha256"],ph)
                self.assertEqual(store.board(db)["submission_count"],0)
                with self.assertRaises(ValueError):
                    cb.confirm(preview["ticket"])
                self.assertEqual(req("POST","/v1/confirm",
                    json.dumps({"ticket":preview["ticket"],"consent":False}),
                    {**headers,"Content-Type":"application/json"})[0],400)
                self.assertEqual(store.board(db)["submission_count"],0)
                self.assertTrue(ca.confirm(preview["ticket"])["added"])
                with self.assertRaises(ValueError):
                    ca.confirm(preview["ticket"])
                with self.assertRaises(ValueError):
                    cb.remove(ph)
                self.assertEqual(len(ca.history("Desktop")["history"]),1)
                self.assertEqual(cb.board()["submission_count"],1)
                self.assertNotIn(a["credential"],json.dumps(cb.board()))
                self.assertNotIn(a["participant_id"],json.dumps(cb.board()))
                self.assertTrue(ca.remove(ph)["removed"])
                self.assertEqual(ca.board()["submission_count"],0)
                preview=ca.preview(raw,"Desktop")
                new=members.rotate(db,a["participant_id"])
                with self.assertRaises(ValueError):
                    ca.confirm(preview["ticket"])
                with self.assertRaises(ValueError):
                    Client(base,new["credential"]).confirm(preview["ticket"])
                self.assertEqual(store.board(db)["submission_count"],0)
                with self.assertRaises(ValueError):
                    Client("http://example.invalid",new["credential"])
                with self.assertRaises(ValueError):
                    Client(base+"/unexpected",new["credential"])
                with self.assertRaises(ValueError):
                    Client("https://user:password@example.invalid",new["credential"])

    def test_pending_expiry_and_replacement(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            ref,p,db=[root/n for n in ("ref.zip","p.zip","rank.db")]
            h=make_bundle(ref)
            make_bundle(p,2.)
            store.initialize(db,ref,h,"Reference")
            members.enable(db)
            a=members.issue(db)
            credential=a["credential"]
            members.assign(db,a["participant_id"],"Desktop")
            pending=Pending(db)
            raw=p.read_bytes()
            with patch("laserbench.managed_api.monotonic",return_value=0.):
                first=pending.preview(credential,raw,"Desktop")["ticket"]
                second=pending.preview(credential,raw,"Desktop")["ticket"]
                with self.assertRaises(ValueError):
                    pending.confirm(credential,first)
            with patch("laserbench.managed_api.monotonic",return_value=601.):
                with self.assertRaises(ValueError):
                    pending.confirm(credential,second)
            self.assertEqual(store.board(db)["submission_count"],0)
            self.assertEqual(len(pending.items),0)
