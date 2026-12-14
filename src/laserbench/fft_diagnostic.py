"""Unranked FFT shape and installed-backend diagnostic, with isolated workers."""
import argparse
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter, perf_counter_ns, process_time_ns, get_clock_info
from html import escape

from .runner import THREAD_VARS, save_json
from .environment import metadata
from .cpu_scope import describe_cpu_scope
from .parallel import cpu_limit
from .native_map import grid
from .comparison import positive

# Equal total elements across shapes within each tier. A batch transforms
# only the last axis; a 2D workload transforms both axes.
PLAN = (
    ("small-1d", (65536,), (-1,), 8),
    ("small-batch", (16,4096), (-1,), 8),
    ("small-2d", (256,256), (-2,-1), 8),
    ("large-1d", (1048576,), (-1,), 4),
    ("large-batch", (64,16384), (-1,), 4),
    ("large-2d", (1024,1024), (-2,-1), 4),
)
BACKENDS = ("scipy", "numpy", "fftw")
FFTW_PIN = "0.15.1"
FFTW_POLICY = "estimate-warm-interface-cache-v1"
TOL = 1e-10
REPEATS = 3
LAUNCHES = 2


def spec(name):
    for label, shape, axes, iterations in PLAN:
        if name == label:
            return {"name":label,"shape":list(shape),"axes":list(axes),
                    "iterations":iterations,"seed":401,"dtype":"complex128",
                    "norm":"backward","estimated_bytes":160*math.prod(shape)}
    raise ValueError("unknown FFT diagnostic shape")


def binary_digest(backend):
    # No path or compiler command line is exported.
    modname = {"scipy":"scipy.fft._pocketfft.pypocketfft",
               "numpy":"numpy.fft._pocketfft_umath", "fftw":"pyfftw.pyfftw"}[backend]
    try:
        module = importlib.import_module(modname)
        with Path(module.__file__).open("rb") as f:
            return hashlib.file_digest(f,"sha256").hexdigest()
    except (ImportError, AttributeError, OSError, TypeError):
        return None


