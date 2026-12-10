"""Repeat the short participant pilot on a clean locked checkout; local only."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter
from zipfile import ZipFile, ZIP_DEFLATED

from first_run import preflight, ROOT
from laserbench.adaptive_validation import COMMIT
from laserbench.comparison import require, positive
from laserbench.participant_pilot import run_pilot, PROTOCOL, CORE, NATIVE, BUDGET
from laserbench.runner import save_json

KEYS=tuple(f"core/{i}-{p}" for i,p in CORE)+("process/QD02-quick",)+tuple(
    f"native/{i}-{p}" for i,p in NATIVE)+("memory/standard",)


def utc():
    return datetime.now(timezone.utc).isoformat()


def summarize(reports):
    result={}
    for key in KEYS:
        values=[]
        settings=[]
        practical=[]
        states=[]
        walls=[]
        for report in reports:
            row=report.get("metrics",{}).get(key,{})
            states.append(row.get("state","missing"))
            walls.append(row.get("wall_s"))
            eligible=(report.get("state") in ("complete","partial")
                      and report.get("environment_unchanged") is True
                      and row.get("state")=="complete")
            choice=row.get("choice") or {}
            best=choice.get("fastest",{})
            selected=choice.get("recommended",{})
            value=best.get("value",row.get("value"))
            eligible=eligible and positive(value)
            values.append(value if eligible else None)
            settings.append(best.get("parallelism",1) if eligible else None)
            practical.append(selected.get("parallelism",1) if eligible else None)
        valid=[v for v in values if v is not None]
        result[key]={"states":states,"wall_s":walls,"values":values,
            "valid_runs":len(valid),"median":median(valid) if valid else None,
            "max_to_min_ratio":max(valid)/min(valid) if len(valid)>1 else None,
            "fastest_settings":settings,"practical_settings":practical}
    return result


def collect_bundle(directory):
    """Copy only JSON evidence and generated HTML, not SQLite, paths or logs."""
    path=directory/"calibration-evidence.zip"
    entries=[]
    for item in sorted(directory.rglob("*")):
        if item.is_symlink():
            raise ValueError("symlink in calibration directory")
        if item.is_file() and item.suffix in (".json",".html"):
            entries.append(item)
    with ZipFile(path,"x",compression=ZIP_DEFLATED) as out:
        for item in entries:
            out.write(item,item.relative_to(directory).as_posix())
    with ZipFile(path) as z:
        require(z.testzip() is None,"calibration archive integrity failure")
    return path


def calibrate(directory,commit,*,repeats=2,ac="unknown",power_mode="unknown",
              root=ROOT,check=preflight,execute=run_pilot):
    root=Path(root).resolve()
    directory=Path(directory).resolve()
    require(isinstance(commit,str) and COMMIT.fullmatch(commit),"explicit full commit required")
    require(type(repeats) is int and 1<=repeats<=3,"choose 1..3 runs")
    require(ac in ("yes","no","unknown") and power_mode in ("normal","performance","power-saving","unknown"),
            "invalid declared conditions")
    require(not directory.is_relative_to(root),"use an output directory outside checkout")
    info=check(root,False)
    require(info["commit"]==commit,"checkout does not match measurement commit")
    directory.mkdir(parents=True,exist_ok=False)
    report={"kind":"participant-hardware-calibration","revision":1,"protocol":PROTOCOL,
            "scored":False,"started_utc":utc(),"commit":commit,"lock_sha256":info["lock_sha256"],
            "preflight":info,"conditions_self_reported":{"ac":ac,"power_mode":power_mode},
            "requested_runs":repeats,"target_wall_s":BUDGET,"runs":[],"metrics":{},
            "state":"running","reference_selected":False}
    reports=[]
    start=perf_counter()
    def checkpoint():
        report["metrics"]=summarize(reports)
        save_json(report,directory/"calibration.json")
    checkpoint()
    try:
        for i in range(1,repeats+1):
            require(check(root,False)==info,"preflight changed between runs")
            name=f"run-{i:02d}"
            entry={"run":i,"directory":name,"state":"running"}
            report["runs"].append(entry)
            checkpoint()
            print(f"=== Short participant calibration {i}/{repeats} ===",flush=True)
            t0=perf_counter()
            m=execute(directory/name)
            duration=perf_counter()-t0
            require(m["protocol"]==PROTOCOL and m["expected"]==len(KEYS),"pilot protocol mismatch")
            entry.update(state=m["state"],wall_s=duration,within_target=duration<=BUDGET,
                         reported_wall_s=m["wall_s"],valid=m["valid"],expected=m["expected"],
                         environment_unchanged=m.get("environment_unchanged") is True)
            reports.append(m)
            checkpoint()
            if m["state"]=="interrupted":
                report["state"]="interrupted"
                break
            require(check(root,False)==info,"preflight changed during run")
        else:
            report["state"]="complete" if all(e["state"]=="complete" and e["within_target"]
                         and e["valid"]==e["expected"] and e["environment_unchanged"]
                         for e in report["runs"]) else "partial"
    except KeyboardInterrupt:
        report["state"]="interrupted"
    except BaseException:
        report["state"]="error"
        raise
    finally:
        report["finished_utc"]=utc()
        report["wall_s"]=perf_counter()-start
        checkpoint()
    path=collect_bundle(directory)
    # A sidecar avoids circular dependency on the archive digest.
    digest=sha256(path.read_bytes()).hexdigest()
    (directory/"calibration-evidence.sha256").write_text(digest+"  "+path.name+"\n",encoding="ascii")
    print("Local evidence (not uploaded): "+str(path),flush=True)
    return report


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit",required=True)
    p.add_argument("--output-dir",type=Path,required=True)
    p.add_argument("--repeats",type=int,choices=(1,2,3),default=2)
    p.add_argument("--ac",choices=("yes","no","unknown"),default="unknown")
    p.add_argument("--power-mode",choices=("normal","performance","power-saving","unknown"),default="unknown")
    a=p.parse_args(argv)
    try:
        r=calibrate(a.output_dir,a.commit,repeats=a.repeats,ac=a.ac,power_mode=a.power_mode)
    except (OSError,ValueError,KeyError) as exc:
        p.error(str(exc))
    return 130 if r["state"]=="interrupted" else 0 if r["state"] in ("complete","partial") else 1


if __name__=="__main__":
    raise SystemExit(main())
