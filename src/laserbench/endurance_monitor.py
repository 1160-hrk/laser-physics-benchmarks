"""Optional EN02 batch-boundary resource observations, outside timed batches."""
import json
import math
from time import time

SAMPLE_INTERVAL_S=60
MAX_EXPORT_SAMPLES=120


def snapshot(pool,active_s,valid_jobs,phase):
    import psutil
    rss=[]
    cpu=[]
    for worker in pool.workers:
        try:
            proc=worker.compute_process
            if proc is None or not proc.is_running():
                continue
            with proc.oneshot():
                m=proc.memory_info()
                t=proc.cpu_times()
            rss.append(int(m.rss))
            cpu.append(float(t.user+t.system))
        except (psutil.Error,OSError,AttributeError):
            continue
    # Do not export PIDs, paths, individual process names, or host identifiers.
    count=len(pool.workers)
    battery=None
    try:
        if hasattr(psutil,"sensors_battery"):
            b=psutil.sensors_battery()
            if b is not None:
                battery=b.power_plugged
    except (OSError,psutil.Error,NotImplementedError):
        pass
    try:
        memory=int(psutil.virtual_memory().available)
    except (OSError,psutil.Error):
        memory=None
    return {"unix_s":time(),"active_s":float(active_s),"valid_jobs":int(valid_jobs),
            "phase":phase,"method":"psutil-compute-workers-batch-boundary-v2","expected_workers":count,"observed_workers":len(rss),
            "worker_rss_sum_bytes":sum(rss) if len(rss)==count else None,
            "worker_rss_max_bytes":max(rss) if len(rss)==count and rss else None,
            "worker_cpu_s_sum":sum(cpu) if len(cpu)==count else None,
            "system_available_bytes":memory,"ac_power_observed":battery}


def record_sample(db,segment,index,data):
    with db:
        db.execute("INSERT INTO endurance_samples VALUES(?,?,?)",
                   (segment,index,json.dumps(data,allow_nan=False,sort_keys=True)))


def summarize_samples(db,key):
    rows=[{"segment":seg,**json.loads(data)} for seg,data in db.execute(
        """SELECT e.segment,e.data FROM endurance_samples e JOIN segments s
        ON e.segment=s.id WHERE s.config=? ORDER BY e.segment,e.sample""",(key,))]
    if not rows:
        return None
    def extreme(field,fn):
        values=[r[field] for r in rows if r[field] is not None]
        return fn(values) if values else None
    n=len(rows)
    stride=max(1,math.ceil((n-1)/(MAX_EXPORT_SAMPLES-1)))
    exported=rows[::stride]
    if exported[-1]!=rows[-1]:
        exported.append(rows[-1])
    methods={r.get("method","psutil-direct-workers-batch-boundary-v1") for r in rows}
    return {"sample_interval_target_s":SAMPLE_INTERVAL_S,"sample_count":n,
            "fully_observed_samples":sum(r["observed_workers"]==r["expected_workers"] for r in rows),
            "max_observed_worker_rss_sum_bytes":extreme("worker_rss_sum_bytes",max),
            "min_observed_system_available_bytes":extreme("system_available_bytes",min),
            "samples":exported,"temperature_c":None,"wall_power_w":None,
            "method":next(iter(methods)) if len(methods)==1 else "mixed-monitor-methods"}
