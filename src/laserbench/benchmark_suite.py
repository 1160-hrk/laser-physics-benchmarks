"""Convenient local benchmark suite; preserves individual workload identities."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import time, perf_counter
from zipfile import ZipFile, ZIP_DEFLATED

from .environment import metadata
from .registry import cases, get_case
from .runner import run_case, save_json
from .parallel import run_parallel, cpu_limit, PROFILE_JOBS
from .comparison import single_metric, parallel_metric, chemistry_path_signature
from .reporting import render, save_report
from .guidance import NATIVE_PROBES, build_guidance, render_guidance


def utc():
    return datetime.now(timezone.utc).isoformat()


def sweep_options(env, available_cpus):
    """Use physical count only when known, feasible, and distinct from auto."""
    options=["1"]
    physical=env.get("physical_cpus")
    if type(physical) is int and 1<physical<available_cpus:
        options.append(str(physical))
    if available_cpus>1:
        options.append("auto")
    return options


def run_suite(profile, output_dir, chemistry=False, ac="unknown", power_mode="unknown",
              timeout=1800, *, environment=metadata, serial=run_case,
              parallel=run_parallel, available_cpus=cpu_limit):
    if profile not in ("quick","standard","extended"):
        raise ValueError("unknown benchmark suite profile")
    if profile=="extended" and chemistry:
        raise ValueError("extended chemistry is not implemented")
    if timeout<=0:
        raise ValueError("timeout must be positive")
    env=environment()
    directory=Path(output_dir)
    directory.mkdir(parents=True,exist_ok=False)
    lock=Path(__file__).resolve().parents[2]/"uv.lock"
    selected=[c for c in cases() if c.profile==profile and c.category!="quantum-chemistry"
              and c.category!="infrastructure"]
    optional=[c for c in cases() if c.profile==profile and c.category=="quantum-chemistry"] if chemistry else []
    repeats=1 if profile=="extended" else 3
    groups=[("core",selected)]
    if optional:
        groups.append(("chemistry",optional))
    cpu=available_cpus() if profile=="standard" else 1
    options=sweep_options(env,cpu) if profile=="standard" else []
    probe_threads=min(4,cpu) if cpu>1 else None
    probe_cases=[c for c in selected if c.id in NATIVE_PROBES] if probe_threads else []
    results={}
    manifest={"schema_version":1,"kind":"benchmark-suite","suite_revision":1,
              "profile":profile,"scored":False,"started_utc":utc(),"environment":env,
              "lock_sha256":sha256(lock.read_bytes()).hexdigest() if lock.is_file() else None,
              "conditions_self_reported":{"ac":ac,"power_mode":power_mode},
              "chemistry_requested":chemistry,"state":"running","steps":[],
              "plan":{"serial_threads":1,"serial_repeats":repeats,"serial_warmup":True,
                      "core_cases":[c.id for c in selected],
                      "chemistry_cases":[c.id for c in optional],
                      "native_probe_cases":[c.id for c in probe_cases],
                      "native_probe_threads":probe_threads,
                      "parallel":{"case":"QD02","profile":"quick","engine":"warm",
                                  "target_jobs":PROFILE_JOBS["quick"],"workers":options}
                                  if options else None,"timeout_s":timeout}}
    names=["core.json","chemistry.json","native.json","parallel.json","guidance.json"]
    start=perf_counter()
    def checkpoint():
        save_json(manifest,directory/"manifest.json")
    checkpoint()
    issues=False
    try:
        for name,group in groups:
            entry={"name":name,"status":"running","completed_cases":0,"expected_cases":len(group)}
            manifest["steps"].append(entry)
            checkpoint()
            result={"schema_version":1,"started_unix_s":time(),
                    "environment":environment(),"cases":[]}
            results[name]=result
            for i,case in enumerate(group,1):
                print(f"[{name} {i}/{len(group)}] {case.id}",flush=True)
                row=serial(case,repeats=repeats,threads=1,timeout=timeout,warmup=True)
                result["cases"].append(row)
                save_json(result,directory/(name+".json"))
                entry["completed_cases"]=i
                checkpoint()
                print(f"  {row['status']}",flush=True)
            valid=all(single_metric(row)[1] is None and chemistry_path_signature(row)[1] is None
                      for row in result["cases"])
            entry["status"]="passed" if valid else "issues"
            issues |= not valid
            save_report(render(result,"html"),directory/(name+".html"))
            checkpoint()
        if probe_cases:
            entry={"name":"native","status":"running","completed_cases":0,"expected_cases":len(probe_cases)}
            manifest["steps"].append(entry)
            checkpoint()
            result={"schema_version":1,"started_unix_s":time(),"environment":environment(),"cases":[]}
            results["native"]=result
            for i,case in enumerate(probe_cases,1):
                print(f"[native {i}/{len(probe_cases)}] {case.id}: {probe_threads} requested threads",flush=True)
                row=serial(case,repeats=repeats,threads=probe_threads,timeout=timeout,warmup=True)
                result["cases"].append(row)
                save_json(result,directory/"native.json")
                entry["completed_cases"]=i
                checkpoint()
            entry["status"]="passed" if all(single_metric(r)[1] is None for r in result["cases"]) else "issues"
            issues |= entry["status"]=="issues"
            save_report(render(result,"html"),directory/"native.html")
            checkpoint()
        if options:
            entry={"name":"parallel","status":"running"}
            manifest["steps"].append(entry)
            checkpoint()
            print("Parallel QD02 Quick (fixed 32 jobs per worker option)",flush=True)
            result=parallel("sweep",get_case("QD02","quick"),options,PROFILE_JOBS["quick"],
                            timeout,directory/"parallel.json",engine="warm")
            results["parallel"]=result
            valid=len(result["configurations"])==len(options) and all(
                parallel_metric(result,row)[2] is None for row in result["configurations"])
            entry["status"]="passed" if valid else "issues"
            issues |= not valid
            save_report(render(result,"html"),directory/"parallel.html")
            checkpoint()
        guidance=build_guidance(results["core"],results.get("chemistry"),results.get("native"),results.get("parallel"))
        save_json(guidance,directory/"guidance.json")
        save_report(render_guidance(guidance),directory/"guidance.html")
        manifest["state"]="completed_with_issues" if issues else "completed"
    except KeyboardInterrupt:
        manifest["state"]="interrupted"
        if manifest["steps"] and manifest["steps"][-1]["status"]=="running":
            manifest["steps"][-1]["status"]="interrupted"
    except BaseException:
        manifest["state"]="error"
        raise
    finally:
        manifest["environment_after"]=environment()
        manifest["finished_utc"]=utc()
        manifest["wall_s"]=perf_counter()-start
        manifest["files"]={name:sha256((directory/name).read_bytes()).hexdigest()
                           for name in names if (directory/name).is_file()}
        checkpoint()
        with ZipFile(directory/"benchmark.zip","x",compression=ZIP_DEFLATED) as z:
            z.write(directory/"manifest.json","manifest.json")
            for name in manifest["files"]:
                z.write(directory/name,name)
        print(f"Local benchmark bundle: {directory/'benchmark.zip'}",flush=True)
    return 0 if manifest["state"]=="completed" else 130 if manifest["state"]=="interrupted" else 1
