"""Real TLS and Gunicorn smoke test using disposable synthetic records (Linux staging)."""
from http.client import HTTPSConnection
import os
from pathlib import Path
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
        with (root/"server.log").open("wb") as log:
            process=subprocess.Popen(command,env=env,cwd=ROOT,stdout=log,stderr=log)
            try:
                deadline=monotonic()+30
                while True:
                    if process.poll() is not None or monotonic()>=deadline:
                        # Report only startup diagnostics, before any credential-bearing request.
                        log.flush()
                        diagnostic=(root/"server.log").read_bytes()[-4096:].decode("utf-8",errors="replace")
                        raise RuntimeError("staging server failed to start: "+diagnostic)
                    try:
                        status,_,_=request(port,context,"GET","/v1/board")
                        require(status==401,"unexpected unauthenticated response")
                        break
                    except (ConnectionError,TimeoutError):
                        sleep(.1)
                try:
                    request(port,ssl.create_default_context(),"GET","/v1/board")
                except ssl.SSLCertVerificationError:
                    pass
                else:
                    raise RuntimeError("untrusted certificate accepted")
                require(request(port,context,"GET","/v1/board",headers={"Host":"wrong.invalid"})[0]==403,
                        "wrong Host accepted")
                # The real client uses the ordinary verifying SSL context, with only the disposable
                # test certificate added through the environment. Never disable verification.
                with patch.dict(os.environ,{"SSL_CERT_FILE":str(cert)}):
                    ca=Client("https://"+host,a["credential"])
                    cb=Client("https://"+host,b["credential"])
                    require(ca.aliases()=={"aliases":["Candidate"]},"TLS API identity mismatch")
                    preview=ca.preview(p.read_bytes(),"Candidate")
                    require(ca.board()["submission_count"]==0,"preview wrote")
                    require(ca.confirm(preview["ticket"])["added"],"confirmation failed")
                    require(cb.board()["submission_count"]==1,"shared ranking missing")
                    require(ca.history("Candidate")["history"][0]["bundle_sha256"]==ph,"history mismatch")
                    try:
                        cb.remove(ph)
                    except ValueError:
                        pass
                    else:
                        raise RuntimeError("cross-owner deletion accepted")
                    status,headers,body=request(port,context,"POST","/login",
                        urlencode({"credential":a["credential"]}),
                        {"Content-Type":"application/x-www-form-urlencoded","Origin":"https://"+host})
                    require(status==200 and "Secure; HttpOnly; SameSite=Strict" in headers["Set-Cookie"],
                            "browser login failed")
                    cookie=headers["Set-Cookie"].split(";")[0]
                    status,_,body=request(port,context,"GET","/",headers={"Cookie":cookie})
                    require(status==200 and b"Candidate" in body,"browser board failed")
                    members.revoke(db,a["participant_id"])
                    require(request(port,context,"GET","/",headers={"Cookie":cookie})[0]==401,
                            "revoked browser credential accepted")
                print("TLS staging smoke passed: trusted certificate, untrusted rejection, Host, "
                      "API submission, ownership, browser cookie and revocation. Synthetic data only.")
            finally:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
                # Never emit logs from credential-bearing requests.
    return 0


if __name__=="__main__":
    raise SystemExit(main())
