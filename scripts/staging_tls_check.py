"""Real TLS and Gunicorn smoke test using disposable synthetic records (Linux staging)."""
from contextlib import contextmanager
from http.client import HTTPSConnection
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic,sleep
from urllib.parse import urlencode
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from test_leaderboard import make_bundle
from laserbench import ranking_store as store, participant_store as members
from laserbench.managed_client import Client
from laserbench.comparison import require


def request(port,context,method,path,body=None,headers=None):
    conn=HTTPSConnection("127.0.0.1",port,context=context,timeout=3)
    try:
        conn.request(method,path,body=body,headers=headers or {})
        r=conn.getresponse()
        return r.status,dict(r.getheaders()),r.read()
    finally:
        conn.close()


@contextmanager
def running_server(command, env, root, port, context):
    with (root/"server.log").open("wb") as log:
        process=subprocess.Popen(command,env=env,cwd=ROOT,stdout=log,stderr=log)
        try:
            deadline=monotonic()+30
            while True:
                if process.poll() is not None or monotonic()>=deadline:
                    # Never emit server logs: restart may follow credential-bearing requests.
                    raise RuntimeError("staging server failed to start")
                try:
                    status,_,_=request(port,context,"GET","/v1/board")
                    require(status==401,"unexpected unauthenticated response")
                    break
                except (ConnectionError,TimeoutError):
                    sleep(.1)
            yield
        finally:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


def browser_login(port,context,host,credential):
    status,headers,body=request(port,context,"POST","/login",
        urlencode({"credential":credential}),
        {"Content-Type":"application/x-www-form-urlencoded","Origin":"https://"+host})
    require(status==200 and "Secure; HttpOnly; SameSite=Strict" in headers.get("Set-Cookie",""),
            "browser login failed")
    match=re.search(rb"name='csrf' value='([A-Za-z0-9_-]{43})'",body)
    require(match is not None,"logout token missing")
    return headers["Set-Cookie"].split(";")[0],match.group(1).decode("ascii")


def rejected(operation, status, message):
    try:
        operation()
    except ValueError as error:
        require(str(error)==f"server rejected operation (HTTP {status})",message)
    else:
        raise RuntimeError(message)


