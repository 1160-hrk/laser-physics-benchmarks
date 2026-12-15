"""Guided lab measurement using a separate administrator-pinned checkout."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from tempfile import mkdtemp
from time import perf_counter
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
from laserbench.leaderboard import checked_alias, inspect_bundle_bytes, MAX_ZIP
from laserbench.ranking_snapshot import render_snapshot
from laserbench.managed_client import Client
from laserbench.adaptive_client import AdaptiveClient, check_board as check_adaptive_board
from laserbench.adaptive_snapshot import render_snapshot as render_adaptive_snapshot
from laserbench.adaptive_validation import MAX_ARCHIVE
from laserbench.adaptive_store import project as adaptive_project
from laserbench.workload_guidance import build_guidance, render_guidance
from laserbench.participant_client import ParticipantClient, check_board as check_participant_board
from laserbench.participant_ranking_store import project as participant_project
from laserbench.participant_report import render_report

SHA=re.compile(r"[0-9a-f]{64}")
COMMIT=re.compile(r"[0-9a-f]{40}")
FIELDS={"server","certificate","certificate_sha256","network_name","source_networks",
        "repository","measurement_commit","lock_sha256","reference_bundle_sha256","series_sha256"}


ADAPTIVE_FIELDS=(FIELDS-{"reference_bundle_sha256"})|{"reference_archive_sha256"}


PARTICIPANT_FIELDS=ADAPTIVE_FIELDS|{"ranking_kind"}


def participant(cfg):
    return cfg.get("ranking_kind")=="participant-ranking"


def adaptive(cfg):
    return "reference_archive_sha256" in cfg


def load_config(path):
    path=Path(path).resolve()
    with path.open("rb") as stream:
        raw=stream.read(65537)
    require(len(raw)<=65536,"configuration too large")
    cfg=json.loads(raw)
    return cfg,configured_client(cfg,path.parent)


def configured_client(cfg,base):
    require(isinstance(cfg,dict) and set(cfg) in (FIELDS,ADAPTIVE_FIELDS,PARTICIPANT_FIELDS)
            and ("ranking_kind" not in cfg or participant(cfg)),"invalid administrator configuration")
    reference_key="reference_archive_sha256" if adaptive(cfg) else "reference_bundle_sha256"
    for key in ("certificate_sha256","lock_sha256",reference_key,"series_sha256"):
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
    client_class=ParticipantClient if participant(cfg) else AdaptiveClient if adaptive(cfg) else Client
    return client_class(cfg["server"],context=context,source_networks=nets)


def check_board(board,cfg):
    if participant(cfg):
        return check_participant_board(board,cfg)
    if adaptive(cfg):
        return check_adaptive_board(board,cfg)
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
    body=(render_adaptive_snapshot if adaptive(cfg) else render_snapshot)(board,stamp)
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
    if participant(cfg):
        run(["uv","run","--locked","--python","3.12","laserbench","participant-pilot",
             "--output-dir",str(directory)],checkout)
        archive=directory/"participant.zip"
        run(["uv","run","--locked","--python","3.12","laserbench","participant-pack",
             str(directory),"--output",str(archive)],checkout)
        return archive
    if adaptive(cfg):
        run(["uv","run","--locked","--python","3.12","laserbench","adaptive-benchmark",
             "--output-dir",str(directory)],checkout)
        archive=directory/"adaptive.zip"
        run(["uv","run","--locked","--python","3.12","laserbench","adaptive-pack",
             str(directory),"--output",str(archive)],checkout)
        return archive
    run(["uv","run","--locked","--python","3.12","laserbench","benchmark",
         "--profile","standard","--output-dir",str(directory)],checkout)
    return directory/"benchmark.zip"


def workflow(cfg,client,root,*,alias=None,ask=input,prepare=prepare_checkout,
             execute=measure,open_browser=webbrowser.open):
    if participant(cfg):
        return participant_workflow(cfg,client,root,alias=alias,ask=ask,prepare=prepare,
                                    execute=execute,open_browser=open_browser)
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
    if adaptive(cfg):
        print("Adaptive benchmark: runtime depends on the hardware and has not yet been calibrated.")
        print("Valid partial results can be registered; unavailable metrics are not zero.")
    else:
        print("Standard benchmark: allow about 10 minutes; slower PCs and first-time setup may take longer.")
    print("Plug in, keep the computer awake and close heavy applications.")
    print("Starting authorizes the benchmark and transfer of its complete result ZIP")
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
    print("Measuring workloads. Results: "+str(directory),flush=True)
    archive=execute(cfg,checkout,directory)
    print("Local result: "+str(archive),flush=True)
    with archive.open("rb") as stream:
        raw=stream.read((MAX_ARCHIVE if adaptive(cfg) else MAX_ZIP)+1)
    if adaptive(cfg):
        local=adaptive_project(raw,cfg["measurement_commit"],cfg["lock_sha256"])
        require(local["valid"]>0,"no valid adaptive metrics; local results retained")
        print(f"Locally valid metrics: {local['valid']}/{local['expected']}")
        try:
            report = build_guidance(local)
            out = archive.parent/"workload-guidance.html"
            with out.open("x",encoding="utf-8") as f:
                f.write(render_guidance(report))
            print("Local compute recommendations: "+str(out),flush=True)
        except (ValueError,OSError,KeyError,TypeError) as exc:
            print("Local guidance unavailable: "+type(exc).__name__,file=sys.stderr)
    else:
        local=inspect_bundle_bytes(raw,alias)
    require(local["commit"]==cfg["measurement_commit"] and local["lock_sha256"]==cfg["lock_sha256"],
            "local archive does not match the approved measurement")
    check_board(client.board(),cfg)
    preview=client.preview(raw,alias)
    require(preview.get("projection")==local
            and preview.get("series_sha256")==cfg["series_sha256"],"server preview differs from local or approved series")
    if adaptive(cfg):
        require(preview.get("alias")==alias and preview.get("comparison",{}).get("reference_archive_sha256")==cfg["reference_archive_sha256"],"adaptive preview identity mismatch")
    else:
        require(preview.get("reference_bundle_sha256")==cfg["reference_bundle_sha256"],"reference mismatch")
    result=client.confirm(preview["ticket"])
    require(type(result.get("added")) is bool,"unexpected registration response; check ranking before retrying")
    if adaptive(cfg):
        require(result.get("alias")==alias and result.get("archive_sha256")==local["archive_sha256"],
                "unexpected registration identity; check ranking before retrying")
    print("Registered." if result["added"] else "Already registered (duplicate).")
    try:
        show_ranking(cfg,client,root,open_browser=open_browser)
    except Exception as exc:
        # A committed registration is not a failed measurement just because
        # the subsequent read or local display failed.
        print("Registration completed; ranking display unavailable: "+str(exc),file=sys.stderr)
        print("Use View Rankings again without repeating the measurement.",file=sys.stderr)
    return 0


def participant_local(cfg,archive):
    with archive.open("rb") as stream:
        raw=stream.read(MAX_ARCHIVE+1)
    local=participant_project(raw,cfg["measurement_commit"],cfg["lock_sha256"])
    require(local["valid"]>0,"no valid participant metrics; local results retained")
    return raw,local


def open_local(path,open_browser):
    print("Local results: "+str(path),flush=True)
    try:
        if path.is_file() and not open_browser(path.resolve().as_uri()):
            print("Open the local HTML file manually.")
    except (OSError,webbrowser.Error):
        print("Open the local HTML file manually.")


def participant_register(cfg,client,root,archive,alias,*,ask,open_browser,checked=None):
    # The local archive is independently replayed before any transfer.
    raw,local=participant_local(cfg,archive) if checked is None else checked
    print(f"Valid metrics: {local['valid']}/{local['expected']}")
    print("Registration sends the result ZIP (hardware/software metadata and timings)")
    print("to the configured lab server. No upload until you explicitly agree.")
    if ask("Type REGISTER to submit, or Enter to keep results local: ")!="REGISTER":
        return 0
    check_board(client.board(),cfg)
    preview=client.preview(raw,alias)
    require(preview.get("projection")==local and preview.get("alias")==alias
            and preview.get("series_sha256")==cfg["series_sha256"]
            and preview.get("comparison",{}).get("reference_archive_sha256")==cfg["reference_archive_sha256"],
            "server preview differs from local result or approved series")
    result=client.confirm(preview["ticket"])
    require(type(result.get("added")) is bool and result.get("alias")==alias
            and result.get("archive_sha256")==local["archive_sha256"],
            "unexpected registration response; check ranking before retrying")
    receipt={"alias":alias,"archive_sha256":local["archive_sha256"],"series_sha256":cfg["series_sha256"]}
    # Registration is committed even if saving the receipt fails.
    print("Registered." if result["added"] else "Already registered (duplicate).")
    try:
        (archive.parent/"registered.json").write_text(json.dumps(receipt),encoding="utf-8")
        show_ranking(cfg,client,root,open_browser=open_browser)
    except Exception as exc:
        print("Registration completed; receipt or ranking display unavailable: "+str(exc),file=sys.stderr)
        print("Use View Rankings without repeating measurement.",file=sys.stderr)
    return 0


def participant_workflow(cfg,client,root,*,alias=None,ask=input,prepare=prepare_checkout,
                         execute=measure,open_browser=webbrowser.open):
    alias=checked_alias(alias if alias is not None else ask("Machine name (no personal information): ").strip())
    print("Short scientific benchmark: target about 10 minutes, plus first-time setup.")
    print("Plug in, keep the computer awake and close heavy applications.")
    print("Results are local first. Registration is optional after reviewing them.")
    if ask("Type START to measure, or Enter to cancel: ")!="START":
        return 0
    print("Preparing the pinned environment (setup is separate from measurement).",flush=True)
    setup_start=perf_counter()
    checkout=prepare(cfg,root)
    setup_wall=perf_counter()-setup_start
    print(f"Environment ready: {setup_wall:.1f} s setup.",flush=True)
    runs=Path(root).resolve()/"participant-runs"
    runs.mkdir(parents=True,exist_ok=True)
    directory=runs/("lab-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ"))
    print("Measuring and preparing the local archive.",flush=True)
    began=perf_counter()
    try:
        archive=execute(cfg,checkout,directory)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        print("Measurement or archive preparation failed. Any local evidence is retained.",file=sys.stderr)
        if (directory/"results.html").is_file():
            open_local(directory/"results.html",open_browser)
        return 2
    # Retain a small local retry descriptor before opening the browser.
    # Never transmit the descriptor or launcher timings to the server.
    record={"alias":alias,"series_sha256":cfg["series_sha256"]}
    (archive.parent/"pending.json").write_text(json.dumps(record),encoding="utf-8")
    checked=None
    try:
        checked=participant_local(cfg,archive)
        display=archive.parent/"participant-report.html"
        display.write_text(render_report(checked[1],alias),encoding="utf-8")
    except Exception as exc:
        print("Validated report unavailable: "+str(exc),file=sys.stderr)
        display=archive.parent/"results.html"
    open_local(display,open_browser)
    local_wall=perf_counter()-began
    timing={"kind":"participant-launch-timing","revision":1,
            "checkout_setup_wall_s":setup_wall,"measurement_to_report_open_attempt_wall_s":local_wall,
            "includes_archive_preparation":True,"within_600s_target":local_wall<=600}
    try:
        (archive.parent/"launcher-timing.json").write_text(json.dumps(timing),encoding="utf-8")
    except OSError:
        print("Could not save local launcher timing.",file=sys.stderr)
    print(f"Measurement through local report open attempt: {local_wall:.1f} s (setup excluded).",flush=True)
    try:
        return participant_register(cfg,client,root,archive,alias,ask=ask,open_browser=open_browser,checked=checked)
    except (OSError,ValueError,RuntimeError,KeyError,TypeError) as exc:
        print("Registration unavailable: "+str(exc),file=sys.stderr)
        print("Local results retained. Use Register Saved Results to retry without remeasurement.",file=sys.stderr)
        return 2


def retry_participant(cfg,client,root,*,ask=input,open_browser=webbrowser.open):
    require(participant(cfg),"saved-result registration requires participant configuration")
    runs=Path(root).resolve()/"participant-runs"
    candidates=[]
    if runs.is_dir():
        for directory in sorted(runs.glob("lab-*"),reverse=True):
            archive=directory/"participant.zip"
            pending=directory/"pending.json"
            if (directory.is_symlink() or archive.is_symlink() or pending.is_symlink()
                    or not archive.is_file() or not pending.is_file()
                    or (directory/"registered.json").exists()):
                continue
            try:
                with pending.open("rb") as f:
                    raw=f.read(4097)
                require(len(raw)<=4096,"invalid retry descriptor")
                obj=json.loads(raw)
                require(obj["series_sha256"]==cfg["series_sha256"],"different series")
                alias=checked_alias(obj["alias"])
            except (OSError,ValueError,KeyError,TypeError):
                continue
            candidates.append((archive,alias))
    if not candidates:
        print("No unregistered saved results for this series.")
        return 0
    for i,(archive,alias) in enumerate(candidates,1):
        print(f"{i}. {alias} — {archive.parent.name}")
    answer=ask("Choose a saved result number, or Enter to cancel: ").strip()
    if not answer:
        return 0
    require(answer.isascii() and answer.isdecimal() and len(answer)<=8
            and 1<=int(answer)<=len(candidates),"invalid selection")
    archive,alias=candidates[int(answer)-1]
    checked=participant_local(cfg,archive)
    display=archive.parent/"participant-report.html"
    try:
        display.write_text(render_report(checked[1],alias),encoding="utf-8")
    except Exception as exc:
        print("Validated report unavailable: "+str(exc),file=sys.stderr)
        display=archive.parent/"results.html"
    open_local(display,open_browser)
    return participant_register(cfg,client,root,archive,alias,ask=ask,open_browser=open_browser,checked=checked)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,required=True,help="trusted administrator-supplied configuration")
    p.add_argument("--workspace",type=Path,default=Path.home()/".laserbench-lab")
    p.add_argument("--alias")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--ranking-only",action="store_true",help="view a fresh verified ranking without measuring")
    mode.add_argument("--register-saved",action="store_true",help="register an existing participant result without remeasurement")
    args=p.parse_args(argv)
    try:
        cfg,client=load_config(args.config)
        if args.register_saved:
            require(args.alias is None,"saved results retain their original alias")
            return retry_participant(cfg,client,args.workspace)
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
