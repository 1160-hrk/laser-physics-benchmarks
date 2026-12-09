"""Browser session and privacy tests using the WSGI contract and synthetic results."""
from io import BytesIO,StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from unittest.mock import patch
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator
import re
import unittest

from laserbench import ranking_store as store, participant_store as members
from laserbench.rank_wsgi import create_app
from laserbench.rank_browser import COOKIE, TTL
from test_leaderboard import make_bundle


class BrowserTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        ref,p,q,self.db=[root/n for n in ("ref.zip","p.zip","q.zip","rank.db")]
        h=make_bundle(ref)
        self.first=make_bundle(p,2.)
        self.second=make_bundle(q,3.)
        store.initialize(self.db,ref,h,"Reference")
        members.enable(self.db)
        self.a,self.b=members.issue(self.db),members.issue(self.db)
        members.assign(self.db,self.a["participant_id"],"Desktop")
        members.assign(self.db,self.b["participant_id"],"Laptop")
        for file in (p,q):
            raw=file.read_bytes()
            credential=self.a["credential"]
            preview=members.preview(self.db,credential,raw,"Desktop")
            members.submit(self.db,credential,raw,"Desktop",
                expected_digest=preview["projection"]["bundle_sha256"],
                expected_reference=preview["reference_bundle_sha256"],
                expected_series=preview["series_sha256"],consent=True)
        self.app=create_app(self.db,"bench.example.invalid")
        self.origin="https://bench.example.invalid"

    def request(self,method,path,*,cookie=None,form=None,query="",**overrides):
        raw=urlencode(form).encode() if form is not None else b""
        env={}
        setup_testing_defaults(env)
        env.update({"REQUEST_METHOD":method,"PATH_INFO":path,"QUERY_STRING":query,
                    "HTTP_HOST":"bench.example.invalid","wsgi.url_scheme":"https",
                    "wsgi.multiprocess":False,"wsgi.input":BytesIO(raw),
                    "wsgi.errors":StringIO(),"CONTENT_LENGTH":str(len(raw)),
                    "CONTENT_TYPE":"application/x-www-form-urlencoded" if form is not None else ""})
        if method=="POST":
            env["HTTP_ORIGIN"]=self.origin
        if cookie:
            env["HTTP_COOKIE"]=cookie
        env.update(overrides)
        seen=[]
        def start(status,headers,exc_info=None):
            seen.append((int(status.split()[0]),dict(headers)))
            return lambda _:None
        response=validator(self.app)(env,start)
        try:
            text=b"".join(response).decode("utf-8")
        finally:
            response.close()
        status,headers=seen[0]
        self.assertEqual(int(headers["Content-Length"]),len(text.encode("utf-8")))
        self.assertEqual(headers["Cache-Control"],"no-store")
        return status,text,headers

    def login(self,account,**overrides):
        status,body,headers=self.request("POST","/login",
                    form={"credential":account["credential"]},**overrides)
        self.assertEqual(status,200)
        self.assertNotIn(account["credential"],body)
        self.assertNotIn(account["participant_id"],body)
        self.assertIn("Secure; HttpOnly; SameSite=Strict",headers["Set-Cookie"])
        self.assertIn("form-action 'self'",headers["Content-Security-Policy"])
        return headers["Set-Cookie"].split(";")[0]

    def test_login_history_and_logout(self):
        self.assertEqual(self.request("GET","/")[0],401)
        status,_,headers=self.request("GET","/login")
        self.assertEqual(status,200)
        self.assertEqual(headers["Referrer-Policy"],"same-origin")
        self.assertEqual(self.request("POST","/login",form={"credential":self.a["credential"]},
                                     HTTP_ORIGIN="null")[0],403)
        self.assertEqual(self.request("POST","/login",form={"credential":"bad"})[0],401)
        self.assertEqual(self.request("POST","/login",form={"credential":self.a["credential"]},
                                     HTTP_ORIGIN="https://other.invalid")[0],403)
        a=self.login(self.a)
        b=self.login(self.b)
        status,body,_=self.request("GET","/",cookie=a,query="metric=quantum-dynamics")
        self.assertEqual(status,200)
        self.assertIn("Desktop",body)
        self.assertIn("500.0",body)
        self.assertIn("Sign out",body)
        self.assertNotIn("Import a benchmark ZIP",body)
        self.assertNotIn(self.a["credential"],body)
        self.assertEqual(self.request("GET","/v1/board",cookie=a)[0],401)
        self.assertEqual(self.request("GET","/",cookie=a+"; "+a)[0],401)
        self.assertEqual(self.request("GET","/",cookie=a,HTTP_SEC_FETCH_SITE="cross-site")[0],403)
        self.assertEqual(self.request("GET","/",cookie=a,HTTP_HOST="other.invalid")[0],403)
        self.assertEqual(self.request("GET","/",cookie=a,**{"wsgi.url_scheme":"http"})[0],403)
        status,own,_=self.request("GET","/machine",cookie=a,query="alias=Desktop")
        self.assertEqual(status,200)
        self.assertIn(self.first,own)
        self.assertIn(self.second,own)
        status,other,_=self.request("GET","/machine",cookie=b,query="alias=Desktop")
        self.assertEqual(status,200)
        self.assertIn("Full history is available only",other)
        self.assertNotIn(self.second,other)
        self.assertEqual(self.request("GET","/machine",cookie=b,query="alias=Missing")[0],404)
        csrf=re.search("name='csrf' value='([^']+)'",own).group(1)
        self.assertEqual(self.request("GET","/logout",cookie=a)[0],405)
        self.assertEqual(self.request("POST","/logout",cookie=a,form={"csrf":"bad"})[0],400)
        self.assertEqual(self.request("POST","/logout",cookie=a,form={"csrf":csrf},
                                     HTTP_ORIGIN="https://other.invalid")[0],403)
        status,_,headers=self.request("POST","/logout",cookie=a,form={"csrf":csrf})
        self.assertEqual(status,200)
        self.assertIn("Max-Age=0",headers["Set-Cookie"])
        self.assertEqual(self.request("GET","/",cookie=a)[0],401)
        self.assertEqual(self.request("GET","/",cookie=b)[0],200)
        self.assertEqual(store.board(self.db)["submission_count"],2)

    def test_rotation_revocation_expiry_and_replacement(self):
        a=self.login(self.a)
        replacement=self.login(self.a)
        self.assertNotEqual(a,replacement)
        self.assertEqual(self.request("GET","/",cookie=a)[0],401)
        rotated=members.rotate(self.db,self.a["participant_id"])
        self.assertEqual(self.request("GET","/",cookie=replacement)[0],401)
        newer=self.login(rotated)
        members.revoke(self.db,self.a["participant_id"])
        self.assertEqual(self.request("GET","/",cookie=newer)[0],401)
        with patch("laserbench.rank_browser.monotonic",return_value=100.):
            b=self.login(self.b)
            self.assertEqual(self.request("GET","/",cookie=b)[0],200)
        with patch("laserbench.rank_browser.monotonic",return_value=100.+TTL):
            self.assertEqual(self.request("GET","/",cookie=b)[0],401)
        self.assertEqual(len(self.app.browser.sessions),0)
