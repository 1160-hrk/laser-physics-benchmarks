"""Capture and aggregate untimed scientific CI evidence, not score evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from importlib.metadata import version

from laserbench.release_review import catalog, PACKAGE_PINS
from laserbench.registry import get_case

ROOT=Path(__file__).resolve().parents[1]
GROUPS={
    "quantum":("review_quantum.py","untimed-quantum-reference-review",("QD01","QD02","QD03")),
    "optical":("review_optical.py","untimed-optical-reference-review",("NL01","NL02")),
    "parametric":("review_parametric.py","untimed-parametric-reference-review",("OP01","OP02","OP03")),
    "laser":("review_laser.py","untimed-laser-reference-review",("LS01","LS02","LS03")),
    "kernels":("review_kernels.py","untimed-kernel-reference-review",("NM01","NM02","NM03","NM04","NM05")),
}
MAX_BYTES=1024*1024


def require(ok,message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def read_json(raw):
    require(len(raw)<=MAX_BYTES,"oversized evidence")
    def unique(pairs):
        d={}
        for k,v in pairs:
            require(k not in d,"duplicate JSON key")
            d[k]=v
        return d
    obj=json.loads(raw,object_pairs_hook=unique)
    canonical(obj) # rejects nonfinite numeric values
    require(isinstance(obj,dict),"expected JSON object")
    return obj


def provenance():
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()
    commit=git("rev-parse","HEAD")
    require(re.fullmatch("[0-9a-f]{40}",commit) is not None,"invalid checkout")
    require(not git("status","--porcelain"),"clean checkout required")
    packages={name:version(name) for name in PACKAGE_PINS}
    require(packages==PACKAGE_PINS,"dependency versions differ from reviewed pins")
    require(sys.version_info[:2]==(3,12),"Python 3.12 required")
    return {"commit":commit,"lock_sha256":digest((ROOT/"uv.lock").read_bytes()),
            "catalog_sha256":catalog()["catalog_sha256"],"packages":packages}


def validate_report(group,report):
    _,kind,ids=GROUPS[group]
    require(report.get("kind")==kind and type(report.get("schema_version")) is int
            and report["schema_version"]==1 and report.get("official") is False
            and report.get("passed") is True,"unexpected or failed review")
    rows=report.get("rows")
    require(isinstance(rows,list),"missing rows")
    expected={(i,"standard",1.) for i in ids}
    if group=="quantum":
        expected|={(i,"quick",s) for i in ids for s in (1.,.1)}
    seen=set()
    for row in rows:
        require(isinstance(row,dict),"invalid row")
        scale=row.get("solver_tolerance_scale",1.)
        require(type(scale) in (int,float),"invalid tolerance scale")
        key=(row.get("id"),row.get("profile"),scale)
        require(key in expected and key not in seen,"unexpected or duplicate review row")
        seen.add(key)
        case=get_case(key[0],key[1])
        tol=case.parameters.get("validation_tol",1e-10)
        require(type(row.get("validation_tol")) in (float,int) and row["validation_tol"]==tol,
                "validation tolerance mismatch")
        require(row.get("passed") is True and row.get("production_validator_passed") is True,
                "row did not pass")
    require(seen==expected,"incomplete review coverage")
    return sorted((get_case(i,"standard").metadata() for i in ids),key=lambda x:x["id"])


def capture(group,output):
    before=provenance()
    script,_,_=GROUPS[group]
    completed=subprocess.run([sys.executable,str(ROOT/"scripts"/script)],cwd=ROOT,
                             stdout=subprocess.PIPE,check=False,timeout=540)
    # Print original report to CI logs even if a numerical gate fails.
    sys.stdout.buffer.write(completed.stdout)
    sys.stdout.flush()
    require(completed.returncode==0,"reference script failed")
    report=read_json(completed.stdout)
    identities=validate_report(group,report)
    require(before==provenance(),"checkout or contract changed")
    envelope={"schema_version":1,"kind":"scientific-review-evidence","group":group,
              "provenance":before,"standard_identities":identities,
              "report":report,"report_sha256":digest(canonical(report))}
    write(output,envelope)


def combine(inputs,expected_provenance):
    require(set(inputs)==set(GROUPS),"all five groups required")
    groups={}
    ids=[]
    for group in sorted(GROUPS):
        raw=inputs[group]
        envelope=read_json(raw)
        require(envelope.get("kind")=="scientific-review-evidence"
                and type(envelope.get("schema_version")) is int and envelope["schema_version"]==1
                and envelope.get("group")==group,"invalid envelope")
        require(envelope.get("provenance")==expected_provenance,"mixed or stale provenance")
        report=envelope.get("report")
        require(isinstance(report,dict),"missing report")
        require(envelope.get("report_sha256")==digest(canonical(report)),"report digest mismatch")
        identities=validate_report(group,report)
        require(envelope.get("standard_identities")==identities,"case identity mismatch")
        ids.extend(x["id"] for x in identities)
        groups[group]={"evidence_sha256":digest(raw),"report_sha256":envelope["report_sha256"],
                       "standard_identities":identities,"report":report}
    current=sorted(c["id"] for c in catalog()["cases"] if c["profile"]=="standard"
                   and c["category"] not in ("quantum-chemistry","infrastructure"))
    require(sorted(ids)==current and len(ids)==16,"Standard core coverage mismatch")
    return {"schema_version":1,"kind":"standard-scientific-review-summary","official":False,
            "passed":True,"provenance":expected_provenance,"standard_cases":sorted(ids),
            "groups":groups,
            "limitations":["Untimed supplemental checks on the discrete synthetic models.",
                           "Not experimental validation, target-machine calibration, or hardware scores.",
                           "Digests and recorded provenance are consistency checks, not signatures.",
                           "No official release authorization or frozen reference."]}


def write(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf-8") as f:
        json.dump(obj,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="operation",required=True)
    cap=sub.add_parser("capture")
    cap.add_argument("--group",choices=GROUPS,required=True)
    cap.add_argument("--output",type=Path,required=True)
    agg=sub.add_parser("combine")
    agg.add_argument("--input-dir",type=Path,required=True)
    agg.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.operation=="capture":
        capture(args.group,args.output)
    else:
        # Flat filenames after artifact download; reject extras rather than
        # silently ignoring incomplete or unexpected evidence groups.
        paths={p.stem:p for p in args.input_dir.glob("*.json")}
        require(set(paths)==set(GROUPS),"unexpected evidence filenames")
        inputs={}
        for group,path in paths.items():
            with path.open("rb") as f:
                inputs[group]=f.read(MAX_BYTES+1)
        result=combine(inputs,provenance())
        write(args.output,result)
        print("Supplemental Standard numerical review: all 16 cases passed; not official scoring.")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
