"""Short, local participant calibration candidate. Not a ranking submission."""
from hashlib import sha256
from html import escape
from pathlib import Path
from statistics import median
from time import perf_counter

from .comparison import positive, identity, single_metric
from .measurement_policy import execution_issue,timing_issue
from .cpu_scope import describe_cpu_scope
from .environment import metadata
from .memory_capacity import PROFILES, isolated_bandwidth, bandwidth_metric
from .parallel import admission, cpu_limit, run_parallel
from .process_evidence import metric as process_metric
from .registry import get_case
from .runner import run_case, save_json

PROTOCOL="participant-pilot-v4"
BLAS_CASES=frozenset(("NM01","NM02"))
CORE=(("QD01","standard"),("QD02","quick"),("QD03","quick"),
      ("NL02","quick"),("OP02","quick"),("LS03","quick"))
NATIVE=(("NM01","quick"),("NM01","standard"),("NM02","standard"),("NM04","standard"))
CORE_SLOT=25
NATIVE_SLOT=60
NATIVE_MAX_CARRY=60
FINAL_RESERVE=15
PROCESS_SLOT=140
MEMORY_SLOT=55
STARTUP_TIMEOUT=15
BUDGET=600
CORE_REPEATS=7
NATIVE_REPEATS=3
REPEATS=3
SCREEN_ACTIVE=2
CONFIRM_ACTIVE=4
NEAR_SCREEN_RATE=.90
PRACTICAL_RATE=.95


def timed_metric(case,row,threads,repeats,*,native=False):
    if (identity(row["case"])!=identity(case.metadata())
            or type(row.get("requested_native_threads")) is not int
            or row["requested_native_threads"]!=threads
            or row.get("requested_repeats")!=repeats
            or row.get("requested_warmup") is not True):
        return None,"trial_contract_mismatch"
    value,reason=single_metric(row)
    if value is None:
        return None,reason
    issue=execution_issue(case,row,threads,native=native) or timing_issue(row)
    return (None,issue) if issue else (value,None)


def plan():
    n,it=PROFILES["standard"]
    return {"core":[get_case(*c).metadata() for c in CORE],
            "native":[get_case(*c).metadata() for c in NATIVE],
            "process":get_case("QD02","quick").metadata(),
            "memory":{"elements":n,"iterations":it},
            "slots_s":{"startup":STARTUP_TIMEOUT,"core_each":CORE_SLOT,"native_each":NATIVE_SLOT,
                       "process":PROCESS_SLOT,"memory":MEMORY_SLOT},
            "core_repeats":CORE_REPEATS,"native_repeats":NATIVE_REPEATS,
            "confirmation_launches":REPEATS,"near_screen_rate":NEAR_SCREEN_RATE,
            "practical_rate":PRACTICAL_RATE,
            "native_capacity_policy":"validated-uniform-openblas-clamp-v1",
            "native_budget_policy":{"carryover":"unused-prior-nominal-wall-v1",
                                    "max_extra_s":NATIVE_MAX_CARRY,
                                    "screen_fraction":.45,"final_reserve_s":FINAL_RESERVE},
            "process_screen_active_s":SCREEN_ACTIVE,"process_confirm_active_s":CONFIRM_ACTIVE}


def within(value,best,higher,rate):
    return value>=rate*best if higher else value<=best/rate


def finalists_for(rates,higher,*,extra=True):
    order=sorted(rates,key=lambda n:((-rates[n] if higher else rates[n]),n))
    finalists=order[:2]
    # One extra resource-saving contender near the strongest screen.
    if extra and order:
        near=[n for n in order[2:] if n<min(finalists) and
              within(rates[n],rates[order[0]],higher,NEAR_SCREEN_RATE)]
        if near:
            finalists.append(min(near))
    return finalists


