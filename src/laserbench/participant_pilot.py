"""Short, local participant calibration candidate. Not a ranking submission."""
from hashlib import sha256
from html import escape
from pathlib import Path
from statistics import median
from time import perf_counter

from .adaptive_suite import serial_metric
from .comparison import positive
from .cpu_scope import describe_cpu_scope
from .environment import metadata
from .memory_capacity import PROFILES, isolated_bandwidth, bandwidth_metric
from .native_capacity import trial_metric
from .parallel import admission, cpu_limit, run_parallel
from .process_evidence import metric as process_metric
from .registry import get_case
from .runner import run_case, save_json

PROTOCOL="participant-pilot-v2"
CORE=(("QD01","standard"),("QD02","quick"),("QD03","quick"),
      ("NL02","quick"),("OP02","quick"),("LS03","quick"))
NATIVE=(("NM01","quick"),("NM01","standard"),("NM02","standard"),("NM04","standard"))
CORE_SLOT=15
NATIVE_SLOT=65
PROCESS_SLOT=150
MEMORY_SLOT=65
BUDGET=600
REPEATS=3
SCREEN_ACTIVE=2
CONFIRM_ACTIVE=4


def grid(limit,physical):
    if type(limit) is not int or limit<1:
        return []
    # Extremes first; bounded candidate count even on many-core machines.
    points=[1,limit]
    if type(physical) is int and 1<=physical<=limit:
        points.append(physical)
    points.extend([max(1,limit//2),min(2,limit)])
    return list(dict.fromkeys(points))


def choose(confirmed,higher):
    if not confirmed:
        return None
    key=lambda r:((-r["value"] if higher else r["value"]),r["parallelism"])
    best=min(confirmed,key=key)
    eligible=[r for r in confirmed if (r["value"]>=.95*best["value"] if higher
                                      else r["value"]<=best["value"]/.95)]
    return {"fastest":best,"recommended":min(eligible,key=lambda r:r["parallelism"])}


def search(points,run,*,higher,deadline,clock):
    start=clock()
    screen_deadline=start+max(0.,deadline-start)*.45
    records=[]
    rates={}
    for n in points:
        if screen_deadline-clock()<1:
            break
        value=run(n,"screen",1,screen_deadline)
        records.append({"parallelism":n,"value":value})
        if positive(value):
            rates[n]=value
    order=sorted(rates,key=lambda n:((-rates[n] if higher else rates[n]),n))
    # Confirm the two strongest screens; a slow baseline must not displace
    # another plausible capacity optimum. Baseline screening stays visible.
    finalists=order[:2]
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
            setting=f'{best["parallelism"]} / {recommended["parallelism"]} {r["resource"]}'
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
            "plan":{"core":[get_case(*c).metadata() for c in CORE],
                    "native":[get_case(*c).metadata() for c in NATIVE],
                    "process":get_case("QD02","quick").metadata(),
                    "memory":{"elements":PROFILES["standard"][0],"iterations":PROFILES["standard"][1]},
                    "slots_s":{"core_each":CORE_SLOT,"native_each":NATIVE_SLOT,
                               "process":PROCESS_SLOT,"memory":MEMORY_SLOT},
                    "process_screen_active_s":SCREEN_ACTIVE,"process_confirm_active_s":CONFIRM_ACTIVE},
            "metrics":{},"state":"running","valid":0}
    def checkpoint():
        report["wall_s"]=clock()-start
        save_json(report,root/"participant-pilot.json")
    def stage(name,slot,unit,resource,action):
        print("Participant calibration: "+name,flush=True)
        began=clock()
        until=min(start+BUDGET-15,began+slot)
        folder=root/name.replace("/","-")
        folder.mkdir()
        row={"state":"unavailable","unit":unit,"resource":resource}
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
        raw=serial(case,repeats=3,threads=1,timeout=max(1,int(until-clock())),warmup=True)
        save_json(raw,folder/"raw.json")
        value,reason=serial_metric(case,raw)
        return {"state":"complete" if positive(value) else "unavailable","value":value,"reason":reason}
    def native_action(case,folder,until):
        def run(n,phase,i,deadline):
            left=int(deadline-clock())
            if left<1:
                return None
            raw=serial(case,repeats=1,threads=n,timeout=min(20,left),warmup=True)
            save_json(raw,folder/f"{phase}-{n}-{i}.json")
            # These Quick/Standard cases use one timed repeat per fresh worker.
            value,_=trial_metric(case,raw,n,phase)
            return value
        return search_row(search(grid(cpu,physical),run,higher=False,deadline=until,clock=clock))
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
        return {**search_row(search(grid(limit,physical),run,higher=True,deadline=until,clock=clock)),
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
