"""PS01 independent TDSE sweeps and EN01 endurance; local transactional journal."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
import json
import math
import os
from pathlib import Path
import signal
import sqlite3
from time import perf_counter
from statistics import median

from .environment import metadata
from .registry import get_case
from .runner import run_case,save_json
from .warm_pool import WarmPool, ProtocolError
from .endurance_monitor import snapshot, record_sample, summarize_samples, SAMPLE_INTERVAL_S

PROFILE_JOBS = {"smoke": 4, "quick": 32, "standard": 64}
WORKER_HEADROOM = 384 * 1024**2


def worker_options(text):
    options = []
    for word in text.split(","):
        word = word.strip().lower()
        if word != "auto":
            if not word.isdecimal() or not 1 <= int(word) <= 1024:
                raise ValueError("workers must be positive integers (<=1024) or auto")
            word = str(int(word))
        if word not in options:
            options.append(word)
    if not options:
        raise ValueError("no workers specified")
    return options


def cpu_limit():
    # Respect cpuset/affinity when observable.
    import psutil
    try:
        return max(1,len(psutil.Process().cpu_affinity()))
    except (AttributeError,NotImplementedError,psutil.Error):
        return os.cpu_count() or 1


def admission(case, requested, jobs=None):
    import psutil
    cpu = cpu_limit()
    wanted = cpu if requested == "auto" else int(requested)
    available = int(psutil.virtual_memory().available)
    per_worker = case.estimated_bytes + WORKER_HEADROOM
    count = min(wanted,cpu,available//2//per_worker)
    if jobs is not None:
        count = min(count,jobs)
    return {"requested_workers":requested,"resolved_requested_workers":wanted,
            "workers":count,"cpu_limit":cpu,"available_bytes":available,
            "estimated_bytes_per_worker":per_worker,"memory_budget_bytes":available//2,
            "capped":count<wanted}


@contextmanager
def exclusive(path):
    lock = Path(str(path)+".lock")
    try:
        fd = os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except FileExistsError:
        raise ValueError("checkpoint is locked; confirm no active runner before removing a stale lock")
    os.close(fd)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


@contextmanager
def stop_on_interrupt():
    stopped = [False]
    previous = signal.getsignal(signal.SIGINT)
    def stop(signum,frame):
        stopped[0] = True
    signal.signal(signal.SIGINT,stop)
    try:
        yield stopped
    finally:
        signal.signal(signal.SIGINT,previous)


def dumps(value):
    return json.dumps(value,allow_nan=False,sort_keys=True)


def open_journal(path,manifest,resume):
    exists = path.exists()
    if exists != resume:
        raise ValueError("checkpoint exists; specify --resume" if exists else "no checkpoint to resume")
    db = sqlite3.connect(path)
    try:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS manifest (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS segments (
            id INTEGER PRIMARY KEY, config TEXT NOT NULL, admission TEXT NOT NULL,
            state TEXT NOT NULL, elapsed REAL NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS jobs (
            config TEXT NOT NULL, job INTEGER NOT NULL, segment INTEGER NOT NULL,
            result TEXT NOT NULL, status TEXT NOT NULL, wall REAL NOT NULL,
            PRIMARY KEY(config,job));
        CREATE TABLE IF NOT EXISTS endurance_samples (
            segment INTEGER NOT NULL, sample INTEGER NOT NULL, data TEXT NOT NULL,
            PRIMARY KEY(segment,sample));
        CREATE TABLE IF NOT EXISTS batches (
            segment INTEGER NOT NULL, batch INTEGER NOT NULL, elapsed REAL NOT NULL,
            valid INTEGER NOT NULL, attempted INTEGER NOT NULL,
            PRIMARY KEY(segment,batch));
        """)
        old = db.execute("SELECT data FROM manifest WHERE id=1").fetchone()
        if resume:
            if old is None or old[0]!=dumps(manifest):
                raise ValueError("resume manifest differs (case revision, settings or environment)")
            with db:
                db.execute("UPDATE segments SET state='crashed' WHERE state='running'")
        else:
            with db:
                db.execute("INSERT INTO manifest VALUES(1,?)",(dumps(manifest),))
        return db
    except BaseException:
        db.close()
        raise


def job_for(mode,case,index):
    return get_case(case.id,case.profile,variant=index) if mode=="sweep" else case


def execute_job(mode,case,index,timeout):
    job = job_for(mode,case,index)
    # Independent cold jobs: worker launch, preparation, validation and
    # teardown are in throughput, not just the solver's internal timer.
    return run_case(job,repeats=1,threads=1,timeout=timeout,warmup=False,isolate_interrupt=True)


