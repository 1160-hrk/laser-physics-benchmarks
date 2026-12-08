"""Local, reproducible machine calibration; never sends results to a server."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter
from zipfile import ZIP_DEFLATED, ZipFile

from laserbench.cli import main as laserbench
from laserbench.environment import metadata
from laserbench.runner import save_json


def utc():
    return datetime.now(timezone.utc).isoformat()


def commands(phase):
    smoke = ("smoke", ["run","--profile","smoke","--threads","1",
                      "--repeats","1","--no-warmup","--timeout","1800"])
    if phase=="smoke":
        return [smoke]
    return [
        smoke,
        ("single",["run","--profile",phase,"--threads","1","--repeats","3","--timeout","1800"]),
        ("native4",["run","--profile",phase,"--category","numerical-kernels",
                    "--threads","4","--repeats","3","--timeout","1800"]),
        ("sweep",["sweep","--benchmark","QD01","--profile",phase,
                  "--workers","1,2,4,8,auto","--timeout","1800"]),
    ]


def bundle(directory, names):
    # Explicit allowlist: no journal, logs, host paths, scratch or credentials.
    path=directory/"calibration.zip"
    with ZipFile(path,"w",compression=ZIP_DEFLATED) as z:
        for name in names:
            source=directory/name
            if source.is_file():
                z.write(source,arcname=name)
    return path


def calibrate(phase,directory,ac,power_mode,invoke=laserbench,environment=metadata,
              root=None):
    root=Path(root) if root is not None else Path(__file__).resolve().parents[1]
    env=environment()
    lock=root/"uv.lock"
    if not lock.is_file():
        raise ValueError("uv.lock is missing; use the verified calibration checkout")
    git=env.get("git",{})
    if not git.get("commit") or git.get("dirty") is not False:
        raise ValueError("calibration requires a clean editable Git checkout")
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=False)
    manifest={"schema_version":1,"kind":"machine-calibration","phase":phase,
              "started_utc":utc(),"environment":env,
              "lock_sha256":sha256(lock.read_bytes()).hexdigest(),
              "conditions_self_reported":{"ac":ac,"power_mode":power_mode},
              "official_score":False,"steps":[],"state":"running"}
    names=["manifest.json"]
    def checkpoint():
        save_json(manifest,directory/"manifest.json")
    checkpoint()
    try:
        for label,argv in commands(phase):
            name=label+".json"
            entry={"name":label,"arguments":argv+["--output",name],"status":"running"}
            manifest["steps"].append(entry)
            checkpoint()
            if label=="native4" and (env.get("logical_cpus") or 0)<4:
                entry.update(status="skipped",reason="fewer_than_four_logical_cpus")
                checkpoint()
                continue
            print(f"\n=== {label} ===",flush=True)
            start=perf_counter()
            try:
                code=invoke(argv+["--output",str(directory/name)])
            except SystemExit as exc:
                code=exc.code if isinstance(exc.code,int) else 1
            entry.update(exit_code=code,status="passed" if code==0 else "nonzero",
                         wall_s=perf_counter()-start)
            if (directory/name).is_file():
                names.append(name)
                entry["sha256"]=sha256((directory/name).read_bytes()).hexdigest()
            checkpoint()
            if label=="smoke" and code!=0:
                manifest["state"]="smoke_failed"
                break
        else:
            manifest["state"]=("completed_with_issues" if any(
                s["status"]=="nonzero" for s in manifest["steps"]) else "completed")
    except KeyboardInterrupt:
        manifest["state"]="interrupted"
        if manifest["steps"] and manifest["steps"][-1]["status"]=="running":
            manifest["steps"][-1]["status"]="interrupted"
    except BaseException:
        manifest["state"]="error"
        raise
    finally:
        # Include any JSON already finalized by the runner, even on interrupt.
        for label,_ in commands(phase):
            name=label+".json"
            if (directory/name).is_file() and name not in names:
                names.append(name)
        manifest["finished_utc"]=utc()
        manifest["environment_after"]=environment()
        checkpoint()
        path=bundle(directory,names)
        print(f"Local calibration bundle: {path}",flush=True)
    return 0 if manifest["state"]=="completed" else 130 if manifest["state"]=="interrupted" else 1


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--phase",choices=("smoke","quick","standard"),default="quick")
    p.add_argument("--output-dir",type=Path,required=True)
    p.add_argument("--ac",choices=("yes","no","unknown"),default="unknown")
    p.add_argument("--power-mode",choices=("normal","performance","power-saving","unknown"),
                   default="unknown")
    a=p.parse_args(argv)
    if sys.version_info[:2]!=(3,12):
        p.error("Python 3.12 is required")
    try:
        return calibrate(a.phase,a.output_dir,a.ac,a.power_mode)
    except (OSError,ValueError) as exc:
        p.error(str(exc))


if __name__=="__main__":
    raise SystemExit(main())
