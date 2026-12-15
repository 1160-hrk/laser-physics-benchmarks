"""Offline, unranked advisor over explicitly supplied local diagnostic directories."""
from collections import defaultdict
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
from statistics import median

from . import fft_diagnostic as fft, memory_map, native_map, quantum_map, hybrid_map
from .blas_diagnostic import backend_evidence
from .comparison import positive
from .custom_tuning import custom_case, trial_value
from .memory_capacity import bandwidth_metric
from .runner import save_json
from .tdse_tuning import reconstruct
from .workload_guidance import choose
from .diagnostic_compatibility import comparison_contract, validate_policy
from .diagnostic_repeatability import repeatability, group_separation, POLICY as REPEATABILITY_POLICY
from .advisor_explorer import render_explorer, EXPLORER_CSP, EXPLORER_CSS

FILES={"native-size-map":"native-map.json","blas-environment-map":"blas-map.json",
       "fft-shape-diagnostic":"fft-diagnostic.json","memory-working-set-map":"memory-map.json",
       "quantum-size-map":"quantum-map.json","hybrid-size-map":"hybrid-map.json"}
MAX_JSON=64*1024*1024
PINS=("numpy","scipy","threadpoolctl","psutil")
MACHINE=("cpu_model","architecture","system","release","logical_cpus","physical_cpus",
         "ram_bytes","ram_measurement","wsl","python")


def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)


def read(root,name):
    if (not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_.-]+",name)
            or name in (".","..") or not name.endswith((".json",".jsonl"))):
        raise ValueError("invalid local evidence filename")
    path=root/name
    if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_JSON:
        raise ValueError("missing or oversized local evidence")
    return path


def load(root,name):
    path=read(root,name)
    obj=json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj,dict):
        raise ValueError("invalid local JSON record")
    return obj


def provenance(r):
    p=r.get("provenance") or {}
    env=r.get("environment") or {}
    if (r.get("scored") is not False or r.get("state") not in ("completed","partial")
            or r.get("environment_unchanged") is not True or env!=r.get("environment_after")
            or ("cpu_scope_after" in r and r["cpu_scope_after"]!=r.get("cpu_scope"))
            or not re.fullmatch(r"[0-9a-f]{40}",str(p.get("commit")))
            or not re.fullmatch(r"[0-9a-f]{64}",str(p.get("lock_sha256")))
            or env.get("git")!={"commit":p["commit"],"dirty":False}
            or not all(k in env for k in MACHINE) or not env.get("cpu_model")
            or not isinstance(r.get("cpu_scope"),dict)):
        raise ValueError("missing clean, stable measurement provenance")
    versions={k:env.get("packages",{}).get(k) for k in PINS}
    if not all(isinstance(v,str) and v for v in versions.values()):
        raise ValueError("missing numerical package versions")
    if any((p.get("packages") or {}).get(k)!=v for k,v in versions.items()):
        raise ValueError("package provenance mismatch")
    return {"commit":p["commit"],"lock_sha256":p["lock_sha256"],
            "runtime_profile":p.get("runtime_profile","uv-default"),
            "packages":versions,"python":env["python"]}


def case_from(meta):
    p=meta["parameters"]
    profile=meta["profile"]
    if profile=="custom":
        c=custom_case(meta["id"],p["n"],p.get("side"))
    elif profile=="custom-tdse":
        c=reconstruct(p)
    elif profile=="quantum-map-density":
        c=quantum_map.density_case(p["n"])
    elif profile=="quantum-map-spmv":
        c=quantum_map.sparse_case(p["n"],p["half_width"])
    else:
        raise ValueError("unknown diagnostic case")
    if c.metadata()!=meta or c.scored:
        raise ValueError("diagnostic case identity mismatch")
    return c


def three_trials(point,key,value,raw_value):
    """Require one screen per grid member and three raw confirmations per finalist."""
    screens={}
    confirmations=defaultdict(dict)
    for t in point["trials"]:
        n=key(t)
        rep=t["repeat"]
        phase=t["phase"]
        v=raw_value(t)
        if v!=t.get(value):
            raise ValueError("trial summary differs from raw data")
        if phase=="screen":
            if rep!=1 or n in screens:
                raise ValueError("duplicate screen")
            screens[n]=v
        elif phase=="confirm":
            if type(rep) is not int or rep not in (1,2,3) or rep in confirmations[n]:
                raise ValueError("duplicate or invalid confirmation")
            confirmations[n][rep]=v
        else:
            raise ValueError("unknown trial phase")
    return screens,confirmations


