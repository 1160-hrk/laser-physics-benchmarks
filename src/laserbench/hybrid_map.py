"""Unranked size-specific process/thread throughput map with warm workers."""
from html import escape
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from .comparison import positive, single_metric
from .cpu_scope import describe_cpu_scope
from .custom_tuning import custom_case
from .environment import metadata
from .hybrid_capacity import grid as candidate_grid, finalists, available_memory
from .parallel import cpu_limit, WORKER_HEADROOM
from .runner import save_json
from .tdse_tuning import tdse_case, sample as tdse_sample
from .warm_pool import WarmPool, ProtocolError, TDSEWarmupError

KINDS=("gemm","eigh","fft","tdse")
REPEATS=3
MAX_BATCHES=512


def plan(tiers,kinds):
    out=[]
    for i in range(tiers):
        cases={
            "gemm":custom_case("NM01",(512,1536,4096)[i]),
            "eigh":custom_case("NM02",(512,1024,2048)[i]),
            "fft":custom_case("NM04",(262144,1048576,4194304)[i],(512,1024,2048)[i]),
            "tdse":tdse_case((128,512,2048)[i],30.,4.,"radau-csc"),
        }
        out.extend((k,cases[k]) for k in KINDS if k in kinds)
    return out


def valid_job(case,row,threads):
    if not isinstance(row,dict) or row.get("case")!=case.metadata():
        return False
    obs=row.get("native_observation") or {}
    if (row.get("requested_native_threads")!=threads
            or row.get("requested_repeats")!=1
            or row.get("requested_warmup") is not False
            or obs.get("requested_threads")!=threads):
        return False
    if case.profile=="custom-tdse":
        return tdse_sample(case,row,threads,warmup=False) is not None
    if case.id in ("NM01","NM02") and obs.get("pool_observation")=="reported_mismatch":
        return False
    if case.id=="NM04" and row.get("requested_fft_workers")!=threads:
        return False
    value,_=single_metric(row)
    return positive(value)


def measure(case,p,t,seconds,timeout,journal,*,cpu,memory=available_memory,
            pool_factory=WarmPool,clock=perf_counter):
    if (any(type(v) is not int or v<1 for v in (p,t,cpu)) or p*t>cpu
            or not positive(seconds) or not positive(timeout)):
        raise ValueError("invalid hybrid trial")
    avail=memory()
    per=case.estimated_bytes+WORKER_HEADROOM
    result={"state":"running","processes":p,"threads_per_process":t,
            "target_active_s":seconds,"timeout_s":timeout,"available_bytes":avail,
            "estimated_bytes_per_process":per,"memory_budget_bytes":avail//2,
            "attempted_jobs":0,"valid_jobs":0,"batches":0,"active_s":0.,
            "jobs_per_s":None,"startup":None}
    if p*per>avail//2:
        result.update(state="skipped",reason="estimated_memory_exceeds_budget")
        return result
    start=clock()
    deadline=start+timeout
    try:
        with Path(journal).open("x",encoding="utf-8") as log:
            with pool_factory(case,p,timeout,fixed=True,threads=t) as pool:
                result["startup"]=pool.startup
                while result["active_s"]<seconds:
                    left=deadline-clock()
                    if left<=0 or result["batches"]>=MAX_BATCHES:
                        result.update(state="timeout" if left<=0 else "partial",
                                      reason="trial_wall_budget" if left<=0 else "batch_limit")
                        break
                    first=result["attempted_jobs"]
                    tick=clock()
                    rows=pool.batch(list(range(first,first+p)),timeout=left)
                    dt=clock()-tick
                    if len(rows)!=p or not positive(dt):
                        raise ProtocolError("incomplete or invalid batch")
                    valid=sum(valid_job(case,r,t) for r in rows)
                    result["active_s"]+=dt
                    result["attempted_jobs"]+=p
                    result["valid_jobs"]+=valid
                    result["batches"]+=1
                    log.write(json.dumps({"first_job":first,"elapsed_s":dt,
                                          "jobs":rows},allow_nan=False)+"\n")
                    log.flush()
                    if valid!=p:
                        result.update(state="invalid",reason="job_validation_or_control")
                        break
                else:
                    if clock()<=deadline:
                        result.update(state="completed",
                                      jobs_per_s=result["valid_jobs"]/result["active_s"])
                    else:
                        result.update(state="timeout",reason="trial_wall_budget")
    except TDSEWarmupError as exc:
        result.update(state="error",reason="tdse_warmup_validation",jobs_per_s=None,
                      startup_failure=exc.warmup)
    except (OSError,TimeoutError,ProtocolError,MemoryError) as exc:
        result.update(state="error",reason=type(exc).__name__,jobs_per_s=None)
    finally:
        result["wall_s"]=max(0.,clock()-start)
    return result


