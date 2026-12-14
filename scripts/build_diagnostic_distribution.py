"""Build local-only diagnostic ZIPs from an exact reviewed source commit."""
import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile, BadZipFile
from urllib.parse import urlsplit

from build_lab_distribution import (ROOT, MAX_ARCHIVE, MACOS_ADAPTER_FILES,
    checked_members, copy_members, add_bytes)
from build_windows_pilot import TOOLS, tool_setup
from laserbench.comparison import require
from diagnostic_launcher import PYTHON_PIN

TARGETS=("windows-x64","macos-arm64")
PREFIX="LaserBench Diagnostics/"
SOURCE=("scripts/diagnostic_launcher.py","scripts/run_diagnostics.py",
        "src/laserbench/integrated_diagnostics.py","uv.lock","LICENSE")


def source_bytes(root,commit,path):
    return subprocess.run(["git","--no-replace-objects","-C",str(root),"show",
                           commit+":"+path],check=True,capture_output=True,timeout=30).stdout


def windows_script():
    return (r'''@echo off
setlocal DisableDelayedExpansion
title LaserBench Diagnostics
set "ROOT=%~dp0"
set "MODE="
if "%~1"=="--setup-only" set "MODE=--setup-only"
echo Local diagnostics only. First launch downloads pinned tools and dependencies.
if not "%PROCESSOR_ARCHITECTURE%"=="AMD64" goto unsupported
if /I "%PROCESSOR_ARCHITEW6432%"=="ARM64" goto unsupported
if not exist "%ROOT%diagnostic-config.json" goto missing
if not exist "%ROOT%diagnostic_launcher.py" goto missing
rem Use inbox Windows PowerShell modules, not the calling PowerShell 7 module path.
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "''' + tool_setup() + r'''"
if errorlevel 1 goto failed
set "UV=%ROOT%tools\uv\uv.exe"
if not exist "%UV%" goto missing
if not exist "%ROOT%tools\git\cmd\git.exe" goto missing
set "PATH=%ROOT%tools\git\cmd;%ROOT%tools\uv;%PATH%"
set "VIRTUAL_ENV="
set "UV_PROJECT_ENVIRONMENT="
set "UV_PYTHON="
set "PYTHONPATH="
set "PYTHONHOME="
cd /d "%ROOT%" || goto missing
"%UV%" --no-config run --no-project --managed-python --python 3.12 python -I -u "%ROOT%diagnostic_launcher.py" --config "%ROOT%diagnostic-config.json" %MODE%
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" exit /b 0
echo Diagnostic launcher stopped. Retain local results and contact the administrator.
if not defined MODE pause
exit /b %RC%
:unsupported
echo Requires native Windows x64.
if not defined MODE pause
exit /b 2
:missing
echo Incomplete package. Extract the entire ZIP, not just the launcher.
if not defined MODE pause
exit /b 2
:failed
echo Tool setup failed. Check network access or contact the administrator.
if not defined MODE pause
exit /b 2
''').replace("\n","\r\n").encode("ascii")


MACOS=r'''#!/bin/sh
set -eu
root=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
test "$(uname -s)" = Darwin && test "$(uname -m)" = arm64 || {
    echo "Requires native macOS arm64."; exit 2; }
case "$#" in
  0) ;;
  1) test "$1" = "--setup-only" || exit 2 ;;
  *) exit 2 ;;
esac
echo "Local diagnostics only. First launch may download Python and dependencies."
for file in diagnostic-config.json diagnostic_launcher.py tools/git/bin/git_adapter.py tools/git/prepare.sh tools/git/requirements.txt tools/git/wheels/dulwich-1.2.22-py3-none-any.whl tools/git/wheels/urllib3-2.8.0-py3-none-any.whl; do
    if [ ! -f "$root/$file" ]; then
        echo "Incomplete package: $file. Extract the entire ZIP."; exit 2
    fi
done
for file in tools/uv/uv tools/git/bin/git; do
    if [ ! -x "$root/$file" ]; then
        echo "Missing or non-executable tool: $file. Contact the administrator."; exit 2
    fi
done
tools_root="$root/tools"
umask 077
adapter_tmp=$(mktemp -d /tmp/laserbench-diagnostics-git.XXXXXX)
trap 'rm -rf -- "$adapter_tmp"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
. "$tools_root/git/prepare.sh" || { echo "Git adapter setup failed."; exit 2; }
cd "$root"
"$root/tools/uv/uv" --no-config run --no-project --managed-python --python 3.12 python -I -u "$root/diagnostic_launcher.py" --config "$root/diagnostic-config.json" "$@"
'''


