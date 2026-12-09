"""First-run helper invoked with uv run --locked --python 3.12.

No download logic beyond uv's explicit setup, no automatic updates or uploads.
"""
import argparse
from datetime import datetime,timezone
from hashlib import sha256
from html import escape
from importlib.util import find_spec
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib
import webbrowser

ROOT=Path(__file__).resolve().parents[1]
REPORTS={"core.html":"Core scientific workloads","chemistry.html":"Optional chemistry",
         "native.html":"Native-thread measurements","parallel.html":"Parallel throughput",
         "guidance.html":"Recommended operating settings","manifest.json":"Measurement metadata",
         "benchmark.zip":"Benchmark result archive"}


def git(root,*args):
    return subprocess.check_output(["git","--no-replace-objects","-C",str(root),*args],text=True,
                                   stderr=subprocess.DEVNULL,timeout=15).strip()


def committed_lock(root,commit):
    # uv.lock is explicitly LF-normalized in .gitattributes on all platforms.
    raw=subprocess.check_output(["git","--no-replace-objects","-C",str(root),
                                 "show",commit+":uv.lock"],
                                stderr=subprocess.DEVNULL,timeout=15)
    if raw!=(root/"uv.lock").read_bytes():
        raise ValueError("working lock bytes differ from the committed lock")
    return sha256(raw).hexdigest()


def package_check(root,env,chemistry):
    from laserbench import __version__
    from laserbench.release_review import PACKAGE_PINS
    project=tomllib.loads((root/"pyproject.toml").read_text(encoding="utf-8"))["project"]
    expected={**PACKAGE_PINS,"laserbench":project["version"]}
    if chemistry:
        for requirement in project["optional-dependencies"]["chemistry"]:
            name,sep,pin=requirement.partition("==")
            if not sep or not name or not pin:
                raise ValueError("chemistry package pins are not exact")
            expected[name]=pin
    packages=env.get("packages")
    if (__version__!=project["version"] or not isinstance(packages,dict)
            or any(packages.get(name)!=pin for name,pin in expected.items())):
        raise ValueError("installed package versions differ from the reviewed project pins; use the locked environment")
    return {name:packages[name] for name in sorted(expected)}


def preflight(root,chemistry):
    if sys.version_info[:2]!=(3,12):
        raise ValueError("Python 3.12 is required; use uv run --locked --python 3.12")
    if not (root/"uv.lock").is_file():
        raise ValueError("committed uv.lock is required")
    commit=git(root,"rev-parse","HEAD")
    if not re.fullmatch(r"[0-9a-f]{40}",commit):
        raise ValueError("cannot identify the checked-out commit")
    if git(root,"status","--porcelain","--untracked-files=all"):
        raise ValueError("checkout is not clean; use a separate clean checkout without deleting your work")
    lock_digest=committed_lock(root,commit)
    from laserbench import environment
    if Path(environment.__file__).resolve()!=(root/"src"/"laserbench"/"environment.py").resolve():
        raise ValueError("installed package is not the selected editable checkout")
    env=environment.metadata()
    if env.get("git")!={"commit":commit,"dirty":False}:
        raise ValueError("installed package does not report this clean checkout")
    if chemistry and any(find_spec(pkg) is None for pkg in ("pyscf","h5py")):
        raise ValueError("install chemistry with uv run --locked --extra chemistry")
    packages=package_check(root,env,chemistry)
    return {"commit":commit,"lock_sha256":lock_digest,"packages":packages,
            "system":env["system"],"architecture":env["architecture"],
            "python":env["python"],"cpu_model":env["cpu_model"],
            "logical_cpus":env["logical_cpus"],"ram_bytes":env["ram_bytes"]}


def write_index(directory):
    """An offline entry page only, never a measurement or eligibility gate."""
    manifest=json.loads((directory/"manifest.json").read_text(encoding="utf-8"))
    state=manifest["state"]
    profile=manifest["profile"]
    links="".join(f'<li><a href="{name}">{escape(label)}</a></li>'
                  for name,label in REPORTS.items() if (directory/name).is_file())
    status=("Completed" if state=="completed" else
            "Partial or failed measurement — inspect the manifest and reports before sharing")
    body=("<!doctype html><html lang='en'><meta charset='utf-8'>"
          "<meta name='viewport' content='width=device-width, initial-scale=1'>"
          "<title>LaserBench results</title><style>body{font:16px system-ui,sans-serif;max-width:760px;margin:3rem auto;padding:0 1rem}li{margin:.8rem 0}</style>"
          "<h1>LaserBench local results</h1><p>"+escape(str(profile))+" · "+escape(status)+
          " ("+escape(str(state))+")</p><ul>"+links+"</ul>"
          "<p>No automatic upload. Raw measurements remain in this directory. "
          "These are provisional results, not official scores.</p></html>")
    path=directory/"index.html"
    with path.open("x",encoding="utf-8") as stream:
        stream.write(body)
    return path


def main(argv=None,*,root=ROOT,check=preflight,run=None,open_report=webbrowser.open):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile",choices=("quick","standard","extended"),default="standard")
    p.add_argument("--chemistry",action="store_true")
    p.add_argument("--ac",choices=("yes","no","unknown"),default="unknown")
    p.add_argument("--power-mode",choices=("normal","performance","power-saving","unknown"),default="unknown")
    p.add_argument("--setup-only",action="store_true",help="check environment without running a benchmark")
    p.add_argument("--open",action="store_true",help="open generated local report in the default browser")
    args=p.parse_args(argv)
    if args.chemistry and args.profile=="extended":
        p.error("extended chemistry is not implemented")
    if args.setup_only and args.open:
        p.error("--open requires a benchmark run")
    try:
        info=check(root,args.chemistry)
        print(json.dumps(info,indent=2,ensure_ascii=True),flush=True)
        if args.setup_only:
            print("Setup verified; no benchmark executed.")
            return 0
        print("Keep the machine awake, plugged in if possible, and free of other heavy workloads.",flush=True)
        directory=root/"results"/(args.profile+"-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ"))
        if run is None:
            from laserbench.benchmark_suite import run_suite
            run=run_suite
        try:
            result=run(args.profile,directory,args.chemistry,args.ac,args.power_mode,1800)
        finally:
            if (directory/"manifest.json").is_file():
                try:
                    index=write_index(directory)
                    print(f"Local report: {index}",flush=True)
                    if args.open:
                        open_report(index.resolve().as_uri())
                except (OSError,ValueError,KeyError,webbrowser.Error):
                    print("Report index unavailable; original measurement files are unchanged.",file=sys.stderr)
        return result
    except (ValueError,OSError,subprocess.SubprocessError,ImportError) as exc:
        p.error(str(exc))


if __name__=="__main__":
    raise SystemExit(main())