def complete_trials(screens,samples,grid,finalists):
    return (bool(grid) and len(grid)==len(set(grid)) and set(grid)<=screens.keys()
            and all(positive(screens[n]) for n in grid)
            and bool(finalists) and len(finalists)==len(set(finalists))
            and set(samples)==set(finalists)
            and all(set(s)=={1,2,3} and all(positive(v) for v in s.values())
                    for s in samples.values()))


def row(workload,metric,unit,higher,settings,preferred,*,repeat_samples,
        sample_unit="fresh-confirmation",**extra):
    return {"workload":workload,"metric":metric,"unit":unit,"higher_is_better":higher,
            "settings":settings,"preferred":preferred,
            "repeatability":repeatability(settings,preferred,higher,repeat_samples,sample_unit),
            **extra}


def native_rows(root,r,p):
    c=case_from(p["case"])
    is_blas=r["kind"]=="blas-environment-map"
    identity=r.get("backend_identity") if is_blas else None
    if is_blas and (not r.get("backend_identity_consistent") or not identity):
        raise ValueError("backend not identified")
    def raw_value(t):
        raw=load(root,t["file"])
        v=trial_value(c,raw,t["threads"])
        if is_blas and v is not None and backend_evidence(raw,r["requested_family"])!=identity:
            raise ValueError("backend evidence mismatch")
        return v
    screens,samples=three_trials(p,lambda t:t["threads"],"value_s",raw_value)
    cap=p["candidate_limit"]
    initial=r["initial_grid"]
    if initial!=native_map.grid(r["cpu_scope"]["search_cpu_limit"],r["environment"]["physical_cpus"]):
        raise ValueError("native initial grid mismatch")
    if type(cap) is not int or cap<1 or cap>max(initial):
        raise ValueError("invalid native candidate cap")
    if cap<max(initial):
        t=next(t for t in p["trials"] if t["phase"]=="screen" and t["threads"]==max(initial))
        if native_map.observed_cap(c,load(root,t["file"]),max(initial))!=cap:
            raise ValueError("unverified native cap")
    grid=list(dict.fromkeys(min(n,cap) for n in initial))
    if grid!=p["screen_grid"]:
        raise ValueError("native grid mismatch")
    valid={n:v for n,v in screens.items() if positive(v)}
    selected=sorted({1,*sorted(valid,key=lambda n:(valid[n],n))[:2],
                     min(n for n in valid if valid[n]<=min(valid.values())/.95)}) if valid else []
    if selected!=p["finalists"] or not complete_trials(screens,samples,grid,selected):
        raise ValueError("incomplete native exploration")
    confirmed=[{"parallelism":n,"samples":[s[i] for i in (1,2,3)],
                "value":median(s.values())} for n,s in sorted(samples.items())]
    choice=choose({"state":"valid","confirmations":confirmed},cap,False)
    if choice!=p["recommendation"]:
        raise ValueError("native recommendation differs from raw confirmations")
    settings=[{"threads":v["parallelism"],"value":v["value"]} for v in confirmed]
    return [row({"case":c.metadata()},"single-job compute latency","s",False,settings,
                {"threads":choice["recommended"]["parallelism"],"value":choice["recommended"]["value"]},
                repeat_samples=[v["samples"] for v in confirmed],
                backend_family=r.get("requested_family"),backend_evidence=identity)]


