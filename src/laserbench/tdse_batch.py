"""Local budget-aware exact finite TDSE batch method and parallel tuning."""
from pathlib import Path
from statistics import median
from time import perf_counter

from .custom_batch import plan,measure,value,recommend,MAX_JOBS
from .hybrid_capacity import finalists,available_memory
from .tdse_tuning import METHODS,NONCOMMUTING,tdse_case
from .cpu_scope import describe_cpu_scope
from .environment import metadata
from .parallel import cpu_limit,WORKER_HEADROOM,stop_on_interrupt
from .runner import save_json


def select(rates,methods):
    key=lambda pt:(-rates[pt],pt[1]*pt[2],pt[1],pt[2],pt[0])
    selected=set(sorted(rates,key=key)[:2])
    for m in methods:
        local={(p,t):v for (method,p,t),v in rates.items() if method==m}
        if local:
            # Preserve one best candidate per method.
            selected.add(min(((m,p,t) for p,t in local),key=key))
    for predicate in (lambda pt:pt[2]==1,lambda pt:pt[1]==1,
                      lambda pt:pt[1]>1 and pt[2]>1):
        group=[pt for pt in rates if predicate(pt)]
        if group:
            selected.add(min(group,key=key))
    return sorted(selected,key=key)


def tune_tdse_batch(n,bandwidth,duration,jobs,output_dir,*,model=NONCOMMUTING,
                    coupling=1.,methods=METHODS,budget=600,timeout=120,
                    execute=measure,environment=metadata,available=cpu_limit,
                    scope=describe_cpu_scope,memory=available_memory,clock=perf_counter):
    if type(budget) is not int or not 1<=budget<=86400 or type(timeout) is not int or timeout<1:
        raise ValueError("invalid budget or timeout")
    if type(jobs) is not int or not 1<=jobs<=MAX_JOBS:
        raise ValueError("jobs must be 1..256")
    if not methods or len(set(methods))!=len(methods) or any(m not in METHODS for m in methods):
        raise ValueError("invalid method list")
    methods=tuple(methods)
    cases={m:tdse_case(n,bandwidth,duration,m,model,coupling) for m in methods}
    env=environment()
    cpu=available()
    mem=memory()
    grids={m:plan(cpu,env.get("physical_cpus"),
                 min(cpu,mem//2//(c.estimated_bytes+WORKER_HEADROOM)),jobs)
           for m,c in cases.items()}
    points={(m,p,t) for m,pts in grids.items() for p,t in pts}
    # Baselines first, then full-resource pure axes, then mixed settings.
    # Interleave methods for identical resource points.
    def priority(pt):
        m,p,t=pt
        priority=0 if (p,t)==(1,1) else 1 if p==1 or t==1 else 2
        return (priority,-p*t,-p,-t,methods.index(m))
    ordered=sorted(points,key=priority)
    root=Path(output_dir)
    root.mkdir(parents=True,exist_ok=False)
    report={"kind":"custom-tdse-batch-tuning","revision":1,"scored":False,
            "protocol":"tdse-finite-warm-pool-v1","model":model,"target_jobs":jobs,
            "problem":{k:v for k,v in next(iter(cases.values())).parameters.items() if k!="method"},
            "environment":env,"cpu_scope":scope(),"cpu_limit":cpu,"initial_available_bytes":mem,
            "methods":[c.metadata() for c in cases.values()],
            "planned_grid":[list(pt) for pt in ordered],"budget_s":budget,"timeout_s":timeout,
            "trials":[],"confirmed":[],"recommendation":None,"state":"running",
            "limitations":["Repeated identical synthetic TDSE jobs, not a heterogeneous parameter sweep.",
                           "Startup includes reference generation and numerical warmup per worker.",
                           "Validated batch dispatch and shutdown included; journal I/O excluded.",
                           "Deadline limits new requests, not strict process-tree termination.",
                           "Only confirmed measured settings; no ranking or global optimum."]}
    start=clock()
    deadline=start+budget
    screen_deadline=start+budget/2
    def checkpoint():
        save_json(report,root/"tdse-batch.json")
    checkpoint()
    try:
        with stop_on_interrupt() as stop:
            def trial(pt,phase,i,until):
                if stop[0]:
                    raise KeyboardInterrupt
                if until-clock()<1:
                    return None,False
                m,p,t=pt
                name=f"{phase}-{m}-{p}p-{t}t-{i}"
                print(f"TDSE batch {phase}: {m}, {p} processes x {t} threads, {jobs} jobs",flush=True)
                raw=execute(cases[m],p,t,jobs,timeout,root/(name+".jsonl"),
                            cpu=cpu,memory=memory,stopped=lambda:stop[0],deadline=until)
                save_json(raw,root/(name+".json"))
                elapsed=value(raw,(p,t),jobs)
                report["trials"].append({"phase":phase,"method":m,"processes":p,
                    "threads_per_process":t,"repeat":i,"makespan_s":elapsed,
                    "state":raw["state"],"report":name+".json"})
                checkpoint()
                if stop[0] or raw["state"]=="interrupted":
                    raise KeyboardInterrupt
                return elapsed,True
            rates={}
            attempted=0
            # Cap individual screens to avoid a single expensive candidate
            # consuming the entire screening window.
            cap=max(1,budget//max(2,2*len(methods)))
            for pt in ordered:
                elapsed,ran=trial(pt,"screen",1,min(screen_deadline,clock()+cap))
                if not ran:
                    break
                attempted+=1
                if elapsed is not None:
                    rates[pt]=1/elapsed
            selected=select(rates,methods)
            report["finalists"]=[list(pt) for pt in selected]
            for pt in selected:
                samples=[]
                for i in range(3):
                    elapsed,ran=trial(pt,"confirm",i+1,deadline)
                    if not ran or elapsed is None:
                        break
                    samples.append(elapsed)
                if len(samples)==3:
                    m,p,t=pt
                    report["confirmed"].append({"method":m,"processes":p,"threads_per_process":t,
                         "median_s":median(samples),"samples_s":samples})
                    checkpoint()
                if deadline-clock()<1:
                    break
            report["screen_attempted"]=attempted
            report["screen_valid"]=len(rates)
            report["environment_after"]=environment()
            report["environment_unchanged"]=env==report["environment_after"]
            report["budget_exhausted"]=deadline-clock()<1
            if report["environment_unchanged"]:
                report["recommendation"]=recommend(report["confirmed"])
            complete=attempted==len(ordered) and len(report["confirmed"])==len(selected) and not report["budget_exhausted"]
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
