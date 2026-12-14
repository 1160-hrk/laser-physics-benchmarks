"""Standalone stdlib bootstrap for local-only diagnostic distributions."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
from urllib.parse import urlsplit
import uuid
import webbrowser

HEX40=re.compile(r"[0-9a-f]{40}")
HEX64=re.compile(r"[0-9a-f]{64}")
PYTHON_PIN="3.12.16"
ALIAS=re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}")


def require(ok,message):
    if not ok:
        raise ValueError(message)


def config(path):
    data=json.loads(Path(path).read_text(encoding="utf-8"))
    require(isinstance(data,dict) and set(data)=={
        "schema_version","protocol","target","repository","measurement_commit","lock_sha256","python_version"},
        "unexpected diagnostic configuration fields")
    require(type(data["schema_version"]) is int and data["schema_version"]==1
            and data["protocol"]=="integrated-diagnostics-v1","unsupported diagnostic protocol")
    require(data["python_version"]==PYTHON_PIN,"unsupported diagnostic Python pin")
    require(data["target"] in ("windows-x64","macos-arm64"),"unsupported platform")
    require(isinstance(data["measurement_commit"],str) and HEX40.fullmatch(data["measurement_commit"])
            and isinstance(data["lock_sha256"],str) and HEX64.fullmatch(data["lock_sha256"]),
            "exact source and dependency pins required")
    url=urlsplit(data["repository"])
    require(url.scheme=="https" and url.netloc=="github.com" and not url.query and not url.fragment
            and re.fullmatch(r"/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\.git",url.path),
            "public HTTPS GitHub repository required")
    return data


def check_platform(target):
    system,arch=platform.system(),platform.machine().lower()
    require((target=="windows-x64" and system=="Windows" and arch in ("amd64","x86_64"))
            or (target=="macos-arm64" and system=="Darwin" and arch=="arm64"),
            "native Windows x64 or macOS arm64 package required")


def run(args,cwd,*,capture=False):
    env=os.environ.copy()
    for k in ("VIRTUAL_ENV","UV_PROJECT_ENVIRONMENT","UV_PYTHON","PYTHONPATH","PYTHONHOME",
              "GIT_DIR","GIT_WORK_TREE","GIT_INDEX_FILE","GIT_OBJECT_DIRECTORY",
              "GIT_ALTERNATE_OBJECT_DIRECTORIES","GIT_CONFIG_COUNT","GIT_CONFIG_PARAMETERS",
              "GIT_EXEC_PATH","GIT_TEMPLATE_DIR","GIT_CONFIG"):
        env.pop(k,None)
    env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0",GIT_NO_REPLACE_OBJECTS="1")
    result=subprocess.run(args,cwd=cwd,env=env,check=True,
                          stdout=subprocess.PIPE if capture else None)
    return result.stdout if capture else None


def prepare(cfg,root,uv,*,execute=run):
    checkout=root/("measurement-"+cfg["measurement_commit"])
    if not checkout.exists():
        execute(["git","clone","--no-checkout","--",cfg["repository"],str(checkout)],root)
        execute(["git","--no-replace-objects","checkout","--detach",cfg["measurement_commit"]],checkout)
    require(checkout.is_dir() and not checkout.is_symlink(),"dedicated checkout required")
    def git(*args):
        return execute(["git","--no-replace-objects",*args],checkout,capture=True)
    require(git("rev-parse","HEAD").decode().strip()==cfg["measurement_commit"],
            "checkout differs from pinned commit; retain files and contact administrator")
    require(not git("status","--porcelain","--untracked-files=all").strip(),
            "checkout is not clean; no files will be deleted")
    lock=git("show",cfg["measurement_commit"]+":uv.lock")
    require(lock==(checkout/"uv.lock").read_bytes() and sha256(lock).hexdigest()==cfg["lock_sha256"],
            "dependency lock differs from reviewed lock")
    execute([str(uv),"--no-config","run","--locked","--managed-python","--python",cfg["python_version"],
             "python","scripts/first_run.py","--setup-only"],checkout)
    return checkout


def workflow(cfg,root,uv,*,ask=input,execute=run,opener=webbrowser.open,setup_only=False):
    if not setup_only:
        print("Local-only diagnostic. No ranking, registration, or result upload.")
        print("First-time setup needs internet access; plug in and keep other workloads idle.")
        alias=ask("Machine alias (no personal information): ").strip()
        require(ALIAS.fullmatch(alias),"invalid machine alias")
        option=ask("1 = Focused (15 min budget), 2 = Full (60 min budget), Enter = cancel: ").strip()
        if not option:
            return 0
        require(option in ("1","2"),"choose 1 or 2")
        profile="focused" if option=="1" else "full"
        print("Time budgets are best effort; complete coverage is not guaranteed.")
        if ask("Type START to begin setup and diagnostics: ").strip()!="START":
            return 0
    root.mkdir(parents=True,exist_ok=True)
    marker=root/"active.lock"
    # Never remove another run's lock or delete a user's existing checkout.
    try:
        fd=os.open(marker,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError:
        raise ValueError("another run or stale lock exists; contact administrator before removing it")
    os.close(fd)
    try:
        checkout=prepare(cfg,root,uv,execute=execute)
        if setup_only:
            print("Pinned diagnostic checkout and locked runtime ready.")
            return 0
        stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        output=root/"runs"/(stamp+"-"+uuid.uuid4().hex[:8])
        args=[str(uv),"--no-config","run","--locked","--managed-python","--python",cfg["python_version"],
              "python","-u","scripts/run_diagnostics.py","--commit",cfg["measurement_commit"],
              "--alias",alias,"--profile",profile,"--output-dir",str(output)]
        try:
            execute(args,checkout)
        finally:
            # Even an interrupted run may have preserved a local index.
            index=output/"index.html"
            if index.is_file():
                print("Local report: "+str(index))
                try:
                    opener(index.resolve().as_uri())
                except (OSError,webbrowser.Error):
                    print("Open the local report manually.")
            elif output.exists():
                print("Retained local evidence: "+str(output))
        return 0
    finally:
        marker.unlink(missing_ok=True)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",required=True,type=Path)
    p.add_argument("--setup-only",action="store_true",help="administrator setup check; no measurement")
    a=p.parse_args(argv)
    try:
        cfg=config(a.config)
        check_platform(cfg["target"])
        package=a.config.resolve().parent
        uv=package/"tools"/"uv"/("uv.exe" if cfg["target"]=="windows-x64" else "uv")
        require(uv.is_file(),"incomplete portable tools")
        return workflow(cfg,Path.home()/".laserbench-diagnostics",uv,setup_only=a.setup_only)
    except KeyboardInterrupt:
        print("Interrupted; any local results are retained.",file=sys.stderr)
        return 130
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        print("Diagnostic launcher: "+type(exc).__name__+": "+str(exc),file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
