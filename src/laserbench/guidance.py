"""Local operational guidance: measured settings are not global optima."""
from html import escape
from .comparison import identity, single_metric, parallel_metric, index_configs
from .reporting import display

# Advice concerns implementations of these particular workloads, not all algorithms.
GUIDE={
    "NM01":("Dense matrix products","For one large matrix product, use native BLAS threads; for many independent products, measure process throughput."),
    "NM02":("Hermitian eigensystems","For one dense eigensystem, test LAPACK/BLAS threads. For many independent matrices, consider separate processes and RAM."),
    "NM03":("Sparse matrix-vector products","Start with one native thread. Independent problems can use processes; sparse kernels may saturate memory bandwidth."),
    "NM04":("FFT","Test FFT workers for a single large transform; for many independent small transforms use processes with one FFT worker."),
    "NM05":("Memory streaming","Start with one thread; measure aggregate bandwidth before increasing workers. More workers can compete for bandwidth."),
    "QD01":("Explicit TDSE","For independent field/initial-state sweeps use persistent processes with one native thread each. A single trajectory is sequential in time."),
    "QD02":("Sparse Radau TDSE","Use persistent processes with one native thread for independent trajectories. Keep the sparse Jacobian and real/imaginary split."),
    "QD03":("Lindblad dynamics","Parallelize independent density matrices; start with one native thread per process. Memory grows with the square of the state dimension."),
    "NL01":("Split-step NLSE","Use one thread per independent pulse/parameter job initially; test FFT workers for larger grids. Time/propagation steps are dependent."),
    "NL02":("GNLSE/RK4IP","Parallelize independent propagation jobs; tune FFT workers at actual grid size. Do not parallelize dependent integration steps."),
    "OP01":("Three-wave mixing","Vectorize independent conditions before adding processes. Test memory-bandwidth limits."),
    "OP02":("Pulsed OPA","Parallelize independent pulse conditions. Start with one FFT worker per process; test large transforms separately."),
    "OP03":("OPO cavity","Parallelize independent cavity conditions, not successive round trips. Test FFT threading for large grids."),
    "LS01":("Laser rate equations","Vectorize independent parameter sets; use processes for separate integrations, not dependent time steps."),
    "LS02":("Passive mode locking","Parallelize independent cavity simulations; test FFT workers for large grids. Round trips are sequential."),
    "LS03":("Mode-locking build-up","Use independent seeded simulations as process jobs, preserve seed and numerical checks. Round trips are sequential."),
    "CH01":("RHF/DFT","Test PySCF native threads and memory budget on the actual molecule; avoid multiplying a large thread count by many processes."),
    "CH02":("RHF/MP2","Test PySCF threads and integral-storage path; limit concurrent molecules by RAM and scratch capacity.")
}
NATIVE_PROBES=("NM01","NM02","NM04")
MARGIN=0.05


def pool_state(row):
    pools=row.get("native_threadpools")
    n=row.get("requested_native_threads")
    if not isinstance(pools,list) or not pools:
        return "unobserved"
    return "reported_match" if all(isinstance(p,dict) and p.get("num_threads")==n for p in pools) else "reported_mismatch"


def native_choice(base,probe):
    """Compare the same case at two requested thread settings only."""
    a,ea=single_metric(base)
    b,eb=single_metric(probe)
    n=probe.get("requested_native_threads")
    if (ea or eb or identity(base["case"])!=identity(probe["case"])
            or base.get("requested_native_threads")!=1 or type(n) is not int or n<=1
            or base.get("requested_repeats")!=probe.get("requested_repeats")
            or base.get("requested_warmup") is not True or probe.get("requested_warmup") is not True):
        return None
    # Prefer fewer requested threads unless median improvement clears 5%
    # and the observed timing ranges are separated. This is not a confidence interval.
    faster=b<=a*(1-MARGIN) and max(probe["times_s"])<min(base["times_s"])
    return {"tested_threads":[1,n],"median_s":[a,b],"speedup":a/b,
            "suggested_requested_threads":n if faster else 1,
            "observed_pool_state":[pool_state(base),pool_state(probe)],
            "selection":"clear_measured_gain" if faster else "conservative_start_no_clear_gain"}


