"""Build a private lab distribution from reviewed source and vetted portable tools.

No network access, installer execution, signature bypass, or live server changes.
Run in the reviewed launcher environment, outside the participant workflow.
"""
import argparse
from hashlib import file_digest, sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED, BadZipFile

from lab_measure import load_config
from laserbench.comparison import require

ROOT=Path(__file__).resolve().parents[1]
SOURCE_PATHS=("src","scripts/lab_measure.py","pyproject.toml","uv.lock","README.md","LICENSE")
MAX_ARCHIVE=512*1024*1024
MAX_EXPANDED=1024*1024*1024
MAX_MEMBERS=20000

WINDOWS=r"""@echo off
setlocal DisableDelayedExpansion
title LaserBench
echo Connect to the laboratory network before starting.
echo Allow about 10 minutes for measurement, plus first-time setup.
set "ROOT=%~dp0"
set "UV=%ROOT%tools\uv\uv.exe"
set "GIT=%ROOT%tools\git\cmd\git.exe"
echo Package root: "%ROOT%"
set "MISSING=%ROOT%lab-config.json"
if not exist "%MISSING%" goto missing
set "MISSING=%ROOT%lab-cert.pem"
if not exist "%MISSING%" goto missing
set "MISSING=%ROOT%launcher\pyproject.toml"
if not exist "%MISSING%" goto missing
set "MISSING=%ROOT%launcher\uv.lock"
if not exist "%MISSING%" goto missing
set "MISSING=%ROOT%launcher\scripts\lab_measure.py"
if not exist "%MISSING%" goto missing
echo Package preflight passed. Checking local tools...
set "MISSING=%UV%"
if not exist "%UV%" goto missing
set "MISSING=%GIT%"
if not exist "%GIT%" goto missing
set "PATH=%ROOT%tools\git\cmd;%ROOT%tools\uv;%PATH%"
set "VIRTUAL_ENV="
set "UV_PROJECT_ENVIRONMENT="
set "UV_PYTHON="
set "PYTHONPATH="
set "PYTHONHOME="
set "MISSING=%ROOT%launcher"
cd /d "%ROOT%launcher" || goto missing
"%UV%" run --locked --python 3.12 python -u scripts/lab_measure.py --config "%ROOT%lab-config.json"
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" exit /b 0
echo.
echo LaserBench stopped. Retain local results and contact the administrator.
pause
exit /b %RC%
:missing
echo Incomplete or inaccessible LaserBench package.
echo Failed path: "%MISSING%"
echo In File Explorer, right-click the ZIP and choose Extract All.
echo Open the extracted folder, not the ZIP, and double-click the launcher.
pause
exit /b 2
"""

MACOS=r"""#!/bin/sh
set -eu
root=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
echo "Connect to the laboratory network before starting."
echo "Allow about 10 minutes for measurement, plus first-time setup."
echo "Package root: $root"
for file in lab-config.json lab-cert.pem launcher/pyproject.toml launcher/uv.lock launcher/scripts/lab_measure.py tools/git/bin/git_adapter.py tools/git/prepare.sh tools/git/requirements.txt tools/git/wheels/dulwich-1.2.22-py3-none-any.whl tools/git/wheels/urllib3-2.8.0-py3-none-any.whl; do
    if [ ! -f "$root/$file" ]; then
        echo "Missing or inaccessible: $root/$file"
        echo "Extract the entire ZIP in Finder and open the extracted folder."
        exit 2
    fi
done
for file in tools/uv/uv tools/git/bin/git; do
    if [ ! -x "$root/$file" ]; then
        echo "Missing or non-executable tool: $root/$file"
        echo "Contact the administrator; do not bypass OS security restrictions."
        exit 2
    fi
done
echo "Package preflight passed."
tools_root="$root/tools"
umask 077
adapter_tmp=$(mktemp -d "${TMPDIR:-/tmp}/laserbench-git.XXXXXX")
trap 'rm -rf -- "$adapter_tmp"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
if ! . "$tools_root/git/prepare.sh"; then
    echo "Git adapter setup failed. Contact the administrator."
    exit 2
fi
cd "$root/launcher"
if "$root/tools/uv/uv" run --locked --python 3.12 python -u scripts/lab_measure.py --config "$root/lab-config.json"; then
    exit 0
else
    rc=$?
    echo "LaserBench stopped. Retain local results and contact the administrator."
    exit "$rc"
fi
"""

MACOS_ADAPTER_FILES=("git/bin/git_adapter.py","git/prepare.sh","git/requirements.txt",
                     "git/wheels/dulwich-1.2.22-py3-none-any.whl",
                     "git/wheels/urllib3-2.8.0-py3-none-any.whl")

TARGETS={
    "windows-x64":("Start LaserBench.cmd",WINDOWS,("uv/uv.exe","git/cmd/git.exe")),
    "macos-arm64":("Start LaserBench.command",MACOS,("uv/uv","git/bin/git")),
}