def memory_rows(root,r,p):
    s=p["spec"]
    n,it=s["elements"],s["iterations"]
    if not any(memory_map.spec(x)==s for x in memory_map.EXPONENTS):
        raise ValueError("unknown memory size")
    def raw_value(t):
        return bandwidth_metric(load(root,t["file"]),n,it,t["workers"])
    screens,samples=three_trials(p,lambda t:t["workers"],"value",raw_value)
    initial=native_map.grid(r["cpu_scope"]["search_cpu_limit"],r["environment"]["physical_cpus"])
    if initial!=r["initial_grid"]:
        raise ValueError("memory initial grid mismatch")
    grid=[1] if s["array_bytes"]<6*2**20 else [v for v in initial if v<=n]
    valid={w:v for w,v in screens.items() if positive(v)}
    selected=sorted({1,min(w for w,v in valid.items() if v>=.95*max(valid.values())),
                     *sorted(valid,key=lambda w:(-valid[w],w))[:2]}) if valid else []
    if grid!=p["screen_grid"] or selected!=p["finalists"] or not complete_trials(screens,samples,grid,selected):
        raise ValueError("incomplete memory exploration")
    confirmed=[{"parallelism":n,"samples":[s[i] for i in (1,2,3)],"value":median(s.values())}
               for n,s in sorted(samples.items())]
    choice=choose({"state":"valid","confirmations":confirmed},max(r["initial_grid"]),True)
    if choice!=p["recommendation"]:
        raise ValueError("memory recommendation differs from raw confirmations")
    settings=[{"workers":v["parallelism"],"value":v["value"]} for v in confirmed]
    return [row({"spec":s},"logical memory bandwidth","bytes/s",True,settings,
                {"workers":choice["recommended"]["parallelism"],"value":choice["recommended"]["value"]},
                repeat_samples=[v["samples"] for v in confirmed])]


def fft_rows(root,r,p):
    s=p["spec"]
    name=s["name"]
    if fft.spec(name)!=s:
        raise ValueError("unknown FFT shape")
    counts=native_map.grid(r["cpu_scope"]["search_cpu_limit"],r["environment"]["physical_cpus"])
    expected={("numpy",None),*(("scipy",n) for n in counts)}
    if r["revision"]==2 and r.get("optional_fftw") is True:
        expected.update(("fftw",n) for n in counts)
    actual=[(x["backend"],x["workers"]) for x in p["settings"]]
    if set(actual)!=expected or len(actual)!=len(expected):
        raise ValueError("FFT grid mismatch")
    summaries=[]
    files=set()
    for x in p["settings"]:
        names=[t["file"] for t in x["trials"]]
        if len(names)!=2 or len(set(names))!=2 or files.intersection(names):
            raise ValueError("incomplete FFT launches")
        files.update(names)
        z=fft.summarize([load(root,n) for n in names],name,x["backend"],x["workers"])
        if not z or z!=x["summary"]:
            raise ValueError("FFT summary differs from raw launches")
        summaries.append((x,z))
    if (len({z["input_sha256"] for _,z in summaries})!=1
            or len({(z["numpy"],z["scipy"]) for _,z in summaries})!=1):
        raise ValueError("FFT input or version mismatch")
    results=[]
    for b in sorted({x["backend"] for x,_ in summaries}):
        subset=[(x,z) for x,z in summaries if x["backend"]==b]
        builds={(z["binary_sha256"],z["pyfftw"],z["fftw_version"],z["fftw_policy"]) for _,z in subset}
        if len(builds)!=1:
            raise ValueError("FFT build changed")
        settings=[{"backend":b,"workers":x["workers"],"value":z["median_roundtrip_s"],
                   "cpu_equivalent":z["median_cpu_equivalent"]} for x,z in subset]
        best=min(settings,key=lambda v:v["value"])
        near=[v for v in settings if v["value"]<=best["value"]/.95]
        preferred=min(near,key=lambda v:v["workers"] or 0)
        binary,wrapper,version,policy=next(iter(builds))
        results.append(row({"spec":s,"input_sha256":subset[0][1]["input_sha256"],
                            "backend":b,"pyfftw":wrapper,"fftw_policy":policy},
                           "FFT round-trip latency","s",False,settings,preferred,
                           repeat_samples=[z["launch_medians_s"] for _,z in subset],
                           sample_unit="independent-launch-median",
                           fft_build={"binary_sha256":binary,"fftw_version":version}))
    return results


