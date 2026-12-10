"""Local size-specific native latency tuning with synthetic inputs, never ranked."""
from dataclasses import replace
from pathlib import Path
from statistics import median
from time import perf_counter

from .capacity import worker_grid, refine_grid
from .comparison import identity, single_metric, positive
from .environment import metadata
from .cpu_scope import describe_cpu_scope
from .parallel import cpu_limit
from .registry import get_case
from .runner import run_case, save_json
from .workload_guidance import choose

SUPPORTED=("NM01","NM02","NM04")


def custom_case(ident, n, side=None):
    if ident not in SUPPORTED or type(n) is not int:
        raise ValueError("unsupported custom workload")
    base=get_case(ident,"standard")
    if ident=="NM04":
        if not 4<=n<=2**26 or type(side) is not int or not 4<=side<=16384:
            raise ValueError("FFT requires n=4..67108864 and side=4..16384")
        params={**base.parameters,"n":n,"side":side}
        estimate=160*(n+side*side)
    else:
        if not 4<=n<=32768 or side is not None:
            raise ValueError("matrix dimension must be 4..32768; side is FFT-only")
        params={**base.parameters,"n":n}
        estimate=(100 if ident=="NM01" else 160)*n*n
    # A distinct profile and timing identity, even if the size matches Standard.
    return replace(base,profile="custom",parameters=params,scored=False,
                   timed_scope="custom-native-compute-v1",estimated_bytes=estimate)


def trial_value(case,row,n):
    if (identity(row["case"])!=identity(case.metadata()) or
            row.get("requested_native_threads")!=n or
            row.get("requested_repeats")!=1 or row.get("requested_warmup") is not True):
        return None
    if case.id in ("NM01","NM02") and (row.get("native_observation") or {}).get("pool_observation")=="reported_mismatch":
        return None
    if case.id=="NM04" and row.get("requested_fft_workers")!=n:
        return None
    value,_=single_metric(row)
    return value if positive(value) and 1e-12<=value<=1e18 else None


def tune(case,output_dir,timeout=1800,*,execute=run_case,environment=metadata,
         scope=describe_cpu_scope,available=cpu_limit):
    if case.metadata()!=custom_case(case.id,case.parameters["n"],case.parameters.get("side")).metadata():
        raise ValueError("invalid custom case")
    if type(timeout) is not int or timeout<1:
        raise ValueError("positive integer timeout required")
    limit=available()
    env=environment()
    initial=worker_grid(limit,env.get("physical_cpus"))
    root=Path(output_dir)
    root.mkdir(parents=True,exist_ok=False)
    report={"kind":"custom-native-tuning","revision":1,"scored":False,
            "objective":"single_job_compute_latency","case":case.metadata(),
            "environment":env,"cpu_scope":scope(),"cpu_limit":limit,
            "timeout_s":timeout,"initial_grid":initial,"trials":[],
            "confirmations":[],"recommendation":None,"state":"running",
            "limitations":["Synthetic inputs of the requested dimensions, not the user's scientific model.",
                           "Only tested settings; no claim of global optimum or verified effective thread count.",
                           "No change of precision, algorithm or accuracy tolerance across candidates.",
                           "No ranked result, upload, or automatic system configuration change."]}
    start=perf_counter()
    def checkpoint():
        save_json(report,root/"custom-tuning.json")
    def trial(n,phase,i):
        print(f"Custom {case.id} {phase}: {n} requested threads",flush=True)
        raw=execute(case,repeats=1,threads=n,timeout=timeout,warmup=True)
        value=trial_value(case,raw,n)
        name=f"{phase}-{n}-{i}.json"
        save_json(raw,root/name)
        report["trials"].append({"phase":phase,"parallelism":n,"value":value,
                                 "status":raw.get("status"),"report":name})
        checkpoint()
        return value
    checkpoint()
    try:
        rates={}
        screened=set()
        for n in initial:
            screened.add(n)
            value=trial(n,"screen",1)
            if value is not None:
                rates[n]=1/value
        for n in refine_grid(screened,rates,limit):
            value=trial(n,"screen",1)
            if value is not None:
                rates[n]=1/value
        # A failed baseline is still confirmed. If memory admission skipped
        # every screen, do not retry the same allocation three more times.
        finalists=sorted({1,*sorted(rates,key=lambda n:(-rates[n],n))[:2]}) if rates else []
        report["finalists"]=finalists
        samples={n:[] for n in finalists}
        for i in range(3):
            for n in finalists if i%2==0 else reversed(finalists):
                samples[n].append(trial(n,"confirm",i+1))
        for n,values in samples.items():
            if all(v is not None for v in values):
                report["confirmations"].append({"parallelism":n,"value":median(values),"samples":values})
        report["environment_after"]=environment()
        report["environment_unchanged"]=report["environment_after"]==env
        if report["environment_unchanged"]:
            report["recommendation"]=choose({"state":"valid","confirmations":report["confirmations"]},limit,False)
        report["state"]="completed" if report["recommendation"] else "unavailable"
    except KeyboardInterrupt:
        report["state"]="interrupted"
    except BaseException:
        report["state"]="error"
        raise
    finally:
        report["wall_s"]=perf_counter()-start
        checkpoint()
    return report