def archive_source(root,commit):
    require(re.fullmatch(r"[0-9a-f]{40}",commit),"full reviewed launcher commit required")
    result=subprocess.run(["git","--no-replace-objects","-C",str(root),"archive","--format=zip",
                           commit,"--",*SOURCE_PATHS],check=True,capture_output=True,timeout=60)
    return result.stdout


def checked_members(archive):
    infos=archive.infolist()
    require(len(infos)<=MAX_MEMBERS and sum(i.file_size for i in infos)<=MAX_EXPANDED,
            "archive exceeds packaging limits")
    files={}
    for item in infos:
        raw=item.filename.rstrip("/")
        path=PurePosixPath(raw)
        require(raw and not path.is_absolute() and path.as_posix()==raw
                and all(part not in (".","..") and part[-1] not in " ."
                        and not re.search(r'[\x00-\x1f\\:<>"|?*]',part)
                        and not re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])",part.split(".")[0],re.I)
                        for part in path.parts),"unsafe archive path")
        mode=item.external_attr>>16
        kind=stat.S_IFMT(mode)
        if item.is_dir():
            require(kind in (0,stat.S_IFDIR),"unsafe archive directory")
            continue
        require(kind in (0,stat.S_IFREG) and not item.flag_bits&1,"only regular unencrypted files allowed")
        require(raw.casefold() not in files,"duplicate archive member")
        files[raw.casefold()]=(item,mode)
    require(all(not any(p.as_posix().casefold() in files for p in PurePosixPath(item.filename).parents
                        if p.as_posix()!=".") for item,_ in files.values()),"file/directory collision")
    return files


def add_bytes(out,name,data,executable=False):
    info=ZipInfo(name)
    info.create_system=3
    info.external_attr=(stat.S_IFREG|(0o755 if executable else 0o644))<<16
    info.compress_type=ZIP_DEFLATED
    out.writestr(info,data)


def copy_members(src,out,files,prefix):
    for item,mode in files.values():
        info=ZipInfo(prefix+item.filename)
        info.create_system=3
        info.external_attr=(stat.S_IFREG|(0o755 if mode&0o111 else 0o644))<<16
        info.compress_type=ZIP_DEFLATED
        with src.open(item) as r,out.open(info,"w") as w:
            shutil.copyfileobj(r,w,1024*1024)


ADAPTIVE_SOURCE = (
    "src/laserbench/adaptive_client.py", "src/laserbench/adaptive_snapshot.py",
    "src/laserbench/adaptive_store.py", "src/laserbench/adaptive_validation.py",
    "src/laserbench/adaptive_suite.py",
)


PARTICIPANT_SOURCE=("src/laserbench/participant_pilot.py","src/laserbench/participant_validation.py",
                    "src/laserbench/participant_ranking_store.py","src/laserbench/participant_client.py")


def check_adaptive_source(cfg, files):
    if "reference_archive_sha256" in cfg:
        require(all(p in files for p in ADAPTIVE_SOURCE), "adaptive launcher source incomplete")
    if cfg.get("ranking_kind")=="participant-ranking":
        require(all(p in files for p in PARTICIPANT_SOURCE),"participant launcher source incomplete")


def adaptive_script(cfg, script):
    if cfg.get("ranking_kind")=="participant-ranking":
        return script.replace("Allow about 10 minutes for measurement, plus first-time setup.",
                              "Target about 10 minutes for measurement, plus first-time setup.")
    if "reference_archive_sha256" in cfg:
        return script.replace("Allow about 10 minutes for measurement, plus first-time setup.",
                              "Adaptive measurement duration varies; no fixed estimate yet.")
    return script


def measurement_note(cfg):
    if cfg.get("ranking_kind")=="participant-ranking":
        return "Target about 10 minutes, plus setup; actual duration and coverage depend on hardware."
    return ("Adaptive measurement duration depends on the hardware; no fixed estimate yet."
            if "reference_archive_sha256" in cfg else
            "Allow about 10 minutes, plus first-time setup; slower computers may take longer.")