def quantum_rows(root,r,p):
    t=r["requested_threads"]
    results=[]
    expected_profile={"tdse":"custom-tdse","lindblad":"quantum-map-density","spmv":"quantum-map-spmv"}[p["kind"]]
    for q in p["cases"]:
        c=case_from(q["case"])
        if c.profile!=expected_profile or not 1<=t<=r["cpu_scope"]["search_cpu_limit"]:
            raise ValueError("quantum scope or profile mismatch")
        trials=q["trials"]
        if q["state"]!="completed" or sorted(v["repeat"] for v in trials)!=[1,2,3]:
            raise ValueError("incomplete quantum confirmations")
        samples=[]
        rss=[]
        for v in sorted(trials,key=lambda v:v["repeat"]):
            raw=load(root,v["file"])
            s=quantum_map.sample(c,raw,t)
            if not s or s!=v["sample"]:
                raise ValueError("quantum summary differs from raw data")
            samples.append(s)
            rss.append(raw.get("peak_rss") or {})
        summary=q["summary"]
        value=median(v["compute_s"] for v in samples)
        setup=median(v["setup_plus_compute_s"] for v in samples)
        if value!=summary["median_compute_s"] or setup!=summary["median_setup_plus_compute_s"]:
            raise ValueError("quantum median mismatch")
        methods={v.get("method") for v in rss}
        peak=max(v["bytes"] for v in rss) if len(methods)==1 and None not in methods and all(
            type(v.get("bytes")) is int and v["bytes"]>0 for v in rss) else None
        setting={"threads":t,"value":value}
        results.append(row({"case":c.metadata(),"requested_threads":t},
                           "single-job compute latency","s",False,[setting],setting,
                           repeat_samples=[[v["compute_s"] for v in samples]],
                           setup_plus_compute_s=setup,peak_rss_bytes=peak,
                           peak_rss_method=next(iter(methods)) if peak else None))
    if p["kind"]=="tdse":
        n=results[0]["workload"]["case"]["parameters"]["n"]
        methods={v["workload"]["case"]["parameters"]["method"] for v in results}
        if methods!=set(quantum_map.methods_for(n)) or len(methods)!=len(results):
            raise ValueError("incomplete TDSE method set")
        problem={k:v for k,v in results[0]["workload"]["case"]["parameters"].items() if k!="method"}
        if any({k:v for k,v in x["workload"]["case"]["parameters"].items() if k!="method"}!=problem
               for x in results):
            raise ValueError("TDSE model mismatch")
        settings=[{"method":v["workload"]["case"]["parameters"]["method"],
                   "threads":t,"value":v["preferred"]["value"]} for v in results]
        results.append(row({"problem":problem,"methods":sorted(methods),"requested_threads":t},
                           "TDSE method comparison latency","s",False,settings,
                           min(settings,key=lambda v:(v["value"],v["method"])),
                           repeat_samples=[v["repeatability"]["settings"][0]["samples"] for v in results]))
    return results


def hybrid_rows(root,r,p):
    c=case_from(p["case"])
    def key(t):
        return t["processes"],t["threads_per_process"]
    def raw_value(t):
        seconds=r["screen_seconds"] if t["phase"]=="screen" else r["confirm_seconds"]
        return hybrid_map.rate(c,load(root,t["file"]),key(t),seconds,read(root,t["journal"]))
    screens,samples=three_trials(p,key,"jobs_per_s",raw_value)
    if r["cpu_limit"]!=r["cpu_scope"]["search_cpu_limit"] or r["protocol"]!="warm-fixed-input-batch-wall-v2":
        raise ValueError("hybrid scope or protocol mismatch")
    grid=hybrid_map.candidate_grid(r["cpu_limit"],r["environment"]["physical_cpus"],
                                  p["initial_memory_worker_limit"])
    if r["revision"]==2:
        cap=r["cpu_limit"]
        probe=(1,cap)
        extra=set()
        if probe in grid and (c.id in ("NM01","NM02") or c.profile=="custom-tdse"):
            t=next(t for t in p["trials"] if t["phase"]=="screen" and key(t)==probe)
            cap=hybrid_map.observed_cap(c,load(root,t["file"]),cap,read(root,t["journal"]))
            if cap<r["cpu_limit"]:
                extra.add(probe)
        grid=hybrid_map.capped_grid(grid,cap)
        if p.get("thread_cap")!=cap or set(screens)!=set(grid)|extra:
            raise ValueError("unverified hybrid cap or unexpected screen")
    valid={n:v for n,v in screens.items() if positive(v)}
    selected=hybrid_map.finalists(valid)
    if valid:
        near=min((n for n in valid if valid[n]>=.95*max(valid.values())),key=lambda n:(n[0]*n[1],*n))
        selected=sorted(set(selected+[near]))
    if set(grid)!={tuple(n) for n in p["grid"]} or selected!=[tuple(n) for n in p["finalists"]] or not complete_trials(screens,samples,grid,selected):
        raise ValueError("incomplete hybrid exploration")
    confirmed=[{"processes":n[0],"threads_per_process":n[1],
                "samples_jobs_per_s":[s[i] for i in (1,2,3)],"median_jobs_per_s":median(s.values())}
               for n,s in sorted(samples.items())]
    best,rec=hybrid_map.choices(confirmed)
    if best!=p["best_confirmed"] or rec!=p["recommendation"]:
        raise ValueError("hybrid recommendation differs from raw journals")
    def setting(v):
        return {"processes":v["processes"],"threads":v["threads_per_process"],"value":v["median_jobs_per_s"]}
    return [row({"case":c.metadata(),"protocol":r["protocol"],"screen_seconds":r["screen_seconds"],
                 "confirm_seconds":r["confirm_seconds"]},"warm validated job throughput","jobs/s",True,
                [setting(v) for v in confirmed],setting(rec),
                 repeat_samples=[v["samples_jobs_per_s"] for v in confirmed])]


