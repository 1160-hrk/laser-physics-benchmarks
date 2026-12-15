"""Short participant end-to-end loopback TLS, with synthetic kernels only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from participant_fixture import make_archive,COMMIT
from staging_adaptive_tls_check import server
from staging_tls_check import request,rejected
from laserbench import participant_ranking_store as store
from laserbench.participant_client import ParticipantClient
from laserbench.comparison import require
from lab_measure import workflow,retry_participant,show_ranking


def main():
    with TemporaryDirectory(prefix="laserbench-participant-tls-") as d:
        root=Path(d)
        ref,lock,rp=make_archive(root/"reference")
        candidate,other_lock,cp=make_archive(root/"candidate",partial=True,factor=2.)
        require(lock==other_lock,"fixture lock drift")
        db=root/"participant.sqlite3"
        series=store.initialize(db,ref.read_bytes(),"Reference",commit=COMMIT,lock=lock,
                                expected_digest=rp["archive_sha256"])
        cert,key=root/"cert.pem",root/"key.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes",
                        "-days","1","-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1,IP:192.0.2.10",
                        "-keyout",str(key),"-out",str(cert)],check=True,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        host=f"127.0.0.1:{port}"
        cfg={"ranking_kind":"participant-ranking","server":"https://"+host,
             "network_name":"Synthetic loopback","measurement_commit":COMMIT,"lock_sha256":lock,
             "reference_archive_sha256":rp["archive_sha256"],"series_sha256":series["series_sha256"]}
        env={**os.environ,"LASERBENCH_PARTICIPANT_DB":str(db),"LASERBENCH_PARTICIPANT_HOST":host,
             "LASERBENCH_RANKING_HOST":host,"LASERBENCH_STAGING_PORT":str(port),
             "LASERBENCH_STAGING_CERT":str(cert),"LASERBENCH_STAGING_KEY":str(key)}
        env.pop("GUNICORN_CMD_ARGS",None)
        context=ssl.create_default_context(cafile=str(cert))
        command=[str(Path(sys.executable).parent/"gunicorn"),"--config",
                 str(ROOT/"deployment/gunicorn_staging.py"),"laserbench.participant_wsgi:from_environment()"]
        client=ParticipantClient(cfg["server"],context=context,source_networks=["127.0.0.1/32"])
        workspace=root/"workspace"
        opened=[]
        calls=[]
        def browser(url):
            opened.append(url)
            return True
        def execute(cfg,checkout,directory):
            calls.append(directory)
            shutil.copytree(candidate.parent,directory)
            return directory/"participant.zip"
        # No service listening yet: local measurement must survive failed registration.
        answers=iter(["START","REGISTER"])
        result=workflow(cfg,client,workspace,alias="Candidate",ask=lambda _:next(answers),
                        prepare=lambda *_:root,execute=execute,open_browser=browser)
        require(result==2 and len(calls)==1 and len(opened)==1,"offline workflow failed")
        archive=calls[0]/"participant.zip"
        report=calls[0]/"participant-report.html"
        require(report.is_file() and opened[0]==report.resolve().as_uri(),
                "validated local report not opened before registration")
        require("10/12" in report.read_text(encoding="utf-8"),"local report coverage mismatch")
        require(archive.is_file() and (calls[0]/"pending.json").is_file(),"local retry evidence lost")
        require(not (calls[0]/"registered.json").exists(),"false registration receipt")
        with server(command,env,root,port,context):
            try:
                request(port,ssl.create_default_context(),"GET","/v2/board")
            except ssl.SSLCertVerificationError:
                pass
            else:
                raise RuntimeError("untrusted certificate accepted")
            require(request(port,context,"GET","/v2/board",headers={"Host":"wrong.invalid"})[0]==403,
                    "wrong Host accepted")
            require(client.board()["submission_count"]==0,"unexpected initial submissions")
            rejected(lambda:client.preview(ref.read_bytes(),"Other"),400,"reference reuse accepted")
            rejected(lambda:client.preview(b"not an archive","Other"),400,"invalid archive accepted")
            answers=iter(["1","REGISTER"])
            result=retry_participant(cfg,client,workspace,ask=lambda _:next(answers),open_browser=browser)
            require(result==0 and len(calls)==1 and len(opened)==3,"saved result registration failed")
            receipt=json.loads((calls[0]/"registered.json").read_text())
            require(receipt["archive_sha256"]==cp["archive_sha256"],"receipt mismatch")
            board=client.board()
            entry=board["entries"][1]
            require(board["submission_count"]==1 and entry["valid"]==10,"partial registration failed")
            require(entry["archive_sha256"]==cp["archive_sha256"],"archive identity mismatch")
            require(entry["groups"]["overall"]["index"] is None,"incomplete overall score")
            require(abs(entry["groups"]["core"]["index"]-500)<1e-8,"core ratio mismatch")
            for path in ("/","/?metric=native","/machine?alias=Candidate","/compare?a=Reference&b=Candidate"):
                status,headers,body=request(port,context,"GET",path)
                require(status==200 and b"Candidate" in body and "text/html" in headers["Content-Type"],
                        "participant browser view failed")
            pending=client.preview(archive.read_bytes(),"Candidate")
            require(pending["duplicate"] and not client.confirm(pending["ticket"])["added"],
                    "duplicate inserted")
            rejected(lambda:client.confirm(pending["ticket"]),400,"replayed ticket accepted")
            stale=client.preview(archive.read_bytes(),"Candidate")["ticket"]
        with server(command,env,root,port,context):
            rejected(lambda:client.confirm(stale),400,"ticket survived restart")
            require(client.board()["submission_count"]==1,"committed result lost")
            show_ranking(cfg,client,workspace,open_browser=browser)
        # The real backend remains loopback-only even when its canonical Host
        # is the external ingress address. A documentation IP is used solely
        # with curl's local connection override; no outside traffic is sent.
        external="192.0.2.10:18444"
        env.update(LASERBENCH_PARTICIPANT_HOST=external,
                   LASERBENCH_PARTICIPANT_BACKEND_PORT=str(port),
                   LASERBENCH_PARTICIPANT_CERT=str(cert),
                   LASERBENCH_PARTICIPANT_KEY=str(key))
        command=[str(Path(sys.executable).parent/"gunicorn"),"--config",
                 str(ROOT/"deployment/gunicorn_participant.py"),
                 "laserbench.participant_wsgi:from_environment()"]
        with server(command,env,root,port,context,ready_host=external):
            require(request(port,context,"GET","/v2/board")[0]==403,
                    "backend Host accepted instead of canonical Host")
            raw=subprocess.check_output(["curl","-q","--noproxy","*","--fail","--silent",
                "--show-error","--max-time","10","--cacert",str(cert),
                "--connect-to",f"192.0.2.10:18444:127.0.0.1:{port}",
                "https://"+external+"/v2/board"],timeout=15)
            board=json.loads(raw)
            require(board["series_sha256"]==series["series_sha256"]
                    and board["submission_count"]==1,"canonical ingress series mismatch")
        print("Participant loopback and canonical Host TLS integration passed (synthetic timing fixtures; not hardware scores).")


if __name__=="__main__":
    main()
