"""Unscored hybrid process/native-thread throughput diagnostic.

Fixed workload, bounded nominal CPU and memory demand, independent warmed
pools per trial. Timed scope is batch dispatch through validated result
receipt; startup and journal writes excluded. Not a global optimum claim.
"""
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from .capacity import worker_grid, SCREEN_SECONDS, CONFIRM_SECONDS, CONFIRM_REPEATS
from .comparison import single_metric, identity, positive
from .environment import metadata
from .cpu_scope import describe_cpu_scope
from .parallel import cpu_limit, WORKER_HEADROOM, stop_on_interrupt
from .registry import get_case
from .runner import save_json
from .warm_pool import WarmPool, ProtocolError

WORKLOADS = (("NM01", "standard"), ("NM04", "extended"))
PROTOCOL = "hybrid-fixed-job-batch-wall-v1"


def available_memory():
    import psutil
    return int(psutil.virtual_memory().available)


def grid(cpu, physical, memory_workers):
    """Full process/thread axes plus CPU-filling and physical-count splits.

    The grid grows logarithmically, not quadratically in logical CPUs.
    Memory constraints apply to processes, not requested thread count.
    """
    if type(cpu) is not int or cpu < 1 or type(memory_workers) is not int or memory_workers < 0:
        raise ValueError("invalid resource bounds")
    if not memory_workers:
        return []
    points = {(p, 1) for p in worker_grid(min(cpu, memory_workers), physical)}
    for t in worker_grid(cpu, physical):
        points.add((1, t))
        points.add((min(cpu // t, memory_workers), t))
        if type(physical) is int and 1 <= physical <= cpu and t <= physical:
            points.add((min(physical // t, memory_workers), t))
    return sorted(points, key=lambda pt: (pt[1], pt[0]))


def finalists(rates):
    # Preserve best on each axis, plus two best overall; no imputed values.
    order = lambda pt: (-rates[pt], pt[0]*pt[1], pt[0], pt[1])
    selected = set(sorted(rates, key=order)[:2])
    for axis in (lambda pt: pt[1] == 1, lambda pt: pt[0] == 1,
                 lambda pt: pt[0] > 1 and pt[1] > 1):
        subset = [pt for pt in rates if axis(pt)]
        if subset:
            selected.add(min(subset, key=order))
    if (1, 1) in rates:
        selected.add((1, 1))
    return sorted(selected, key=lambda pt: (pt[1], pt[0]))


def job_valid(case, row, threads):
    if (identity(row["case"]) != identity(case.metadata()) or
            row.get("requested_native_threads") != threads or
            row.get("requested_repeats") != 1 or row.get("requested_warmup") is not False or
            row.get("native_observation", {}).get("requested_threads") != threads):
        return False
    # For BLAS, an observed pool mismatch is an explicit failed control
    # check. FFT worker arguments are explicit and unrelated BLAS pools
    # are still recorded but not used to infer FFT concurrency.
    if case.id == "NM01" and row["native_observation"].get("pool_observation") == "reported_mismatch":
        return False
    value, _ = single_metric(row)
    return value is not None


def measure(case, processes, threads, seconds, timeout, journal, *, cpu,
            memory=available_memory, pool_factory=WarmPool, stopped=lambda: False):
    if not all(type(n) is int and n > 0 for n in (processes,threads,cpu)) or processes*threads > cpu:
        raise ValueError("hybrid CPU budget exceeded")
    if not positive(seconds) or not positive(timeout):
        raise ValueError("positive trial duration and timeout required")
    available = memory()
    per = case.estimated_bytes + WORKER_HEADROOM
    result = {"processes":processes,"threads_per_process":threads,"nominal_threads":processes*threads,
              "target_active_s":seconds,"timeout_s":timeout,"available_bytes":available,
              "memory_budget_bytes":available//2,"estimated_bytes_per_process":per,
              "state":"running","valid_jobs":0,"attempted_jobs":0,"elapsed_s":0.,
              "jobs_per_s":None,"batches":0,"startup":None}
    if processes*per > available//2:
        result.update(state="skipped",reason="memory_budget")
        return result
    try:
        with Path(journal).open("x",encoding="utf-8") as log:
            with pool_factory(case,processes,timeout,fixed=True,threads=threads) as pool:
                result["startup"]=pool.startup
                while result["elapsed_s"] < seconds and not stopped():
                    first = result["attempted_jobs"]
                    t0 = perf_counter()
                    rows = pool.batch(list(range(first,first+processes)))
                    dt = perf_counter()-t0
                    if len(rows) != processes:
                        raise ProtocolError("incomplete batch")
                    valid = sum(job_valid(case,r,threads) for r in rows)
                    result["elapsed_s"] += dt
                    result["valid_jobs"] += valid
                    result["attempted_jobs"] += len(rows)
                    result["batches"] += 1
                    log.write(json.dumps({"first_job":first,"elapsed_s":dt,"jobs":rows},allow_nan=False)+"\n")
                    log.flush()
                    if valid != len(rows):
                        result.update(state="invalid",reason="job_validation_or_control")
                        break
                else:
                    if stopped():
                        result.update(state="interrupted",reason="interrupt")
                    elif result["valid_jobs"] > 0 and result["elapsed_s"] >= seconds:
                        result.update(state="completed",jobs_per_s=result["valid_jobs"]/result["elapsed_s"])
                    else:
                        result.update(state="invalid",reason="incomplete_duration")
    except (OSError,TimeoutError,ProtocolError,MemoryError) as exc:
        result.update(state="error",reason=type(exc).__name__,jobs_per_s=None)
    return result


def rate(row, pt, seconds):
    if (row.get("state")!="completed" or row.get("processes")!=pt[0] or
            row.get("threads_per_process")!=pt[1] or row.get("target_active_s")!=seconds or
            not positive(row.get("elapsed_s")) or row["elapsed_s"]<seconds or
            type(row.get("valid_jobs")) is not int or row["valid_jobs"]<=0 or
            row["valid_jobs"]!=row.get("attempted_jobs") or row["valid_jobs"]%pt[0] or
            row.get("batches")!=row["valid_jobs"]//pt[0] or not positive(row.get("jobs_per_s"))):
        return None
    import math
    v=row["valid_jobs"]/row["elapsed_s"]
    return v if math.isclose(v,row["jobs_per_s"],rel_tol=1e-12) else None


def run_hybrid_capacity(output_dir, timeout=1800, *, environment=metadata,
                        scope=describe_cpu_scope, available=cpu_limit,
                        memory=available_memory, execute=measure):
    if type(timeout) is not int or timeout < 1:
        raise ValueError("positive integer timeout required")
    root=Path(output_dir)
    root.mkdir(parents=True,exist_ok=False)
    env=environment()
    cpu=available()
    report={"kind":"hybrid-capacity-candidate","revision":1,"scored":False,
            "protocol":PROTOCOL,"environment":env,"cpu_scope":scope(),"cpu_limit":cpu,
            "screen_seconds":SCREEN_SECONDS,"confirm_seconds":CONFIRM_SECONDS,
            "confirm_repeats":CONFIRM_REPEATS,"timeout_s":timeout,"cases":[],"state":"running"}
    start=perf_counter()
    def checkpoint():
        save_json(report,root/"hybrid-capacity.json")
    checkpoint()
    try:
        with stop_on_interrupt() as stop:
            for ident,profile in WORKLOADS:
                case=get_case(ident,profile)
                limit=min(cpu,memory()//2//(case.estimated_bytes+WORKER_HEADROOM))
                points=grid(cpu,env.get("physical_cpus"),limit)
                result={"case":case.metadata(),"initial_memory_worker_limit":limit,
                        "grid":[list(pt) for pt in points],"trials":[],"confirmed":[],
                        "best_confirmed":None,"state":"running"}
                report["cases"].append(result)
                def trial(pt,phase,i,seconds):
                    if stop[0]:
                        raise KeyboardInterrupt
                    p,t=pt
                    name=f"{ident}-{profile}-{phase}-{p}p-{t}t-{i}"
                    print(f"Hybrid {ident}/{profile} {phase}: {p} processes x {t} requested threads",flush=True)
                    row=execute(case,p,t,seconds,timeout,root/(name+".jsonl"),
                                cpu=cpu,memory=memory,stopped=lambda:stop[0])
                    save_json(row,root/(name+".json"))
                    value=rate(row,pt,seconds)
                    result["trials"].append({"phase":phase,"processes":p,"threads_per_process":t,
                        "jobs_per_s":value,"state":row["state"],"report":name+".json"})
                    checkpoint()
                    if row["state"]=="interrupted" or stop[0]:
                        raise KeyboardInterrupt
                    return value
                rates={}
                for pt in points:
                    value=trial(pt,"screen",1,SCREEN_SECONDS)
                    if value is not None:
                        rates[pt]=value
                selected=finalists(rates)
                result["finalists"]=[list(pt) for pt in selected]
                samples={pt:[] for pt in selected}
                for i in range(CONFIRM_REPEATS):
                    for pt in selected if i%2==0 else reversed(selected):
                        samples[pt].append(trial(pt,"confirm",i+1,CONFIRM_SECONDS))
                for (p,t),values in samples.items():
                    if all(v is not None for v in values):
                        result["confirmed"].append({"processes":p,"threads_per_process":t,
                            "samples_jobs_per_s":values,"median_jobs_per_s":median(values)})
                confirmed=result["confirmed"]
                def best(rows):
                    return min(rows,key=lambda r:(-r["median_jobs_per_s"],
                        r["processes"]*r["threads_per_process"],r["processes"],r["threads_per_process"])) if rows else None
                result["best_confirmed"]=best(confirmed)
                result["best_process_only"]=best([r for r in confirmed if r["threads_per_process"]==1])
                result["best_thread_only"]=best([r for r in confirmed if r["processes"]==1])
                result["best_mixed"]=best([r for r in confirmed if r["processes"]>1 and r["threads_per_process"]>1])
                result["state"]="completed" if confirmed else "unavailable"
                checkpoint()
        count=sum(r["best_confirmed"] is not None for r in report["cases"])
        report["state"]="completed" if count==len(WORKLOADS) else "partial" if count else "unavailable"
    except KeyboardInterrupt:
        report["state"]="interrupted"
        if report["cases"] and report["cases"][-1]["state"]=="running":
            report["cases"][-1]["state"]="interrupted"
    except BaseException:
        report["state"]="error"
        raise
    finally:
        report["wall_s"]=perf_counter()-start
        report["environment_after"]=environment()
        checkpoint()
    return report
