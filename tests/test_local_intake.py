"""Local import integration with synthetic bundles, never real hardware records."""
from http.client import HTTPConnection
from pathlib import Path
import re
import tempfile
from threading import Thread
from urllib.parse import urlencode
import unittest
from unittest.mock import patch

from laserbench import ranking_store as store
from laserbench.local_web import create_server
from laserbench.local_intake import Intake, multipart
from test_leaderboard import make_bundle


def form_body(csrf,alias,raw):
    boundary="LaserBenchTestBoundary"
    items=[("csrf",csrf.encode("ascii"),""),("alias",alias.encode("ascii"),""),
           ("bundle",raw,'; filename="benchmark.zip"')]
    body=b""
    for key,value,extra in items:
        body+=(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"{extra}\r\n\r\n".encode("ascii")
               +value+b"\r\n")
    body+=f"--{boundary}--\r\n".encode("ascii")
    return f"multipart/form-data; boundary={boundary}",body


class LocalImportTests(unittest.TestCase):
    def test_preview_confirm_and_replay(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref,other,db=[root/n for n in ("ref.zip","other.zip","ranking.db")]
            h=make_bundle(ref)
            make_bundle(other,2.,lambda m,o:o["guidance.json"].update(secret="UNTRUSTED_GUIDANCE"))
            raw=other.read_bytes()
            store.initialize(db,ref,h,"Reference")
            with create_server(db,0,allow_import=True) as server:
                thread=Thread(target=server.serve_forever,kwargs={"poll_interval":0.05},daemon=True)
                thread.start()
                origin=f"http://127.0.0.1:{server.server_port}"
                def req(path,body=None,kind=None,headers=None):
                    conn=HTTPConnection("127.0.0.1",server.server_port,timeout=5)
                    try:
                        hdr={} if body is None else {"Content-Type":kind,"Origin":origin}
                        hdr.update(headers or {})
                        conn.request("GET" if body is None else "POST",path,body,headers=hdr)
                        r=conn.getresponse()
                        return r.status,r.read().decode("utf-8")
                    finally:
                        conn.close()
                try:
                    status,html=req("/import")
                    self.assertEqual(status,200)
                    csrf=re.search("name='csrf' value='([^']+)'",html).group(1)
                    kind,body=form_body(csrf,"Desktop",raw)
                    self.assertEqual(multipart(kind,body)["bundle"],raw)
                    self.assertEqual(req("/preview",body,kind,{"Origin":"https://example.invalid"})[0],403)
                    self.assertEqual(req("/preview",body,kind,{"Host":"example.invalid"})[0],403)
                    bad_kind,bad_body=form_body("bad","Desktop",raw)
                    self.assertEqual(req("/preview",bad_body,bad_kind)[0],400)
                    status,html=req("/preview",body,kind)
                    self.assertEqual(status,200,html)
                    self.assertIn("500.0",html)
                    self.assertNotIn("UNTRUSTED_GUIDANCE",html)
                    ticket=re.search("name='ticket' value='([^']+)'",html).group(1)
                    self.assertEqual(store.board(db)["submission_count"],0)
                    urlkind="application/x-www-form-urlencoded"
                    data={"csrf":csrf,"ticket":ticket,"consent":"yes"}
                    self.assertEqual(req("/confirm",urlencode({**data,"consent":"no"}),urlkind)[0],400)
                    self.assertEqual(store.board(db)["submission_count"],0)
                    self.assertEqual(req("/confirm",urlencode(data),urlkind)[0],200)
                    self.assertEqual(store.board(db)["submission_count"],1)
                    self.assertEqual(req("/confirm",urlencode(data),urlkind)[0],400)
                    self.assertEqual(store.board(db)["submission_count"],1)
                    self.assertNotIn(b"UNTRUSTED_GUIDANCE",db.read_bytes())
                finally:
                    server.shutdown()
                    thread.join(timeout=5)
                self.assertFalse(thread.is_alive())

    def test_expiry_replacement_and_transaction_recheck(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref,p,q,db=[root/n for n in ("ref.zip","p.zip","q.zip","ranking.db")]
            h=make_bundle(ref)
            make_bundle(p,2.)
            make_bundle(q,3.)
            store.initialize(db,ref,h,"Reference")
            intake=Intake(db)
            fields={"csrf":intake.csrf,"alias":"Desktop","bundle":p.read_bytes()}
            _,ticket=intake.preview(fields)
            with patch("laserbench.local_intake.monotonic",return_value=1e20):
                with self.assertRaises(ValueError):
                    intake.commit({"csrf":intake.csrf,"ticket":ticket,"consent":"yes"})
            _,old=intake.preview(fields)
            _,new=intake.preview({**fields,"bundle":q.read_bytes()})
            with self.assertRaises(ValueError):
                intake.commit({"csrf":intake.csrf,"ticket":old,"consent":"yes"})
            store.add(db,q,"Another")
            with self.assertRaises(ValueError):
                intake.commit({"csrf":intake.csrf,"ticket":new,"consent":"yes"})
            self.assertEqual(store.board(db)["submission_count"],1)

    def test_multipart_rejects_malformed_and_duplicate_fields(self):
        kind,body=form_body("token","Desktop",b"zip")
        with self.assertRaises(ValueError):
            multipart(kind,body.replace(b'name="alias"',b'name="csrf"'))
        with self.assertRaises(ValueError):
            multipart(kind,body[:-30])
        with self.assertRaises(ValueError):
            multipart("text/plain",body)