def clamp_candidate(case, row, requested):
    """A numerically valid, uniformly clamped OpenBLAS job suggests a retest.
    
    Removing the control mismatch on a copy is ONLY for diagnosing the
    numerical gate. The original job never qualifies for a throughput rate.
    """
    if not isinstance(row, dict):
        return requested
    if case.id not in ("NM01", "NM02") and case.profile != "custom-tdse":
        return requested
    obs = row.get("native_observation") or {}
    pools = row.get("native_threadpools")
    if (not isinstance(obs, dict) or obs.get("pool_observation") != "reported_mismatch"
            or obs.get("requested_threads") != requested
            or not isinstance(pools, list) or not pools):
        return requested
    if not all(isinstance(p, dict) and p.get("user_api") == "blas"
               and p.get("internal_api") == "openblas"
               and type(p.get("num_threads")) is int
               and 1 <= p["num_threads"] < requested for p in pools):
        return requested
    counts = {p["num_threads"] for p in pools}
    if len(counts) != 1:
        return requested
    normalized = {**row, "native_observation": {**obs, "pool_observation": "reported_match"}}
    try:
        return next(iter(counts)) if valid_job(case, normalized, requested) else requested
    except (KeyError, TypeError, ValueError):
        return requested


def observed_cap(case, raw, requested, journal):
    """Infer only from the maximum single-process probe; never from a timeout."""
    if (raw.get("processes") != 1 or raw.get("threads_per_process") != requested
            or raw.get("jobs_per_s") is not None):
        return requested
    if (case.profile == "custom-tdse" and raw.get("state") == "error"
            and raw.get("reason") == "tdse_warmup_validation"):
        warmup = raw.get("startup_failure")
        if not isinstance(warmup, dict):
            return requested
        row = {**warmup, "requested_native_threads": requested,
               "requested_repeats": 1, "requested_warmup": False}
        return clamp_candidate(case, row, requested)
    if (case.id not in ("NM01", "NM02") or raw.get("state") != "invalid"
            or raw.get("reason") != "job_validation_or_control"
            or raw.get("attempted_jobs") != 1 or raw.get("valid_jobs") != 0
            or raw.get("batches") != 1):
        return requested
    try:
        with Path(journal).open(encoding="utf-8") as f:
            batch = json.loads(f.readline())
            if f.read(1):
                return requested
        if (batch.get("first_job") != 0 or not positive(batch.get("elapsed_s"))
                or batch.get("elapsed_s") != raw.get("active_s")
                or not isinstance(batch.get("jobs"), list) or len(batch["jobs"]) != 1):
            return requested
        row = batch["jobs"][0]
        return clamp_candidate(case, row, requested)
    except (OSError, ValueError, TypeError, AttributeError):
        return requested


def capped_grid(points, cap):
    """Cap only native threads per process, not total CPU capacity."""
    return sorted({(p, min(t, cap)) for p, t in points},
                  key=lambda pt: (pt != (1, 1), -(pt[0]*pt[1]), pt[1], pt[0]))