def build(target,repository,commit,output,*,tools_zip=None,tools_sha256=None,
          root=ROOT,read_source=source_bytes):
    require(target in TARGETS,"unsupported target")
    require(re.fullmatch(r"[0-9a-f]{40}",commit),"full source commit required")
    u=urlsplit(repository)
    require(u.scheme=="https" and u.netloc=="github.com" and not u.query and not u.fragment
            and re.fullmatch(r"/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\.git",u.path),
            "public HTTPS GitHub repository required")
    source={p:read_source(root,commit,p) for p in SOURCE}
    require(all(source.values()),"incomplete committed diagnostic source")
    cfg={"schema_version":1,"protocol":"integrated-diagnostics-v1","target":target,
         "repository":repository,"measurement_commit":commit,"python_version":PYTHON_PIN,
         "lock_sha256":sha256(source["uv.lock"]).hexdigest()}
    output=Path(output)
    require(not output.exists(),"output already exists")
    if target=="windows-x64":
        require(tools_zip is None and tools_sha256 is None,"Windows tools are downloaded on first launch")
    else:
        require(tools_zip is not None and isinstance(tools_sha256,str)
                and re.fullmatch(r"[0-9a-f]{64}",tools_sha256),"vetted macOS tools ZIP and digest required")
    created=False
    try:
        with output.open("xb") as stream:
            created=True
            with ZipFile(stream,"w") as out:
                if target=="macos-arm64":
                    with Path(tools_zip).open("rb") as t:
                        require(t.seek(0,2)<=MAX_ARCHIVE,"tools ZIP too large")
                        t.seek(0)
                        require(file_digest(t,"sha256").hexdigest()==tools_sha256,"tools ZIP digest mismatch")
                        t.seek(0)
                        with ZipFile(t) as tools:
                            members=checked_members(tools)
                            require(all(p in members for p in ("uv/uv","git/bin/git",*MACOS_ADAPTER_FILES)),
                                    "macOS tools incomplete")
                            require(all(members[p][1]&0o111 for p in ("uv/uv","git/bin/git")),
                                    "macOS tools must preserve executable modes")
                            require(tools.read(members["git/bin/git"][0]).startswith(b"#!/bin/sh\n")
                                    and not any(p.startswith("git/libexec/") for p in members),
                                    "only reviewed pure Python Git adapter supported")
                            require(any(p.startswith("licenses/") for p in members),"third-party notices missing")
                            require(all(p.startswith(("uv/","git/","licenses/")) for p in members),
                                    "unexpected tool archive member")
                            copy_members(tools,out,members,PREFIX+"tools/")
                    name="Start Diagnostics.command"
                    script=MACOS.encode()
                else:
                    name="Start Diagnostics.cmd"
                    script=windows_script()
                add_bytes(out,PREFIX+"diagnostic_launcher.py",source["scripts/diagnostic_launcher.py"])
                add_bytes(out,PREFIX+"diagnostic-config.json",json.dumps(cfg,indent=2).encode())
                add_bytes(out,PREFIX+"LICENSE",source["LICENSE"])
                add_bytes(out,PREFIX+name,script,executable=True)
                add_bytes(out,PREFIX+"READ ME.txt",(
                    "Extract the entire ZIP and double-click "+name+".\n"
                    "First-time setup needs internet; no preinstalled Git or Python required.\n"
                    "Choose Focused (15 min budget) or Full (60 min budget), then type START.\n"
                    "Actual duration and coverage vary. Keep the computer awake and plugged in.\n"
                    "Results are local in your home directory under .laserbench-diagnostics/runs.\n"
                    "No ranking connection, registration or uploads. Optional FFTW/MKL not included.\n"
                    "Do not bypass operating-system security restrictions. Contact the administrator.\n"
                    ).encode())
                add_bytes(out,PREFIX+"distribution.json",json.dumps({
                    **cfg,"tools_sha256":tools_sha256,
                    "tool_downloads":[{"name":n,"url":u,"sha256":h} for n,u,h,_ in TOOLS]
                        if target=="windows-x64" else [],
                },indent=2).encode())
    except BaseException:
        if created:
            output.unlink(missing_ok=True)
        raise
    with output.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target",required=True,choices=TARGETS)
    p.add_argument("--repository",required=True)
    p.add_argument("--commit",required=True)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--tools-zip",type=Path)
    p.add_argument("--tools-sha256")
    a=p.parse_args(argv)
    try:
        digest=build(a.target,a.repository,a.commit,a.output,
                     tools_zip=a.tools_zip,tools_sha256=a.tools_sha256)
    except (ValueError,OSError,KeyError,BadZipFile,subprocess.SubprocessError) as exc:
        p.error(str(exc))
    print("SHA-256:",digest)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