def config_summary(db,key,mode,target):
    segments = [
        {"segment":sid,"admission":json.loads(admit),"state":state,"elapsed_s":elapsed}
        for sid,admit,state,elapsed in db.execute(
            "SELECT id,admission,state,elapsed FROM segments WHERE config=? ORDER BY id",(key,))
    ]
    counts = dict(db.execute("SELECT status,count(*) FROM jobs WHERE config=? GROUP BY status",(key,)))
    attempted=sum(counts.values())
    valid=counts.get("passed",0)
    elapsed=sum(s["elapsed_s"] for s in segments)
    latency=[r[0] for r in db.execute("SELECT wall FROM jobs WHERE config=? AND status='passed'",(key,))]
    # Each batch is a contiguous measured interval; use <=20 aggregate windows
    # in the exported summary, retaining all individual batches in SQLite.
    rows=list(db.execute("""SELECT b.elapsed,b.valid,b.attempted FROM batches b
                           JOIN segments s ON s.id=b.segment WHERE s.config=?
                           ORDER BY b.segment,b.batch""",(key,)))
    stride=max(1,math.ceil(len(rows)/20))
    windows=[]
    end=0.
    for i in range(0,len(rows),stride):
        group=rows[i:i+stride]
        dt=sum(r[0] for r in group)
        jobs=sum(r[1] for r in group)
        end+=dt
        windows.append({"end_elapsed_s":end,"elapsed_s":dt,"valid_jobs":jobs,
                        "attempted_jobs":sum(r[2] for r in group),
                        "valid_jobs_per_s":jobs/dt if dt>0 else None})
    complete=(attempted==target if mode=="sweep" else elapsed>=target)
    clean=(len(segments)==1 and segments[0]["state"]=="completed"
           and not segments[0]["admission"]["capped"] and attempted==valid and valid>0)
    summary={"requested_workers":key,"segments":segments,"counts":counts,
            "attempted_jobs":attempted,"valid_jobs":valid,"elapsed_s":elapsed,
            "valid_jobs_per_s":valid/elapsed if elapsed>0 else None,
            "median_job_wall_s":median(latency) if latency else None,
            "complete":complete,"uninterrupted_uncapped_valid":bool(complete and clean),
            "rolling_windows":windows,"scored":False}
    samples=summarize_samples(db,key)
    if samples is not None:
        summary["resource_monitor"]=samples
    return summary


def execute_config(db,key,mode,case,target,timeout,stop,engine="cold"):
    prior=config_summary(db,key,mode,target)
    if prior["complete"] or stop[0]:
        return
    # Retain failed results; do not silently retry or erase them on resume.
    if prior["attempted_jobs"]!=prior["valid_jobs"]:
        return
    admit=admission(case,key,int(target) if mode=="sweep" else None)
    workers=admit["workers"]
    with db:
        sid=db.execute("INSERT INTO segments(config,admission,state) VALUES(?,?,'running')",
                       (key,dumps(admit))).lastrowid
    if not workers:
        with db:
            db.execute("UPDATE segments SET state='memory_skip' WHERE id=?",(sid,))
        return
    remaining=set(range(int(target))) if mode=="sweep" else None
    if remaining is not None:
        remaining.difference_update(r[0] for r in db.execute("SELECT job FROM jobs WHERE config=?",(key,)))
    next_index=prior["attempted_jobs"]
    total=prior["elapsed_s"]
    elapsed=0.
    batch=0
    failed=False
    monitored=engine=="warm" and mode=="endurance"
    # Preserve the batch schedule across engines. Only the worker lifecycle differs.
    with ExitStack() as stack:
        if engine=="warm":
            try:
                pool=stack.enter_context(WarmPool(case,workers,timeout,fixed=mode=="endurance"))
            except (OSError,TimeoutError,ProtocolError) as exc:
                admit["startup_error"]=type(exc).__name__
                with db:
                    db.execute("UPDATE segments SET state='startup_failed',admission=? WHERE id=?",
                               (dumps(admit),sid))
                return
            admit["warm_pool_startup"]=pool.startup
            with db:
                db.execute("UPDATE segments SET admission=? WHERE id=?",(dumps(admit),sid))
        else:
            pool=stack.enter_context(ThreadPoolExecutor(max_workers=workers))
        if monitored:
            sample_index=0
            last_sample=perf_counter()
            record_sample(db,sid,sample_index,snapshot(pool,total,prior["valid_jobs"],"start"))
            sample_index+=1
        while not stop[0]:
            if remaining is not None:
                ids=sorted(remaining)[:workers]
            else:
                if total+elapsed>=target:
                    break
                ids=list(range(next_index,next_index+workers))
            if not ids:
                break
            started=perf_counter()
            if engine=="warm":
                results=pool.batch(ids)
            else:
                futures=[pool.submit(execute_job,mode,case,i,timeout) for i in ids]
                results=[f.result() for f in futures]
            dt=perf_counter()-started
            elapsed+=dt
            valid=sum(r["status"]=="passed" for r in results)
            with db:
                for index,result in zip(ids,results):
                    db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?)",
                               (key,index,sid,dumps(result),result["status"],result["worker_wall_s"]))
                db.execute("INSERT INTO batches VALUES(?,?,?,?,?)",(sid,batch,dt,valid,len(ids)))
                db.execute("UPDATE segments SET elapsed=? WHERE id=?",(elapsed,sid))
            batch+=1
            next_index+=len(ids)
            if monitored and perf_counter()-last_sample>=SAMPLE_INTERVAL_S:
                count=next_index-len(ids)+valid
                record_sample(db,sid,sample_index,snapshot(pool,total+elapsed,count,"periodic"))
                sample_index+=1
                last_sample=perf_counter()
            if remaining is not None:
                remaining.difference_update(ids)
            if valid!=len(ids):
                failed=True
                break
        if monitored:
            count=db.execute("SELECT count(*) FROM jobs WHERE config=? AND status='passed'",(key,)).fetchone()[0]
            record_sample(db,sid,sample_index,snapshot(pool,total+elapsed,count,"end"))
    complete=(not remaining if remaining is not None else total+elapsed>=target)
    state="failed" if failed else "interrupted" if stop[0] else "completed" if complete else "interrupted"
    with db:
        db.execute("UPDATE segments SET state=? WHERE id=?",(state,sid))


