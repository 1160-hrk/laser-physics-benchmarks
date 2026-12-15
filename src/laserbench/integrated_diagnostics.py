"""Sequential local diagnostic suite with a shared best-effort wall budget."""
from html import escape
from pathlib import Path
import re
from time import perf_counter

from . import native_map, fft_diagnostic, memory_map, quantum_map, hybrid_map
from .environment import metadata
from .cpu_scope import describe_cpu_scope
from .runner import save_json
from .workload_advisor import ingest, write as write_advisor

# Fixed profile plans, not machine-dependent workload sizes.
STAGES=("native","fft","memory","quantum","hybrid")
PROFILES={
    "focused":{
        "default_budget":900,
        "stages":(
            ("native",4,{"tiers":2}),
            ("fft",4,{"tiers":1}),
            ("memory",2,{"exponents":(12,18,22,24)}),
        ),
    },
    "full":{
        "default_budget":3600,
        "stages":(
            ("native",35,{"tiers":3}),
            ("fft",20,{"tiers":2}),
            ("memory",15,{"extended":False}),
            ("quantum",20,{"tiers":2}),
            ("hybrid",25,{"tiers":1}),
        ),
    },
}
MAX_STAGE={"native":7200,"fft":3600,"memory":7200,"quantum":7200,"hybrid":7200}
MIN_STAGE=30
REPORT_RESERVE=15
RESULTS={
    "native":"native-map.html","fft":"fft-diagnostic.html",
    "memory":"memory-map.html","quantum":"quantum-map.html","hybrid":"hybrid-map.html",
}
RUNNERS={"native":native_map.characterize,"fft":fft_diagnostic.diagnose,
         "memory":memory_map.characterize,"quantum":quantum_map.characterize,
         "hybrid":hybrid_map.characterize}


def make_plan(profile, stages=None, include_fftw=False):
    if profile not in PROFILES or type(include_fftw) is not bool:
        raise ValueError("unknown diagnostic profile")
    base=PROFILES[profile]["stages"]
    names=tuple(n for n,_,_ in base)
    wanted=tuple(stages) if stages is not None else names
    if not wanted or len(set(wanted))!=len(wanted) or any(n not in names for n in wanted):
        raise ValueError("selected stages must be distinct members of the profile")
    if include_fftw and "fft" not in wanted:
        raise ValueError("optional FFTW requires the FFT stage")
    return [{"stage":n,"weight":w,
             "options":{**kw,**({"include_fftw":include_fftw} if n=="fft" else {})}}
            for n,w,kw in base if n in wanted]


