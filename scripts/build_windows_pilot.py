"""Build a private Windows x64 pilot; no third-party binary redistribution.

The participant downloads fixed official archives on first launch, verifies
their independently pinned SHA-256 digests, and installs only locally.
The admin must review these pins and test the actual Windows environment.
"""
import argparse
from hashlib import file_digest, sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile, BadZipFile

from build_lab_distribution import (ROOT, SOURCE_PATHS, archive_source, checked_members,
                                   copy_members, add_bytes, WINDOWS, check_adaptive_source, adaptive_script, measurement_note)
from lab_measure import load_config
from laserbench.comparison import require

# Versioned official release assets. No latest-version resolution.
# MinGit digest corroborated by Docker official image build metadata and
# release mirrors; uv digest by the Scoop package manifest.
TOOLS=(
    ("git","https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.1/MinGit-2.56.1-64-bit.zip",
     "4a92850b6e917da4fd010669b614b55dccf5b0ec333a534cc4be4700dfefdafd","cmd/git.exe"),
    ("uv","https://github.com/astral-sh/uv/releases/download/0.13.13/uv-x86_64-pc-windows-msvc.zip",
     "b656d0fee47bfac6d2656743c74131b248aaadcfa7359fa0b0c05b07d8ed576a","uv.exe"),
)


def tool_setup():
    # Static PowerShell command, with the package root passed as an environment
    # variable. No downloaded scripts, execution-policy change, or PATH install.
    # Extract into a unique staging directory and publish only after checks.
    commands=[]
    for name,url,digest,exe in TOOLS:
        commands.append(
            "$dest=Join-Path $tools '"+name+"';"
            "$exe=Join-Path $dest '"+exe+"';"
            "if(Test-Path -LiteralPath $dest){"
            "if(!(Test-Path -LiteralPath $exe -PathType Leaf)){throw 'Incomplete local tools; extract a fresh package'}"
            "}else{"
            "Write-Host 'Preparing "+name+" (first launch only)...';"
            "$temp=Join-Path $tools ([Guid]::NewGuid().ToString('N'));"
            "New-Item -ItemType Directory -Path $temp | Out-Null;"
            "try{"
            "$zip=Join-Path $temp 'download.zip';"
            "$stage=Join-Path $temp 'expanded';"
            "Invoke-WebRequest -UseBasicParsing -Uri '"+url+"' -OutFile $zip -TimeoutSec 180;"
            "if((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant() -ne '"+digest+"'){throw 'Tool checksum mismatch'};"
            "Expand-Archive -LiteralPath $zip -DestinationPath $stage;"
            "if(!(Test-Path -LiteralPath (Join-Path $stage '"+exe+"') -PathType Leaf)){throw 'Unexpected tool archive layout'};"
            "if(Test-Path -LiteralPath $dest){throw 'Another setup is running; retry after it finishes'};"
            "Move-Item -LiteralPath $stage -Destination $dest;"
            "}finally{Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue}"
            "};")
    return ("$ErrorActionPreference='Stop';"
            "$ProgressPreference='SilentlyContinue';"
            "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;"
            "$tools=Join-Path $env:ROOT 'tools';"
            "New-Item -ItemType Directory -Force -Path $tools | Out-Null;"
            +"".join(commands))


def wrapper(ranking=False, cfg=None, *, register_saved=False):
    require(not (ranking and register_saved), "select one launcher action")
    # The launcher prints network guidance before initial tool setup.
    # The verified TLS/source checks precede measurement or result transfer,
    # not dependency downloads. No trust-store or firewall change.
    script=WINDOWS.replace('if not exist "%UV%" goto missing',
        'if not "%PROCESSOR_ARCHITECTURE%"=="AMD64" goto unsupported\n'
        'powershell.exe -NoProfile -NonInteractive -Command "'+tool_setup()+'"\n'
        'if errorlevel 1 goto setupfailed\n'
        'if not exist "%UV%" goto missing')
    script+='\n:unsupported\necho This package requires native Windows x64.\npause\nexit /b 2\n'
    script+=':setupfailed\necho Tool setup failed. Check network access or contact the administrator.\npause\nexit /b 2\n'
    if ranking:
        script=script.replace("scripts/lab_measure.py --config","scripts/lab_measure.py --ranking-only --config")
    if register_saved:
        script=script.replace("scripts/lab_measure.py --config","scripts/lab_measure.py --register-saved --config")
    return adaptive_script(cfg or {},script).replace("\n","\r\n").encode("ascii")