def rate(case,row,pt,seconds,journal):
    """Reconstruct throughput from complete, validated batches, not summary claims."""
    import math
    p,t=pt
    if (row.get("state")!="completed" or row.get("processes")!=p
            or row.get("threads_per_process")!=t or row.get("target_active_s")!=seconds):
        return None
    elapsed=0.
    count=batches=0
    try:
        with Path(journal).open(encoding="utf-8") as f:
            for line in f:
                b=json.loads(line)
                if (not isinstance(b,dict) or batches>=MAX_BATCHES or b.get("first_job")!=count
                        or not positive(b.get("elapsed_s")) or not isinstance(b.get("jobs"),list)
                        or len(b["jobs"])!=p or not all(valid_job(case,j,t) for j in b["jobs"])):
                    return None
                elapsed+=b["elapsed_s"]
                count+=p
                batches+=1
    except (OSError,ValueError,TypeError,KeyError):
        return None
    if (not count or elapsed<seconds or row.get("attempted_jobs")!=count
            or row.get("valid_jobs")!=count or row.get("batches")!=batches
            or not positive(row.get("active_s")) or not positive(row.get("jobs_per_s"))
            or not math.isclose(row["active_s"],elapsed,rel_tol=1e-12)):
        return None
    v=count/elapsed
    return v if math.isclose(v,row["jobs_per_s"],rel_tol=1e-12) else None


def choices(confirmed):
    if not confirmed:
        return None,None
    def resources(r):
        p,t=r["processes"],r["threads_per_process"]
        return p*t,p,t
    best=min(confirmed,key=lambda r:(-r["median_jobs_per_s"],*resources(r)))
    near=[r for r in confirmed if r["median_jobs_per_s"]>=.95*best["median_jobs_per_s"]]
    return best,min(near,key=resources)


