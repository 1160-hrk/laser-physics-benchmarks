"""Budgeted, local native size map. No ranking or system configuration changes."""
from html import escape
from pathlib import Path
from statistics import median
from time import perf_counter

from .comparison import single_metric, positive
from .custom_tuning import custom_case, trial_value
from .cpu_scope import describe_cpu_scope
from .environment import metadata
from .parallel import cpu_limit
from .runner import run_case, save_json
from .workload_guidance import choose

# Fixed common sizes, interleaved by tier; never resize a timed workload.
PLAN = (
    ("NM04", 65536, 256), ("NM01", 512, None), ("NM02", 512, None),
    ("NM04", 262144, 512), ("NM01", 1536, None), ("NM02", 1024, None),
    ("NM04", 1048576, 1024), ("NM01", 4096, None), ("NM02", 2048, None),
    ("NM04", 4194304, 2048), ("NM01", 8192, None), ("NM02", 4096, None),
)


def grid(limit, physical):
    if type(limit) is not int or limit < 1:
        raise ValueError("positive CPU limit required")
    counts = [1, limit]
    if type(physical) is int and 1 <= physical <= limit:
        counts.append(physical)
    counts += [max(1, limit//2), min(2, limit), min(4, limit)]
    if limit >= 32:
        counts.append(limit//4)
    return list(dict.fromkeys(counts))


def observed_cap(case, raw, requested):
    """A uniform valid OpenBLAS clamp only suggests a count to retest."""
    if case.id not in ("NM01", "NM02"):
        return requested
    if (raw.get("case") != case.metadata()
            or raw.get("requested_native_threads") != requested
            or raw.get("requested_repeats") != 1
            or raw.get("requested_warmup") is not True
            or single_metric(raw)[0] is None):
        return requested
    obs = raw.get("native_observation") or {}
    pools = raw.get("native_threadpools")
    if obs.get("pool_observation") != "reported_mismatch" or not isinstance(pools,list) or not pools:
        return requested
    if not all(isinstance(p, dict) and p.get("user_api") == "blas"
               and p.get("internal_api") == "openblas"
               and type(p.get("num_threads")) is int
               and 1 <= p["num_threads"] < requested for p in pools):
        return requested
    counts = {p["num_threads"] for p in pools}
    return counts.pop() if len(counts) == 1 else requested


def cpu_equivalent(raw):
    values = [v.get("cpu_equivalent") for v in raw.get("compute_cpu_samples", [])
              if isinstance(v, dict)]
    values = [v for v in values if positive(v)]
    return median(values) if values else None


def render(report):
    e = lambda v: escape(str(v), quote=True)
    def fmt(v):
        return "—" if v is None else f"{v:.5g}"
    rows = []
    detail = []
    for p in report["points"]:
        c = p["case"]
        name = c["id"] + " / n=" + str(c["parameters"]["n"])
        if "side" in c["parameters"]:
            name += " / side=" + str(c["parameters"]["side"])
        rec = p.get("recommendation")
        best = rec["fastest"] if rec else {}
        practical = rec["recommended"] if rec else {}
        rows.append("<tr>" + "".join("<td>"+e(v)+"</td>" for v in
                    (name,p["state"],best.get("parallelism","—"),
                     fmt(best.get("value")),practical.get("parallelism","—"),
                     fmt(practical.get("value")))) + "</tr>")
        detail.append("<h3>"+e(name)+"</h3><p>Estimated bytes: "+e(c["estimated_bytes"])+
                      "; candidate ceiling: "+e(p.get("candidate_limit","—"))+"</p>")
        detail.append("<table><tr><th>Phase</th><th>Requested threads</th><th>Status</th>"
                      "<th>Validated seconds</th><th>CPU time / wall time</th><th>Raw record</th></tr>")
        for t in p["trials"]:
            detail.append("<tr>"+"".join("<td>"+e(v)+"</td>" for v in
                (t["phase"],t["threads"],t["status"],fmt(t["value_s"]),
                 fmt(t["cpu_equivalent"]),t["file"]))+"</tr>")
        detail.append("</table>")
    return ("<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            "<title>LaserBench native size map</title><style>body{font:15px system-ui;"
            "max-width:1100px;margin:2rem auto;padding:0 1rem}table{border-collapse:collapse;"
            "width:100%;margin-bottom:1rem}th,td{padding:.5rem;border-bottom:1px solid #ccc;"
            "text-align:left}small{color:#555}</style><h1>Native size map — unranked</h1><p>"+
            e(report["environment"].get("cpu_model"))+" · "+e(report["state"])+
            " · "+fmt(report.get("wall_s"))+" s</p><p>Validated compute latency only. "
            "NM04 combines 1D and 2D FFT round trips. CPU equivalents are observations, "
            "not verified thread counts. No recommendation for incomplete searches.</p>"
            "<table><tr><th>Size</th><th>State</th><th>Fastest threads</th><th>Seconds</th>"
            "<th>Practical threads</th><th>Seconds</th></tr>"+"".join(rows)+"</table>"
            "<h2>Measured trials</h2>"+"".join(detail)+"<h2>Limitations</h2><ul>"+
            "".join("<li>"+e(v)+"</li>" for v in report["limitations"])+"</ul></html>")


def characterize(output, *, budget_s=900, worker_timeout_s=60, tiers=3, dimensions=None,
                 cases=("NM04","NM01","NM02"), provenance=None,
                 execute=run_case, environment=metadata, scope=describe_cpu_scope,
                 available=cpu_limit, clock=perf_counter):
    if (type(budget_s) is not int or not 30 <= budget_s <= 7200
            or type(worker_timeout_s) is not int or not 1 <= worker_timeout_s <= 600
            or type(tiers) is not int or not 1 <= tiers <= 4
            or not cases or len(set(cases)) != len(cases)
            or any(c not in ("NM01","NM02","NM04") for c in cases)):
        raise ValueError("invalid native characterization plan")
    if dimensions is not None and (not dimensions or len(set(dimensions)) != len(dimensions)
            or any(type(n) is not int or n < 1 for n in dimensions)):
        raise ValueError("invalid native dimensions")
    selected = [(i,p) for i,p in enumerate(PLAN[:3*tiers])
                if p[0] in cases and (dimensions is None or p[1] in dimensions)]
    if not selected or (dimensions is not None and set(dimensions) != {p[1] for _,p in selected}):
        raise ValueError("dimensions must select existing fixed cases")
    plan = [custom_case(*p) for _,p in selected]
    # Higher fixed tiers have larger setup, warmup and compute costs. These
    # are budget weights only; neither case identity nor trial scope changes.
    weights = [2**(i//3) for i,_ in selected]
    env = environment()
    limit = available()
    initial = grid(limit, env.get("physical_cpus"))
    root = Path(output)
    root.mkdir(parents=True, exist_ok=False)
    report = {"kind":"native-size-map","revision":1,"scored":False,
              "environment":env,"cpu_scope":scope(),"provenance":provenance,
              "budget_s":budget_s,"worker_timeout_s":worker_timeout_s,
              "initial_grid":initial,"state":"running","points":[],
              "point_budget_policy":"tier-weighted-carryover-v1",
              "limitations":[
                  "Synthetic complex128 inputs; exact tested sizes only.",
                  "Fixed common size plan. Memory skips are not zero scores.",
                  "One warmup and one timed validated computation per fresh process.",
                  "Three independent confirmation samples per finalist; screen values never enter recommendation.",
                  "Smallest confirmed count at 95% of best confirmed reciprocal latency; not a global optimum.",
                  "CPU-time equivalents include all process threads and do not prove effective FFT concurrency.",
                  "Wall budget uses fixed tier weights (1,2,4,8); unused time rolls forward. Subprocess cleanup and reporting may extend it.",
                  "No library replacement, ranking submission, or system setting changes."]}
    for case in plan:
        report["points"].append({"case":case.metadata(),"state":"not_started",
                                 "trials":[],"recommendation":None})
    start = clock()
    deadline = start + budget_s

    def checkpoint():
        report["wall_s"] = max(0., clock()-start)
        save_json(report, root/"native-map.json")

    checkpoint()
    try:
        for i, (case, point) in enumerate(zip(plan, report["points"])):
            remaining = deadline-clock()
            if remaining < 1:
                break
            # Reserve proportionally more time for larger fixed tiers.
            # Recompute from actual elapsed wall time, never granted slots.
            allocation = remaining*weights[i]/sum(weights[i:])
            until = min(deadline, clock()+allocation)
            point["allocated_budget_s"] = allocation
            point["state"] = "running"
            point["candidate_limit"] = limit

            def trial(n, phase, rep):
                left = until-clock()
                if left < 1:
                    return None
                timeout = min(worker_timeout_s, left)
                print(f"Native map {case.id} n={case.parameters['n']} {phase}: {n} threads", flush=True)
                raw = execute(case, repeats=1, threads=n, timeout=timeout, warmup=True)
                value = trial_value(case, raw, n)
                filename = f"point-{i:02d}-{phase}-{n}-{rep}.json"
                save_json(raw, root/filename)
                point["trials"].append({"phase":phase,"threads":n,"repeat":rep,
                    "status":raw.get("status"),"reason":raw.get("reason"),
                    "value_s":value,"cpu_equivalent":cpu_equivalent(raw),"file":filename})
                checkpoint()
                return raw, value

            rates = {}
            tested = set()
            # Probe the maximum first for BLAS so a reported clamp can alter
            # the candidate grid. The clamped timing itself is never eligible.
            cap = limit
            if case.id in ("NM01","NM02"):
                result = trial(limit,"screen",1)
                if result is not None:
                    raw, value = result
                    tested.add(limit)
                    cap = observed_cap(case,raw,limit)
                    if value is not None:
                        rates[limit] = value
            point["candidate_limit"] = cap
            points = list(dict.fromkeys(min(n,cap) for n in initial))
            point["screen_grid"] = points
            for n in points:
                if n in tested:
                    continue
                result = trial(n,"screen",1)
                if result is None:
                    break
                raw,value = result
                tested.add(n)
                if value is not None:
                    rates[n] = value
                # A memory skip applies to this fixed size, not a faster
                # or smaller substitute. Stop the point, retain evidence.
                if raw.get("reason") == "estimated_memory_exceeds_budget":
                    break
            finalists = sorted({1,*sorted(rates,key=lambda n:(rates[n],n))[:2]}) if rates else []
            # Include the smallest screened count near the best, if distinct.
            if rates:
                smallest = min(n for n in rates if rates[n] <= min(rates.values())/.95)
                finalists = sorted(set(finalists+[smallest]))
            point["finalists"] = finalists
            samples = {n:[] for n in finalists}
            failed = set()
            for rep in range(1,4):
                for n in finalists if rep%2 else reversed(finalists):
                    if n in failed:
                        continue
                    result = trial(n,"confirm",rep)
                    if result is None or result[1] is None:
                        failed.add(n)
                    else:
                        samples[n].append(result[1])
            confirmed = [{"parallelism":n,"samples":s,"value":median(s)}
                         for n,s in samples.items() if len(s)==3 and n not in failed]
            point["confirmations"] = confirmed
            complete = (set(points) <= rates.keys() and bool(finalists)
                        and len(confirmed)==len(finalists))
            point["state"] = "completed" if complete else "partial" if rates else "unavailable"
            if complete:
                point["recommendation"] = choose({"state":"valid","confirmations":confirmed}, cap, False)
            checkpoint()
        report["environment_after"] = environment()
        report["environment_unchanged"] = report["environment_after"] == env
        if not report["environment_unchanged"]:
            for point in report["points"]:
                point["recommendation"] = None
        report["state"] = ("completed" if report["environment_unchanged"] and
                           all(p["state"]=="completed" for p in report["points"])
                           else "partial")
    except KeyboardInterrupt:
        report["state"] = "interrupted"
        for point in report["points"]:
            point["recommendation"] = None
    except BaseException:
        report["state"] = "error"
        for point in report["points"]:
            point["recommendation"] = None
        raise
    finally:
        checkpoint()
        (root/"native-map.html").write_text(render(report), encoding="utf-8")
    return report
