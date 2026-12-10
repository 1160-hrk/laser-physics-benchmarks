"""Guided lab measurement using a separate administrator-pinned checkout."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from tempfile import mkdtemp
from ipaddress import ip_address, ip_network
import json
from pathlib import Path
import re
import ssl
import subprocess
import os
import sys
from urllib.parse import urlsplit
import webbrowser

from laserbench.comparison import require
from laserbench.leaderboard import checked_alias, inspect_bundle_bytes, MAX_ZIP, render_html
from laserbench.managed_client import Client

SHA=re.compile(r"[0-9a-f]{64}")
COMMIT=re.compile(r"[0-9a-f]{40}")
FIELDS={"server","certificate","certificate_sha256","network_name","source_networks",
        "repository","measurement_commit","lock_sha256","reference_bundle_sha256","series_sha256"}


def load_config(path):
    path=Path(path).resolve()
    with path.open("rb") as stream:
        raw=stream.read(65537)
    require(len(raw)<=65536,"configuration too large")
    cfg=json.loads(raw)
    return cfg,configured_client(cfg,path.parent)


def configured_client(cfg,base):
    require(isinstance(cfg,dict) and set(cfg)==FIELDS,"invalid administrator configuration")
    for key in ("certificate_sha256","lock_sha256","reference_bundle_sha256","series_sha256"):
        require(isinstance(cfg[key],str) and SHA.fullmatch(cfg[key]),"invalid configured digest")
    require(isinstance(cfg["measurement_commit"],str) and COMMIT.fullmatch(cfg["measurement_commit"]),
            "full reviewed measurement commit required")
    require(isinstance(cfg["network_name"],str) and 0<len(cfg["network_name"])<=100
            and cfg["network_name"].isprintable(),"invalid network name")
    nets=cfg["source_networks"]
    require(isinstance(nets,list) and 0<len(nets)<=16,"authorized source networks required")
    for value in nets:
        net=ip_network(value,strict=True)
        require(net.version==4 and net.prefixlen>=16 and not net.is_loopback
                and not net.is_multicast and not net.is_unspecified,"explicit non-loopback IPv4 network required")
    url=urlsplit(cfg["server"])
    require(url.scheme=="https" and url.port and not url.username and url.password is None
            and url.path in ("","/") and not url.query and not url.fragment,"explicit HTTPS origin required")
    address=ip_address(url.hostname)
    require(address.version==4 and not address.is_loopback and not address.is_unspecified
            and not address.is_multicast,"explicit lab IPv4 server required")
    repo=urlsplit(cfg["repository"])
    require(repo.scheme=="https" and repo.hostname and not repo.username and repo.password is None
            and not repo.query and not repo.fragment and repo.path.endswith(".git"),
            "administrator-approved HTTPS Git repository required")
    certificate=Path(base)/cfg["certificate"]
    with certificate.open("rb") as stream:
        pem=stream.read(65537)
    require(0<len(pem)<=65536 and sha256(pem).hexdigest()==cfg["certificate_sha256"],
            "certificate digest mismatch")
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=pem.decode("ascii"))
    return Client(cfg["server"],context=context,source_networks=nets)


def check_board(board,cfg):
    require(board.get("kind")=="leaderboard-preview" and board.get("policy_version")==2
            and board.get("reference_bundle_sha256")==cfg["reference_bundle_sha256"]
            and board.get("series_sha256")==cfg["series_sha256"]
            and board.get("lock_sha256")==cfg["lock_sha256"]
            and cfg["measurement_commit"] in board.get("approved_commits",[]),
            "server no longer matches the administrator-approved measurement series")


def show_ranking(cfg,client,root,*,open_browser=webbrowser.open):
    """Fetch current ranking with the pinned TLS context and render it locally.

    No local listener, remote URL in the browser, or OS trust-store change.
    The timestamped snapshot is not a live dashboard.
    """
    board=client.board()
    check_board(board,cfg)
    stamp=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    body=render_html(board)
    # The existing renderer escapes all data. Add a restrictive offline CSP
    # and distinguish an on-demand snapshot from the live server.
    body=body.replace('<meta charset="utf-8">','<meta charset="utf-8">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; '
        'base-uri \'none\'; form-action \'none\'">',1)
    body=body.replace("<h1>Local leaderboard preview</h1>",
        "<h1>LaserBench ranking</h1><p>Snapshot retrieved "+stamp+
        ". To refresh, launch View Rankings again.</p>",1)
    root=Path(root).resolve()
    root.mkdir(parents=True,exist_ok=True)
    directory=Path(mkdtemp(prefix="ranking-",dir=root))
    path=directory/"ranking.html"
    with path.open("x",encoding="utf-8") as stream:
        stream.write(body)
    print("Verified ranking snapshot: "+str(path),flush=True)
    try:
        opened=open_browser(path.as_uri())
        if not opened:
            print("Open the local HTML file manually.")
    except (OSError,webbrowser.Error):
        print("Open the local HTML file manually.")
    return path


def run_command(args,cwd,*,capture=False):
    env=os.environ.copy()
    # The launcher and measurement checkout must not share a virtual environment.
    for name in ("VIRTUAL_ENV","UV_PROJECT_ENVIRONMENT","UV_PYTHON","PYTHONPATH","PYTHONHOME"):
        env.pop(name,None)
    result=subprocess.run(args,cwd=cwd,env=env,check=True,
                          stdout=subprocess.PIPE if capture else None)
    return result.stdout if capture else None


def prepare_checkout(cfg,root,run=run_command):
    root=Path(root).resolve()
    root.mkdir(parents=True,exist_ok=True)
    checkout=root/("measurement-"+cfg["measurement_commit"])
    if not checkout.exists():
        run(["git","clone","--no-checkout","--",cfg["repository"],str(checkout)],root)
        run(["git","--no-replace-objects","checkout","--detach",cfg["measurement_commit"]],checkout)
    def git(*args):
        return run(["git","--no-replace-objects",*args],checkout,capture=True)
    require(git("rev-parse","HEAD").decode().strip()==cfg["measurement_commit"],
            "measurement checkout changed; use a new dedicated directory")
    require(not git("status","--porcelain","--untracked-files=all").strip(),
            "measurement checkout is not clean; no files will be deleted")
    lock=git("show",cfg["measurement_commit"]+":uv.lock")
    require(lock==(checkout/"uv.lock").read_bytes() and sha256(lock).hexdigest()==cfg["lock_sha256"],
            "measurement lock differs from reviewed lock")
    run(["uv","run","--locked","--python","3.12","python","scripts/first_run.py","--setup-only"],checkout)
    return checkout


def measure(cfg,checkout,directory,run=run_command):
    run(["uv","run","--locked","--python","3.12","laserbench","benchmark",
         "--profile","standard","--output-dir",str(directory)],checkout)
    return directory/"benchmark.zip"


def workflow(cfg,client,root,*,alias=None,ask=input,prepare=prepare_checkout,
             execute=measure,open_browser=webbrowser.open):
    print("Connect to "+cfg["network_name"]+" before starting.",flush=True)
    check_board(client.board(),cfg)
    print("Verified TLS connection via an allowed source network.",flush=True)
    alias=checked_alias(alias if alias is not None else ask("Machine name (no personal information): ").strip())
    board=client.board()
    check_board(board,cfg)
    require(alias.casefold()!=board["reference_alias"].casefold(),"reference name is reserved")
    for row in board.get("entries",[]):
        require(row["alias"].casefold()!=alias.casefold() or row["alias"]==alias,
                "use the exact existing machine name")
    print("Standard benchmark: allow about 10 minutes; slower PCs and first-time setup may take longer.")
    print("Plug in, keep the computer awake and close heavy applications.")
    print("Starting authorizes the Standard benchmark and transfer of its complete result ZIP")
    print("to the verified lab server, followed by registration if validation succeeds.")
    print("Results contain hardware/software metadata and timings; use no personal identifiers.")
    print("A local copy of the ZIP is retained. Failed local validation prevents transfer;")
    print("failed server validation prevents registration.")
    if ask("Type START to measure and register, or press Enter to cancel: ")!="START":
        print("Cancelled; no benchmark or upload.")
        return 0
    checkout=prepare(cfg,root)
    check_board(client.board(),cfg)
    directory=checkout/"results"/("lab-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ"))
    print("Measuring Standard workloads. Results: "+str(directory),flush=True)
    archive=execute(cfg,checkout,directory)
    print("Local result: "+str(archive),flush=True)
    with archive.open("rb") as stream:
        raw=stream.read(MAX_ZIP+1)
    local=inspect_bundle_bytes(raw,alias)
    require(local["commit"]==cfg["measurement_commit"] and local["lock_sha256"]==cfg["lock_sha256"],
            "local archive does not match the approved measurement")
    check_board(client.board(),cfg)
    preview=client.preview(raw,alias)
    require(preview.get("projection")==local
            and preview.get("reference_bundle_sha256")==cfg["reference_bundle_sha256"]
            and preview.get("series_sha256")==cfg["series_sha256"],"server preview differs from local or approved series")
    result=client.confirm(preview["ticket"])
    require(type(result.get("added")) is bool,"unexpected registration response; check ranking before retrying")
    print("Registered." if result["added"] else "Already registered (duplicate).")
    try:
        show_ranking(cfg,client,root,open_browser=open_browser)
    except Exception as exc:
        # A committed registration is not a failed measurement just because
        # the subsequent read or local display failed.
        print("Registration completed; ranking display unavailable: "+str(exc),file=sys.stderr)
        print("Use View Rankings again without repeating the measurement.",file=sys.stderr)
    return 0


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,required=True,help="trusted administrator-supplied configuration")
    p.add_argument("--workspace",type=Path,default=Path.home()/".laserbench-lab")
    p.add_argument("--alias")
    p.add_argument("--ranking-only",action="store_true",help="view a fresh verified ranking without measuring")
    args=p.parse_args(argv)
    try:
        cfg,client=load_config(args.config)
        if args.ranking_only:
            require(args.alias is None,"--alias is not needed for ranking viewing")
            print("Connect to "+cfg["network_name"]+" before viewing rankings.",flush=True)
            show_ranking(cfg,client,args.workspace)
            return 0
        return workflow(cfg,client,args.workspace,alias=args.alias)
    except KeyboardInterrupt:
        print("Interrupted; retain any local results and check ranking before retrying.",file=sys.stderr)
        return 130
    except Exception as exc:
        print("Lab measurement stopped: "+str(exc),file=sys.stderr)
        print("Any local results are retained; if registration was interrupted, check ranking before retrying.",
              file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
