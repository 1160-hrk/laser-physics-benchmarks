"""Operational suggestions from validated current-series measurements, never scores."""
from html import escape
import json
from statistics import median

from .comparison import positive
from .guidance import GUIDE, NATIVE_PROBES
from .memory_capacity import PROFILES
from .registry import get_case

FRACTION = 0.95
PROFILES_ORDER = ("quick", "standard", "extended")
METHODS = {
    "NM01": "Use complex128 BLAS matrix multiplication; batch independent products only after checking memory and throughput.",
    "NM02": "For dense Hermitian matrices use eigh, not general eig. If only a few eigenpairs are needed, evaluate a sparse iterative solver with residual checks.",
    "NM03": "Use CSR for repeated sparse matvecs; preserve sparsity instead of forming a dense matrix.",
    "NM04": "Use explicit scipy.fft workers; preserve normalization and numerical precision.",
    "QD01": "Use a sparse Hamiltonian and adaptive DOP853 for the tested nonstiff model. Recheck tolerances and conservation on the actual problem.",
    "QD02": "Use sparse Jacobian and real/imaginary split for the tested stiff Radau problem. Validate convergence before changing tolerance or solver.",
    "QD03": "Use a matrix-free density-matrix evolution; avoid constructing a dense Liouvillian of dimension n² by n².",
    "NL01": "Use split-step FFT; verify step-size convergence, time window and aliasing.",
    "NL02": "Use RK4IP for the tested GNLSE; verify grid and propagation-step convergence.",
    "OP01": "Vectorize independent conditions; check photon-flux invariants.",
    "OP02": "Keep propagation steps sequential; parallelize independent pulses; verify walk-off and step convergence.",
    "OP03": "Keep round trips sequential; parallelize cavity parameters and verify convergence.",
    "LS01": "Vectorize independent rate-equation systems or use separate processes; validate solver stiffness and convergence.",
    "LS02": "Parallelize independent cavity conditions, not dependent round trips; check steady-state criteria.",
    "LS03": "Parallelize independent fixed seeds or parameter sets; preserve seed provenance and convergence criteria.",
    "CH01": "Keep basis, functional, grid and SCF convergence fixed; measure integral-storage path and memory before changing execution policy.",
    "CH02": "Keep basis and MP2 accuracy fixed; distinguish in-memory and disk-backed integral storage and budget scratch space.",
}


def confirmed(row, limit):
    """Use full confirmed samples only, not screening values or interpolations."""
    if not isinstance(row, dict) or row.get("state")!="valid":
        return []
    entries = row.get("confirmations")
    if not isinstance(entries,list):
        entries = [row]
    valid = []
    seen = set()
    for r in entries:
        n = r.get("parallelism")
        v = r.get("value")
        s = r.get("samples")
        if (type(n) is int and 1<=n<=limit and n not in seen and positive(v)
                and isinstance(s,list) and len(s)==3 and all(positive(x) for x in s)
                and median(s)==v):
            valid.append({"parallelism":n,"value":v,"samples":s})
            seen.add(n)
    return valid


def choose(row, limit, higher):
    rows=confirmed(row,limit)
    if not rows:
        return None
    best=min(rows,key=lambda r:(-r["value"] if higher else r["value"],r["parallelism"]))
    near=[r for r in rows if (r["value"]>=FRACTION*best["value"] if higher else
                               r["value"]<=best["value"]/FRACTION)]
    suggested=min(near,key=lambda r:r["parallelism"])
    return {"fastest":best,"recommended":suggested,"confirmed":rows,
            "policy":"smallest_confirmed_parallelism_within_95_percent_of_best_rate"}


def describe_case(case):
    return {"id":case.id,"profile":case.profile,"title":GUIDE.get(case.id,(case.id,""))[0],
            "parameters":case.parameters,"algorithm":case.algorithm,"precision":case.precision,
            "backend":case.backend,"estimated_bytes":case.estimated_bytes}


