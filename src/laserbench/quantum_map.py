"""Local size/solver map for synthetic quantum dynamics and sparse matvecs."""
import argparse
from contextlib import redirect_stdout
from dataclasses import replace
from html import escape
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter

from .comparison import positive, single_metric
from .cpu_scope import describe_cpu_scope
from .environment import metadata
from .parallel import cpu_limit
from .registry import get_case
from .runner import run_case, save_json, THREAD_VARS
from .tdse_tuning import tdse_case, sample as tdse_sample

TDSE_SIZES = (128,512,2048,8192)
DENSITY_SIZES = (24,64,192,512)
SPARSE_SIZES = (4096,16384,65536,262144)
BANDWIDTHS = (2.,30.)
HALF_WIDTHS = (1,4,16)
DURATION = 4.
REPEATS = 3
KINDS = ("tdse","lindblad","spmv")
METHODS = ("dop853-csr","dop853-stencil","dop853-dense","radau-csc","radau-dense")


def density_case(n):
    if type(n) is not int or not 4<=n<=512:
        raise ValueError("invalid density dimension")
    base=get_case("QD03","standard")
    return replace(base,profile="quantum-map-density",parameters={**base.parameters,
                   "n":n,"duration":DURATION},scored=False,
                   timed_scope="quantum-map-density-compute-v1",estimated_bytes=2048*n*n)


def _spmv_prepare(p):
    import numpy as np
    from scipy.sparse import diags
    n, w = p["n"],p["half_width"]
    offsets=list(range(-w,w+1))
    weights=[complex(1/(1+abs(k)), k/(1+abs(k))**2) for k in offsets]
    a=diags(weights,offsets,shape=(n,n),format="csr",dtype=np.complex128)
    i=np.arange(n,dtype=np.float64)
    x=np.cos(.13*i)+1j*np.sin(.27*i)
    return p,a,x,offsets,weights


def _spmv_compute(data):
    p,a,x,offsets,weights=data
    for _ in range(p["iterations"]):
        y=a@x
    return p,x,y,offsets,weights,int(a.nnz)


def _spmv_validate(result):
    import numpy as np
    p,x,y,offsets,weights,nnz=result
    ref=np.zeros_like(x)
    for k,v in zip(offsets,weights):
        if k<0:
            ref[-k:]+=v*x[:k]
        elif k>0:
            ref[:-k]+=v*x[k:]
        else:
            ref+=v*x
    err=float(np.linalg.norm(y-ref)/max(np.linalg.norm(ref),1e-30))
    finite=math.isfinite(err)
    return {"passed":finite and err<=p["validation_tol"] and nnz==p["nnz"],
            "relative_error":err if finite else None,"tolerance":p["validation_tol"],
            "nnz":nnz}


def sparse_case(n,half_width):
    if (type(n) is not int or not 64<=n<=262144 or type(half_width) is not int
            or half_width not in HALF_WIDTHS or n<=half_width):
        raise ValueError("invalid sparse dimensions")
    w=half_width
    nnz=(2*w+1)*n-w*(w+1)
    return replace(get_case("NM03","standard"),profile="quantum-map-spmv",
                   algorithm="complex-banded-csr-spmv-v1",
                   parameters={"n":n,"half_width":w,"nnz":nnz,"iterations":16,
                               "validation_tol":1e-10},
                   prepare=_spmv_prepare,compute=_spmv_compute,validate=_spmv_validate,
                   scored=False,timed_scope="quantum-map-spmv-compute-v1",
                   estimated_bytes=96*nnz+256*n)


def methods_for(n):
    # Bound the dense direct-factorization scope; not a claim it cannot run.
    return tuple(m for m in METHODS if (m!="radau-dense" or n<=512)
                 and (m!="dop853-dense" or n<=2048))


def plan(tiers,kinds):
    points=[]
    for i in range(tiers):
        n=TDSE_SIZES[i]
        if "tdse" in kinds:
            for bw in BANDWIDTHS:
                points.append(("tdse",[tdse_case(n,bw,DURATION,m) for m in methods_for(n)]))
        if "lindblad" in kinds:
            points.append(("lindblad",[density_case(DENSITY_SIZES[i])]))
        if "spmv" in kinds:
            for w in HALF_WIDTHS:
                points.append(("spmv",[sparse_case(SPARSE_SIZES[i],w)]))
    return points


