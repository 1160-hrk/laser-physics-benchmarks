"""Measure or compare local BLAS environments without changing any packages."""
import argparse
import json
from pathlib import Path
import re
import sys

from first_run import ROOT, preflight, git, committed_lock
from laserbench import environment as source_environment
from laserbench.blas_diagnostic import FAMILIES, characterize_blas, compare
from laserbench.environment import metadata
from laserbench.runner import save_json


def observed_environment():
    env = metadata()
    # Record conda package identity, not arbitrary package URLs or local paths.
    directory = Path(sys.prefix)/"conda-meta"
    inventory = []
    for path in sorted(directory.glob("*.json")):
        row = json.loads(path.read_text(encoding="utf-8"))
        item = {}
        for key in ("name","version","build","subdir","sha256","md5"):
            value = row.get(key)
            item[key] = value if isinstance(value,str) and re.fullmatch(
                r"[A-Za-z0-9_.+!-]{1,128}",value) else None
        inventory.append(item)
    env["conda_inventory"] = inventory if directory.is_dir() else None
    return env


def candidate_preflight():
    # The conda diagnostic is a source-only runtime, not an installed v4
    # package. PYTHONPATH must point at this exact checkout.
    env = metadata()
    commit = git(ROOT,"rev-parse","HEAD")
    if (git(ROOT,"status","--porcelain","--untracked-files=all")
            or env["git"] != {"commit":commit,"dirty":False}
            or Path(source_environment.__file__).resolve() != ROOT/"src"/"laserbench"/"environment.py"
            or not (Path(sys.prefix)/"conda-meta").is_dir()
            or sys.version_info[:2] != (3,12)):
        raise ValueError("clean source-only conda candidate required")
    pins = {"numpy":"2.2.6","scipy":"1.15.2","psutil":"7.0.0","threadpoolctl":"3.7.0"}
    if any(env["packages"].get(k)!=v for k,v in pins.items()):
        raise ValueError("candidate package versions differ from diagnostic pins")
    return {"commit":commit,"lock_sha256":committed_lock(ROOT,commit),
            "packages":pins,"runtime_profile":"conda-candidate-v2"}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command",required=True)
    run = sub.add_parser("measure")
    run.add_argument("--commit",required=True)
    run.add_argument("--family",required=True,choices=FAMILIES)
    run.add_argument("--runtime-profile",choices=("uv-default","conda-candidate-v2"),default="uv-default")
    run.add_argument("--output-dir",required=True,type=Path)
    run.add_argument("--budget",type=int,default=900)
    run.add_argument("--worker-timeout",type=int,default=60)
    run.add_argument("--tiers",type=int,choices=(1,2,3,4),default=3)
    cmp = sub.add_parser("compare")
    cmp.add_argument("--left",type=Path,required=True)
    cmp.add_argument("--right",type=Path,required=True)
    cmp.add_argument("--output",type=Path,required=True)
    a = p.parse_args(argv)
    try:
        output = (a.output_dir if a.command=="measure" else a.output).resolve()
        if output.is_relative_to(ROOT.resolve()) or output.exists():
            raise ValueError("use a new output path outside the checkout")
        if a.command=="compare":
            report = compare(a.left,a.right)
            save_json(report,output)
            print("Local comparison: "+str(output),flush=True)
            return 0
        info = (candidate_preflight() if a.runtime_profile=="conda-candidate-v2"
                else preflight(ROOT,False))
        info["runtime_profile"] = a.runtime_profile
        if info["commit"]!=a.commit:
            raise ValueError("measurement checkout mismatch")
        info["lock_scope"]="source uv.lock identity only; alternative runtime builds not locked by uv"
        report=characterize_blas(output,family=a.family,provenance=info,
            tiers=a.tiers,budget_s=a.budget,worker_timeout_s=a.worker_timeout,
            environment=observed_environment)
    except (OSError,ValueError,KeyError) as exc:
        p.error(str(exc))
    print("Local report: "+str(output/"native-map.html"),flush=True)
    print("State: "+report["state"],flush=True)
    return 130 if report["state"]=="interrupted" else 0


if __name__=="__main__":
    raise SystemExit(main())
