"""WSGI application contract tests; synthetic results, no public listener."""
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

from laserbench import ranking_store as store, participant_store as members
from laserbench.rank_wsgi import create_app, from_environment, checked_host
from laserbench.leaderboard import MAX_ZIP
from test_leaderboard import make_bundle


class WSGITests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        ref,p,self.db=[root/n for n in ("ref.zip","p.zip","rank.db")]
        h=make_bundle(ref)
        self.digest=make_bundle(p,2.)
        self.raw=p.read_bytes()
        store.initialize(self.db,ref,h,"Reference")
        members.enable(self.db)
        a,b=members.issue(self.db),members.issue(self.db)
        self.a,self.b=a["credential"],b["credential"]
        members.assign(self.db,a["participant_id"],"Desktop")
        members.assign(self.db,b["participant_id"],"Laptop")
        self.app=create_app(self.db,"bench.example.invalid")

    def request(self,method,path,credential=None,query="",body=b"",kind="",**overrides):
        environ={}
        setup_testing_defaults(environ)
        environ.update({"REQUEST_METHOD":method,"PATH_INFO":path,"QUERY_STRING":query,
                        "HTTP_HOST":"bench.example.invalid","wsgi.url_scheme":"https",
                        "wsgi.multiprocess":False,"wsgi.input":BytesIO(body),
                        "wsgi.errors":StringIO(),"CONTENT_LENGTH":str(len(body)),
                        "CONTENT_TYPE":kind})
        if credential is not None:
            environ["HTTP_AUTHORIZATION"]="Bearer "+credential
        environ.update(overrides)
        seen=[]
        def start(status,headers,exc_info=None):
            seen.append((int(status.split()[0]),dict(headers)))
            return lambda _:None
        result=validator(self.app)(environ,start)
        try:
            data=b"".join(result)
        finally:
            result.close()
        status,headers=seen[0]
        self.assertEqual(int(headers["Content-Length"]),len(data))
        self.assertEqual(headers["Cache-Control"],"no-store")
        return status,json.loads(data),headers

    def test_https_host_framing_and_authentication(self):
        status,_,headers=self.request("GET","/v1/board")
        self.assertEqual(status,401)
        self.assertEqual(headers["Referrer-Policy"],"no-referrer")
        for overrides in ({"wsgi.url_scheme":"http","HTTP_X_FORWARDED_PROTO":"https"},
                          {"HTTP_HOST":"other.invalid"},{"SCRIPT_NAME":"/prefix"},
                          {"HTTP_ORIGIN":"https://bench.example.invalid"},
                          {"HTTP_SEC_FETCH_SITE":"same-origin"}):
            self.assertEqual(self.request("GET","/v1/board",self.a,**overrides)[0],403)
        self.assertEqual(self.request("GET","/v1/board",self.a,
                                      **{"wsgi.multiprocess":True})[0],503)
        self.assertEqual(self.request("GET","/v1/board",self.a,body=b"x")[0],400)
        self.assertEqual(self.request("POST","/v1/preview",self.a,
                    query="alias=Desktop",body=self.raw,kind="application/zip",
                    HTTP_TRANSFER_ENCODING="chunked")[0],400)
        self.assertEqual(self.request("POST","/v1/preview",self.a,
                    query="alias=Desktop",kind="application/zip",
                    CONTENT_LENGTH=str(MAX_ZIP+1))[0],400)
        self.assertEqual(self.request("POST","/v1/preview",self.a,
                    query="alias=Desktop",body=b"x",kind="application/zip",CONTENT_LENGTH="2")[0],400)
        self.assertEqual(self.request("GET","/v1/aliases",self.a)[1],{"aliases":["Desktop"]})

    def test_submission_and_replay(self):
        def preview(token,alias):
            return self.request("POST","/v1/preview",token,query=urlencode({"alias":alias}),
                                body=self.raw,kind="application/zip")
        self.assertEqual(preview(self.b,"Desktop")[0],400)
        status,p,_=preview(self.a,"Desktop")
        self.assertEqual(status,200)
        self.assertEqual(p["projection"]["bundle_sha256"],self.digest)
        self.assertEqual(store.board(self.db)["submission_count"],0)
        def confirm(token,consent):
            return self.request("POST","/v1/confirm",token,
                body=json.dumps({"ticket":p["ticket"],"consent":consent}).encode(),
                kind="application/json")
        self.assertEqual(confirm(self.b,True)[0],400)
        self.assertEqual(confirm(self.a,False)[0],400)
        self.assertEqual(confirm(self.a,True)[0],200)
        self.assertEqual(confirm(self.a,True)[0],400)
        self.assertEqual(self.request("GET","/v1/board",self.b)[1]["submission_count"],1)
        self.assertEqual(self.request("DELETE","/v1/submission",self.b,
                    query="digest="+self.digest)[0],400)
        self.assertEqual(self.request("DELETE","/v1/submission",self.a,
                    query="digest="+self.digest)[0],200)

    def test_admission_and_configuration(self):
        self.app.lock.acquire()
        try:
            status,_,headers=self.request("GET","/v1/aliases",self.a)
            self.assertEqual(status,503)
            self.assertEqual(headers["Retry-After"],"1")
        finally:
            self.app.lock.release()
        with patch("laserbench.rank_wsgi.MAX_REQUESTS",2),patch("laserbench.rank_wsgi.monotonic",return_value=100.):
            self.assertEqual(self.request("GET","/v1/aliases",self.a)[0],200)
            self.assertEqual(self.request("GET","/v1/aliases")[0],401)
            status,_,headers=self.request("GET","/v1/aliases",self.a)
            self.assertEqual(status,429)
            self.assertEqual(headers["Retry-After"],"60")
        with patch("laserbench.rank_wsgi.monotonic",return_value=161.):
            self.assertEqual(self.request("GET","/v1/aliases",self.a)[0],200)
        for bad in ("*","https://example.invalid","a..b","example.invalid:0","example.invalid:65536"):
            with self.assertRaises(ValueError):
                checked_host(bad)
        with patch.dict("os.environ",{"LASERBENCH_RANKING_DB":str(self.db),
                                      "LASERBENCH_RANKING_HOST":"bench.example.invalid"}):
            self.assertEqual(from_environment().host,"bench.example.invalid")
        with patch.dict("os.environ",{"LASERBENCH_RANKING_DB":"relative.sqlite3",
                                      "LASERBENCH_RANKING_HOST":"bench.example.invalid"}):
            with self.assertRaises(ValueError):
                from_environment()