def isolated(case, *, repeats=1,threads=1,timeout=60,warmup=True):
    # TDSE uses the unchanged custom TDSE worker. New cases have an
    # independent entry point and never enter the ranked case registry.
    if case.profile=="custom-tdse":
        return run_case(case,repeats=repeats,threads=threads,timeout=timeout,warmup=warmup)
    if (type(repeats) is not int or repeats!=1 or warmup is not True or
            type(threads) is not int or threads<1 or timeout<=0):
        raise ValueError("invalid quantum-map worker request")
    p=case.parameters
    if case.profile=="quantum-map-density":
        reconstructed=density_case(p["n"])
    elif case.profile=="quantum-map-spmv":
        reconstructed=sparse_case(p["n"],p["half_width"])
    else:
        raise ValueError("unsupported quantum-map case")
    if reconstructed.metadata()!=case.metadata():
        raise ValueError("case identity mismatch")
    import psutil
    available=int(psutil.virtual_memory().available)
    evidence={"case":case.metadata(),"requested_native_threads":threads,
              "requested_repeats":1,"requested_warmup":True,
              "memory_available_bytes":available,"memory_budget_bytes":available//2,
              "timeout_s":timeout}
    if case.estimated_bytes>available//2:
        return {**evidence,"status":"skipped","reason":"estimated_memory_exceeds_budget"}
    env=dict(os.environ)
    env.update({k:str(threads) for k in THREAD_VARS})
    env.update(OMP_DYNAMIC="FALSE",MKL_DYNAMIC="FALSE")
    cmd=[sys.executable,"-m","laserbench.quantum_map","--worker",case.profile,
         "--n",str(p["n"])]
    if case.profile=="quantum-map-spmv":
        cmd+=["--half-width",str(p["half_width"])]
    start=perf_counter()
    try:
        proc=subprocess.run(cmd,env=env,capture_output=True,text=True,
                            encoding="utf-8",errors="replace",timeout=timeout)
        if proc.returncode:
            raw={"status":"error","reason":"worker_exit","returncode":proc.returncode}
        else:
            raw=json.loads(proc.stdout)
            if not isinstance(raw,dict) or raw.get("status") not in (
                    "passed","invalid","error","skipped"):
                raise ValueError("invalid worker protocol")
    except subprocess.TimeoutExpired:
        raw={"status":"timeout","reason":"worker_wall_timeout"}
    except (OSError,ValueError):
        raw={"status":"error","reason":"worker_launch_or_protocol_error"}
    return {**raw,**evidence,"worker_wall_s":perf_counter()-start}


def sample(case,raw,threads):
    if case.profile=="custom-tdse":
        return tdse_sample(case,raw,threads)
    if (raw.get("case")!=case.metadata() or raw.get("requested_native_threads")!=threads
            or raw.get("requested_repeats")!=1 or raw.get("requested_warmup") is not True
            or (raw.get("native_observation") or {}).get("pool_observation")=="reported_mismatch"):
        return None
    elapsed,_=single_metric(raw)
    if elapsed is None:
        return None
    tol=case.parameters["validation_tol"]
    def within(v,lower=0.):
        return type(v) in (int,float) and math.isfinite(v) and lower<=v<=tol
    for c in raw["checks"]:
        if c.get("tolerance")!=tol:
            return None
        if case.profile=="quantum-map-density":
            eigen=c.get("min_eigenvalue")
            if (c.get("solver_success") is not True or
                    not all(within(c.get(k)) for k in
                            ("density_frobenius_error","trace_error","hermiticity_error"))
                    or type(eigen) not in (int,float) or not math.isfinite(eigen) or eigen < -tol):
                return None
        elif c.get("nnz")!=case.parameters["nnz"] or not within(c.get("relative_error")):
            return None
    setup=raw.get("setup_times_s")
    if not isinstance(setup,list) or len(setup)!=1 or not positive(setup[0]):
        return None
    check=raw["checks"][-1]
    result={"compute_s":elapsed,"setup_s":setup[0],"setup_plus_compute_s":elapsed+setup[0]}
    if case.profile=="quantum-map-density":
        result.update({k:check[k] for k in ("density_frobenius_error","trace_error",
                       "hermiticity_error","min_eigenvalue","nfev","njev","nlu")})
    else:
        result.update(relative_error=check["relative_error"],nnz=check["nnz"],
                      nnz_per_s=case.parameters["nnz"]*case.parameters["iterations"]/elapsed)
    return result


