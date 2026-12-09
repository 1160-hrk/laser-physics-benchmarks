"""Real Chromium form/cookie checks against disposable loopback TLS staging."""
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import sync_playwright, Error

from staging_tls_check import ROOT, running_server, make_bundle
from laserbench import ranking_store as store, participant_store as members
from laserbench.managed_client import Client
from laserbench.comparison import require

COOKIE="__Host-laserbench"


def run_quiet(command):
    subprocess.run(command,check=True,stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL,timeout=30)


def navigate(page,url,status):
    response=page.goto(url,wait_until="load")
    require(response is not None and response.status==status,"unexpected navigation status")
    return response


def click(page,locator,status):
    with page.expect_navigation(wait_until="load") as event:
        locator.click()
    response=event.value
    if response is None or response.status!=status:
        # Report only numeric status and a coarse Origin class, never form data.
        received=response.status if response is not None else 0
        origin=response.request.header_value("origin") if response is not None else None
        origin_class="missing" if origin is None else "null" if origin=="null" else "present"
        print(f"Navigation status: expected={status} received={received} origin={origin_class}",file=sys.stderr)
        raise RuntimeError("unexpected form/link status")
    return response


def login(page,origin,credential):
    navigate(page,origin+"/login",200)
    page.locator("input[name=credential]").fill(credential)
    click(page,page.get_by_role("button",name="Sign in",exact=True),200)
    require(page.get_by_role("heading",name="Signed in",exact=True).count()==1,"sign-in heading absent")
    require(credential not in page.content(),"credential echoed")
    click(page,page.get_by_role("link",name="View rankings",exact=True),200)


def check_cookie(context,page):
    cookies=[c for c in context.cookies() if c["name"]==COOKIE]
    require(len(cookies)==1,"session cookie absent")
    c=cookies[0]
    require(c["secure"] and c["httpOnly"] and c["sameSite"]=="Strict"
            and c["domain"]=="127.0.0.1" and c["path"]=="/" and c["expires"]>0,
            "session cookie attributes incorrect")
    require(COOKIE not in page.evaluate("document.cookie"),"cookie readable by script")