def grid(limit,physical):
    if type(limit) is not int or limit<1:
        return []
    # Extremes first; bounded candidate count even on many-core machines.
    points=[1,limit]
    if type(physical) is int and 1<=physical<=limit:
        points.append(physical)
    points.extend([max(1,limit//2),min(2,limit),min(4,limit)])
    if limit>=32:
        points.append(limit//4)
    return list(dict.fromkeys(points))


def native_cap(case,row,limit):
    """Use only a numerically valid trial with a uniform observed OpenBLAS clamp.

    A clamped trial establishes a candidate ceiling, never a performance
    metric. Every retained candidate must still pass exact thread checks.
    """
    if case.id not in BLAS_CASES:
        return limit
    value,reason=timed_metric(case,row,limit,NATIVE_REPEATS,native=True)
    if value is not None or reason!="reported_pool_mismatch" or timing_issue(row):
        return limit
    pools=row.get("native_threadpools")
    observation=row.get("native_observation")
    if not isinstance(pools,list) or not pools or not isinstance(observation,dict):
        return limit
    if observation.get("pool_observation")!="reported_mismatch":
        return limit
    if not all(isinstance(p,dict) and p.get("user_api")=="blas"
               and p.get("internal_api")=="openblas"
               and type(p.get("num_threads")) is int
               and 1<=p["num_threads"]<limit for p in pools):
        return limit
    counts={p["num_threads"] for p in pools}
    return counts.pop() if len(counts)==1 else limit


def native_grid(limit,physical,cap):
    # Preserve the original feasible candidates; replace unreachable
    # counts with one explicitly tested ceiling.
    return list(dict.fromkeys(min(n,cap) for n in grid(limit,physical)))


def choose(confirmed,higher):
    if not confirmed:
        return None
    key=lambda r:((-r["value"] if higher else r["value"]),r["parallelism"])
    best=min(confirmed,key=key)
    eligible=[r for r in confirmed if within(r["value"],best["value"],higher,PRACTICAL_RATE)]
    return {"fastest":best,"recommended":min(eligible,key=lambda r:r["parallelism"]),
            "near_best_settings":sorted(r["parallelism"] for r in eligible)}


def search(points,run,*,higher,deadline,clock,extra=True,screen_until=None):
    start=clock()
    screen_deadline=start+max(0.,deadline-start)*.45 if screen_until is None else screen_until
    records=[]
    rates={}
    for n in points:
        if screen_deadline-clock()<1:
            break
        value=run(n,"screen",1,screen_deadline)
        records.append({"parallelism":n,"value":value})
        if positive(value):
            rates[n]=value
    finalists=finalists_for(rates,higher,extra=extra)
    confirmed=[]
    samples={n:[] for n in finalists}
    failed=set()
    # Alternate independent launches to reduce systematic order bias.
    for i in range(REPEATS):
        for n in finalists if i%2==0 else reversed(finalists):
            if n in failed:
                continue
            if deadline-clock()<1:
                break
            value=run(n,"confirm",i+1,deadline)
            if not positive(value):
                failed.add(n)
            else:
                samples[n].append(value)
    for n,values in samples.items():
        if n not in failed and len(values)==REPEATS:
            confirmed.append({"parallelism":n,"samples":values,"value":median(values)})
    full=(len(records)==len(points) and len(confirmed)==len(finalists) and bool(confirmed)
          and len(rates)==len(points))
    return {"grid":points,"screening":records,"finalists":finalists,"confirmed":confirmed,
            "search_complete":full,"choice":choose(confirmed,higher)}


def render(report):
    def e(x):
        return escape(str(x),quote=True)
    rows=[]
    for name,r in report["metrics"].items():
        selection=r.get("choice")
        if report["state"] in ("environment_changed","interrupted","error"):
            value="Not eligible — run "+report["state"]
            setting="No recommendation"
        elif selection:
            best=selection["fastest"]
            recommended=selection["recommended"]
            value=f'{best["value"]:.5g} {r["unit"]}'
            near=", ".join(str(n) for n in selection["near_best_settings"])
            setting=f'{best["parallelism"]} / {recommended["parallelism"]} {r["resource"]}; near best: {near}'
        elif positive(r.get("value")):
            value=f'{r["value"]:.5g} {r["unit"]}'
            setting="1 requested native thread"
        else:
            value="Unavailable"
            setting="Not measured"
        rows.append("<tr><td>"+e(name)+"</td><td>"+e(value)+"</td><td>"+e(setting)+
                    "</td><td>"+e(r["state"])+"</td><td>"+e(f'{r["wall_s"]:.1f}')+"</td></tr>")
    env=report["environment"]
    return ("<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>LaserBench participant calibration</title><style>"
            "body{font:16px system-ui;margin:2rem;max-width:960px}table{border-collapse:collapse;width:100%}"
            "th,td{text-align:left;padding:.6rem;border-bottom:1px solid #ccc}small{color:#555}</style>"
            "<h1>LaserBench — local calibration</h1><p>"+e(env.get("cpu_model","Unknown CPU"))+
            " · "+e(report["cpu_limit"])+" available CPU slots</p><p>"+
            e(report["state"])+" · "+e(f'{report["wall_s"]:.1f} s before final report write')+
            " · "+e(report["valid"])+" / "+e(report["expected"])+" complete metrics</p>"
            "<p>Calibration only; no ranking or reference score. Fastest / recommended settings "
            "are independently confirmed on this exact synthetic workload; recommendations use "
            "at least 95% of best confirmed rate. Partial searches are not rank eligible.</p>"
            "<table><thead><tr><th>Workload</th><th>Performance</th><th>Fastest / practical</th>"
            "<th>State</th><th>Wall (s)</th></tr></thead><tbody>"+"".join(rows)+
            "</tbody></table><p>Thread requests are not verified active thread counts. "
            "Memory traffic is logical bytes. See participant-pilot.json and raw trial files "
            "for dimensions, errors, confirmation samples and scope.</p></html>")


def stage_deadline(start,began,nominal_elapsed,slot,*,native=False):
    """Spend only unused earlier nominal time, bounded by the global budget.

    Do not accumulate unused grants: each stage is charged its nominal slot
    in the ledger and actual elapsed wall time (including overhead) is read
    from the monotonic clock. Non-native stage limits are unchanged.
    """
    credit=min(NATIVE_MAX_CARRY,max(0.,nominal_elapsed-(began-start))) if native else 0.
    return min(start+BUDGET-FINAL_RESERVE,began+slot+credit)


def run_pilot(output_dir,*,serial=run_case,parallel=run_parallel,bandwidth=isolated_bandwidth,
              environment=metadata,scope=describe_cpu_scope,available=cpu_limit,
              admit=admission,clock=perf_counter):
    root=Path(output_dir)
    root.mkdir(parents=True,exist_ok=False)
    start=clock()
    env=environment()
    cpu=available()
    physical=env.get("physical_cpus")
    lock=Path(__file__).resolve().parents[2]/"uv.lock"
    report={"kind":"participant-pilot-calibration","protocol":PROTOCOL,"scored":False,
            "environment":env,"cpu_scope":scope(),"cpu_limit":cpu,
            "lock_sha256":sha256(lock.read_bytes()).hexdigest() if lock.is_file() else None,
            "target_wall_s":BUDGET,"expected":len(CORE)+len(NATIVE)+2,
            "plan":plan(),
            "metrics":{},"state":"running","valid":0}
    def checkpoint():
        report["wall_s"]=clock()-start
        save_json(report,root/"participant-pilot.json")
    nominal_elapsed=STARTUP_TIMEOUT
    def stage(name,slot,unit,resource,action):
        nonlocal nominal_elapsed
        print("Participant calibration: "+name,flush=True)
        began=clock()
        until=stage_deadline(start,began,nominal_elapsed,slot,native=name.startswith("native/"))
        nominal_elapsed+=slot
        folder=root/name.replace("/","-")
        folder.mkdir()
        row={"state":"unavailable","unit":unit,"resource":resource,
             "allocated_wall_s":max(0.,until-began)}
        if until-clock()>=1:
            try:
                row.update(action(folder,until))
            except (OSError,ValueError,RuntimeError,MemoryError,KeyError,TypeError) as exc:
                row.update(state="error",reason=type(exc).__name__)
        else:
            row["reason"]="budget_exhausted"
        row["wall_s"]=clock()-began
        report["metrics"][name]=row
        checkpoint()
    def core_action(case,folder,until):
        # Give the first scientific worker a limited retry only for a
        # startup/wall timeout. Never retry invalid physics or cherry-pick times.
        first=case.id==CORE[0][0] and case.profile==CORE[0][1]
        left=max(1,int(until-clock()))
        raw=serial(case,repeats=CORE_REPEATS,threads=1,timeout=min(15,left) if first else left,warmup=True)
        save_json(raw,folder/"raw.json")
        retried=False
        retry_timeout=min(CORE_SLOT-min(15,left),int(until-clock()))
        if first and raw.get("status")=="timeout" and retry_timeout>=1:
            raw=serial(case,repeats=CORE_REPEATS,threads=1,timeout=retry_timeout,warmup=True)
            save_json(raw,folder/"retry.json")
            retried=True
        value,reason=timed_metric(case,raw,1,CORE_REPEATS)
        return {"state":"complete" if positive(value) else "unavailable","value":value,
                "reason":reason,"retried":retried}
    def native_action(case,folder,until):
        def trial(n,phase,i,deadline):
            left=int(deadline-clock())
            if left<1:
                return None
            raw=serial(case,repeats=NATIVE_REPEATS,threads=n,timeout=min(20,left),warmup=True)
            save_json(raw,folder/f"{phase}-{n}-{i}.json")
            return raw
        probe=None
        cap=cpu
        began=clock()
        screen_until=began+max(0.,until-began)*.45
        if case.id in BLAS_CASES:
            probe=trial(cpu,"screen",1,screen_until)
            if probe is not None:
                cap=native_cap(case,probe,cpu)
        def run(n,phase,i,deadline):
            raw=probe if probe is not None and n==cpu and phase=="screen" else trial(n,phase,i,deadline)
            if raw is None:
                return None
            value,_=timed_metric(case,raw,n,NATIVE_REPEATS,native=True)
            return value
        result=search(native_grid(cpu,physical,cap),run,higher=False,deadline=until,clock=clock,
                      screen_until=screen_until)
        return {**search_row(result),"native_search_limit":cap}
    def process_action(folder,until):
        case=get_case("QD02","quick")
        resources=admit(case,"auto")
        limit=min(cpu,resources["workers"])
        def run(n,phase,i,deadline):
            target=SCREEN_ACTIVE if phase=="screen" else CONFIRM_ACTIVE
            # Startup plus final-batch overshoot can each consume a worker
            # timeout. Admission is conservative; cleanup is not hard bounded.
            left=int(deadline-clock())
            timeout=min(20,(left-target)//2)
            if timeout<1:
                return None
            path=folder/f"{phase}-{n}-{i}.json"
            raw=parallel("endurance",case,[str(n)],target,timeout,path,engine="warm",evidence=True)
            row=raw["configurations"][0]
            if any(s.get("state")=="interrupted" for s in row.get("segments",[])):
                raise KeyboardInterrupt
            value,actual,_=process_metric(raw,row)
            return value if actual==n else None
        return {**search_row(search(grid(limit,physical),run,higher=True,deadline=until,clock=clock,extra=False)),
                "initial_admission":resources}
    def memory_action(folder,until):
        n,it=PROFILES["standard"]
        def run(k,phase,i,deadline):
            left=int(deadline-clock())
            if left<1:
                return None
            raw=bandwidth(n,it,k,timeout=min(15,left))
            save_json(raw,folder/f"{phase}-{k}-{i}.json")
            return bandwidth_metric(raw,n,it,k)
        return search_row(search(grid(cpu,physical),run,higher=True,deadline=until,clock=clock))
    checkpoint()
    try:
        # Untimed numerical startup probe (within total wall budget); do
        # not treat a failed probe as a score or suppress subsequent metrics.
        print("Participant calibration: numerical startup check",flush=True)
        warm=serial(get_case("QD01","quick"),repeats=1,threads=1,
                    timeout=STARTUP_TIMEOUT,warmup=False)
        save_json(warm,root/"startup.json")
        report["startup_status"]=warm.get("status")
        checkpoint()
        # Measure core and process capacity first; reserve separate slots for
        # each native size and memory. No new stage gets a fresh global budget.
        for ident,profile in CORE:
            case=get_case(ident,profile)
            stage(f"core/{ident}-{profile}",CORE_SLOT,"s","threads",
                  lambda folder,until,c=case:core_action(c,folder,until))
        stage("process/QD02-quick",PROCESS_SLOT,"jobs/s","processes",process_action)
        for ident,profile in NATIVE:
            case=get_case(ident,profile)
            stage(f"native/{ident}-{profile}",NATIVE_SLOT,"s","requested threads",
                  lambda folder,until,c=case:native_action(c,folder,until))
        stage("memory/standard",MEMORY_SLOT,"bytes/s","workers",memory_action)
        report["environment_after"]=environment()
        report["environment_unchanged"]=report["environment_after"]==env
        report["valid"]=sum(r["state"]=="complete" for r in report["metrics"].values())
        if not report["environment_unchanged"]:
            report["state"]="environment_changed"
            report["valid"]=0
        else:
            report["state"]="complete" if report["valid"]==report["expected"] else "partial" if report["valid"] or any(r.get("choice") for r in report["metrics"].values()) else "unavailable"
    except KeyboardInterrupt:
        report["state"]="interrupted"
    except BaseException:
        report["state"]="error"
        raise
    finally:
        checkpoint()
        html=root/"results.html"
        html.write_text(render(report),encoding="utf-8")
        report["wall_s"]=clock()-start
        checkpoint()
    return report


def search_row(result):
    return {**result,"state":"complete" if result["search_complete"] else
            "partial" if result["choice"] else "unavailable"}