def allocate(remaining, pending):
    """Reallocate unused wall time; leave at least the minimum for later stages."""
    left=int(remaining)
    if not pending or left<MIN_STAGE:
        return None
    n=len(pending)
    weight=sum(p["weight"] for p in pending)
    share=max(MIN_STAGE,left*pending[0]["weight"]//weight)
    # If all remaining minimums fit, reserve them; otherwise give the
    # first remaining stage a minimum and explicitly skip later ones.
    if left>=n*MIN_STAGE:
        share=min(share,left-(n-1)*MIN_STAGE)
    return min(left,share,MAX_STAGE[pending[0]["stage"]])


def render(report,root):
    e=lambda v:escape(str(v),quote=True)
    rows=[]
    for stage in report["stages"]:
        n=stage["stage"]
        rel=n+"/"+RESULTS[n]
        link=('<a href="'+rel+'">Detail</a>') if (root/rel).is_file() else "—"
        rows.append("<tr>"+"".join("<td>"+e(v)+"</td>" for v in (
            n,stage["state"],stage.get("allocated_budget_s","—"),
            f"{stage['wall_s']:.2f}" if "wall_s" in stage else "—",
            stage.get("eligible_points","—"),stage.get("excluded_points","—"),
            stage.get("reason","—")))+"<td>"+link+"</td></tr>")
    advisor=report.get("advisor") or {}
    link=('<p><a href="advisor/workload-advisor.html">Open integrated Workload Advisor</a>'
          " · "+e(advisor.get("comparison_groups",0))+" eligible comparison groups</p>") if (
          advisor.get("state")=="written" and (root/"advisor"/"workload-advisor.html").is_file()
          ) else "<p>Integrated advisor unavailable: "+e(advisor.get("reason","not generated"))+"</p>"
    return ("<!doctype html><html lang='en'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            "<title>LaserBench diagnostics</title><style>body{font:16px system-ui;max-width:1100px;"
            "margin:2rem auto;padding:0 1rem}table{border-collapse:collapse;width:100%}"
            "td,th{text-align:left;padding:.5rem;border-bottom:1px solid #ccc}</style>"
            "<h1>LaserBench integrated diagnostics — unranked</h1><p>"+
            e(report["alias"])+" · "+e(report["profile"])+" · "+e(report["state"])+"</p><p>Budget: "+
            e(report["budget_s"])+" s · observed wall: "+e(f"{report['wall_s']:.2f}")+" s</p>"+link+
            "<table><tr><th>Stage</th><th>State</th><th>Allocated seconds</th><th>Wall seconds</th>"
            "<th>Eligible points</th><th>Excluded points</th><th>Reason</th><th>Report</th></tr>"+
            "".join(rows)+"</table><h2>Limitations</h2><ul>"+
            "".join("<li>"+e(v)+"</li>" for v in report["limitations"])+"</ul></html>")


def run_suite(output,*,alias,provenance,profile="focused",budget_s=None,stages=None,
              include_fftw=False,runners=RUNNERS,environment=metadata,
              scope=describe_cpu_scope,clock=perf_counter,
              inspect=ingest,advisor_writer=write_advisor):
    if not isinstance(alias,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}",alias):
        raise ValueError("use a short nonpersonal ASCII machine alias")
    if not isinstance(provenance,dict) or not provenance.get("commit") or not provenance.get("lock_sha256"):
        raise ValueError("reviewed source provenance required")
    plan=make_plan(profile,stages,include_fftw)
    budget=PROFILES[profile]["default_budget"] if budget_s is None else budget_s
    if type(budget) is not int or not 45<=budget<=14400:
        raise ValueError("budget must be an integer from 45 to 14400 seconds")
    root=Path(output)
    root.mkdir(parents=True,exist_ok=False)
    start=clock()
    measure_until=start+budget-REPORT_RESERVE
    env=environment()
    cpu_scope=scope()
    report={"kind":"integrated-diagnostics","revision":1,"scored":False,"alias":alias,
            "profile":profile,"budget_s":budget,"report_reserve_s":REPORT_RESERVE,
            "environment":env,"cpu_scope":cpu_scope,"provenance":provenance,
            "state":"running","stages":[{**p,"state":"not_started"} for p in plan],
            "advisor":{"state":"not_started"},
            "limitations":[
                "Sequential fixed diagnostic plans; no simultaneous measurements or machine-specific size substitution.",
                "Wall budget is best effort, not a completion promise or hard deadline; cleanup and evidence analysis may exceed it.",
                "Unused stage time is redistributed by remaining weights; fifteen seconds are initially reserved for report generation.",
                "Only stable, raw-validated complete points enter the integrated advisor. Partial stages remain visible.",
                "Optional FFTW requires explicit preinstallation. Alternative BLAS environments are separate diagnostics.",
                "No installation during measurement, ranking, submission, network access or system setting changes."]}
    accepted=[]
    interrupted=False

    def checkpoint():
        report["wall_s"]=max(0.,clock()-start)
        save_json(report,root/"diagnostics.json")

    checkpoint()
    try:
        for i,p in enumerate(plan):
            item=report["stages"][i]
            n=p["stage"]
            allocation=allocate(measure_until-clock(),plan[i:])
            if allocation is None:
                item.update(state="skipped",reason="suite_budget_exhausted")
                checkpoint()
                continue
            item.update(state="running",allocated_budget_s=allocation)
            checkpoint()
            print(f"Diagnostics {n}: {allocation} s budget",flush=True)
            tick=clock()
            try:
                result=runners[n](root/n,budget_s=allocation,
                                  provenance=provenance,**p["options"])
                state=result.get("state")
                if state=="interrupted":
                    item.update(state="interrupted",reason="operator_interrupt")
                    interrupted=True
                elif state not in ("completed","partial"):
                    item.update(state="error",reason="diagnostic_not_eligible")
                else:
                    source,rows=inspect(alias,root/n,len(accepted)+1)
                    coverage=source["coverage"]
                    eligible=sum(v["state"]=="eligible" for v in coverage)
                    excluded=sum(v["state"]=="excluded" for v in coverage)
                    item.update(state="completed" if state=="completed" and coverage and not excluded
                                else "partial",eligible_points=eligible,
                                excluded_points=excluded,advisor_rows=len(rows))
                    accepted.append((alias,root/n))
            except KeyboardInterrupt:
                item.update(state="interrupted",reason="operator_interrupt")
                interrupted=True
            except (OSError,ValueError,KeyError,TypeError,RuntimeError,ImportError) as exc:
                # Do not leak absolute paths or command arguments into reports.
                item.update(state="error",reason=type(exc).__name__)
            finally:
                item["wall_s"]=max(0.,clock()-tick)
                checkpoint()
            if interrupted:
                break
        report["environment_after"]=environment()
        report["cpu_scope_after"]=scope()
        report["environment_unchanged"]=(report["environment_after"]==env and
                                         report["cpu_scope_after"]==cpu_scope)
        if interrupted:
            report["advisor"]={"state":"skipped","reason":"operator_interrupt"}
            report["state"]="interrupted"
        elif not report["environment_unchanged"]:
            report["advisor"]={"state":"skipped","reason":"suite_environment_drift"}
            report["state"]="partial"
        elif not accepted:
            report["advisor"]={"state":"skipped","reason":"no_eligible_source_headers"}
            report["state"]="partial"
        else:
            try:
                combined=advisor_writer(accepted,root/"advisor")
                report["advisor"]={"state":"written",
                    "sources":len(combined["sources"]),
                    "comparison_groups":len(combined["comparisons"])}
                report["state"]="completed" if all(
                    x["state"]=="completed" for x in report["stages"]) else "partial"
            except (OSError,ValueError,KeyError,TypeError,RuntimeError) as exc:
                report["advisor"]={"state":"error","reason":type(exc).__name__}
                report["state"]="partial"
    except KeyboardInterrupt:
        report["state"]="interrupted"
        report["advisor"]={"state":"skipped","reason":"operator_interrupt"}
    except BaseException:
        report["state"]="error"
        raise
    finally:
        for item in report["stages"]:
            if item["state"]=="not_started":
                item.update(state="skipped",reason="suite_"+report["state"])
        checkpoint()
        (root/"index.html").write_text(render(report,root),encoding="utf-8")
    return report