def build(config,commit,output,*,root=ROOT,source_archive=archive_source):
    require(re.fullmatch(r"[0-9a-f]{40}",commit),"full reviewed launcher commit required")
    config=Path(config).resolve()
    cfg,_=load_config(config)
    cert=(config.parent/cfg["certificate"]).read_bytes()
    require(sha256(cert).hexdigest()==cfg["certificate_sha256"]
            and cert.count(b"-----BEGIN CERTIFICATE-----")==1
            and b"PRIVATE KEY" not in cert,"only the verified public certificate is allowed")
    cfg={**cfg,"certificate":"lab-cert.pem"}
    output=Path(output)
    require(not output.exists(),"output already exists")
    with ZipFile(BytesIO(source_archive(root,commit))) as source:
        files=checked_members(source)
        check_adaptive_source(cfg,files)
        require(all(p in files for p in ("scripts/lab_measure.py","pyproject.toml","uv.lock","license",
                    "src/laserbench/ranking_snapshot.py")),"launcher source incomplete")
        require(all(any(k==p.lower() or k.startswith(p.lower()+"/") for p in SOURCE_PATHS)
                    for k in files),"unexpected launcher source")
        created=False
        try:
            with output.open("xb") as stream:
                created=True
                with ZipFile(stream,"w") as out:
                    prefix="LaserBench/"
                    copy_members(source,out,files,prefix+"launcher/")
                    add_bytes(out,prefix+"lab-config.json",json.dumps(cfg,ensure_ascii=True,indent=2).encode())
                    add_bytes(out,prefix+"lab-cert.pem",cert)
                    add_bytes(out,prefix+"Start LaserBench.cmd",wrapper(cfg=cfg))
                    add_bytes(out,prefix+"View Rankings.cmd",wrapper(True,cfg))
                    participant=cfg.get("ranking_kind")=="participant-ranking"
                    retry_note=""
                    if participant:
                        add_bytes(out,prefix+"Register Saved Results.cmd",wrapper(cfg=cfg,register_saved=True))
                        retry_note=("Review local results, then type REGISTER only if you consent.\r\n"
                                    "If registration fails or is declined, use Register Saved Results.cmd later.\r\n")
                    add_bytes(out,prefix+"READ ME.txt",(
                        "Extract the entire ZIP. Connect to the named lab network.\r\n"
                        "Double-click Start LaserBench.cmd and enter your machine name and START.\r\n"+
                        measurement_note(cfg)+"\r\n"+
                        retry_note+
                        "View Rankings.cmd refreshes rankings without measurement.\r\n"
                        "No admin privileges or certificate installation required.\r\n"
                        "Do not bypass OS or endpoint security restrictions.\r\n").encode())
                    add_bytes(out,prefix+"distribution.json",json.dumps({
                        "schema_version":1,"target":"windows-x64","launcher_commit":commit,
                        "measurement_commit":cfg["measurement_commit"],
                        "protocol":"participant-v3" if participant else "adaptive-v2" if "reference_archive_sha256" in cfg else "legacy-v1",
                        "certificate_sha256":cfg["certificate_sha256"],
                        "tool_downloads":[{"name":n,"url":u,"sha256":h} for n,u,h,_ in TOOLS]
                    },indent=2).encode())
        except BaseException:
            if created:
                output.unlink(missing_ok=True)
            raise
    with output.open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",type=Path,required=True)
    parser.add_argument("--launcher-commit",required=True)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args(argv)
    try:
        print("SHA-256:",build(a.config,a.launcher_commit,a.output))
    except (ValueError,OSError,TypeError,KeyError,BadZipFile,subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