ADAPTERS={"native-size-map":native_rows,"blas-environment-map":native_rows,
          "fft-shape-diagnostic":fft_rows,"memory-working-set-map":memory_rows,
          "quantum-size-map":quantum_rows,"hybrid-size-map":hybrid_rows}


def ingest(label,root,source_id):
    root=Path(root)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}",label):
        raise ValueError("use a short nonpersonal ASCII machine alias")
    # BLAS maps intentionally also contain a copy of native-map.json.
    names=[n for n in FILES.values() if (root/n).is_file()]
    if "blas-map.json" in names and "native-map.json" in names:
        names.remove("native-map.json")
    if len(names)!=1:
        raise ValueError("select one diagnostic result directory")
    r=load(root,names[0])
    kind=r.get("kind")
    if FILES.get(kind)!=names[0] or r.get("revision") not in ((1,2) if kind in ("fft-shape-diagnostic","hybrid-size-map") else (1,)):
        raise ValueError("unsupported diagnostic protocol")
    info=provenance(r)
    source={"id":source_id,"alias":label,"kind":kind,"state":r["state"],
            "source_revision":r["revision"],
            "report_sha256":sha256(read(root,names[0]).read_bytes()).hexdigest(),
            "machine":{k:r["environment"][k] for k in MACHINE},
            "provenance":info,"cpu_scope":r["cpu_scope"],"coverage":[]}
    results=[]
    for i,p in enumerate(r["points"]):
        # Explicitly show missing points as well as eligible points.
        m=p.get("case") or p.get("spec") or ((p.get("cases") or [{}])[0].get("case") or {})
        detail={"point":i,"workload":m.get("algorithm") or m.get("name") or p.get("kind") or "memory",
                "parameters":m.get("parameters") or {k:m[k] for k in ("shape","array_bytes") if k in m}}
        # FFT has no point state field; its adapter requires all launches.
        try:
            if kind!="fft-shape-diagnostic" and p.get("state")!="completed":
                raise ValueError("point incomplete")
            rows=ADAPTERS[kind](root,r,p)
        except (ValueError,KeyError,TypeError,IndexError,OSError,StopIteration) as exc:
            # Do not export exception text: local paths can appear in errors.
            source["coverage"].append({**detail,"state":"excluded",
                                       "reason":"incomplete point" if p.get("state") not in (None,"completed") else "raw evidence or protocol check failed",
                                       "error_type":type(exc).__name__})
            continue
        source["coverage"].append({**detail,"state":"eligible","rows":len(rows)})
        for v in rows:
            if not v["settings"] or not all(positive(s.get("value")) for s in v["settings"]):
                raise ValueError("invalid derived rate")
            v.update(source_id=source_id,alias=label,kind=kind,provenance=info,
                     source_revision=r["revision"])
            v["fastest"]=min(v["settings"],key=lambda s:-s["value"] if v["higher_is_better"] else s["value"])
            results.append(v)
    return source,results