def build(config,tools_zip,tools_sha256,target,commit,output,*,root=ROOT,source_archive=archive_source):
    require(target in TARGETS,"unsupported target")
    require(re.fullmatch(r"[0-9a-f]{64}",tools_sha256),"pin the vetted tools ZIP digest")
    require(re.fullmatch(r"[0-9a-f]{40}",commit),"pin the reviewed launcher commit")
    config=Path(config).resolve()
    cfg,_=load_config(config)
    cert=(config.parent/cfg["certificate"]).read_bytes()
    require(sha256(cert).hexdigest()==cfg["certificate_sha256"]
            and cert.count(b"-----BEGIN CERTIFICATE-----")==1
            and b"PRIVATE KEY" not in cert,"only the verified public certificate is allowed")
    cfg={**cfg,"certificate":"lab-cert.pem"}
    name,script,required=TARGETS[target]
    script=adaptive_script(cfg,script)
    output=Path(output)
    require(not output.exists(),"output already exists")
    with Path(tools_zip).open("rb") as stream:
        require(stream.seek(0,2)<=MAX_ARCHIVE,"tools ZIP too large")
        stream.seek(0)
        require(file_digest(stream,"sha256").hexdigest()==tools_sha256,"tools ZIP digest mismatch")
        stream.seek(0)
        with ZipFile(stream) as tools,ZipFile(BytesIO(source_archive(root,commit))) as source:
            tool_files=checked_members(tools)
            source_files=checked_members(source)
            check_adaptive_source(cfg,source_files)
            for path in required:
                require(path.casefold() in tool_files and tool_files[path.casefold()][0].filename==path,
                        "missing platform executable: "+path)
                if target.startswith("macos"):
                    require(tool_files[path.casefold()][1]&0o111,"macOS tools must preserve executable modes")
            if target.startswith("macos"):
                require(all(p in tool_files for p in MACOS_ADAPTER_FILES),"pure Python Git adapter incomplete")
                require(tools.read(tool_files["git/bin/git"][0]).startswith(b"#!/bin/sh\n"),
                        "macOS Git must be a shell adapter, not a native binary")
                require(not any(p.startswith("git/libexec/") for p in tool_files),
                        "native Git helpers are not supported")
            require(any(k.startswith("licenses/") for k in tool_files),"include third-party license notices")
            require(all(p in source_files for p in ("scripts/lab_measure.py","pyproject.toml","uv.lock","license")),
                    "launcher source incomplete")
            # Never package working-tree data, credentials, or the live database.
            require(all(any(k==p.lower() or k.startswith(p.lower()+"/") for p in SOURCE_PATHS)
                        for k in source_files),"unexpected launcher source")
            created=False
            try:
                with output.open("xb") as destination:
                    created=True
                    with ZipFile(destination,"w",compression=ZIP_DEFLATED) as out:
                        prefix="LaserBench/"
                        copy_members(source,out,source_files,prefix+"launcher/")
                        copy_members(tools,out,tool_files,prefix+"tools/")
                        add_bytes(out,prefix+"lab-config.json",json.dumps(cfg,ensure_ascii=True,indent=2).encode())
                        add_bytes(out,prefix+"lab-cert.pem",cert)
                        add_bytes(out,prefix+name,script.replace("\n","\r\n").encode() if target.startswith("windows")
                                  else script.encode(),executable=True)
                        view_name=name.replace("Start LaserBench","View Rankings")
                        view_script=script.replace("scripts/lab_measure.py --config",
                                                   "scripts/lab_measure.py --ranking-only --config")
                        require(view_script!=script,"ranking viewer command missing")
                        add_bytes(out,prefix+view_name,view_script.replace("\n","\r\n").encode()
                                  if target.startswith("windows") else view_script.encode(),executable=True)
                        participant=cfg.get("ranking_kind")=="participant-ranking"
                        retry_note=""
                        if participant:
                            retry_name=name.replace("Start LaserBench","Register Saved Results")
                            retry_script=script.replace("scripts/lab_measure.py --config",
                                                        "scripts/lab_measure.py --register-saved --config")
                            require(retry_script!=script,"saved result launcher command missing")
                            add_bytes(out,prefix+retry_name,retry_script.replace("\n","\r\n").encode()
                                      if target.startswith("windows") else retry_script.encode(),executable=True)
                            retry_note=("Review local results, then type REGISTER only if you consent.\n"
                                        "If offline or registration fails, double-click "+retry_name+" later.\n")
                        add_bytes(out,prefix+"READ ME.txt",(
                            "Extract the entire ZIP. Connect to the named lab network.\n"
                            "Double-click "+name+". Enter a machine name and START.\n"+
                            measurement_note(cfg)+"\n"+
                            "Plug in and keep the computer awake. Results stay local before registration.\n"+retry_note+
                            "Double-click "+view_name+" to refresh rankings without running a measurement.\n"
                            "Ranking opens as a local HTML snapshot; no browser certificate installation.\n"
                            "Do not bypass OS security warnings. Contact the administrator if launch fails.\n").encode())
                        add_bytes(out,prefix+"distribution.json",json.dumps({
                            "schema_version":1,"target":target,"launcher_commit":commit,
                            "measurement_commit":cfg["measurement_commit"],"tools_sha256":tools_sha256,
                            "protocol":"participant-v4" if participant else "adaptive-v2" if "reference_archive_sha256" in cfg else "legacy-v1",
                            "certificate_sha256":cfg["certificate_sha256"]},indent=2).encode())
            except BaseException:
                if created:
                    output.unlink(missing_ok=True)
                raise
    with output.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",type=Path,required=True)
    p.add_argument("--tools-zip",type=Path,required=True)
    p.add_argument("--tools-sha256",required=True)
    p.add_argument("--target",choices=tuple(TARGETS),required=True)
    p.add_argument("--launcher-commit",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args(argv)
    try:
        digest=build(a.config,a.tools_zip,a.tools_sha256,a.target,a.launcher_commit,a.output)
    except (ValueError,OSError,TypeError,KeyError,BadZipFile,subprocess.SubprocessError) as exc:
        p.error(str(exc))
    print("Private distribution:",a.output)
    print("SHA-256:",digest)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
