"""Unranked working-set map using the existing validated two-pass triad."""
from html import escape
from pathlib import Path
from statistics import median
from time import perf_counter

from .comparison import positive
from .cpu_scope import describe_cpu_scope
from .environment import metadata
from .memory_capacity import isolated_bandwidth, bandwidth_metric
from .native_map import grid
from .parallel import cpu_limit
from .runner import save_json
from .workload_guidance import choose

# Total footprint = three float64 arrays, independent of worker count.
EXPONENTS = (8,10,12,14,16,18,20,21,22,23,24,25,26,27)
DEFAULT_MAX = 24
REPEATS = 3


def spec(exponent):
    if type(exponent) is not int or exponent not in EXPONENTS:
        raise ValueError("unsupported working-set size")
    n = 2**exponent
    # Fixed per-size iteration policy, not a machine-specific calibration.
    iterations = max(4,min(8192,(2**28+40*n-1)//(40*n)))
    return {"elements":n,"array_bytes":24*n,"iterations":iterations,
            "logical_bytes":40*n*iterations,
            "timed_scope":"threaded-two-pass-triad-wall-v1"}


def render(report):
    e = lambda x:escape(str(x),quote=True)
    def rate(v):
        return "—" if v is None else f"{v/1e9:.4g}"
    rows=[]
    details=[]
    for p in report["points"]:
        s=p["spec"]
        c=p.get("recommendation")
        base=next((v["value"] for v in p.get("confirmations",[]) if v["parallelism"]==1),None)
        best=c["fastest"] if c else {}
        practical=c["recommended"] if c else {}
        rows.append("<tr>"+"".join("<td>"+e(x)+"</td>" for x in
                    (f"{s['array_bytes']/1024:g}",s["iterations"],p["state"],
                     rate(base),best.get("parallelism","—"),rate(best.get("value")),
                     practical.get("parallelism","—"),rate(practical.get("value"))))+"</tr>")
        details.append("<h3>"+e(f"{s['array_bytes']/1024:g} KiB")+"</h3>"
                       "<table><tr><th>Phase</th><th>Workers</th><th>Status</th>"
                       "<th>Logical GB/s</th><th>Raw record</th></tr>")
        for t in p["trials"]:
            details.append("<tr>"+"".join("<td>"+e(x)+"</td>" for x in
                 (t["phase"],t["workers"],t["status"],rate(t["value"]),t["file"]))+"</tr>")
        details.append("</table>")
    return ("<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            "<title>Memory working-set map</title><style>body{font:15px system-ui;max-width:1100px;"
            "margin:2rem auto;padding:0 1rem}table{border-collapse:collapse;width:100%}"
            "td,th{padding:.5rem;border-bottom:1px solid #ccc;text-align:left}</style>"
            "<h1>Memory working-set map — unranked</h1><p>"+e(report["state"])+
            " · "+e(report["environment"].get("cpu_model"))+"</p>"
            "<p>Logical GB/s, not hardware-bus traffic. The total three-array footprint stays fixed "
            "across worker counts. Small working sets include software overhead and cache reuse.</p>"
            "<table><tr><th>Total KiB</th><th>Iterations</th><th>State</th><th>1 worker GB/s</th>"
            "<th>Fastest workers</th><th>GB/s</th><th>Practical workers</th><th>GB/s</th></tr>"+
            "".join(rows)+"</table><h2>Trial evidence</h2>"+"".join(details)+
            "<h2>Limitations</h2><ul>"+"".join("<li>"+e(v)+"</li>" for v in report["limitations"])+"</ul></html>")


def characterize(output, *, budget_s=900, worker_timeout_s=45, extended=False,
                 exponents=None, provenance=None, execute=isolated_bandwidth,
                 environment=metadata, scope=describe_cpu_scope,
                 available=cpu_limit, clock=perf_counter):
    if (type(budget_s) is not int or not 30<=budget_s<=7200 or
            type(worker_timeout_s) is not int or not 1<=worker_timeout_s<=300 or
            type(extended) is not bool):
        raise ValueError("invalid memory diagnostic budget")
    allowed = tuple(x for x in EXPONENTS if extended or x<=DEFAULT_MAX)
    sizes = tuple(exponents) if exponents is not None else allowed
    if not sizes or len(sizes)!=len(set(sizes)) or any(type(x) is not int or x not in allowed for x in sizes):
        raise ValueError("invalid working-set selection")
    env=environment()
    cpu_scope=scope()
    limit=available()
    counts=grid(limit,env.get("physical_cpus"))
    root=Path(output)
    root.mkdir(parents=True,exist_ok=False)
    report={"kind":"memory-working-set-map","revision":1,"scored":False,
            "environment":env,"cpu_scope":cpu_scope,"provenance":provenance,
            "budget_s":budget_s,"worker_timeout_s":worker_timeout_s,
            "extended":extended,"initial_grid":counts,"state":"running",
            "points":[{"spec":spec(x),"state":"not_started","trials":[],
                       "recommendation":None} for x in sizes],
            "limitations":[
                "Two-pass NumPy float64 triad; logical bytes count 5 transfers per element per iteration.",
                "Repeated warm working sets, not cold-cache traffic or measured physical memory-bus bytes.",
                "Small arrays include Python, NumPy and executor overhead; no direct cache latency, cache capacity or cache-level identification.",
                "Fixed aggregate footprint split into disjoint worker chunks; per-worker footprint changes with worker count.",
                "Thread placement, cache sharing, NUMA locality and hardware traffic are not controlled or verified.",
                "Memory admission uses half of current available RAM plus per-worker allowance; estimates are not peak-RSS guarantees.",
                "Three independent valid confirmations per finalist; 95% near-best policy is not a confidence interval.",
                "Best-effort wall budget includes subprocesses; bookkeeping and cleanup may extend it. No ranking or uploads."]}
    start=clock()
    deadline=start+budget_s

    def checkpoint():
        report["wall_s"]=max(0.,clock()-start)
        save_json(report,root/"memory-map.json")

    checkpoint()
    try:
        for i,p in enumerate(report["points"]):
            remaining=deadline-clock()
            if remaining<1:
                break
            until=min(deadline,clock()+remaining/(len(sizes)-i))
            s=p["spec"]
            n,it=s["elements"],s["iterations"]
            # Small sizes emphasize the serial working-set curve. Parallel
            # comparisons begin at 6 MiB total; no implicit per-PC resizing.
            candidates=[1] if s["array_bytes"]<6*2**20 else [v for v in counts if v<=n]
            p["screen_grid"]=candidates
            p["state"]="running"

            def trial(workers,phase,rep):
                left=until-clock()
                if left<1:
                    return None
                print(f"Memory map {s['array_bytes']/2**20:g} MiB {phase}: {workers} workers",flush=True)
                raw=execute(n,it,workers,timeout=min(worker_timeout_s,left))
                value=bandwidth_metric(raw,n,it,workers)
                file=f"size-{i:02d}-{phase}-{workers}-{rep}.json"
                save_json(raw,root/file)
                p["trials"].append({"phase":phase,"workers":workers,"repeat":rep,
                    "value":value,"status":raw.get("status"),"reason":raw.get("reason"),"file":file})
                checkpoint()
                return raw,value

            rates={}
            for w in candidates:
                result=trial(w,"screen",1)
                if result is None:
                    break
                raw,value=result
                if positive(value):
                    rates[w]=value
                # A larger worker count has no smaller memory estimate.
                if raw.get("reason")=="estimated_memory_exceeds_budget" and w==1:
                    break
            finalists=[]
            if rates:
                near=min(w for w,v in rates.items() if v>=.95*max(rates.values()))
                finalists=sorted({1,near,*sorted(rates,key=lambda w:(-rates[w],w))[:2]})
            p["finalists"]=finalists
            samples={w:[] for w in finalists}
            failed=set()
            for rep in range(1,REPEATS+1):
                for w in finalists if rep%2 else reversed(finalists):
                    if w in failed:
                        continue
                    result=trial(w,"confirm",rep)
                    if result is None or not positive(result[1]):
                        failed.add(w)
                    else:
                        samples[w].append(result[1])
            confirmed=[{"parallelism":w,"samples":v,"value":median(v)}
                       for w,v in samples.items() if len(v)==REPEATS and w not in failed]
            p["confirmations"]=confirmed
            complete=set(candidates)<=rates.keys() and bool(finalists) and len(confirmed)==len(finalists)
            p["state"]="completed" if complete else "partial" if rates else "unavailable"
            if complete:
                p["recommendation"]=choose({"state":"valid","confirmations":confirmed},limit,True)
            checkpoint()
        report["environment_after"]=environment()
        report["cpu_scope_after"]=scope()
        report["environment_unchanged"]=(report["environment_after"]==env and
                                         report["cpu_scope_after"]==cpu_scope)
        if not report["environment_unchanged"]:
            for p in report["points"]:
                p["recommendation"]=None
        report["state"]="completed" if report["environment_unchanged"] and all(
            p["state"]=="completed" for p in report["points"]) else "partial"
    except KeyboardInterrupt:
        report["state"]="interrupted"
        for p in report["points"]:
            p["recommendation"]=None
    except BaseException:
        report["state"]="error"
        for p in report["points"]:
            p["recommendation"]=None
        raise
    finally:
        checkpoint()
        (root/"memory-map.html").write_text(render(report),encoding="utf-8")
    return report
