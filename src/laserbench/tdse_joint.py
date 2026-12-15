"""Budget-aware local joint TDSE method/thread tuning, never ranked."""
from pathlib import Path
from statistics import median
from time import perf_counter

from .capacity import worker_grid, refine_grid
from .cpu_scope import describe_cpu_scope
from .environment import metadata
from .parallel import cpu_limit
from .runner import run_case, save_json
from .tdse_tuning import METHODS, NONCOMMUTING, tdse_case, sample

REPEATS=3


def candidates(screened, methods, objective):
    """Preserve each method's best screen and overall best two settings."""
    key=lambda pt:(screened[pt][objective],pt[1],pt[0])
    chosen=set(sorted(screened,key=key)[:2])
    for m in methods:
        points=[pt for pt in screened if pt[0]==m]
        if points:
            chosen.add(min(points,key=key))
    return sorted(chosen,key=key)


def summarize(pt, rows):
    m,t=pt
    return {"method":m,"requested_threads":t,"samples":rows,
            "median_compute_s":median(r["compute_s"] for r in rows),
            "median_setup_plus_compute_s":median(r["setup_plus_compute_s"] for r in rows),
            "max_state_l2_error":max(r["state_l2_error"] for r in rows),
            "max_norm_error":max(r["norm_error"] for r in rows)}


def recommend(rows, objective):
    if not rows:
        return None
    metric="median_"+objective
    best=min(rows,key=lambda r:(r[metric],r["requested_threads"],r["method"]))
    near=min((r for r in rows if r[metric]<=best[metric]/.95),
             key=lambda r:(r["requested_threads"],r[metric],r["method"]))
    return {"fastest_confirmed":best,"resource_saving":near}


def tune_joint(n,bandwidth,duration,output_dir,*,model=NONCOMMUTING,
               coupling=1.,methods=METHODS,objective="compute_s",budget=600,
               timeout=120,execute=run_case,environment=metadata,
               available=cpu_limit,scope=describe_cpu_scope,clock=perf_counter):
    if type(budget) is not int or not 1<=budget<=86400 or type(timeout) is not int or timeout<1:
        raise ValueError("budget must be 1..86400 seconds; timeout must be positive")
    if objective not in ("compute_s","setup_plus_compute_s"):
        raise ValueError("invalid objective")
    if not methods or len(set(methods))!=len(methods) or any(m not in METHODS for m in methods):
        raise ValueError("invalid method list")
    methods=tuple(methods)
    cases={m:tdse_case(n,bandwidth,duration,m,model,coupling) for m in methods}
    env=environment()
    cpu=available()
    grid=worker_grid(cpu,env.get("physical_cpus"))
    root=Path(output_dir)
    root.mkdir(parents=True,exist_ok=False)
    report={"kind":"custom-tdse-joint-tuning","revision":1,"scored":False,
            "model":model,"problem":{k:v for k,v in next(iter(cases.values())).parameters.items() if k!="method"},
            "objective":objective,"environment":env,"cpu_scope":scope(),"cpu_limit":cpu,
            "budget_s":budget,"timeout_s":timeout,"initial_thread_grid":grid,
            "methods":[c.metadata() for c in cases.values()],"trials":[],"confirmed":[],
            "recommendation":None,"state":"running","budget_exhausted":False,
            "limitations":["Only tested synthetic model and settings; no global optimum claim.",
                           "Budget is an admission deadline, not a hard process-tree wall-time limit.",
                           "Reference and warmup consume budget but not timed compute.",
                           "Observed thread limits are not actual active thread counts.",
                           "The 95% resource-saving threshold is a heuristic, not statistical confidence."]}
    start=clock()
    def checkpoint():
        save_json(report,root/"tdse-joint.json")
    def remaining():
        return budget-(clock()-start)
    def trial(pt,phase,i,cap=None):
        m,t=pt
        left=remaining()
        if left<1:
            report["budget_exhausted"]=True
            return None,False
        # Screen with a bounded portion of the total budget; confirmation
        # gets the actual remaining budget, never a fresh full deadline.
        duration_limit=min(timeout,int(left),cap if cap is not None else timeout)
        if duration_limit<1:
            report["budget_exhausted"]=True
            return None,False
        name=f"{phase}-{m}-{t}-{i}.json"
        print(f"TDSE joint {phase}: {m}, {t} requested threads, timeout {duration_limit}s",flush=True)
        before=clock()
        raw=execute(cases[m],repeats=1,threads=t,timeout=duration_limit,warmup=True)
        s=sample(cases[m],raw,t)
        save_json(raw,root/name)
        report["trials"].append({"phase":phase,"method":m,"requested_threads":t,"repeat":i,
             "timeout_s":duration_limit,"elapsed_wall_s":clock()-before,
             "status":raw.get("status"),"sample":s,"report":name})
        checkpoint()
        return s,True
    checkpoint()
    try:
        screened={}
        attempted={m:set() for m in methods}
        # Give every method a one-thread opportunity first. Reserve half
        # the budget for confirmation by limiting admission of screens.
        screen_cap=max(1,min(timeout,budget//max(2,2*len(methods))))
        def screen(pt):
            if remaining()<=budget/2:
                return False
            m,t=pt
            cap=min(screen_cap,max(1,int(remaining()-budget/2)))
            s,ran=trial(pt,"screen",1,cap)
            if ran:
                attempted[m].add(t)
                if s is not None:
                    screened[pt]=s
            return ran
        for t in grid:
            for m in methods:
                if not screen((m,t)):
                    break
            if remaining()<=budget/2:
                break
        for m in methods:
            rates={t:1/s[objective] for (method,t),s in screened.items() if method==m}
            for t in refine_grid(attempted[m],rates,cpu):
                if not screen((m,t)):
                    break
        selected=candidates(screened,methods,objective)
        report["finalists"]=[{"method":m,"requested_threads":t} for m,t in selected]
        # Complete each finalist before starting another, so an exhausted
        # budget can still return a fully confirmed candidate. Fastest
        # screens first; order bias is explicit.
        for pt in selected:
            rows=[]
            for i in range(REPEATS):
                s,ran=trial(pt,"confirm",i+1)
                if not ran or s is None:
                    break
                rows.append(s)
            if len(rows)==REPEATS:
                report["confirmed"].append(summarize(pt,rows))
                checkpoint()
            if remaining()<1:
                report["budget_exhausted"]=True
                break
        report["environment_after"]=environment()
        report["environment_unchanged"]=env==report["environment_after"]
        report["screened_count"]=len(screened)
        report["initial_grid_complete"]=all(set(grid)<=attempted[m] for m in methods)
        if report["environment_unchanged"]:
            report["recommendation"]=recommend(report["confirmed"],objective)
        complete=(report["initial_grid_complete"] and len(report["confirmed"])==len(selected)
                  and not report["budget_exhausted"])
        report["state"]="completed" if report["recommendation"] and complete else "partial" if report["recommendation"] else "unavailable"
    except KeyboardInterrupt:
        report["state"]="interrupted"
    except BaseException:
        report["state"]="error"
        raise
    finally:
        report["wall_s"]=clock()-start
        checkpoint()
    return report