def sweep_choice(obj):
    if (obj.get("id")!="PS02" or obj.get("mode")!="sweep" or
        obj.get("case",{}).get("id")!="QD02" or obj["case"].get("profile")!="quick" or
        obj.get("target_jobs")!=32):
        return None
    rows=[]
    rejected=[]
    for key,row in index_configs(obj).items():
        rate,count,error=parallel_metric(obj,row)
        if error:
            rejected.append({"requested":key,"reason":error})
        else:
            rows.append({"requested":key,"workers":count,"jobs_per_s":rate,
                         "parallel_efficiency":None})
    baseline=next((x["jobs_per_s"] for x in rows if x["requested"]=="1"),None)
    if not rows or baseline is None:
        return None
    for row in rows:
        row["speedup"]=row["jobs_per_s"]/baseline
        row["parallel_efficiency"]=row["speedup"]/row["workers"]
    best=max(rows,key=lambda x:x["jobs_per_s"])
    # Select the smallest tested count within 95% of best throughput.
    near=min((x for x in rows if x["jobs_per_s"]>=best["jobs_per_s"]*(1-MARGIN)),
             key=lambda x:x["workers"])
    return {"workload":"QD02 Quick / PS02 / 32 jobs","threads_per_job":1,
            "tested_valid":rows,"excluded":rejected,"fastest_tested_workers":best["workers"],
            "suggested_workers":near["workers"],"suggested_jobs_per_s":near["jobs_per_s"],
            "selection":"smallest_tested_count_within_5_percent_of_best"}


def build_guidance(core,chemistry=None,native=None,parallel=None):
    rows=[]
    probe_index={r["case"]["id"]:r for r in (native or {}).get("cases",[])}
    for row in core["cases"]+(chemistry or {}).get("cases",[]):
        ident=row["case"]["id"]
        if ident not in GUIDE:
            continue
        title,tip=GUIDE[ident]
        value,error=single_metric(row)
        probe=probe_index.get(ident)
        measured=native_choice(row,probe) if probe is not None else None
        rows.append({"id":ident,"profile":row["case"]["profile"],"title":title,
                     "serial_median_s":value,"serial_status":error or "passed",
                     "general_guidance":tip,"native_thread_test":measured})
    return {"schema_version":1,"kind":"operating-guidance","revision":1,"scored":False,
            "cases":rows,"process_sweep":sweep_choice(parallel) if parallel else None,
            "limitations":[
                "Recommendations apply to the tested sizes, implementations and available resources.",
                "Requested thread counts are not verified effective concurrency; inspect reported pools.",
                "Only QD02 Quick process scaling and explicitly probed native-thread cases have measured settings.",
                "Do not transfer the worker count to other algorithms or larger grids without testing.",
                "Keep processes times native threads within the usable CPU budget initially; RAM and bandwidth can bind sooner.",
                "No thermal, power, sustained-load or GPU conclusion follows from this short suite."
            ]}


def render_guidance(obj):
    def e(v):
        return escape(display(v),quote=True)
    head=('<!doctype html><html lang="en"><meta charset="utf-8"><title>LaserBench operating guidance</title>'
          '<style>body{font:15px system-ui,sans-serif;max-width:1050px;margin:2rem auto;padding:0 1rem;line-height:1.5}'
          'table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccc;padding:.6rem;text-align:left;vertical-align:top}</style>'
          '<h1>Operating guidance for this machine</h1><p>Measured settings are provisional; untested settings are starting points, not optima.</p>')
    sweep=obj["process_sweep"]
    if sweep:
        head+=('<h2>Independent Radau jobs (QD02 Quick only)</h2><p>Suggested tested count: <strong>'
               +e(sweep["suggested_workers"])+'</strong> processes, 1 requested native thread per process. Fastest tested: '
               +e(sweep["fastest_tested_workers"])+'. Selection favors fewer workers within 5% of maximum throughput.</p>'
               '<table><tr><th>Workers</th><th>Jobs/s</th><th>Speedup</th><th>Efficiency</th></tr>')
        for r in sweep["tested_valid"]:
            head+="<tr>"+"".join("<td>"+e(v)+"</td>" for v in (r["workers"],r["jobs_per_s"],r["speedup"],r["parallel_efficiency"]))+"</tr>"
        head+="</table>"
        if sweep["excluded"]:
            head+="<p>Excluded: "+e([r["requested"]+": "+r["reason"] for r in sweep["excluded"]])+"</p>"
    else:
        head+="<p>No eligible QD02 Quick sweep with one-worker baseline; process count not measured.</p>"
    head+='<h2>Workload-specific settings</h2><table><tr><th>Case</th><th>Serial measurement</th><th>Tested native threads</th><th>Implementation guidance</th></tr>'
    for r in obj["cases"]:
        t=r["native_thread_test"]
        choice=("Requested "+str(t["suggested_requested_threads"])+"; tested "+str(t["tested_threads"])+
                "; speedup "+format(t["speedup"],".3g")+"x; pools "+", ".join(t["observed_pool_state"])) if t else "Not measured"
        head+="<tr>"+"".join("<td>"+e(v)+"</td>" for v in (
            r["id"]+" "+r["title"],r["serial_status"] if r["serial_median_s"] is None else str(round(r["serial_median_s"],6))+" s",
            choice,r["general_guidance"]))+"</tr>"
    return head+"</table><h2>Limits</h2><ul>"+"".join("<li>"+e(x)+"</li>" for x in obj["limitations"])+"</ul></html>"