def build_guidance(projection):
    metrics=projection["metrics"]
    limit=projection["cpu_scope"]["search_cpu_limit"]
    rows=[]
    for ident,(title,tip) in GUIDE.items():
        for profile in PROFILES_ORDER:
            try:
                case=get_case(ident,profile)
            except ValueError:
                continue
            record=describe_case(case)
            key=f"native-{profile}/{ident}"
            native=choose(metrics.get(key),limit,False) if ident in NATIVE_PROBES else None
            process=choose(metrics.get("process/QD02"),limit,True) if (ident,profile)==("QD02","quick") else None
            record.update(single_job=native,independent_jobs=process,
                          general=tip,implementation=METHODS.get(ident,tip),
                          serial_baseline=metrics.get("core/"+ident,{}).get("value") if profile=="standard" else None,
                          evidence="confirmed_exact_workload" if native or process else "general_starting_point_only")
            rows.append(record)
    memory=[]
    for profile,(n,it) in PROFILES.items():
        result=choose(metrics.get(f"memory-{profile}/triad"),limit,True)
        memory.append({"profile":profile,"working_set_bytes":24*n,"elements":n,"iterations":it,
                       "choice":result})
    return {"kind":"adaptive-workload-guidance","revision":1,"scored":False,
            "machine":projection["machine"],"cpu_limit":limit,"archive_sha256":projection["archive_sha256"],
            "cases":rows,"memory":memory,"limitations":[
                "Exact tested algorithm, precision, size and software only; no interpolation to other inputs.",
                "For unmeasured sizes the text is a starting point, not a measured optimum.",
                "Requested thread counts are not verified effective concurrency.",
                "Near-best policy is a resource-saving heuristic, not a confidence interval.",
                "For independent jobs check current available RAM, number of jobs and CPU allocation before launch.",
                "Memory estimates are not peak RSS guarantees. Do not change precision or tolerances for speed without independent validation.",
                "Hybrid and memory hierarchy diagnostics are not yet included in submitted ranking evidence."
            ]}


def render_section(report):
    def e(x):
        return escape(str(x),quote=True)
    def setting(choice,kind):
        if not choice:
            return "Not measured for this size and objective"
        selected=choice["recommended"]
        fastest=choice["fastest"]
        fmt=lambda r: f"{r['parallelism']} {kind}, {r['value']:.5g}"
        return (e(fmt(selected))+"<br><small>Fastest tested: "+e(fmt(fastest))+
                "; confirmed samples: "+e(selected["samples"])+"</small>")
    body=("<h2>Workload-specific operating guidance</h2><p>Choose by workload, exact size and objective. "
          "Recommendations use the smallest confirmed setting achieving at least 95% of best confirmed rate. "
          "For latency, rate means reciprocal compute time. Ranking scores are unchanged.</p>"
          "<div class='scroll'><table><thead><tr><th>Workload and size</th><th>Single-job latency (s)</th>"
          "<th>Independent jobs (jobs/s)</th><th>Implementation and limitations</th></tr></thead><tbody>")
    for row in report["cases"]:
        params=json.dumps(row["parameters"],sort_keys=True,ensure_ascii=True)
        body+=("<tr><td><strong>"+e(row["id"]+" "+row["title"])+"</strong><br>"+e(row["profile"])+
               "<details><summary>Exact workload</summary><code>"+e(params)+"</code><br>"+
               e(row["algorithm"]+" / "+row["precision"]+" / "+row["backend"])+
               "<br>Estimated bytes per job: "+e(row["estimated_bytes"])+"</details></td><td>"+
               setting(row["single_job"],"requested threads")+
               ("<br>Standard baseline (1 requested thread): "+e(f"{row['serial_baseline']:.5g} s")
                if positive(row["serial_baseline"]) else "")+
               "</td><td>"+setting(row["independent_jobs"],"processes × 1 thread")+"</td><td>"+
               e(row["implementation"])+"<br><small>"+e(row["general"])+"</small></td></tr>")
    body+="</tbody></table></div><h2>Memory streaming</h2><table><tr><th>Working set</th><th>Recommended workers / logical bytes/s</th></tr>"
    for row in report["memory"]:
        body+="<tr><td>"+e(f"{row['working_set_bytes']/2**20:g} MiB")+"</td><td>"+setting(row["choice"],"workers")+"</td></tr>"
    return body+"</table><h2>Limits</h2><ul>"+"".join("<li>"+e(x)+"</li>" for x in report["limitations"])+"</ul>"


def render_guidance(report):
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            "<title>LaserBench workload guidance</title><style>body{font:15px system-ui,sans-serif;margin:2rem;color:#172033}"
            "table{border-collapse:collapse}td,th{border-bottom:1px solid #ddd;padding:.55rem;text-align:left;vertical-align:top}"
            ".scroll{overflow:auto}small{color:#536275}code{overflow-wrap:anywhere}</style></head><body>"
            "<h1>Compute settings for this machine</h1><p>"+escape(report["machine"]["cpu_model"])+
            " · "+str(report["cpu_limit"])+" usable requested CPU slots</p>"+render_section(report)+"</body></html>")
