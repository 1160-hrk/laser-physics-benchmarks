"""Repeat the short participant pilot on a clean locked checkout; local only."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from math import isclose
from pathlib import Path
from statistics import median
from time import perf_counter
from zipfile import ZipFile, ZIP_DEFLATED

from first_run import preflight, ROOT
from laserbench.adaptive_validation import COMMIT
from laserbench.comparison import require, positive
from laserbench.participant_pilot import run_pilot, PROTOCOL, CORE, NATIVE, BUDGET
from laserbench.runner import save_json
from laserbench.participant_validation import pack, inspect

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
        near_best=[]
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
            near_best.append(choice.get("near_best_settings") if eligible and choice else None)
        valid=[v for v in values if v is not None]
        result[key]={"states":states,"wall_s":walls,"values":values,
            "valid_runs":len(valid),"median":median(valid) if valid else None,
            "max_to_min_ratio":max(valid)/min(valid) if len(valid)>1 else None,
            "fastest_settings":settings,"practical_settings":practical,
            "near_best_settings_by_run":near_best}
    return result


def review_repeatability(metrics, requested_runs):
    """Provisional review flags, not a scoring or release authorization."""
    rows={}
    for key in KEYS:
        m=metrics[key]
        ratio=m["max_to_min_ratio"]
        coverage=m["valid_runs"]==requested_runs and requested_runs>=2
        rate_state=("insufficient" if not coverage or not positive(ratio) else
                    "within_review_band" if ratio<=1.05 else "review")
        parallel=not key.startswith("core/")
        sets=m["near_best_settings_by_run"]
        common=None
        if parallel and coverage and all(isinstance(v,list) and v for v in sets):
            common=sorted(set.intersection(*(set(v) for v in sets)))
        settings_state=("not_applicable" if not parallel else
                        "insufficient" if common is None else
                        "common_confirmed_setting" if common else "review")
        rows[key]={"performance":rate_state,"parallel_settings":settings_state,
                   "common_confirmed_near_best_settings":common,
                   "recommended_setting_identical":(
                       len(set(m["practical_settings"]))==1 if parallel and coverage else None)}
    return {"kind":"provisional-repeatability-review","max_to_min_review_ratio":1.05,
            "minimum_repetitions":2,"metrics":rows,
            "review_required":any(r["performance"]!="within_review_band" or
                r["parallel_settings"] not in ("not_applicable","common_confirmed_setting")
                for r in rows.values()),
            "release_approved":False}


def replay_run(directory, report, commit, lock):
    """Check local results against the same independent replay used by ranking."""
    archive=directory/"participant-submission.zip"
    pack(directory,archive)
    projection=inspect(archive.read_bytes(),approved_commit=commit,approved_lock=lock)
    compare_projection(report,projection)
    save_json(projection,directory/"participant-projection.json")
    return projection


def compare_projection(report, projection):
    """Compare local eligibility and choices with replayed raw evidence."""
    require(set(projection["metrics"])==set(KEYS)
            and projection["expected"]==report["expected"]
            and projection["valid"]==report["valid"],"replay coverage mismatch")
    for key in KEYS:
        local=report["metrics"].get(key,{})
        verified=projection["metrics"][key]
        eligible=local.get("state")=="complete"
        require(eligible==(verified["state"]=="valid"),"replay metric eligibility mismatch")
        if not eligible:
            continue
        choice=local.get("choice") or {}
        value=choice.get("fastest",{}).get("value",local.get("value"))
        require(positive(value) and isclose(value,verified["value"],rel_tol=1e-12,abs_tol=0.),
                "replay metric value mismatch")
        if choice:
            require(choice["fastest"]["parallelism"]==verified["parallelism"]
                    and choice["recommended"]["parallelism"]==verified["recommended_parallelism"]
                    and choice["near_best_settings"]==verified["choice"]["near_best_settings"],
                    "replay recommendation mismatch")


def collect_bundle(directory):
    """Retain raw evidence and exact submission bytes, not DBs or logs."""
    path=directory/"calibration-evidence.zip"
    entries=[]
    for item in sorted(directory.rglob("*")):
        if item.is_symlink():
            raise ValueError("symlink in calibration directory")
        relative=item.relative_to(directory)
        is_submission=(len(relative.parts)==2 and relative.parts[0].startswith("run-")
                       and item.name=="participant-submission.zip")
        if item.is_file() and (item.suffix in (".json",".html") or is_submission):
            entries.append(item)
    with ZipFile(path,"x",compression=ZIP_DEFLATED) as out:
        for item in entries:
            out.write(item,item.relative_to(directory).as_posix())
    with ZipFile(path) as z:
        require(z.testzip() is None,"calibration archive integrity failure")
    return path


def calibrate(directory,commit,*,repeats=2,ac="unknown",power_mode="unknown",
              root=ROOT,check=preflight,execute=run_pilot,verify=replay_run):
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
    report={"kind":"participant-hardware-calibration","revision":3,"protocol":PROTOCOL,
            "scored":False,"started_utc":utc(),"commit":commit,"lock_sha256":info["lock_sha256"],
            "preflight":info,"conditions_self_reported":{"ac":ac,"power_mode":power_mode},
            "requested_runs":repeats,"target_wall_s":BUDGET,"runs":[],"metrics":{},
            "state":"running","reference_selected":False}
    reports=[]
    start=perf_counter()
    def checkpoint():
        report["metrics"]=summarize(reports)
        report["repeatability_review"]=review_repeatability(report["metrics"],repeats)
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
            entry["replay_state"]="unavailable"
            if m["state"] in ("complete","partial"):
                try:
                    projection=verify(directory/name,m,commit,info["lock_sha256"])
                    entry.update(replay_state="verified",archive_sha256=projection["archive_sha256"])
                except (OSError,ValueError,KeyError,TypeError,AttributeError,RuntimeError,OverflowError):
                    # Preserve all raw evidence but never admit a failed replay
                    # to calibration repeatability or a reference candidate.
                    entry["replay_state"]="rejected"
            if entry["replay_state"]=="verified":
                reports.append(m)
            else:
                reports.append({**m,"state":"replay_unverified"})
            checkpoint()
            if m["state"]=="interrupted":
                report["state"]="interrupted"
                break
            require(check(root,False)==info,"preflight changed during run")
        else:
            report["state"]="complete" if all(e["state"]=="complete" and e["within_target"]
                         and e["valid"]==e["expected"] and e["environment_unchanged"]
                         and e["replay_state"]=="verified"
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