def run_parallel(mode,case,options,target,timeout,output,resume=False,engine="cold",evidence=False):
    if mode not in ("sweep","endurance") or not options or timeout<=0:
        raise ValueError("invalid parallel workload configuration")
    if engine not in ("cold","warm"):
        raise ValueError("unknown worker engine")
    if engine=="warm" and case.id not in ("QD01","QD02"):
        raise ValueError("warm engine supports QD01 and QD02 only")
    supported=("QD01","QD02") if engine=="warm" else ("QD01",)
    if mode=="sweep" and (case.id not in supported or target!=int(target) or not 1<=target<=64):
        raise ValueError("sweep requires a supported case and 1..64 jobs")
    if mode=="endurance" and (len(options)!=1 or not math.isfinite(target) or target<=0):
        raise ValueError("endurance requires one worker option and a positive finite budget")
    if evidence and (mode!="endurance" or engine!="warm" or case.id!="QD02" or case.profile!="quick"):
        raise ValueError("job evidence requires fixed QD02 Quick warm endurance")
    output=Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    path=output.with_suffix(output.suffix+".sqlite3")
    if not resume and output.exists():
        raise ValueError("output exists; choose a new file")
    env=metadata()
    manifest={"schema_version":1,"kind":"parallel","id":("PS02" if engine=="warm" else "PS01") if mode=="sweep" else ("EN02" if engine=="warm" else "EN01"),
              "revision":1,"mode":mode,"case":case.metadata(),
              "variant_scheme":("qd02-relative-bandwidth-duration-v1" if case.id=="QD02" else
                                "qd01-bandwidth-duration-v1") if mode=="sweep" else None,
              "target_jobs":int(target) if mode=="sweep" else None,
              "target_active_s":float(target) if mode=="endurance" else None,
              "threads_per_job":1,"timeout_s":timeout,"worker_options":options,
              "environment":env,"timed_scope":("warm-job-batch-wall-v1" if engine=="warm" else
                                               "cold-job-batch-wall-v1"),"scored":False}
    if manifest["id"]=="EN02":
        manifest["resource_sample_interval_s"]=SAMPLE_INTERVAL_S
        manifest["resource_monitor_method"]="psutil-compute-workers-batch-boundary-v2"
    if evidence:
        from .process_evidence import PROCESS_PROTOCOL,export_evidence
        manifest["process_evidence_protocol"]=PROCESS_PROTOCOL
    with exclusive(path),stop_on_interrupt() as stop:
        db=open_journal(path,manifest,resume)
        try:
            for key in options:
                execute_config(db,key,mode,case,target,timeout,stop,engine)
                if stop[0]:
                    break
            summaries=[config_summary(db,key,mode,target) for key in options]
            if evidence:
                for key,row in zip(options,summaries):
                    row["job_evidence"]=export_evidence(db,key,case,row)
            report={**manifest,"configurations":summaries}
            if evidence and len(dumps(report).encode())>7*1024**2:
                for row in summaries:
                    row["job_evidence"]={"state":"unavailable","reason":"trial_report_byte_limit"}
            save_json(report,output,indent=None) if evidence else save_json(report,output)
        finally:
            db.close()
    return report