def validate(x, f, y, axes):
    """Round trip, Parseval and independently evaluated nonzero DFT bins."""
    import numpy as np
    if any(a.shape != x.shape or a.dtype != np.complex128 for a in (f,y)):
        return {"passed":False,"reason":"shape_or_precision_mismatch"}
    norm = float(np.linalg.norm(x.ravel()))
    n = math.prod(x.shape[a] for a in axes)
    if not positive(norm):
        return {"passed":False,"reason":"invalid_input_norm"}
    errors = [float(np.linalg.norm((y-x).ravel())/norm),
              abs(float(np.linalg.norm(f.ravel()))/(math.sqrt(n)*norm)-1)]
    if len(axes)==2:
        rows, cols = x.shape
        for k,l in ((1,2),(3,5)):
            z = np.exp(-2j*np.pi*k*np.arange(rows)/rows) @ x @ np.exp(-2j*np.pi*l*np.arange(cols)/cols)
            errors.append(float(abs(f[k,l]-z)/(math.sqrt(n)*norm)))
    else:
        xx, ff = x.reshape(-1,n), f.reshape(-1,n)
        for i in sorted({0,len(xx)//2,len(xx)-1}):
            scale = max(float(np.linalg.norm(xx[i]))*math.sqrt(n),1e-30)
            for k in (1,3):
                z = np.dot(xx[i],np.exp(-2j*np.pi*k*np.arange(n)/n))
                errors.append(float(abs(ff[i,k]-z)/scale))
    finite = all(math.isfinite(v) for v in errors)
    return {"passed":finite and max(errors)<=TOL,"tolerance":TOL,
            "roundtrip_error":errors[0] if finite else None,
            "parseval_error":errors[1] if finite else None,
            "max_direct_bin_error":max(errors[2:]) if finite else None}


def worker(name, backend, workers):
    if backend not in BACKENDS or (backend=="numpy" and workers is not None) or (
            backend in ("scipy","fftw") and (type(workers) is not int or workers<1)):
        raise ValueError("invalid FFT backend or worker request")
    p = spec(name)
    import numpy as np
    import scipy
    from scipy import fft as scipy_fft
    import psutil
    from threadpoolctl import threadpool_limits
    if p["estimated_bytes"] > psutil.virtual_memory().available//2:
        return {"status":"skipped","reason":"estimated_memory_exceeds_budget"}
    rng = np.random.Generator(np.random.PCG64(p["seed"]))
    x = rng.standard_normal(p["shape"]) + 1j*rng.standard_normal(p["shape"])
    digest = hashlib.sha256(x.astype("<c16",copy=False).tobytes()).hexdigest()
    fft = scipy_fft if backend=="scipy" else np.fft
    extra = {}
    axes = tuple(p["axes"])
    kwargs = {"norm":p["norm"]}
    if backend=="scipy":
        kwargs["workers"] = workers
    if backend=="fftw":
        try:
            import pyfftw
            from pyfftw.interfaces import numpy_fft, cache
        except ImportError:
            return {"status":"skipped","reason":"optional_pyfftw_unavailable"}
        if pyfftw.__version__ != FFTW_PIN:
            return {"status":"skipped","reason":"optional_pyfftw_version_mismatch"}
        fft = numpy_fft
        cache.enable()
        cache.set_keepalive_time(3600)
        kwargs.update(threads=workers, planner_effort="FFTW_ESTIMATE", overwrite_input=False)
        extra = {"pyfftw":pyfftw.__version__, "fftw_version":str(pyfftw.fftw_version).strip() or None,
                 "fftw_policy":FFTW_POLICY}
    if len(axes)==2:
        forward, inverse = fft.fft2, fft.ifft2
        kwargs["axes"] = axes
    else:
        forward, inverse = fft.fft, fft.ifft
        kwargs["axis"] = axes[0]
    checks, wall, cpu = [], [], []
    # Pin BLAS to one independently of FFT worker requests. The NumPy FFT
    # API has no explicit worker parameter; do not call it verified serial.
    with threadpool_limits(limits=1, user_api="blas"):
        for rep in range(REPEATS+1):
            c0, t0 = process_time_ns(), perf_counter_ns()
            for _ in range(p["iterations"]):
                f = forward(x, **kwargs)
                y = inverse(f, **kwargs)
            t1, c1 = perf_counter_ns(), process_time_ns()
            check = validate(x,f,y,axes)
            checks.append(check)
            del f,y
            if not check["passed"]:
                return {"status":"invalid","reason":"numerical_validation_failed","checks":checks}
            if rep:
                wall.append((t1-t0)/1e9)
                cpu.append((c1-c0)/1e9)
            else:
                first_block_s = (t1-t0)/1e9
    if backend=="fftw":
        cache.disable()
    return {**extra,"status":"passed","spec":p,"backend":backend,"workers":workers,
            "first_block_s":first_block_s,
            "input_sha256":digest,"binary_sha256":binary_digest(backend),
            "numpy":np.__version__,"scipy":scipy.__version__,
            "wall_block_s":wall,"cpu_block_s":cpu,"checks":checks,
            "process_clock_resolution_s":get_clock_info("process_time").resolution}


def execute(name, backend, workers, timeout):
    import psutil
    p = spec(name)
    available = int(psutil.virtual_memory().available)
    evidence = {"memory_available_bytes":available,"estimated_bytes":p["estimated_bytes"]}
    if p["estimated_bytes"]>available//2:
        return {**evidence,"status":"skipped","reason":"estimated_memory_exceeds_budget"}
    env = dict(os.environ)
    env.update({k:"1" for k in THREAD_VARS})
    env.update(OMP_DYNAMIC="FALSE", MKL_DYNAMIC="FALSE")
    if backend=="fftw":
        # FFTW may use OpenMP; BLAS remains separately restricted to one.
        env["OMP_NUM_THREADS"] = str(workers)
    cmd = [sys.executable,"-m","laserbench.fft_diagnostic","--worker",name,
           "--backend",backend]
    if workers is not None:
        cmd += ["--workers",str(workers)]
    try:
        result = subprocess.run(cmd,env=env,capture_output=True,text=True,
                                encoding="utf-8",errors="replace",timeout=timeout)
        if result.returncode:
            return {**evidence,"status":"error","reason":"worker_exit","returncode":result.returncode}
        raw = json.loads(result.stdout)
        if not isinstance(raw,dict):
            raise ValueError("invalid worker protocol")
        return {**raw,**evidence}
    except subprocess.TimeoutExpired:
        return {**evidence,"status":"timeout","reason":"worker_wall_timeout"}
    except (OSError,ValueError):
        return {**evidence,"status":"error","reason":"worker_launch_or_protocol_error"}


def valid(raw, name, backend, workers):
    if (raw.get("status")!="passed" or raw.get("spec")!=spec(name)
            or raw.get("backend")!=backend or raw.get("workers")!=workers):
        return False
    if backend=="fftw":
        digest = raw.get("binary_sha256")
        if (raw.get("pyfftw")!=FFTW_PIN or raw.get("fftw_policy")!=FFTW_POLICY
                or "fftw_version" not in raw
                or (raw["fftw_version"] is not None and
                    (not isinstance(raw["fftw_version"],str) or not raw["fftw_version"]))
                or not isinstance(digest,str) or len(digest)!=64
                or any(c not in "0123456789abcdef" for c in digest)
                or not positive(raw.get("first_block_s"))):
            return False
    wall,cpu,checks = (raw.get(k) for k in ("wall_block_s","cpu_block_s","checks"))
    digest = raw.get("input_sha256")
    return (isinstance(digest,str) and len(digest)==64 and
            all(c in "0123456789abcdef" for c in digest) and
            isinstance(wall,list) and len(wall)==REPEATS and all(positive(v) for v in wall)
            and isinstance(cpu,list) and len(cpu)==REPEATS and
            all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in cpu)
            and isinstance(checks,list) and len(checks)==REPEATS+1 and
            all(isinstance(c,dict) and c.get("passed") is True and c.get("tolerance")==TOL
                and all(type(c.get(k)) in (int,float) and math.isfinite(c[k]) and 0<=c[k]<=TOL
                        for k in ("roundtrip_error","parseval_error","max_direct_bin_error"))
                for c in checks))


def summarize(records, name, backend, workers):
    if len(records)!=LAUNCHES or not all(valid(r,name,backend,workers) for r in records):
        return None
    if len({(r["input_sha256"],r.get("binary_sha256"),r.get("numpy"),r.get("scipy"),
             r.get("pyfftw"),r.get("fftw_version"),r.get("fftw_policy"))
            for r in records})!=1:
        return None
    iterations = spec(name)["iterations"]
    times = [v/iterations for r in records for v in r["wall_block_s"]]
    equivalents = [c/t for r in records for c,t in zip(r["cpu_block_s"],r["wall_block_s"])]
    return {"median_roundtrip_s":median(times),"samples_roundtrip_s":times,
            "launch_medians_s":[median(r["wall_block_s"])/iterations for r in records],
            "median_cpu_equivalent":median(equivalents),
            "min_block_s":min(v for r in records for v in r["wall_block_s"]),
            "input_sha256":records[0]["input_sha256"],
            "binary_sha256":records[0].get("binary_sha256"),
            "numpy":records[0].get("numpy"),"scipy":records[0].get("scipy"),
            "pyfftw":records[0].get("pyfftw"),"fftw_version":records[0].get("fftw_version"),
            "fftw_policy":records[0].get("fftw_policy"),
            "first_blocks_s":[r.get("first_block_s") for r in records]}


def render(report):
    e = lambda x:escape(str(x),quote=True)
    def fmt(x):
        return "—" if x is None else f"{x:.5g}"
    rows = []
    for point in report["points"]:
        base = next((r["summary"] for r in point["settings"]
                     if r["backend"]=="scipy" and r["workers"]==1),None)
        for r in point["settings"]:
            s = r["summary"]
            t = s["median_roundtrip_s"] if s else None
            ratio = base["median_roundtrip_s"]/t if base and s and point.get("common_input") and point.get("consistent_builds") and report.get("environment_unchanged") else None
            rows.append("<tr>"+"".join("<td>"+e(v)+"</td>" for v in (
                point["spec"]["name"],point["spec"]["shape"],r["backend"],
                r["workers"] if r["workers"] is not None else "API default",
                "valid" if s else "incomplete",fmt(t),fmt(ratio),
                fmt(s["median_cpu_equivalent"] if s else None)))+"</tr>")
    return ("<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            "<title>FFT shape diagnostic</title><style>body{font:15px system-ui;margin:2rem}"
            "table{border-collapse:collapse}td,th{padding:.6rem;border-bottom:1px solid #ccc;text-align:left}</style>"
            "<h1>FFT shape diagnostic — unranked</h1><p>"+e(report["state"])+
            " · "+e(report["environment"].get("cpu_model"))+"</p>"
            "<p>Median of six timed blocks (two fresh processes), divided by round trips per block. "
            "Speedup uses SciPy workers=1 for the identical shape and input. NumPy has no explicit worker request. "
            "CPU time / wall time is not a verified active thread count. "
            "Optional FFTW uses FFTW_ESTIMATE with the interface cache enabled before the untimed warmup; "
            "cache hits are not verified. First block times are retained separately in JSON.</p>"
            "<table><tr><th>Shape</th><th>Dimensions</th><th>Backend API</th><th>Workers</th>"
            "<th>Coverage</th><th>Seconds / round trip</th><th>Speedup</th><th>CPU equivalent</th></tr>"+
            "".join(rows)+"</table><p>Short timing blocks may have coarse CPU-time resolution. "
            "Raw per-launch evidence and binary digests remain in local JSON. No scores or uploads.</p></html>")


def diagnose(output, *, budget_s=300, worker_timeout_s=45, tiers=2, provenance=None,
             include_fftw=False,
             run=execute, environment=metadata, scope=describe_cpu_scope,
             available=cpu_limit, clock=perf_counter):
    if (type(budget_s) is not int or not 30<=budget_s<=3600 or
            type(worker_timeout_s) is not int or not 1<=worker_timeout_s<=300 or
            type(tiers) is not int or tiers not in (1,2) or type(include_fftw) is not bool):
        raise ValueError("invalid FFT diagnostic plan")
    env = environment()
    counts = grid(available(),env.get("physical_cpus"))
    settings = [("scipy",1),("numpy",None)]+[("scipy",n) for n in counts if n!=1]
    if include_fftw:
        # Interleave the same explicit counts, not a backend-specific optimum.
        settings = [("numpy",None)] + [(b,n) for n in counts for b in ("scipy","fftw")]
    root = Path(output)
    root.mkdir(parents=True,exist_ok=False)
    report = {"kind":"fft-shape-diagnostic","revision":2 if include_fftw else 1,"scored":False,
              "optional_fftw":include_fftw,
              "environment":env,"cpu_scope":scope(),"provenance":provenance,
              "budget_s":budget_s,"worker_timeout_s":worker_timeout_s,
              "state":"running","points":[{"spec":spec(p[0]),"common_input":False,
                  "settings":[{"backend":b,"workers":n,"trials":[],"summary":None}
                              for b,n in settings]} for p in PLAN[:3*tiers]]}
    start = clock()
    deadline = start+budget_s

    def checkpoint():
        report["wall_s"] = max(0.,clock()-start)
        save_json(report,root/"fft-diagnostic.json")

    checkpoint()
    try:
        for i,p in enumerate(report["points"]):
            remaining = deadline-clock()
            if remaining<1:
                break
            until = min(deadline,clock()+remaining/(len(report["points"])-i))
            name = p["spec"]["name"]
            for launch in range(LAUNCHES):
                order = p["settings"] if launch==0 else reversed(p["settings"])
                for s in order:
                    left = until-clock()
                    if left<1:
                        break
                    b,n = s["backend"],s["workers"]
                    print(f"FFT {name}: {b} workers={n} launch={launch+1}",flush=True)
                    raw = run(name,b,n,min(worker_timeout_s,left))
                    file = f"{name}-{b}-{n}-{launch+1}.json"
                    save_json(raw,root/file)
                    s["trials"].append({"file":file,"status":raw.get("status")})
                    # Keep the raw record authoritative and reconstruct from it.
                    records = [json.loads((root/t["file"]).read_text(encoding="utf-8"))
                               for t in s["trials"]]
                    s["summary"] = summarize(records,name,b,n)
                    checkpoint()
            digests = {s["summary"]["input_sha256"] for s in p["settings"] if s["summary"]}
            p["common_input"] = len(digests)==1
            summaries = [s["summary"] for s in p["settings"] if s["summary"]]
            versions = {(s["numpy"],s["scipy"]) for s in summaries}
            p["consistent_builds"] = (len(versions)==1 and all(
                len({(s["summary"]["binary_sha256"],s["summary"]["pyfftw"],
                      s["summary"]["fftw_version"],s["summary"]["fftw_policy"])
                     for s in p["settings"] if s["backend"]==b and s["summary"]})<=1 for b in BACKENDS))
            checkpoint()
        report["environment_after"] = environment()
        report["environment_unchanged"] = report["environment_after"]==env
        report["state"] = ("completed" if report["environment_unchanged"] and
                           all(p["common_input"] and p.get("consistent_builds") and all(s["summary"] for s in p["settings"])
                               for p in report["points"]) else "partial")
    except KeyboardInterrupt:
        report["state"] = "interrupted"
    except BaseException:
        report["state"] = "error"
        raise
    finally:
        checkpoint()
        (root/"fft-diagnostic.html").write_text(render(report),encoding="utf-8")
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--worker",required=True,choices=[r[0] for r in PLAN])
    p.add_argument("--backend",required=True,choices=BACKENDS)
    p.add_argument("--workers",type=int)
    a = p.parse_args()
    print(json.dumps(worker(a.worker,a.backend,a.workers),allow_nan=False))


if __name__=="__main__":
    main()