def suite_sources(root):
    """Expand only accepted stages from an intact, stable integrated suite.
    
    Revalidate each stage header and the recorded report digest; raw
    evidence is still replayed by ingest when assembling the advisor.
    """
    root=Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("invalid integrated diagnostics directory")
    report=load(root,"diagnostics.json")
    if (report.get("kind")!="integrated-diagnostics" or report.get("revision")!=1
            or report.get("advisor",{}).get("state")!="written"
            or report.get("cpu_scope_after")!=report.get("cpu_scope")):
        raise ValueError("integrated suite is not eligible")
    info=provenance(report)
    alias=report["alias"]
    advisor_root=root/"advisor"
    if advisor_root.is_symlink():
        raise ValueError("invalid integrated advisor directory")
    saved=load(advisor_root,"workload-advisor.json")
    names={"native":"native-size-map","fft":"fft-shape-diagnostic",
           "memory":"memory-working-set-map","quantum":"quantum-size-map",
           "hybrid":"hybrid-size-map"}
    accepted=[]
    seen=set()
    for stage in report["stages"]:
        name=stage["stage"]
        if name not in names or name in seen:
            raise ValueError("invalid suite stage plan")
        seen.add(name)
        if stage["state"] not in ("completed","partial"):
            continue
        path=root/name
        if path.is_symlink() or not path.is_dir():
            raise ValueError("invalid suite stage directory")
        kind=names[name]
        stage_report=load(path,FILES[kind])
        if (stage_report.get("kind")!=kind or provenance(stage_report)!=info
                or stage_report["cpu_scope"]!=report["cpu_scope"]
                or any(stage_report["environment"].get(k)!=report["environment"].get(k) for k in MACHINE)):
            raise ValueError("suite and stage provenance mismatch")
        digest=sha256(read(path,FILES[kind]).read_bytes()).hexdigest()
        refs=[v for v in saved["sources"] if v["kind"]==kind and v["alias"]==alias]
        if len(refs)!=1 or refs[0]["report_sha256"]!=digest:
            raise ValueError("suite stage digest mismatch")
        accepted.append((alias,path))
    if not accepted or len(accepted)!=len(saved["sources"]):
        raise ValueError("suite stage coverage mismatch")
    return accepted


def assemble(inputs, *, compatibility=None):
    validate_policy(compatibility)
    sources=[]
    rows=[]
    for i,(label,root) in enumerate(inputs,1):
        s,rr=ingest(label,root,i)
        sources.append(s)
        rows.extend(rr)
    if not sources:
        raise ValueError("at least one source is required")
    if compatibility is not None:
        # A repair must not silently change the machine/environment scope
        # represented by an alias. This is a consistency check, not identity
        # authentication. The strict legacy mode retains its original rules.
        machines={}
        for src in sources:
            fingerprint=canonical({"machine":src["machine"],"cpu_scope":src["cpu_scope"]})
            if src["alias"] in machines and machines[src["alias"]]!=fingerprint:
                raise ValueError("inconsistent machine or CPU scope for repair alias")
            machines[src["alias"]]=fingerprint
    groups=defaultdict(list)
    for r in rows:
        k=comparison_contract(r,compatibility)
        groups[canonical(k)].append(r)
    comparisons=[]
    for key,members in sorted(groups.items()):
        k=json.loads(key)
        aliases=[v["alias"] for v in members]
        unique=len(set(aliases))==len(aliases)
        best=min(members,key=lambda v:-v["fastest"]["value"] if k["higher_is_better"] else v["fastest"]["value"])
        best_alias=best["alias"] if unique and len(members)>=2 else None
        comparisons.append({"contract":k,"members":members,
                            "best_observed_alias":best_alias,
                            "repeatability_separation":group_separation(members,best_alias,k["higher_is_better"]),
                            "reason":None if unique and len(members)>=2 else "duplicate alias or only one eligible system"})
    # Local backend comparisons are explicitly separate from same-backend
    # cross-machine comparisons. For BLAS, require matched machine metadata,
    # CPU scope, case, source and application versions. An alias still does
    # not authenticate the physical machine. Repeated inputs are ambiguous.
    local=defaultdict(list)
    for v in rows:
        src=sources[v["source_id"]-1]
        if v["kind"]=="fft-shape-diagnostic":
            w=v["workload"]
            k={"kind":"FFT","source_id":v["source_id"],"alias":v["alias"],
               "spec":w["spec"],"input_sha256":w["input_sha256"]}
            local[canonical(k)].append((w["backend"],v))
        elif v["kind"]=="blas-environment-map":
            k={"kind":"BLAS","alias":v["alias"],"workload":v["workload"],
               "provenance":v["provenance"],"machine":src["machine"],"cpu_scope":src["cpu_scope"]}
            local[canonical(k)].append((v["backend_family"],v))
    backends=[]
    for key,members in sorted(local.items()):
        families=[b for b,_ in members]
        if len(set(families))<2:
            continue
        unique=len(families)==len(set(families))
        best=min(members,key=lambda bv:bv[1]["fastest"]["value"])
        backends.append({"contract":json.loads(key),"options":[{"backend":b,"source_id":v["source_id"],
                         "fastest":v["fastest"],"practical":v["preferred"],
                         "backend_evidence":v.get("backend_evidence") or v.get("fft_build")}
                         for b,v in members],"fastest_observed_backend":best[0] if unique else None,
                         "reason":None if unique else "multiple runs of one backend; select a run explicitly"})
    return {"kind":"workload-advisor","revision":2 if compatibility else 1,
            "compatibility_policy":compatibility,"repeatability_policy":REPEATABILITY_POLICY,
            "scored":False,"sources":sources,
            "comparisons":comparisons,"local_backend_comparisons":backends,"limitations":[
                "Only explicitly supplied, locally trusted diagnostic directories; not an archive security validator.",
                "Revalidated raw confirmation evidence, not authenticated measurements; aliases do not prove machine identity.",
                "Eligible complete points only; partial points are excluded, not scored as zero.",
                ("Exact workload, versions and source lock; only explicitly reviewed repair contracts may group distinct commits. "
                 "Search coverage and trial order can differ; no assertion of identical performance or global optimum."
                 if compatibility else "Exact workload, numerical package versions, Python version, commit and source lock groups; no interpolation."),
                "Different OS, native library builds, CPU requests and search coverage remain system-level confounders.",
                "Best observed system among supplied eligible runs, not a global hardware or algorithm optimum.",
                "Repeat envelopes are descriptive observed ranges, not statistical confidence intervals. FFT uses two independent launch medians; other diagnostics use three fresh confirmations. No independence claim across settings or machines.",
                "The practical recommendation is unchanged. An overlapping or sensitive observed range is a reason to remeasure if the choice matters, not proof of equivalence.",
                "Separate latency, FFT, bandwidth and throughput objectives; no aggregate score or ranking submission.",
                "Backend recommendations are local to the tested environment; no automatic installation or system changes.",
                "Memory measurements do not guarantee admission or peak solver memory for a different problem."]}


