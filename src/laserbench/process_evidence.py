"""Compact, replayable evidence for the fixed QD02 Quick capacity trial.

This checks reported numerical errors and accounting, not authenticity of
the underlying state vectors or clocks. Full worker records stay in SQLite.
"""
import json
import math

from .comparison import identity, parallel_metric, positive, single_metric
from .measurement_policy import execution_issue,timing_issue
from .registry import get_case

PROCESS_PROTOCOL="fixed-qd02-job-evidence-v1"
CAPACITY_REVISION=2
MAX_JOBS=100_000
MAX_EVIDENCE_BYTES=5*1024**2
COLUMNS=["compute_s","worker_wall_s","state_l2_error","norm_error","pool_counts","observation_requested_threads"]


def error_ok(x,tol):
    return type(x) in (int,float) and math.isfinite(x) and 0<=x<=tol


def compact_job(case,row):
    if (identity(row["case"])!=identity(case.metadata())
        or type(row.get("requested_native_threads")) is not int
        or row["requested_native_threads"]!=1
        or row.get("requested_repeats")!=1 or row.get("requested_warmup") is not False):
        raise ValueError("job identity or execution policy")
    elapsed,_=single_metric(row)
    if elapsed is None or execution_issue(case,row,1) or timing_issue(row):
        raise ValueError("job timing or control")
    c=row["checks"][0]
    tol=case.parameters["validation_tol"]
    if (c.get("solver_success") is not True or c.get("tolerance")!=tol
        or not all(error_ok(c.get(k),tol) for k in ("state_l2_error","norm_error"))):
        raise ValueError("job numerical validation")
    wall=row.get("worker_wall_s")
    if not positive(wall) or elapsed>wall:
        raise ValueError("job wall interval")
    pools=[p.get("num_threads") for p in (row.get("native_threadpools") or [])]
    obs=row.get("native_observation")
    return [elapsed,wall,c["state_l2_error"],c["norm_error"],pools,
            obs["requested_threads"] if obs is not None else None]


def warmup_valid(case,w):
    raw=w["warmup"]
    compact_job(case,{**raw,"requested_native_threads":1,"requested_repeats":1,
                      "requested_warmup":False,"worker_wall_s":w["startup_wall_s"]})


def export_evidence(db,key,case,row):
    """Export only a complete single segment; no truncation or silent sampling."""
    if not row.get("uninterrupted_uncapped_valid"):
        return {"state":"unavailable","reason":"incomplete_trial"}
    if row["attempted_jobs"]>MAX_JOBS:
        return {"state":"unavailable","reason":"evidence_job_limit"}
    try:
        seg=row["segments"][0]
        sid=seg["segment"]
        workers=seg["admission"]["workers"]
        for w in seg["admission"]["warm_pool_startup"]["workers"]:
            warmup_valid(case,w)
        jobs=iter(db.execute("SELECT job,result,status,wall FROM jobs WHERE config=? AND segment=? ORDER BY job",(key,sid)))
        batches=[]
        expected=0
        for index,dt,valid,attempted in db.execute(
                "SELECT batch,elapsed,valid,attempted FROM batches WHERE segment=? ORDER BY batch",(sid,)):
            if index!=len(batches) or valid!=attempted or attempted!=workers:
                raise ValueError("batch identity or counts")
            entries=[]
            for _ in range(attempted):
                job,raw,status,wall=next(jobs)
                result=json.loads(raw)
                if job!=expected or status!="passed" or result.get("worker_wall_s")!=wall:
                    raise ValueError("job journal mismatch")
                entries.append(compact_job(case,result))
                expected+=1
            batches.append({"elapsed_s":dt,"jobs":entries})
        if next(jobs,None) is not None or expected!=row["attempted_jobs"]:
            raise ValueError("job count mismatch")
        evidence={"state":"complete","protocol":PROCESS_PROTOCOL,"columns":COLUMNS,"batches":batches}
        if len(json.dumps(evidence,allow_nan=False,separators=(",",":")).encode())>MAX_EVIDENCE_BYTES:
            return {"state":"unavailable","reason":"evidence_byte_limit"}
        return evidence
    except (KeyError,IndexError,TypeError,ValueError,StopIteration,OverflowError):
        return {"state":"unavailable","reason":"invalid_job_evidence"}


def metric(obj,row):
    rate,n,reason=parallel_metric(obj,row)
    if rate is None:
        return rate,n,reason
    try:
        from .parallel import WORKER_HEADROOM
        case=get_case("QD02","quick")
        if identity(obj["case"])!=identity(case.metadata()) or obj.get("process_evidence_protocol")!=PROCESS_PROTOCOL:
            raise ValueError("wrong process evidence contract")
        seg=row["segments"][0]
        admit=seg["admission"]
        avail=admit["available_bytes"]
        per=case.estimated_bytes+WORKER_HEADROOM
        if (type(avail) is not int or avail<=0 or admit["estimated_bytes_per_worker"]!=per
                or admit["memory_budget_bytes"]!=avail//2 or type(admit["cpu_limit"]) is not int
                or n>min(admit["cpu_limit"],avail//2//per)):
            raise ValueError("trial memory admission")
        for w in admit["warm_pool_startup"]["workers"]:
            warmup_valid(case,w)
        ev=row["job_evidence"]
        if ev.get("state")!="complete" or ev.get("protocol")!=PROCESS_PROTOCOL or ev.get("columns")!=COLUMNS:
            raise ValueError("missing job evidence")
        batches=ev["batches"]
        count=row["valid_jobs"]
        if not isinstance(batches,list) or not batches or count>MAX_JOBS or len(batches)*n!=count:
            raise ValueError("batch count mismatch")
        if len(json.dumps(ev,allow_nan=False,separators=(",",":")).encode())>MAX_EVIDENCE_BYTES:
            raise ValueError("evidence byte limit")
        elapsed=0.
        tol=case.parameters["validation_tol"]
        target=obj["target_active_s"]
        for batch in batches:
            dt=batch["elapsed_s"]
            jobs=batch["jobs"]
            if elapsed>=target or not positive(dt) or not isinstance(jobs,list) or len(jobs)!=n:
                raise ValueError("batch timing or size")
            for entry in jobs:
                if not isinstance(entry,list) or len(entry)!=len(COLUMNS):
                    raise ValueError("job shape")
                compute,wall,state,norm,pools,obs=entry
                if (not positive(compute) or not 1e-12<=compute<=1e18
                    or not positive(wall) or not compute<=wall<=dt
                    or not error_ok(state,tol) or not error_ok(norm,tol)
                    or not isinstance(pools,list)
                    or any(v is not None and (type(v) is not int or v!=1) for v in pools)
                    or (obs is not None and (type(obs) is not int or obs!=1))):
                    raise ValueError("job evidence invalid")
            elapsed+=dt
        if elapsed<target or not math.isclose(elapsed,row["elapsed_s"],rel_tol=1e-12):
            raise ValueError("batch elapsed mismatch")
        return count/elapsed,n,None
    except (KeyError,IndexError,TypeError,ValueError,AttributeError,OverflowError):
        return None,n,"missing_or_inconsistent_job_evidence"