def render(report):
    e=lambda x:escape(str(x),quote=True)
    rows=[]
    for p in report["points"]:
        for c in p["cases"]:
            m=c["case"]
            s=c.get("summary") or {}
            params=m["parameters"]
            label=f"{m['algorithm']} / n={params['n']}"
            if "bandwidth" in params:
                label+=f" / bandwidth={params['bandwidth']:g}"
            if "nnz" in params:
                label+=f" / nnz={params['nnz']}"
            rss=s.get("peak_rss_bytes")
            vals=(p["kind"],label,c["state"],
                  f"{s['median_compute_s']:.5g}" if s else "—",
                  f"{s['median_setup_plus_compute_s']:.5g}" if s else "—",
                  f"{rss/2**20:.4g}" if rss is not None else "—",
                  "yes" if p.get("fastest_compute")==m["algorithm"] else "—")
            rows.append("<tr>"+"".join("<td>"+e(v)+"</td>" for v in vals)+"</tr>")
    return ("<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            "<title>Quantum size map</title><style>body{font:15px system-ui;margin:2rem}"
            "table{border-collapse:collapse}td,th{padding:.5rem;border-bottom:1px solid #ccc;text-align:left}</style>"
            "<h1>Quantum size map — unranked</h1><p>"+e(report["state"])+
            " · requested native threads: "+e(report["requested_threads"])+"</p>"
            "<table><tr><th>Kind</th><th>Algorithm and size</th><th>Coverage</th>"
            "<th>Compute s</th><th>Setup + compute s</th><th>Max process peak RSS MiB</th>"
            "<th>Fastest within complete TDSE point</th></tr>"+"".join(rows)+"</table>"
            "<ul>"+"".join("<li>"+e(x)+"</li>" for x in report["limitations"])+"</ul></html>")