def main():
    with TemporaryDirectory(prefix="laserbench-tls-") as d:
        root=Path(d)
        ref,p,db=[root/n for n in ("ref.zip","candidate.zip","rank.sqlite3")]
        rh=make_bundle(ref)
        ph=make_bundle(p,2.)
        store.initialize(db,ref,rh,"Reference")
        members.enable(db)
        a,b=members.issue(db),members.issue(db)
        members.assign(db,a["participant_id"],"Candidate")
        members.assign(db,b["participant_id"],"Other")
        cert,key=root/"cert.pem",root/"key.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes",
                        "-days","1","-subj","/CN=127.0.0.1",
                        "-addext","subjectAltName=IP:127.0.0.1",
                        "-keyout",str(key),"-out",str(cert)],
                       check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
        # Reserve a candidate ephemeral port, then close it before Gunicorn binds.
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        if port<1024:
            raise RuntimeError("unexpected privileged port")
        host=f"127.0.0.1:{port}"
        env={**os.environ,"LASERBENCH_RANKING_DB":str(db),"LASERBENCH_RANKING_HOST":host,
             "LASERBENCH_STAGING_PORT":str(port),"LASERBENCH_STAGING_CERT":str(cert),
             "LASERBENCH_STAGING_KEY":str(key)}
        env.pop("GUNICORN_CMD_ARGS",None)
        context=ssl.create_default_context(cafile=str(cert))
        command=[str(Path(sys.executable).parent/"gunicorn"),"--config",
                 str(ROOT/"deployment/gunicorn_staging.py"),"laserbench.rank_wsgi:from_environment()"]
        # Capture ordinary trust before adding the disposable test certificate.
        untrusted_context=ssl.create_default_context()
        with patch.dict(os.environ,{"SSL_CERT_FILE":str(cert)}):
            ca=Client("https://"+host,a["credential"])
            cb=Client("https://"+host,b["credential"])
            with running_server(command,env,root,port,context):
                try:
                    request(port,untrusted_context,"GET","/v1/board")
                except ssl.SSLCertVerificationError:
                    pass
                else:
                    raise RuntimeError("untrusted certificate accepted")
                require(request(port,context,"GET","/v1/board",headers={"Host":"wrong.invalid"})[0]==403,
                        "wrong Host accepted")
                require(ca.aliases()=={"aliases":["Candidate"]},"TLS API identity mismatch")
                preview=ca.preview(p.read_bytes(),"Candidate")
                require(ca.board()["submission_count"]==0,"preview wrote")
                rejected(lambda: cb.confirm(preview["ticket"]),400,"cross-owner confirmation accepted")
                require(ca.confirm(preview["ticket"])["added"],"confirmation failed")
                rejected(lambda: ca.confirm(preview["ticket"]),400,"confirmation replay accepted")
                require(cb.board()["submission_count"]==1,"shared ranking missing")
                require(ca.history("Candidate")["history"][0]["bundle_sha256"]==ph,"history mismatch")
                rejected(lambda: cb.remove(ph),400,"cross-owner deletion accepted")

                cookie,csrf=browser_login(port,context,host,a["credential"])
                status,_,body=request(port,context,"GET","/",headers={"Cookie":cookie})
                require(status==200 and b"Candidate" in body,"browser board failed")
                form_headers={"Cookie":cookie,"Content-Type":"application/x-www-form-urlencoded",
                              "Origin":"https://"+host}
                require(request(port,context,"POST","/logout",urlencode({"csrf":"invalid"}),
                                form_headers)[0]==400,"invalid logout token accepted")
                require(request(port,context,"POST","/logout",urlencode({"csrf":csrf}),
                                {**form_headers,"Origin":"https://wrong.invalid"})[0]==403,
                        "cross-origin logout accepted")
                require(request(port,context,"POST","/logout",urlencode({"csrf":csrf}),
                                form_headers)[0]==200,"valid logout failed")
                require(request(port,context,"GET","/",headers={"Cookie":cookie})[0]==401,
                        "logged-out session accepted")
                cookie,_=browser_login(port,context,host,a["credential"])
                replacement,_=browser_login(port,context,host,a["credential"])
                require(request(port,context,"GET","/",headers={"Cookie":cookie})[0]==401,
                        "replaced session accepted")
                require(request(port,context,"GET","/",headers={"Cookie":replacement})[0]==200,
                        "replacement session unavailable")

                other=root/"other.zip"
                make_bundle(other,3.)
                pending=cb.preview(other.read_bytes(),"Other")
                restart_cookie,_=browser_login(port,context,host,b["credential"])
                members.revoke(db,a["participant_id"])
                require(request(port,context,"GET","/",headers={"Cookie":replacement})[0]==401,
                        "revoked browser credential accepted")
                rejected(ca.board,401,"revoked API credential accepted")

            with running_server(command,env,root,port,context):
                require(request(port,context,"GET","/",headers={"Cookie":restart_cookie})[0]==401,
                        "pre-restart browser session accepted")
                rejected(lambda: cb.confirm(pending["ticket"]),400,"pre-restart ticket accepted")
                rejected(ca.board,401,"revocation lost on restart")
                require(cb.board()["submission_count"]==1,"committed ranking lost on restart")
                require(cb.history("Other")["history"]==[],"unconfirmed preview persisted")
                require(store.history(db,"Candidate")[0]["bundle_sha256"]==ph,
                        "committed history lost on restart")
                fresh,_=browser_login(port,context,host,b["credential"])
                require(request(port,context,"GET","/",headers={"Cookie":fresh})[0]==200,
                        "browser reauthentication failed")
        print("TLS staging smoke passed: certificate, Host, authorization, replay, logout, "
              "session replacement, revocation and restart persistence. Synthetic data only.")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
