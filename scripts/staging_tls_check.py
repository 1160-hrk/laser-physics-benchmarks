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
def running_server(command, env, root, port, context, expected_status=401, probe=None):
    with (root/"server.log").open("wb") as log:
        process=subprocess.Popen(command,env=env,cwd=ROOT,stdout=log,stderr=log)
        try:
            deadline=monotonic()+30
            while True:
                if process.poll() is not None or monotonic()>=deadline:
                    # Never emit server logs: restart may follow credential-bearing requests.
                    raise RuntimeError("staging server failed to start")
                try:
                    status,_,_=probe() if probe else request(port,context,"GET","/v1/board")
                    require(status==expected_status,"unexpected unauthenticated response")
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



def transport_bounds(port,context,host,credential):
    """Bounded local negative checks; a fresh connection for each request."""
    from http.client import HTTPConnection, RemoteDisconnected
    from laserbench.leaderboard import MAX_ZIP
    from laserbench.rank_wsgi import MAX_REQUESTS

    # Plaintext is sent without any credential. Either a transport rejection
    # or an explicit client error is acceptable, never successful service.
    conn=HTTPConnection("127.0.0.1",port,timeout=3)
    try:
        conn.request("GET","/v1/board")
        response=conn.getresponse()
        require(400<=response.status<500,"plaintext request not rejected")
    except (ConnectionResetError,BrokenPipeError,RemoteDisconnected):
        pass
    finally:
        conn.close()

    auth={"Authorization":"Bearer "+credential}
    checks=[
        ("oversized request target","GET","/v1/board?"+"a"*2100,None,auth,(400,414)),
        ("oversized header","GET","/v1/board",None,{**auth,"X-Staging-Padding":"a"*4200},(400,431)),
        ("unexpected GET body","GET","/v1/board",b"x",auth,(400,)),
        ("invalid upload media type","POST","/v1/preview?alias=Other",b"x",
            {**auth,"Content-Type":"text/plain"},(400,)),
        ("oversized upload declaration","POST","/v1/preview?alias=Other",b"",
            {**auth,"Content-Type":"application/zip","Content-Length":str(MAX_ZIP+1)},(400,413)),
        ("invalid confirmation","POST","/v1/confirm",b"{}",
            {**auth,"Content-Type":"application/json"},(400,)),
    ]
    for label,method,path,body,headers,expected in checks:
        status,_,_=request(port,context,method,path,body,headers)
        require(status in expected,label+" not rejected")
        require(request(port,context,"GET","/v1/aliases",headers=auth)[0]==200,
                "valid request failed after rejected "+label)

    # Bounded requests to this disposable loopback instance only. Verify
    # the actual HTTP response and that rejection also applies to a valid
    # credential. Reset the test instance, not the policy, afterwards.
    for _ in range(MAX_REQUESTS+1):
        status,headers,_=request(port,context,"GET","/v1/board")
        if status==429:
            require(headers.get("Retry-After")=="60","missing rate limit retry hint")
            break
        require(status==401,"unexpected admission response")
    else:
        raise RuntimeError("rate limit not observed")
    require(request(port,context,"GET","/v1/aliases",headers=auth)[0]==429,
            "authenticated request bypassed rate limit")
    print("TLS transport bounds passed: plaintext, request target, header, body, content type and admission.")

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
                        "-addext","subjectAltName=IP:127.0.0.1,IP:192.0.2.10",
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
        env["LASERBENCH_RANKING_MODE"]="managed"
        env.pop("LASERBENCH_RANKING_PILOT_HOST",None)
        env.pop("LASERBENCH_RANKING_DNS_HOST",None)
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
                transport_bounds(port,context,host,b["credential"])
                require(store.board(db)["submission_count"]==1,
                        "rejected requests modified committed data")

            with running_server(command,env,root,port,context):
                require(cb.aliases()=={"aliases":["Other"]},"service did not recover after restart")
                require(cb.board()["submission_count"]==1,"committed state lost after admission test")

            # Toggle modes without migrating or replacing the populated database.
            open_env={**env,"LASERBENCH_RANKING_MODE":"open-lab"}
            anonymous=Client("https://"+host)
            with running_server(command,open_env,root,port,context,expected_status=200):
                status,headers,body=request(port,context,"GET","/")
                require(status==200 and b"Candidate" in body and b"Open lab preview" in body
                        and "Set-Cookie" not in headers,"anonymous browser failed")
                require(request(port,context,"GET","/machine?alias=Candidate")[0]==200,
                        "anonymous detail failed")
                require(anonymous.board()["submission_count"]==1,"existing registration lost")
                guarded=Client("https://"+host,context=context,source_networks=["127.0.0.1/32"])
                require(guarded.board()["submission_count"]==1,"allowed source rejected")
                try:
                    Client("https://"+host,context=context,
                           source_networks=["192.0.2.0/24"]).board()
                except ValueError as exc:
                    require("authorized lab network" in str(exc),"unexpected source rejection")
                else:
                    raise RuntimeError("disallowed source accepted")

                require(request(port,context,"GET","/v1/board",headers={"Host":"wrong.invalid"})[0]==403,
                        "wrong Host accepted in open mode")
                require(request(port,context,"POST","/v1/preview?alias=NewMachine",b"x",
                    {"Origin":"https://"+host,"Content-Type":"application/zip"})[0]==403,
                    "browser-origin mutation accepted")
                rejected(lambda: anonymous.preview(other.read_bytes(),"Reference"),400,
                         "reserved reference alias accepted")
                preview=anonymous.preview(other.read_bytes(),"NewMachine")
                require(anonymous.board()["submission_count"]==1,"anonymous preview wrote")
                require(anonymous.confirm(preview["ticket"])["added"],"anonymous registration failed")
                rejected(lambda: anonymous.confirm(preview["ticket"]),400,"ticket replay accepted")
                preview=anonymous.preview(other.read_bytes(),"NewMachine")
                require(preview["duplicate"] and not anonymous.confirm(preview["ticket"])["added"],
                        "duplicate registration")
                rejected(lambda: anonymous.remove(ph),404,"anonymous removal accepted")
                rejected(lambda: cb.remove(ph),404,"credential enabled remote removal in open mode")
                require(anonymous.board()["submission_count"]==2,"open ranking count mismatch")
                require(anonymous.history("NewMachine")["history"],"anonymous history missing")
                from laserbench import rank_backup
                require(rank_backup.verify(db)["submissions"]==2,"open database verification failed")

            with running_server(command,env,root,port,context):
                require(cb.board()["submission_count"]==2,"mode switch lost measurements")
                rejected(anonymous.board,401,"managed mode no longer requires authentication")
                require(cb.aliases()=={"aliases":["Other"]},"existing ownership changed")
                members.admin_remove(db,ph)
                require(cb.board()["submission_count"]==1,"local administrator removal failed")
            # Exercise the actual external URL's Host and IP identity, without
            # binding or connecting to any external network.
            pilot="192.0.2.10:18443"
            pilot_env={**open_env,"LASERBENCH_RANKING_PILOT_HOST":pilot}
            with running_server(command,pilot_env,root,port,context,expected_status=200):
                def pilot_request(path,headers=None,address="192.0.2.10"):
                    conn=HTTPSConnection(address,18443,context=context,timeout=3)
                    conn._create_connection=lambda address,timeout,source_address: socket.create_connection(
                        ("127.0.0.1",port),timeout,source_address)
                    try:
                        conn.request("GET",path,headers=headers or {})
                        response=conn.getresponse()
                        return response.status,response.read()
                    finally:
                        conn.close()
                status,body=pilot_request("/")
                require(status==200 and b"NewMachine" in body,"pilot browser failed")
                require(pilot_request("/machine?alias=NewMachine")[0]==200,"pilot detail failed")
                require(pilot_request("/v1/board")[0]==200,"pilot API failed")
                require(pilot_request("/",{"Origin":"https://"+host})[0]==403,"cross-origin pilot accepted")
                require(pilot_request("/",{"Origin":"https://"+pilot})[0]==200,"same-origin pilot rejected")
                require(pilot_request("/",{"Host":"unknown.invalid"})[0]==403,"unknown authority accepted")
                require(request(port,context,"GET","/")[0]==200,"loopback browser lost")
                try:
                    pilot_request("/",address="192.0.2.11")
                except ssl.SSLCertVerificationError:
                    pass
                else:
                    raise RuntimeError("incorrect pilot certificate identity accepted")
            print("Pilot authority TLS smoke passed: exact external IP identity, loopback preservation, origin isolation.")
            # DNS-only leaf: never require a public certificate to cover localhost.
            dns="bench.example.invalid"
            dc,dk=root/"dns-cert.pem",root/"dns-key.pem"
            subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                            "-subj","/CN="+dns,"-addext","subjectAltName=DNS:"+dns,
                            "-keyout",str(dk),"-out",str(dc)],
                           check=True,capture_output=True,timeout=30)
            dns_env={**open_env,"LASERBENCH_RANKING_DNS_HOST":dns,
                     "LASERBENCH_STAGING_CERT":str(dc),"LASERBENCH_STAGING_KEY":str(dk)}
            dns_context=ssl.create_default_context(cafile=str(dc))
            dns_context.hostname_checks_common_name=False
            def dns_request(path="/v1/board",headers=None,address=dns,ctx=dns_context):
                conn=HTTPSConnection(address,context=ctx,timeout=3)
                conn._create_connection=lambda address,timeout,source_address: socket.create_connection(
                    ("127.0.0.1",port),timeout,source_address)
                try:
                    conn.request("GET",path,headers=headers or {})
                    response=conn.getresponse()
                    return response.status,dict(response.getheaders()),response.read()
                finally:
                    conn.close()
            with running_server(command,dns_env,root,port,dns_context,expected_status=200,probe=dns_request):
                require(dns_request("/")[0]==200,"DNS browser failed")
                require(dns_request("/",{"Origin":"https://"+dns})[0]==200,"DNS origin rejected")
                require(dns_request("/",{"Host":host})[0]==403,"old authority accepted in DNS mode")
                require(dns_request("/",{"Origin":"https://"+host})[0]==403,"wrong origin accepted")
                for address,ctx in (("other.example.invalid",dns_context),(dns,untrusted_context)):
                    try:
                        dns_request(address=address,ctx=ctx)
                    except ssl.SSLCertVerificationError:
                        pass
                    else:
                        raise RuntimeError("wrong DNS identity or trust accepted")
                # Simulate ordinary CA trust using a disposable trusted test leaf.
                # No DNS lookup or external network request is made.
                connect=socket.create_connection
                with patch.dict(os.environ,{"SSL_CERT_FILE":str(dc)}):
                    with patch("socket.create_connection",side_effect=lambda address,timeout,source_address:
                               connect(("127.0.0.1",port),timeout,source_address)):
                        require(Client("https://"+dns,source_networks=["127.0.0.1/32"]).board()["submission_count"]==1,
                                "default CA DNS client failed")
            print("DNS authority TLS smoke passed: DNS-only certificate, default CA client, wrong name and untrusted rejection.")


            print("Open lab TLS smoke passed: no sign-in, anonymous submission, replay, duplicate, "
                  "administrator-only deletion, verified database and managed-mode rollback.")

        print("TLS staging smoke passed: certificate, Host, authorization, replay, logout, "
              "session replacement, revocation and restart persistence. Synthetic data only.")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