def render(report):
    e=lambda v:escape(str(v),quote=True)
    def table(head,rows):
        return "<div class='table-scroll'><table><thead><tr>"+"".join("<th>"+e(x)+"</th>" for x in head)+"</tr></thead><tbody>"+\
            "".join("<tr>"+"".join("<td>"+e(x)+"</td>" for x in r)+"</tr>" for r in rows)+"</tbody></table></div>"
    def fmt(s,unit):
        return f"{s['value']:.5g} {unit}; "+", ".join(f"{k}={v}" for k,v in s.items() if k not in ("value","cpu_equivalent"))
    def repfmt(m,unit):
        r=m.get("repeatability")
        if not r:
            return "Unavailable"
        lo,hi=r["preferred_range"]
        return (f"{lo:.5g}–{hi:.5g} {unit}; spread {100*r['preferred_relative_spread']:.1f}%; "
                +r["preferred_status"].replace("_"," "))
    def repeat_details(m,unit):
        r=m.get("repeatability")
        if not r:
            return ""
        return ("<h4>"+e(m["alias"]+" — "+r["sample_unit"])+
                "</h4>"+table(("Setting","Objective","Observed repeats","Range / median","Median near best","Envelope"),
                    [(canonical(v["setting"]),f"{v['value']:.5g} {unit}",
                      ", ".join(f"{s:.5g}" for s in v["samples"]),f"{100*v['relative_spread']:.1f}%",
                      "yes" if v["median_near_best"] else "no",v["observed_status"].replace("_"," "))
                     for v in r["settings"]]))
    coverage=table(("Source","Alias","Diagnostic","Measurement commit","Eligible points","Excluded points"),[
        (s["id"],s["alias"],s["kind"],s["provenance"]["commit"][:12],sum(x["state"]=="eligible" for x in s["coverage"]),
         sum(x["state"]=="excluded" for x in s["coverage"])) for s in report["sources"]])
    excluded=table(("Source","Workload","Parameters","Reason"),[
        (s["id"],p["workload"],canonical(p["parameters"]),p["reason"])
        for s in report["sources"] for p in s["coverage"] if p["state"]=="excluded"])
    backend_sections=[]
    for g in report["local_backend_comparisons"]:
        c=g["contract"]
        title=c["kind"]+" / "+c["alias"]+" / "+canonical(c.get("spec") or c.get("workload"))
        backend_sections.append("<h3>"+e(title)+"</h3><p>Fastest observed backend: "+
            e(g["fastest_observed_backend"] or "not assigned")+"</p>"+table(
            ("Backend","Source","Fastest","Practical"),
            [(x["backend"],x["source_id"],fmt(x["fastest"],"s"),fmt(x["practical"],"s"))
             for x in g["options"]]))
    sections=[]
    for i,g in enumerate(report["comparisons"],1):
        c=g["contract"]
        w=c["workload"]
        if "case" in w:
            title=w["case"]["algorithm"]+" "+canonical(w["case"]["parameters"])
        elif "spec" in w:
            title=canonical(w["spec"])
        else:
            title=canonical(w)
        rows=[]
        for m in g["members"]:
            rows.append((m["alias"],m["source_id"],m["provenance"]["commit"][:12],fmt(m["fastest"],c["unit"]),fmt(m["preferred"],c["unit"]),
                         repfmt(m,c["unit"]),m.get("peak_rss_bytes","—"),
                         m.get("backend_family") or w.get("backend") or "default"))
        review=c.get("reviewed_source_set")
        source_label=("reviewed source set "+review["policy"]+" ("+
                      ", ".join(v[:12] for v in review["commits"])+")" if review else
                      "commit "+c["provenance"]["commit"][:12])
        sections.append(f'<section id="evidence-{i}"><h3>'+e(c["metric"]+" — "+title)+"</h3><p>Best observed system: "+
                        e(g["best_observed_alias"] or "not assigned")+" · "+e(source_label)+
                        " · runtime "+e(c["provenance"]["runtime_profile"])+"</p>"+
                        "<p>Repeat separation: "+e(g.get("repeatability_separation","unavailable").replace("_"," "))+"</p>"+
                        table(("Machine","Source","Measurement commit","Fastest measured","Practical setting","Practical observed repeats","Peak RSS bytes","Backend"),rows)+
                        "<details><summary>Exact comparison contract and provenance</summary><pre style='white-space:pre-wrap;overflow-wrap:anywhere'>"+
                        e(json.dumps(c,indent=2,ensure_ascii=True))+"</pre></details>"+
                        "<details><summary>All observed repeat evidence and near-best alternatives</summary>"+
                        "".join(repeat_details(m,c["unit"]) for m in g["members"])+"</details><p><a href=\"#workload-explorer\">Back to workload explorer</a></p></section>")
    return ("<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'; script-src "+EXPLORER_CSP+"\">"
            "<title>LaserBench Workload Advisor</title><style>body{font:15px system-ui;max-width:1180px;margin:2rem auto;padding:0 1rem}"
            "table{border-collapse:collapse;width:100%;margin-bottom:1rem}td,th{text-align:left;padding:.5rem;border-bottom:1px solid #ccc}"
            "h3{overflow-wrap:anywhere}section{margin:2rem 0}td{overflow-wrap:anywhere}.table-scroll{max-width:100%;overflow-x:auto}"+EXPLORER_CSS+"</style>"
            "<h1>LaserBench Workload Advisor — unranked</h1><p>System-level evidence for exact tested workloads only.</p>"
            "<p>Comparison policy: "+e(report.get("compatibility_policy") or "strict same commit")+"</p>"+
            "<p>Repeat ranges describe observations only; they are not confidence intervals. The practical choice remains the original median-based policy.</p>"+
            render_explorer(report)+"<h2>Coverage</h2>"+coverage+"<h2>Excluded points</h2>"+excluded+
            "<h2>Local backend comparisons</h2>"+("".join(backend_sections) or "<p>No comparable backend alternatives.</p>")+
            "<h2>Measured workload comparisons</h2>"+
            ("".join(sections) or "<p>No eligible complete points.</p>")+
            "<h2>Limitations</h2><ul>"+"".join("<li>"+e(v)+"</li>" for v in report["limitations"])+"</ul></html>")


def write(inputs,output,*,compatibility=None):
    result=assemble(inputs,compatibility=compatibility)
    root=Path(output)
    root.mkdir(parents=True,exist_ok=False)
    save_json(result,root/"workload-advisor.json")
    (root/"workload-advisor.html").write_text(render(result),encoding="utf-8")
    return result
