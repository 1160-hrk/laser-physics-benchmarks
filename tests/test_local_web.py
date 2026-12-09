"""Loopback integration tests; all data are synthetic."""
from http.client import HTTPConnection
from pathlib import Path
import tempfile
from threading import Thread
import unittest

from laserbench import ranking_store as store
from laserbench.local_web import create_server, dashboard
from test_leaderboard import make_bundle


class LocalWebTests(unittest.TestCase):
    def test_real_http_requests(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref,other,db=[root/n for n in ("ref.zip","other.zip","ranking.db")]
            h=make_bundle(ref)
            make_bundle(other,2.)
            store.initialize(db,ref,h,"Reference")
            store.add(db,other,"Desktop")
            with create_server(db,0) as server:
                thread=Thread(target=server.serve_forever,kwargs={"poll_interval":0.05},daemon=True)
                thread.start()
                def request(path,method="GET",headers=None):
                    conn=HTTPConnection("127.0.0.1",server.server_port,timeout=5)
                    try:
                        conn.request(method,path,headers=headers or {})
                        response=conn.getresponse()
                        return response.status,response.read().decode("utf-8"),dict(response.getheaders())
                    finally:
                        conn.close()
                try:
                    status,body,headers=request("/")
                    self.assertEqual(status,200)
                    self.assertIn("Reference",body)
                    self.assertIn("Desktop",body)
                    self.assertIn("500.0",body)
                    self.assertIn("no-store",headers["Cache-Control"])
                    self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])
                    self.assertEqual(request("/?metric=quantum-dynamics")[0],200)
                    status,body,_=request("/machine?alias=Desktop")
                    self.assertEqual(status,200)
                    self.assertIn("Implicit TDSE integration",body)
                    self.assertIn("Measurement history",body)
                    self.assertIn("4.00000",body)
                    self.assertEqual(request("/machine?alias=Missing")[0],404)
                    self.assertEqual(request("/?metric=bad")[0],400)
                    self.assertEqual(request("/?metric=core&metric=auto")[0],400)
                    self.assertEqual(request("/",headers={"Host":"example.invalid"})[0],403)
                    self.assertEqual(request("/",headers={"Sec-Fetch-Site":"cross-site"})[0],403)
                    self.assertEqual(request("/",method="POST")[0],405)
                    self.assertEqual(request("/unknown")[0],404)
                    self.assertEqual(store.board(db)["submission_count"],1)
                finally:
                    server.shutdown()
                    thread.join(timeout=5)
                self.assertFalse(thread.is_alive())

    def test_unavailable_auto_and_escape(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            ref,other,db=[root/n for n in ("ref.zip","other.zip","ranking.db")]
            h=make_bundle(ref)
            def cap(m,o):
                o["parallel.json"]["configurations"][-1]["uninterrupted_uncapped_valid"]=False
            make_bundle(other,2.,cap)
            store.initialize(db,ref,h,"Reference")
            store.add(db,other,"Desktop")
            board=store.board(db)
            self.assertIn("Not eligible / unavailable",dashboard(board,"auto"))
            board["entries"][1]["alias"]="<script>alert(1)</script>"
            body=dashboard(board)
            self.assertNotIn("<script>",body)
            self.assertIn("&lt;script&gt;",body)
