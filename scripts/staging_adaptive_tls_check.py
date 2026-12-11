"""Actual loopback TLS / Gunicorn with fresh-series synthetic archive fixtures."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import socket
import ssl
import subprocess
import sys
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tests"))
from adaptive_fixture import make_archive, COMMIT
from staging_tls_check import request, rejected
from laserbench import adaptive_store as store
from laserbench.adaptive_client import AdaptiveClient
from laserbench.comparison import require
from lab_measure import workflow, show_ranking


@contextmanager
def server(command, env, root, port, context, *, ready_host=None):
    with (root/"adaptive-server.log").open("wb") as log:
        proc = subprocess.Popen(command, cwd=ROOT, env=env, stdout=log, stderr=log)
        try:
            deadline = monotonic() + 30
            while True:
                if proc.poll() is not None or monotonic() >= deadline:
                    raise RuntimeError("adaptive TLS staging startup failed")
                try:
                    status, _, _ = request(port, context, "GET", "/v2/board",
                                           headers={"Host": ready_host} if ready_host else None)
                    require(status == 200, "adaptive board unavailable")
                    break
                except (ConnectionError, TimeoutError):
                    sleep(.1)
            yield
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


def main():
    with TemporaryDirectory(prefix="laserbench-adaptive-tls-") as d:
        root = Path(d)
        ref, lock, rp = make_archive(root/"reference")
        candidate, _, cp = make_archive(root/"candidate", partial=True, factor=2.)
        db = root/"adaptive.sqlite3"
        series = store.initialize(db, ref.read_bytes(), "Reference", commit=COMMIT,
                                  lock=lock, expected_digest=rp["archive_sha256"])
        cert, key = root/"cert.pem", root/"key.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes",
                        "-days","1","-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1",
                        "-keyout",str(key),"-out",str(cert)],check=True,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port = sock.getsockname()[1]
        host = f"127.0.0.1:{port}"
        cfg = {"server": "https://"+host, "network_name": "Synthetic loopback",
               "measurement_commit": COMMIT, "lock_sha256": lock,
               "reference_archive_sha256": rp["archive_sha256"],
               "series_sha256": series["series_sha256"]}
        env = {**os.environ, "LASERBENCH_ADAPTIVE_DB": str(db), "LASERBENCH_ADAPTIVE_HOST": host,
               "LASERBENCH_RANKING_HOST": host, "LASERBENCH_STAGING_PORT": str(port),
               "LASERBENCH_STAGING_CERT": str(cert), "LASERBENCH_STAGING_KEY": str(key)}
        env.pop("GUNICORN_CMD_ARGS",None)
        context = ssl.create_default_context(cafile=str(cert))
        command = [str(Path(sys.executable).parent/"gunicorn"),"--config",
                   str(ROOT/"deployment/gunicorn_staging.py"),
                   "laserbench.adaptive_wsgi:from_environment()"]
        client = AdaptiveClient(cfg["server"],context=context,source_networks=["127.0.0.1/32"])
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
            rejected(lambda: client.preview(ref.read_bytes(),"Other"),400,"reference reuse accepted")
            rejected(lambda: client.preview(b"not an archive","Other"),400,"bad archive accepted")
            opened = []
            # Actual launcher consent, local verification, upload, confirmation,
            # snapshot rendering. Only hardware execution/setup are fixture-injected.
            result = workflow(cfg,client,root/"workspace",alias="Candidate",
                              ask=lambda _: "START",prepare=lambda *_: root,
                              execute=lambda *_: candidate,open_browser=lambda url: opened.append(url) or True)
            require(result==0 and len(opened)==1,"guided registration or snapshot failed")
            board = client.board()
            require(board["submission_count"]==1 and board["entries"][1]["valid"]==23,
                    "partial registration failed")
            require(board["entries"][1]["archive_sha256"]==cp["archive_sha256"],"archive identity mismatch")
            require(board["entries"][1]["indices"]["memory-extended/triad"] is None,"missing metric scored")
            for path in ("/","/?metric=process%2FQD02","/machine?alias=Candidate",
                         "/compare?a=Reference&b=Candidate"):
                status,headers,body = request(port,context,"GET",path)
                require(status==200 and b"Candidate" in body and "text/html" in headers["Content-Type"],
                        "browser view failed")
            pending = client.preview(candidate.read_bytes(),"Candidate")
            require(pending["duplicate"],"duplicate not identified")
            require(not client.confirm(pending["ticket"])["added"],"duplicate inserted")
            rejected(lambda: client.confirm(pending["ticket"]),400,"replayed ticket accepted")
            stale = client.preview(candidate.read_bytes(),"Candidate")["ticket"]
        with server(command,env,root,port,context):
            rejected(lambda: client.confirm(stale),400,"ticket survived restart")
            require(client.board()["submission_count"]==1,"committed result lost on restart")
            show_ranking(cfg,client,root/"workspace",open_browser=lambda _: True)
        print("Adaptive loopback TLS integration passed (synthetic timing fixtures, not hardware scores).")


if __name__=="__main__":
    main()