def main():
    stage="setup"
    try:
        with TemporaryDirectory(prefix="laserbench-browser-") as d:
            root=Path(d)
            ref,first,second,db=[root/n for n in ("ref.zip","first.zip","second.zip","rank.sqlite3")]
            rh=make_bundle(ref)
            ah=make_bundle(first,2.)
            bh=make_bundle(second,3.)
            store.initialize(db,ref,rh,"Reference")
            members.enable(db)
            a,b=members.issue(db),members.issue(db)
            members.assign(db,a["participant_id"],"Candidate")
            members.assign(db,b["participant_id"],"Other")
            cert,key=root/"cert.pem",root/"key.pem"
            run_quiet(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                       "-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1",
                       "-keyout",str(key),"-out",str(cert)])
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port=sock.getsockname()[1]
            host=f"127.0.0.1:{port}"
            origin="https://"+host
            env={**os.environ,"LASERBENCH_RANKING_DB":str(db),"LASERBENCH_RANKING_HOST":host,
                 "LASERBENCH_STAGING_PORT":str(port),"LASERBENCH_STAGING_CERT":str(cert),
                 "LASERBENCH_STAGING_KEY":str(key)}
            env.pop("GUNICORN_CMD_ARGS",None)
            context=ssl.create_default_context(cafile=str(cert))
            command=[str(Path(sys.executable).parent/"gunicorn"),"--config",
                     str(ROOT/"deployment/gunicorn_staging.py"),"laserbench.rank_wsgi:from_environment()"]
            home=root/"browser-home"
            # Chromium M146+ default NSS Shared DB location.
            nss=home/".local"/"share"/"pki"/"nssdb"
            nss.mkdir(parents=True)
            run_quiet(["certutil","-N","--empty-password","-d","sql:"+str(nss)])
            browser_env={**os.environ,"HOME":str(home),"XDG_CONFIG_HOME":str(home/".config"),
                         "XDG_DATA_HOME":str(home/".local"/"share"),
                         "XDG_CACHE_HOME":str(home/".cache")}
            with sync_playwright() as pw:
                with running_server(command,env,root,port,context):
                    stage="untrusted certificate"
                    browser=pw.chromium.launch(channel="chromium",env=browser_env)
                    try:
                        page=browser.new_page(ignore_https_errors=False)
                        try:
                            page.goto(origin+"/login",timeout=10000)
                        except Error as exc:
                            require("ERR_CERT_AUTHORITY_INVALID" in str(exc),"unexpected TLS failure")
                        else:
                            raise RuntimeError("untrusted certificate accepted")
                    finally:
                        browser.close()
                    stage="isolated certificate trust"
                    run_quiet(["certutil","-A","-d","sql:"+str(nss),"-t","P,,",
                               "-n","Disposable staging peer","-i",str(cert)])
                    browser=pw.chromium.launch(channel="chromium",env=browser_env)
                    try:
                        ca=browser.new_context(ignore_https_errors=False)
                        cb=browser.new_context(ignore_https_errors=False)
                        pa,pb=ca.new_page(),cb.new_page()
                        for p in (pa,pb):
                            p.set_default_timeout(10000)
                        stage="synthetic API registration"
                        with patch.dict(os.environ,{"SSL_CERT_FILE":str(cert)}):
                            for account,alias,archive in ((a,"Candidate",first),(b,"Other",second)):
                                client=Client(origin,account["credential"])
                                ticket=client.preview(archive.read_bytes(),alias)["ticket"]
                                require(client.confirm(ticket)["added"],"synthetic registration failed")
                        stage="unauthenticated and failed login"
                        response=navigate(pa,origin+"/",401)
                        require(response.headers.get("cache-control")=="no-store","missing cache control")
                        require(response.headers.get("referrer-policy")=="same-origin","native form referrer policy mismatch")
                        stage="failed native login form"
                        pa.locator("input[name=credential]").fill("x"*43)
                        click(pa,pa.get_by_role("button",name="Sign in",exact=True),401)
                        require(pa.get_by_role("alert").inner_text()=="Sign-in failed","failed login alert missing")
                        stage="real forms and cookies"
                        login(pa,origin,a["credential"])
                        login(pb,origin,b["credential"])
                        check_cookie(ca,pa)
                        check_cookie(cb,pb)
                        require(pa.get_by_role("heading",name="Machine rankings").count()==1,"ranking absent")
                        require(pa.locator("tbody tr").count()==3,"ranking row count mismatch")
                        click(pa,pa.get_by_role("link",name="Auto throughput",exact=True),200)
                        require(pa.get_by_role("heading",name="Auto throughput",exact=True).count()==1,"metric absent")
                        stage="owner history isolation"
                        click(pa,pa.get_by_role("link",name="Candidate",exact=True),200)
                        require(ah in pa.content() and bh not in pa.content(),"owner history mismatch")
                        navigate(pa,origin+"/machine?alias=Other",200)
                        require(bh not in pa.content() and "Full history is available only" in pa.content(),
                                "foreign history exposed")
                        navigate(pb,origin+"/machine?alias=Other",200)
                        require(bh in pb.content(),"second owner history absent")
                        stage="browser cookie cannot authorize API"
                        response=pa.goto(origin+"/v1/board",wait_until="load")
                        require(response is not None and response.status in (401,403),"cookie authorized API")
                        stage="cross-origin form"
                        foreign=browser.new_page(ignore_https_errors=False)
                        foreign.set_content("<form method='post' action='"+origin+"/login'>"
                                            "<input name='credential' value='invalid'>"
                                            "<button>Submit</button></form>")
                        click(foreign,foreign.get_by_role("button",name="Submit"),403)
                        foreign.close()
                        stage="logout"
                        navigate(pa,origin+"/",200)
                        click(pa,pa.get_by_role("button",name="Sign out",exact=True),200)
                        require(pa.get_by_role("alert").inner_text()=="Signed out","logout alert absent")
                        require(not any(c["name"]==COOKIE for c in ca.cookies()),"cookie not cleared")
                        navigate(pa,origin+"/",401)
                        stage="credential rotation and revocation"
                        login(pa,origin,a["credential"])
                        rotated=members.rotate(db,a["participant_id"])
                        navigate(pa,origin+"/",401)
                        login(pa,origin,rotated["credential"])
                        members.revoke(db,b["participant_id"])
                        navigate(pb,origin+"/",401)
                        stage="restart"
                        # Keep A's real browser context/cookie for the restarted service.
                    except BaseException:
                        browser.close()
                        raise
                try:
                    with running_server(command,env,root,port,context):
                        navigate(pa,origin+"/",401)
                        login(pa,origin,rotated["credential"])
                        require(pa.locator("tbody tr").count()==3,"committed rankings lost after restart")
                        navigate(pa,origin+"/machine?alias=Candidate",200)
                        require(ah in pa.content(),"committed history lost after restart")
                finally:
                    browser.close()
        print("Chromium TLS, form, cookie, ranking, ownership, logout, rotation, revocation and restart checks passed.")
        return 0
    except Exception:
        # Playwright errors can include form inputs and locator call logs.
        # Never print them, browser traces, screenshots, cookies or credentials.
        print("Browser staging failed at: "+stage,file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
