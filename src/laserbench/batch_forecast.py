"""Bounded-work local forecasting of homogeneous finite batches, not rankings."""
from pathlib import Path
from statistics import median
from time import perf_counter

from .custom_batch import measure, value, recommend, MAX_JOBS
from .custom_tuning import custom_case
from .hybrid_capacity import grid, finalists, available_memory
from .environment import metadata
from .cpu_scope import describe_cpu_scope
from .parallel import cpu_limit, WORKER_HEADROOM, stop_on_interrupt
from .runner import save_json

MIN_JOBS=MAX_JOBS+1
MAX_TARGET=10**9
FIT_BATCHES=2
HOLDOUT_BATCHES=4
REPEATS=3
ERROR_LIMIT=0.20
PROTOCOL="homogeneous-batch-component-forecast-v1"


def calibration_count(p,target,full):
    return full*p+target%p


def component_model(row,pt,target,full=FIT_BATCHES):
    p,t=pt
    count=calibration_count(p,target,full)
    if value(row,pt,count) is None:
        return None
    times=row["batch_times_s"]
    return {"startup_s":row["startup_s"],"shutdown_s":row["shutdown_s"],
            "full_batch_s":median(times[:full]),
            "tail_jobs":target%p,"tail_s":times[-1] if target%p else 0.}


def predict(model,p,jobs):
    if jobs%p!=model["tail_jobs"]:
        raise ValueError("unmeasured tail size")
    return model["startup_s"]+(jobs//p)*model["full_batch_s"]+model["tail_s"]+model["shutdown_s"]


def aggregate(models):
    if not models or len({r["tail_jobs"] for r in models})!=1:
        raise ValueError("incompatible calibration models")
    return {k:models[0][k] if k=="tail_jobs" else median(r[k] for r in models)
            for k in models[0]}


def check_holdout(model,row,pt,target):
    p,_=pt
    actual=component_model(row,pt,target,HOLDOUT_BATCHES)
    if actual is None:
        return None
    count=calibration_count(p,target,HOLDOUT_BATCHES)
    observed=row["makespan_s"]
    forecast=predict(model,p,count)
    total_error=abs(forecast-observed)/observed
    full_error=abs(model["full_batch_s"]-actual["full_batch_s"])/actual["full_batch_s"]
    return {"jobs":count,"predicted_s":forecast,"observed_s":observed,
            "relative_makespan_error":total_error,"relative_full_batch_error":full_error,
            "passed":max(total_error,full_error)<=ERROR_LIMIT}


def tune_forecast(case,jobs,output_dir,timeout=1800,*,execute=measure,
                  environment=metadata,scope=describe_cpu_scope,available=cpu_limit,
                  memory=available_memory):
    if case.metadata()!=custom_case(case.id,case.parameters["n"],case.parameters.get("side")).metadata():
        raise ValueError("invalid custom case")
    if type(jobs) is not int or not MIN_JOBS<=jobs<=MAX_TARGET:
        raise ValueError("forecast target must be 257..1000000000 jobs; use custom-batch for smaller targets")
    if type(timeout) is not int or timeout<1:
        raise ValueError("positive integer timeout required")
    env=environment()
    cpu=available()
    mem=memory()
    # Keep the longer holdout smaller than the target for every candidate.
    limit=min(cpu,mem//2//(case.estimated_bytes+WORKER_HEADROOM),jobs//5)
    points=grid(cpu,env.get("physical_cpus"),limit)
    root=Path(output_dir)
    root.mkdir(parents=True,exist_ok=False)
    report={"kind":"custom-batch-forecast","revision":1,"scored":False,
            "protocol":PROTOCOL,"case":case.metadata(),"target_jobs":jobs,
            "environment":env,"cpu_scope":scope(),"cpu_limit":cpu,
            "initial_available_bytes":mem,"process_limit":limit,
            "grid":[list(pt) for pt in points],"timeout_s":timeout,
            "fit_full_batches":FIT_BATCHES,"holdout_full_batches":HOLDOUT_BATCHES,
            "holdout_relative_error_limit":ERROR_LIMIT,"trials":[],"forecasts":[],
            "recommendation":None,"state":"running",
            "limitations":["Synthetic homogeneous jobs and fixed barrier scheduling only.",
                           "Prediction extrapolates stable batch duration, not a measurement of the target.",
                           "Short holdout cannot establish long-run thermal stability or confidence intervals.",
                           "Empirical range spans three calibration predictions; it is not a statistical interval.",
                           "Calibration work is bounded per candidate, not a total wall-time deadline.",
                           "Process count is additionally limited to target_jobs//5 for the held-out run.",
                           "No user data, actual research workload, automatic upload or score."]}
    start=perf_counter()
    def checkpoint():
        save_json(report,root/"batch-forecast.json")
    checkpoint()
    try:
        with stop_on_interrupt() as stop:
            def trial(pt,phase,i,full):
                if stop[0]:
                    raise KeyboardInterrupt
                p,t=pt
                count=calibration_count(p,jobs,full)
                name=f"{phase}-{p}p-{t}t-{i}"
                print(f"Forecast {phase}: {p} processes x {t} threads; {count} calibration jobs",flush=True)
                raw=execute(case,p,t,count,timeout,root/(name+".jsonl"),
                            cpu=cpu,memory=memory,stopped=lambda:stop[0],job_limit=5*cpu)
                save_json(raw,root/(name+".json"))
                model=component_model(raw,pt,jobs,full)
                report["trials"].append({"phase":phase,"processes":p,"threads_per_process":t,
                    "calibration_jobs":count,"state":raw["state"],"model":model,"report":name+".json"})
                checkpoint()
                if stop[0] or raw["state"]=="interrupted":
                    raise KeyboardInterrupt
                return raw,model
            rates={}
            for pt in points:
                _,model=trial(pt,"screen",1,FIT_BATCHES)
                if model is not None:
                    rates[pt]=1/predict(model,pt[0],jobs)
            selected=finalists(rates)
            report["finalists"]=[list(pt) for pt in selected]
            models={pt:[] for pt in selected}
            for i in range(REPEATS):
                for pt in selected if i%2==0 else reversed(selected):
                    _,model=trial(pt,"fit",i+1,FIT_BATCHES)
                    models[pt].append(model)
            for pt in selected:
                if any(m is None for m in models[pt]):
                    continue
                p,t=pt
                model=aggregate(models[pt])
                # Entire new pool, more full batches, no holdout data used in fit.
                raw,_=trial(pt,"holdout",1,HOLDOUT_BATCHES)
                check=check_holdout(model,raw,pt,jobs)
                estimates=[predict(m,p,jobs) for m in models[pt]]
                report["forecasts"].append({"processes":p,"threads_per_process":t,
                    "predicted_s":predict(model,p,jobs),
                    "calibration_prediction_samples_s":estimates,
                    "empirical_prediction_range_s":[min(estimates),max(estimates)],
                    "model":model,"holdout":check,"eligible":bool(check and check["passed"])})
                checkpoint()
        report["environment_after"]=environment()
        report["environment_unchanged"]=report["environment_after"]==env
        eligible=[{**r,"median_s":r["predicted_s"]} for r in report["forecasts"] if r["eligible"]]
        if report["environment_unchanged"]:
            choice=recommend(eligible)
            if choice:
                # Remove the internal adapter key: target predictions are not measured medians.
                report["recommendation"]={"policy":choice["policy"],
                    **{k:{a:b for a,b in choice[k].items() if a!="median_s"}
                       for k in ("fastest","recommended")}}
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
