"""Local finite-job mixed parallel tuning, independent of ranking evidence."""
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from .comparison import identity, positive, single_metric
from .custom_tuning import custom_case
from .environment import metadata
from .cpu_scope import describe_cpu_scope
from .hybrid_capacity import grid, finalists, available_memory
from .parallel import cpu_limit, WORKER_HEADROOM, stop_on_interrupt
from .runner import save_json
from .warm_pool import WarmPool, ProtocolError

MAX_JOBS = 256
REPEATS = 3
PROTOCOL = "finite-warm-pool-makespan-v1"


def plan(cpu,physical,mem_workers,jobs):
    if type(jobs) is not int or not 1<=jobs<=MAX_JOBS:
        raise ValueError("jobs must be 1..256")
    limit=min(cpu,mem_workers,jobs)
    points=set(grid(cpu,physical,limit))
    # Near divisors of the requested job count can reduce the tail batch.
    # Include the largest admissible process count for each tested thread count,
    # and its nearest lower exact divisor (if different).
    for t in sorted({t for _,t in points}):
        cap=min(cpu//t,limit)
        if cap:
            points.add((cap,t))
            divisor=next(p for p in range(cap,0,-1) if jobs%p==0)
            points.add((divisor,t))
    return sorted(points,key=lambda pt:(pt[1],pt[0]))


def valid_job(case,row,threads):
    if not isinstance(row,dict) or row.get("status")!="passed":
        return False
    if (identity(row["case"])!=identity(case.metadata()) or
        row.get("requested_native_threads")!=threads or
        row.get("requested_repeats")!=1 or row.get("requested_warmup") is not False):
        return False
    obs=row.get("native_observation") or {}
    if obs.get("requested_threads")!=threads:
        return False
    if case.id in ("NM01","NM02") and obs.get("pool_observation")=="reported_mismatch":
        return False
    if case.profile=="custom-tdse":
        from .tdse_tuning import sample
        return sample(case,row,threads,warmup=False) is not None
    if case.id=="NM04" and row.get("requested_fft_workers")!=threads:
        return False
    value,_=single_metric(row)
    return value is not None


def measure(case,p,t,jobs,timeout,journal,*,cpu,memory=available_memory,
            pool_factory=WarmPool,stopped=lambda:False,job_limit=MAX_JOBS,deadline=None):
    if (not all(type(x) is int and x>0 for x in (p,t,jobs,cpu,timeout))
            or type(job_limit) is not int or not 1<=job_limit<=max(MAX_JOBS,5*cpu)
            or p*t>cpu or p>jobs or jobs>job_limit):
        raise ValueError("invalid finite batch resource policy")
    available=memory()
    per=case.estimated_bytes+WORKER_HEADROOM
    row={"processes":p,"threads_per_process":t,"target_jobs":jobs,
         "timeout_s":timeout,"available_bytes":available,"memory_budget_bytes":available//2,
         "estimated_bytes_per_process":per,"state":"running","valid_jobs":0,
         "attempted_jobs":0,"batch_sizes":[],"batch_times_s":[],"startup_s":None,
         "shutdown_s":None,"makespan_s":None,"startup":None}
    if p*per>available//2:
        return {**row,"state":"skipped","reason":"memory_budget"}
    def remaining_timeout():
        return timeout if deadline is None else min(timeout,int(deadline-perf_counter()))
    if remaining_timeout()<1:
        return {**row,"state":"budget_exhausted","reason":"deadline"}
    try:
        with Path(journal).open("x",encoding="utf-8") as log:
            started=perf_counter()
            with pool_factory(case,p,max(1,remaining_timeout()),fixed=True,threads=t) as pool:
                row["startup_s"]=perf_counter()-started
                row["startup"]=pool.startup
                while row["attempted_jobs"]<jobs and not stopped():
                    left=remaining_timeout()
                    if left<1:
                        row.update(state="budget_exhausted",reason="deadline")
                        break
                    first=row["attempted_jobs"]
                    size=min(p,jobs-first)
                    start=perf_counter()
                    ids=list(range(first,first+size))
                    batch=pool.batch(ids) if deadline is None else pool.batch(ids,timeout=left)
                    elapsed=perf_counter()-start
                    if len(batch)!=size:
                        raise ProtocolError("incomplete batch")
                    count=sum(valid_job(case,r,t) for r in batch)
                    row["attempted_jobs"]+=size
                    row["valid_jobs"]+=count
                    row["batch_sizes"].append(size)
                    row["batch_times_s"].append(elapsed)
                    log.write(json.dumps({"first_job":first,"elapsed_s":elapsed,"jobs":batch},
                                         allow_nan=False)+"\n")
                    log.flush()
                    if count!=size:
                        row.update(state="invalid",reason="job_validation_or_control")
                        break
                shutdown_start=perf_counter()
            row["shutdown_s"]=perf_counter()-shutdown_start
            if stopped():
                row.update(state="interrupted",reason="interrupt")
            elif deadline is not None and perf_counter()>=deadline:
                row.update(state="budget_exhausted",reason="deadline",makespan_s=None)
            elif row["state"]=="running":
                if row["valid_jobs"]==row["attempted_jobs"]==jobs:
                    row.update(state="completed",makespan_s=row["startup_s"]+
                               sum(row["batch_times_s"])+row["shutdown_s"])
                else:
                    row.update(state="invalid",reason="incomplete_jobs")
    except (OSError,TimeoutError,ProtocolError,MemoryError) as exc:
        row.update(state="error",reason=type(exc).__name__,makespan_s=None)
    return row


def value(row,pt,jobs):
    p,t=pt
    if (row.get("state")!="completed" or row.get("processes")!=p or
        row.get("threads_per_process")!=t or row.get("target_jobs")!=jobs or
        row.get("valid_jobs")!=jobs or row.get("attempted_jobs")!=jobs):
        return None
    sizes=[min(p,jobs-i) for i in range(0,jobs,p)]
    times=row.get("batch_times_s")
    if (row.get("batch_sizes")!=sizes or not isinstance(times,list) or len(times)!=len(sizes)
        or not all(positive(x) for x in times) or not positive(row.get("startup_s"))
        or not positive(row.get("shutdown_s")) or not positive(row.get("makespan_s"))):
        return None
    import math
    total=row["startup_s"]+sum(times)+row["shutdown_s"]
    return total if math.isclose(total,row["makespan_s"],rel_tol=1e-12) else None


def recommend(rows):
    if not rows:
        return None
    def resource(r):
        return (r["processes"]*r["threads_per_process"],r["processes"],r["threads_per_process"])
    best=min(rows,key=lambda r:(r["median_s"],*resource(r)))
    near=min((r for r in rows if r["median_s"]<=best["median_s"]/0.95),key=resource)
    return {"fastest":best,"recommended":near,
            "policy":"minimum_nominal_cpu_slots_within_95_percent_of_best_rate"}


def tune_batch(case,jobs,output_dir,timeout=1800,*,execute=measure,
               environment=metadata,scope=describe_cpu_scope,available=cpu_limit,
               memory=available_memory):
    if case.metadata()!=custom_case(case.id,case.parameters["n"],case.parameters.get("side")).metadata():
        raise ValueError("invalid custom case")
    if type(timeout) is not int or timeout<1:
        raise ValueError("positive integer timeout required")
    env=environment()
    cpu=available()
    initial_memory=memory()
    limit=min(cpu,initial_memory//2//(case.estimated_bytes+WORKER_HEADROOM))
    points=plan(cpu,env.get("physical_cpus"),limit,jobs)
    root=Path(output_dir)
    root.mkdir(parents=True,exist_ok=False)
    report={"kind":"custom-batch-tuning","revision":1,"scored":False,
            "protocol":PROTOCOL,"case":case.metadata(),"target_jobs":jobs,
            "environment":env,"cpu_scope":scope(),"cpu_limit":cpu,
            "initial_available_bytes":initial_memory,"initial_memory_worker_limit":limit,
            "timeout_s":timeout,"grid":[list(pt) for pt in points],"trials":[],
            "confirmations":[],"recommendation":None,"state":"running"}
    start=perf_counter()
    def checkpoint():
        save_json(report,root/"custom-batch.json")
    checkpoint()
    try:
        with stop_on_interrupt() as stop:
            def trial(pt,phase,i):
                if stop[0]:
                    raise KeyboardInterrupt
                p,t=pt
                name=f"{phase}-{p}p-{t}t-{i}"
                print(f"Custom batch {phase}: {jobs} jobs; {p} processes x {t} threads",flush=True)
                raw=execute(case,p,t,jobs,timeout,root/(name+".jsonl"),
                            cpu=cpu,memory=memory,stopped=lambda:stop[0])
                save_json(raw,root/(name+".json"))
                measured=value(raw,pt,jobs)
                report["trials"].append({"phase":phase,"processes":p,"threads_per_process":t,
                    "makespan_s":measured,"state":raw["state"],"report":name+".json"})
                checkpoint()
                if stop[0] or raw["state"]=="interrupted":
                    raise KeyboardInterrupt
                return measured
            rates={}
            for pt in points:
                elapsed=trial(pt,"screen",1)
                if elapsed is not None:
                    rates[pt]=1/elapsed
            selected=finalists(rates)
            report["finalists"]=[list(pt) for pt in selected]
            samples={pt:[] for pt in selected}
            for i in range(REPEATS):
                for pt in selected if i%2==0 else reversed(selected):
                    samples[pt].append(trial(pt,"confirm",i+1))
            for (p,t),times in samples.items():
                if all(x is not None for x in times):
                    report["confirmations"].append({"processes":p,"threads_per_process":t,
                        "median_s":median(times),"samples_s":times})
        report["environment_after"]=environment()
        report["environment_unchanged"]=report["environment_after"]==env
        if report["environment_unchanged"]:
            report["recommendation"]=recommend(report["confirmations"])
        report["state"]="completed" if report["recommendation"] else "unavailable"
    except KeyboardInterrupt:
        report["state"]="interrupted"
    except BaseException:
        report["state"]="error"
        raise
    finally:
        report["wall_s"]=perf_counter()-start
        checkpoint()
    return report