def render(report):
    e=lambda v:escape(str(v),quote=True)
    def fmt(v):
        return "—" if v is None else f"{v:.5g}"
    rows=[]
    details=[]
    for point in report["points"]:
        c=point["case"]
        title=f"{point['kind']} / n={c['parameters']['n']}"
        if "side" in c["parameters"]:
            title+=f" / side={c['parameters']['side']}"
        best=point.get("best_confirmed") or {}
        rec=point.get("recommendation") or {}
        def setting(r):
            return f"{r['processes']} × {r['threads_per_process']}" if r else "—"
        rows.append("<tr>"+"".join("<td>"+e(v)+"</td>" for v in (
            title,point["state"],setting(best),fmt(best.get("median_jobs_per_s")),
            setting(rec),fmt(rec.get("median_jobs_per_s"))))+"</tr>")
        details.append("<h3>"+e(title)+"</h3><table><tr><th>Phase</th><th>Processes</th>"
                       "<th>Threads/process</th><th>State</th><th>Validated jobs/s</th></tr>")
        for t in point["trials"]:
            details.append("<tr>"+"".join("<td>"+e(v)+"</td>" for v in
                (t["phase"],t["processes"],t["threads_per_process"],t["state"],
                 fmt(t["jobs_per_s"])))+"</tr>")
        details.append("</table>")
    return ("<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            "<title>Hybrid size map</title><style>body{font:15px system-ui;max-width:1100px;"
            "margin:2rem auto;padding:0 1rem}table{border-collapse:collapse;width:100%}"
            "td,th{padding:.5rem;border-bottom:1px solid #ccc;text-align:left}</style>"
            "<h1>Hybrid size map — unranked</h1><p>"+e(report["state"])+
            " · "+e(report["environment"].get("cpu_model"))+"</p>"
            "<p>Warm validated fixed-input job throughput. Best confirmed is descriptive; "
            "practical settings require complete eligible exploration and stable metadata.</p>"
            "<table><tr><th>Workload</th><th>Coverage</th><th>Best confirmed P × T</th>"
            "<th>Jobs/s</th><th>Practical P × T</th><th>Jobs/s</th></tr>"+
            "".join(rows)+"</table><h2>Trials</h2>"+"".join(details)+"<ul>"+
            "".join("<li>"+e(v)+"</li>" for v in report["limitations"])+"</ul></html>")


def characterize(output,*,tiers=2,kinds=KINDS,budget_s=1800,trial_timeout_s=60,
                 screen_s=1,confirm_s=3,provenance=None,execute=measure,
                 environment=metadata,scope=describe_cpu_scope,available=cpu_limit,
                 memory=available_memory,clock=perf_counter):
    if (type(tiers) is not int or not 1<=tiers<=3 or not kinds or len(kinds)!=len(set(kinds))
            or any(k not in KINDS for k in kinds)
            or type(budget_s) is not int or not 30<=budget_s<=7200
            or type(trial_timeout_s) is not int or not 1<=trial_timeout_s<=600
            or not positive(screen_s) or not positive(confirm_s)
            or not 0.1<=screen_s<=30 or not screen_s<=confirm_s<=60):
        raise ValueError("invalid hybrid map plan")
    tasks=plan(tiers,kinds)
    env=environment()
    cpu=available()
    initial_scope=scope()
    root=Path(output)
    root.mkdir(parents=True,exist_ok=False)
    report={"kind":"hybrid-size-map","revision":2,"scored":False,
            "protocol":"warm-fixed-input-batch-wall-v2","environment":env,
            "cpu_scope":initial_scope,"cpu_limit":cpu,"provenance":provenance,
            "budget_s":budget_s,"trial_timeout_s":trial_timeout_s,
            "screen_seconds":screen_s,"confirm_seconds":confirm_s,
            "state":"running","points":[{"kind":k,"case":c.metadata(),"state":"not_started",
                "trials":[],"confirmations":[],"best_confirmed":None,"recommendation":None}
                for k,c in tasks],
            "limitations":[
                "Repeated identical synthetic jobs, not a variable-cost parameter sweep.",
                "P × T is a nominal CPU request; affinity and effective native concurrency are not verified.",
                "Fresh warmed process pool per trial; batch timing includes preparation, compute, numerical validation and response receipt.",
                "Startup, teardown and journal writes excluded from active rate but included in best-effort wall budget.",
                "At most 512 full batches per trial. No partial-batch credit or rate for timeout/invalid jobs.",
                "Aggregate memory estimate includes 384 MiB headroom per worker, not a peak-RSS guarantee.",
                "Grid samples process-only, thread-only and mixed settings; no global optimum.",
                "Three confirmation trials; practical choice minimizes requested P×T then P then T within 95% of best confirmed rate.",
                "Requested counts are not verified active concurrency. A numerical OpenBLAS clamp observation may reduce the per-process thread grid; every retained setting is measured exactly.",
                "No ranking, uploads, dependency or system changes."]}
    start=clock()
    deadline=start+budget_s

    def checkpoint():
        report["wall_s"]=max(0.,clock()-start)
        save_json(report,root/"hybrid-map.json")
    checkpoint()
    try:
        for i,((kind,case),point) in enumerate(zip(tasks,report["points"])):
            left=deadline-clock()
            if left<1:
                break
            until=min(deadline,clock()+left/(len(tasks)-i))
            limit=min(cpu,memory()//2//(case.estimated_bytes+WORKER_HEADROOM))
            # Put serial and high-occupancy endpoints before the rest.
            pts=candidate_grid(cpu,env.get("physical_cpus"),limit)
            pts=capped_grid(pts,cpu)
            point["grid"]=[list(pt) for pt in pts]
            point["thread_cap"]=cpu
            point["initial_memory_worker_limit"]=limit
            point["state"]="running"

            def trial(pt,phase,rep,seconds,remaining_slots):
                left=until-clock()
                if left<seconds+1:
                    return None
                timeout=min(trial_timeout_s,left,max(seconds+1.,2*left/max(1,remaining_slots)))
                p,t=pt
                name=f"point-{i:02d}-{phase}-{p}p-{t}t-{rep}"
                print(f"Hybrid map {kind} n={case.parameters['n']} {phase}: {p} × {t}",flush=True)
                journal=root/(name+".jsonl")
                raw=execute(case,p,t,seconds,timeout,journal,cpu=cpu,memory=memory)
                value=rate(case,raw,pt,seconds,journal)
                save_json(raw,root/(name+".json"))
                point["trials"].append({"phase":phase,"processes":p,"threads_per_process":t,
                    "repeat":rep,"state":raw.get("state"),"reason":raw.get("reason"),
                    "jobs_per_s":value,"file":name+".json","journal":journal.name})
                checkpoint()
                return value

            rates={}
            # Reserve roughly half the point budget for confirmations.
            screen_until=clock()+max(0.,until-clock())*.5
            original_until=until
            until=screen_until
            tested=set()
            probe=(1,cpu)
            if probe in pts and (case.id in ("NM01","NM02") or case.profile=="custom-tdse"):
                v=trial(probe,"screen",1,screen_s,len(pts))
                if point["trials"]:
                    tested.add(probe)
                    if positive(v):
                        rates[probe]=v
                    evidence=point["trials"][-1]
                    raw=json.loads((root/evidence["file"]).read_text(encoding="utf-8"))
                    cap=observed_cap(case,raw,cpu,root/evidence["journal"])
                    point["thread_cap"]=cap
                    pts=capped_grid(pts,cap)
                    point["grid"]=[list(pt) for pt in pts]
            for j,pt in enumerate(pts):
                if pt in tested:
                    continue
                if clock()>=until:
                    break
                v=trial(pt,"screen",1,screen_s,len(pts)-j)
                if positive(v):
                    rates[pt]=v
            until=original_until
            selected=finalists(rates)
            if rates:
                near=min((pt for pt in rates if rates[pt]>=.95*max(rates.values())),
                         key=lambda pt:(pt[0]*pt[1],pt[0],pt[1]))
                selected=sorted(set(selected+[near]))
            point["finalists"]=[list(pt) for pt in selected]
            samples={pt:[] for pt in selected}
            failed=set()
            for rep in range(1,REPEATS+1):
                for pt in selected if rep%2 else reversed(selected):
                    if pt in failed:
                        continue
                    pending=sum(REPEATS-len(v) for k,v in samples.items() if k not in failed)
                    v=trial(pt,"confirm",rep,confirm_s,pending)
                    if positive(v):
                        samples[pt].append(v)
                    else:
                        failed.add(pt)
            confirmed=[{"processes":p,"threads_per_process":t,"samples_jobs_per_s":v,
                        "median_jobs_per_s":median(v)} for (p,t),v in samples.items()
                       if len(v)==REPEATS and (p,t) not in failed]
            point["confirmations"]=confirmed
            best,rec=choices(confirmed)
            point["best_confirmed"]=best
            complete=bool(pts) and set(pts)<=rates.keys() and bool(selected) and len(confirmed)==len(selected)
            point["state"]="completed" if complete else "partial" if rates else "unavailable"
            point["recommendation"]=rec if complete else None
            checkpoint()
        report["environment_after"]=environment()
        report["cpu_scope_after"]=scope()
        report["environment_unchanged"]=(report["environment_after"]==env and
                                         report["cpu_scope_after"]==initial_scope)
        report["state"]="completed" if report["environment_unchanged"] and all(
            p["state"]=="completed" for p in report["points"]) else "partial"
    except KeyboardInterrupt:
        report["state"]="interrupted"
    except BaseException:
        report["state"]="error"
        raise
    finally:
        if report.get("environment_unchanged") is not True:
            for p in report["points"]:
                p["recommendation"]=None
        checkpoint()
        (root/"hybrid-map.html").write_text(render(report),encoding="utf-8")
    return report