def characterize(output, *, tiers=3,kinds=KINDS,threads=1,budget_s=900,
                 worker_timeout_s=60,provenance=None,execute=isolated,
                 environment=metadata,scope=describe_cpu_scope,available=cpu_limit,
                 clock=perf_counter):
    if (type(tiers) is not int or not 1<=tiers<=4 or not kinds or len(kinds)!=len(set(kinds))
            or any(k not in KINDS for k in kinds)
            or type(threads) is not int or not 1<=threads<=available()
            or type(budget_s) is not int or not 30<=budget_s<=7200
            or type(worker_timeout_s) is not int or not 1<=worker_timeout_s<=600):
        raise ValueError("invalid quantum map plan")
    tasks=plan(tiers,kinds)
    root=Path(output)
    root.mkdir(parents=True,exist_ok=False)
    env=environment()
    cpu_scope=scope()
    report={"kind":"quantum-size-map","revision":1,"scored":False,
            "environment":env,"cpu_scope":cpu_scope,"provenance":provenance,
            "requested_threads":threads,"budget_s":budget_s,
            "worker_timeout_s":worker_timeout_s,"state":"running",
            "points":[{"kind":k,"state":"not_started","fastest_compute":None,
                "fastest_setup_plus_compute":None,"cases":[{"case":c.metadata(),
                "state":"not_started","trials":[],"summary":None} for c in cs]}
                for k,cs in tasks],
            "limitations":[
                "Dimensionless synthetic models, not a general molecular Hamiltonian.",
                "TDSE chain has an exact interaction-picture solution. Bandwidth is a spectral-span parameter, not proof of stiffness.",
                "Fixed duration, precision and tolerances within each model; dense methods deliberately omitted at larger sizes.",
                "Lindblad state has N squared complex elements; no explicit dense Liouvillian.",
                "Sparse matrix has deterministic banded structure; results do not generalize to arbitrary sparsity patterns.",
                "Three independent validated trials per setting. No winner when a TDSE point is incomplete.",
                "Compute timing excludes initialization and validation. Setup + compute excludes warmup and process startup.",
                "Peak RSS covers the whole worker including validation; OS measurement methods differ.",
                "Memory guard and wall budget are best effort; no rankings, uploads or system changes."]}
    start=clock()
    deadline=start+budget_s

    def checkpoint():
        report["wall_s"]=max(0.,clock()-start)
        save_json(report,root/"quantum-map.json")
    checkpoint()
    try:
        for i,((kind,cs),point) in enumerate(zip(tasks,report["points"])):
            left=deadline-clock()
            if left<1:
                break
            until=min(deadline,clock()+left/(len(tasks)-i))
            point["state"]="running"
            for rep in range(1,REPEATS+1):
                order=range(len(cs)) if rep%2 else reversed(range(len(cs)))
                for j in order:
                    c=cs[j]
                    row=point["cases"][j]
                    if row["state"]=="failed":
                        continue
                    left=until-clock()
                    if left<1:
                        break
                    # Reserve part of the remaining point budget for peers,
                    # so one dense timeout does not consume the whole group.
                    pending=sum(REPEATS-len(q["trials"]) for q in point["cases"]
                                if q["state"]!="failed")
                    timeout=min(worker_timeout_s,left,max(1.,2*left/max(1,pending)))
                    print(f"Quantum map {kind} {c.algorithm} n={c.parameters['n']} repeat={rep}",flush=True)
                    raw=execute(c,repeats=1,threads=threads,timeout=timeout,warmup=True)
                    result=sample(c,raw,threads)
                    filename=f"point-{i:02d}-case-{j:02d}-{rep}.json"
                    save_json(raw,root/filename)
                    rss=raw.get("peak_rss") or {}
                    row["trials"].append({"repeat":rep,"file":filename,"status":raw.get("status"),
                                         "reason":raw.get("reason"),"sample":result,"peak_rss":rss})
                    row["state"]="measured" if result else "failed"
                    checkpoint()
            for row in point["cases"]:
                trials=row["trials"]
                if len(trials)!=REPEATS or not all(t["sample"] for t in trials):
                    row["state"]="partial" if trials else "not_started"
                    continue
                samples=[t["sample"] for t in trials]
                rss=[t["peak_rss"] for t in trials]
                methods={v.get("method") for v in rss}
                comparable=len(methods)==1 and None not in methods and all(
                    type(v.get("bytes")) is int and v["bytes"]>0 for v in rss)
                row["summary"]={"median_compute_s":median(s["compute_s"] for s in samples),
                    "median_setup_plus_compute_s":median(s["setup_plus_compute_s"] for s in samples),
                    "samples":samples,"peak_rss_bytes":max(v["bytes"] for v in rss) if comparable else None,
                    "peak_rss_method":next(iter(methods)) if comparable else None}
                row["state"]="completed"
            complete=all(row["summary"] for row in point["cases"])
            point["state"]="completed" if complete else "partial"
            if complete and kind=="tdse":
                for key,metric in (("fastest_compute","median_compute_s"),
                                   ("fastest_setup_plus_compute","median_setup_plus_compute_s")):
                    point[key]=min(point["cases"],key=lambda c:(c["summary"][metric],
                                                               c["case"]["algorithm"]))["case"]["algorithm"]
            checkpoint()
        report["environment_after"]=environment()
        report["cpu_scope_after"]=scope()
        report["environment_unchanged"]=(report["environment_after"]==env and
                                         report["cpu_scope_after"]==cpu_scope)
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
                p["fastest_compute"]=p["fastest_setup_plus_compute"]=None
        checkpoint()
        (root/"quantum-map.html").write_text(render(report),encoding="utf-8")
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--worker",required=True,choices=("quantum-map-density","quantum-map-spmv"))
    p.add_argument("--n",required=True,type=int)
    p.add_argument("--half-width",type=int)
    a=p.parse_args()
    try:
        with redirect_stdout(sys.stderr):
            from .worker import execute
            if a.worker=="quantum-map-density":
                if a.half_width is not None:
                    raise ValueError("density worker does not take half-width")
                case=density_case(a.n)
            else:
                case=sparse_case(a.n,a.half_width)
            import psutil
            if case.estimated_bytes>psutil.virtual_memory().available//2:
                result={"status":"skipped","reason":"estimated_memory_exceeds_budget"}
            else:
                result=execute(case,1,True)
    except Exception as exc:
        result={"status":"error","reason":type(exc).__name__}
    print(json.dumps(result,allow_nan=False))


if __name__=="__main__":
    main()
