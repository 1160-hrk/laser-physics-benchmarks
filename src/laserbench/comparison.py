"""Read-only provisional comparisons. Never turn preview/CI data into official scores."""
import hashlib
import json
import math
from statistics import median
from pathlib import Path

from .registry import cases

IDENTITY = ("id","revision","category","profile","input_digest","algorithm",
            "precision","backend","timed_scope")
MAX_BYTES = 64*1024*1024


def positive(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) and x>0


def require(condition,message):
    if not condition:
        raise ValueError(message)


def identity(case):
    require(isinstance(case,dict) and all(k in case for k in IDENTITY),"incomplete case identity")
    require(all(isinstance(case[k],str) for k in IDENTITY if k!="revision")
            and type(case["revision"]) is int and case["revision"]>0,"invalid case identity")
    params=case.get("parameters")
    require(isinstance(params,dict),"missing case parameters")
    digest=hashlib.sha256(json.dumps(params,sort_keys=True,separators=(",",":"),
                                    allow_nan=False).encode()).hexdigest()
    require(digest==case["input_digest"],"case input digest mismatch")
    return tuple(case[k] for k in IDENTITY)


def parse_result(raw):
    require(isinstance(raw,bytes) and len(raw)<=MAX_BYTES,"result exceeds 64 MiB or is not bytes")
    def unique(pairs):
        obj={}
        for k,v in pairs:
            if k in obj:
                raise ValueError("duplicate JSON key")
            obj[k]=v
        return obj
    def bad_constant(_):
        raise ValueError("nonfinite JSON constant")
    def finite_float(token):
        value=float(token)
        if not math.isfinite(value):
            raise ValueError("nonfinite JSON number")
        return value
    obj=json.loads(raw,object_pairs_hook=unique,parse_constant=bad_constant,parse_float=finite_float)
    require(isinstance(obj,dict) and obj.get("schema_version")==1,"unsupported result schema")
    return obj,hashlib.sha256(raw).hexdigest()


def read_result(path):
    with Path(path).open("rb") as f:
        return parse_result(f.read(MAX_BYTES+1))


def result_kind(obj):
    kind=obj.get("kind","single")
    require(kind in ("single","parallel","comparison"),"unknown result kind")
    return kind


def validate_header(obj):
    require(isinstance(obj,dict) and obj.get("schema_version")==1,"unsupported result schema")
    require(isinstance(obj.get("environment"),dict),"missing environment metadata")
    return result_kind(obj)


def index_cases(obj):
    require(validate_header(obj)=="single","expected single-job results")
    require(isinstance(obj.get("cases"),list),"missing cases")
    index={}
    for row in obj["cases"]:
        require(isinstance(row,dict),"invalid case record")
        key=identity(row.get("case"))
        short=(key[0],key[3])
        require(short not in index,"duplicate case/profile")
        index[short]=row
    return index


def single_metric(row):
    if row.get("status")!="passed":
        return None,"status_"+str(row.get("status","missing"))
    times=row.get("times_s")
    checks=row.get("checks")
    reps=row.get("requested_repeats")
    warmup=row.get("requested_warmup")
    if (type(reps) is not int or reps<1 or type(warmup) is not bool or
        not isinstance(times,list) or len(times)!=reps or not all(positive(x) for x in times) or
        not isinstance(checks,list) or len(checks)!=reps+int(warmup) or
        not all(isinstance(c,dict) and c.get("passed") is True and
                c.get("warmup") is (warmup and i==0) for i,c in enumerate(checks))):
        return None,"invalid_timing_or_validation"
    m=median(times)
    if not positive(row.get("median_s")) or not math.isclose(row["median_s"],m,rel_tol=1e-12):
        return None,"median_mismatch"
    return m,None


def chemistry_path_signature(row):
    """Conservative observed-path classification; not exact PySCF branch tracing."""
    c=row["case"]
    if c["id"] not in ("CH01","CH02") or c["profile"]!="standard" or c["revision"]<3:
        return None,None
    signatures=[]
    methods=("rhf","rks") if c["id"]=="CH01" else ("rhf",)
    for check in row["checks"]:
        path=check.get("chemistry_path")
        if not isinstance(path,dict):
            return None,"chemistry_path_unobserved"
        parts=[]
        for method in methods:
            record=path.get(method)
            events=record.get("jk_cache_bytes") if isinstance(record,dict) else None
            if not isinstance(events,list) or not events or not all(
                    v is None or (type(v) is int and v>0) for v in events):
                return None,"chemistry_path_unobserved"
            present=[v is not None for v in events]
            if any(present) and not all(present):
                return None,"chemistry_path_mixed"
            parts.append(method+":"+("cached" if all(present) else "uncached"))
        if c["id"]=="CH02":
            storage=path.get("mp2_ovov_storage")
            if not isinstance(storage,list) or not storage or not all(
                    v in ("numpy.ndarray","h5py._hl.dataset.Dataset") for v in storage):
                return None,"chemistry_path_unobserved"
            if any(v!=storage[0] for v in storage):
                return None,"chemistry_path_mixed"
            parts.append("mp2:"+("ndarray" if storage[0]=="numpy.ndarray" else "hdf5"))
        signatures.append("; ".join(parts))
    if not signatures:
        return None,"chemistry_path_unobserved"
    if any(s!=signatures[0] for s in signatures):
        return None,"chemistry_path_varies_between_iterations"
    return signatures[0],None


def single_row(a,b):
    c=(a or b)["case"]
    row={"id":c["id"],"category":c["category"],"profile":c["profile"],
         "revision":c["revision"],"metric":"median_compute_s",
         "reference":None,"candidate":None,"relative_index":None,
         "reference_status":a.get("status") if a else "missing",
         "candidate_status":b.get("status") if b else "missing",
         "eligible_for_official_score":False,"notes":[]}
    if a:
        row["reference"],ea=single_metric(a)
        if ea is None:
            row["reference_min_s"],row["reference_max_s"]=min(a["times_s"]),max(a["times_s"])
        row["reference_peak_rss"] = a.get("peak_rss")
    if b:
        row["candidate"],eb=single_metric(b)
        if eb is None:
            row["candidate_min_s"],row["candidate_max_s"]=min(b["times_s"]),max(b["times_s"])
        row["candidate_peak_rss"] = b.get("peak_rss")
    if not a or not b:
        row["reason"]="missing_case"
    elif identity(a["case"])!=identity(b["case"]):
        row["reason"]="incompatible_case"
    elif c["profile"]=="smoke":
        row["reason"]="smoke_not_performance"
    elif not (type(a.get("requested_native_threads")) is int and a["requested_native_threads"]>0
              and a["requested_native_threads"]==b.get("requested_native_threads")
              and a.get("requested_warmup") is b.get("requested_warmup")
              and a.get("requested_repeats")==b.get("requested_repeats")):
        row["reason"]="incompatible_thread_or_repetition_policy"
    elif ea or eb:
        row["reason"]=ea or eb
    else:
        sa,pa=chemistry_path_signature(a)
        sb,pb=chemistry_path_signature(b)
        if c["category"]=="quantum-chemistry":
            row["reference_chemistry_path"]=sa
            row["candidate_chemistry_path"]=sb
            if c["revision"]<3:
                row["notes"].append("legacy_chemistry_path_unobserved")
        ratio=1000*row["reference"]/row["candidate"]
        if pa or pb or sa!=sb:
            row["reason"]=pa or pb or "incompatible_chemistry_path"
        elif not positive(ratio):
            row["reason"]="invalid_ratio"
        else:
            row["relative_index"]=ratio
            row["reason"]=None
        row["requested_native_threads"]=a["requested_native_threads"]
        if a["requested_repeats"]<3:
            row["notes"].append("fewer_than_three_repetitions")
        if not a["requested_warmup"]:
            row["notes"].append("no_warmup")
        for label,x in (("reference",a),("candidate",b)):
            pools=x.get("native_threadpools")
            if not isinstance(pools,list) or not pools:
                row["notes"].append(label+"_native_pools_unobserved")
            elif any(not isinstance(p,dict) or p.get("num_threads")!=x["requested_native_threads"] for p in pools):
                row["notes"].append(label+"_native_pool_count_differs")
    return row


def aggregates(rows,ia,ib):
    # Declare completeness against the installed registry, not just intersection.
    expected={}
    for c in cases():
        if c.profile in ("quick","standard","extended"):
            expected.setdefault((c.profile,c.category),[]).append(c.metadata())
    summaries=[]
    def group(profile,label,items):
        matched=[]
        for c in items:
            key=(c["id"],profile)
            a,b=ia.get(key),ib.get(key)
            row=next((r for r in rows if (r["id"],r["profile"])==key),None)
            if (row and row["relative_index"] is not None and a and b
                and identity(a["case"])==identity(c) and identity(b["case"])==identity(c)):
                matched.append(row)
        value=None
        if len(matched)==len(items) and items:
            policies={(ia[(r["id"],profile)]["requested_native_threads"],
                       ia[(r["id"],profile)]["requested_repeats"],
                       ia[(r["id"],profile)]["requested_warmup"]) for r in matched}
            if len(policies)==1:
                value=math.exp(sum(math.log(r["relative_index"]) for r in matched)/len(items))
        summaries.append({"profile":profile,"group":label,"matched":len(matched),
                          "expected":len(items),"relative_index":value,"scored":False,
                          "required_cases":sorted(c["id"] for c in items)})
    profiles={p for _,p in set(ia)|set(ib)}-{"smoke"}
    for profile in sorted(profiles):
        groups={k[1]:v for k,v in expected.items() if k[0]==profile}
        for category,items in sorted(groups.items()):
            group(profile,category,items)
        core=[c for category,items in groups.items() if category!="quantum-chemistry" for c in items]
        all_cases=[c for items in groups.values() for c in items]
        if core:
            group(profile,"overall-core",core)
        if all_cases and len(all_cases)>len(core):
            group(profile,"overall-with-chemistry",all_cases)
    return summaries


def parallel_identity(obj):
    require(validate_header(obj)=="parallel","expected parallel results")
    for key in ("id","revision","mode","variant_scheme","target_jobs","target_active_s",
                "threads_per_job","timeout_s","timed_scope"):
        require(key in obj,"incomplete parallel identity")
    require((obj["id"],obj["mode"]) in (("PS01","sweep"),("PS02","sweep"),("EN01","endurance"),("EN02","endurance")),"unknown parallel mode")
    require(obj["threads_per_job"]==1 and positive(obj["timeout_s"]),"invalid parallel policy")
    require(positive(obj["target_jobs"] if obj["mode"]=="sweep" else obj["target_active_s"]),
            "invalid parallel target")
    return (identity(obj.get("case")),)+(tuple(obj[k] for k in (
        "id","revision","mode","variant_scheme","target_jobs","target_active_s",
        "threads_per_job","timeout_s","timed_scope")))


def index_configs(obj):
    parallel_identity(obj)
    require(isinstance(obj.get("configurations"),list),"missing parallel configurations")
    out={}
    for row in obj["configurations"]:
        require(isinstance(row,dict),"invalid parallel configuration")
        key=row.get("requested_workers")
        require(isinstance(key,str) and (key=="auto" or (key.isdecimal() and int(key)>0)),
                "invalid worker option")
        require(key not in out,"duplicate worker option")
        out[key]=row
    return out


def parallel_metric(obj,row):
    seg=row.get("segments")
    n=row.get("valid_jobs")
    elapsed=row.get("elapsed_s")
    if (row.get("complete") is not True or row.get("uninterrupted_uncapped_valid") is not True
        or type(n) is not int or n<=0 or row.get("attempted_jobs")!=n
        or row.get("counts")!={"passed":n}
        or not positive(elapsed) or not isinstance(seg,list) or len(seg)!=1):
        return None,None,"incomplete_failed_capped_or_resumed"
    s=seg[0]
    if not isinstance(s,dict) or not isinstance(s.get("admission"),dict):
        return None,None,"invalid_admission_or_segment"
    admit=s["admission"]
    workers=admit.get("workers")
    if (s.get("state")!="completed" or admit.get("capped") is not False
        or admit.get("requested_workers")!=row["requested_workers"]
        or type(workers) is not int or workers<1
        or workers!=admit.get("resolved_requested_workers")
        or (row["requested_workers"]!="auto" and workers!=int(row["requested_workers"]))
        or not positive(s.get("elapsed_s")) or not math.isclose(elapsed,s["elapsed_s"],rel_tol=1e-12)):
        return None,None,"invalid_admission_or_segment"
    if obj["id"] in ("PS02","EN02"):
        startup=admit.get("warm_pool_startup")
        records=startup.get("workers") if isinstance(startup,dict) else None
        if (not isinstance(records,list) or len(records)!=workers
            or not positive(startup.get("pool_startup_wall_s"))
            or not all(isinstance(w,dict) and positive(w.get("startup_wall_s"))
                       and isinstance(w.get("warmup"),dict)
                       and w["warmup"].get("status")=="passed"
                       and isinstance(w["warmup"].get("checks"),list)
                       and len(w["warmup"]["checks"])==1
                       and isinstance(w["warmup"]["checks"][0],dict)
                       and w["warmup"]["checks"][0].get("passed") is True for w in records)):
            return None,workers,"invalid_warm_pool_startup"
    if (obj["mode"]=="sweep" and n!=obj["target_jobs"]) or (
        obj["mode"]=="endurance" and elapsed<obj["target_active_s"]):
        return None,workers,"target_not_reached"
    rate=n/elapsed
    if not positive(row.get("valid_jobs_per_s")) or not math.isclose(rate,row["valid_jobs_per_s"],rel_tol=1e-12):
        return None,workers,"throughput_mismatch"
    return rate,workers,None


def compare_parallel(a,b):
    ia,ib=index_configs(a),index_configs(b)
    compatible=parallel_identity(a)==parallel_identity(b)
    rows=[]
    for key in sorted(set(ia)|set(ib),key=lambda x:(x=="auto",0 if x=="auto" else int(x))):
        x,y=ia.get(key),ib.get(key)
        r,wr,er=parallel_metric(a,x) if x else (None,None,"missing_configuration")
        c,wc,ec=parallel_metric(b,y) if y else (None,None,"missing_configuration")
        reason=("incompatible_parallel_workload" if not compatible else
                "smoke_not_performance" if a["case"]["profile"]=="smoke" else er or ec)
        index=1000*c/r if reason is None else None
        if index is not None and not positive(index):
            index,reason=None,"invalid_ratio"
        rows.append({"id":a["id"],"category":"parallel","profile":a["case"]["profile"],
                     "workers":key,"reference_workers":wr,"candidate_workers":wc,
                     "metric":"validated_jobs_per_s","reference":r,"candidate":c,
                     "relative_index":index,"reason":reason,"eligible_for_official_score":False,
                     "notes":["auto_machine_capacity_not_equal_worker_comparison"] if key=="auto" else []})
    # Scaling is within one machine only; never use the other machine's baseline.
    if compatible and a["mode"]=="sweep" and a["case"]["profile"]!="smoke":
        for label,obj,indexed in (("reference",a,ia),("candidate",b,ib)):
            baseline=indexed.get("1")
            base,_,error=parallel_metric(obj,baseline) if baseline else (None,None,"missing")
            if error is not None:
                continue
            for row in rows:
                source=indexed.get(row["workers"])
                rate,workers,err=parallel_metric(obj,source) if source else (None,None,"missing")
                if err is None:
                    row[label+"_speedup"]=rate/base
                    row[label+"_parallel_efficiency"]=rate/base/workers
    return rows


def compare(a,b,reference_sha=None,candidate_sha=None):
    ka,kb=validate_header(a),validate_header(b)
    require(ka==kb and ka in ("single","parallel"),"compare two results of the same workload family")
    if ka=="single":
        ia,ib=index_cases(a),index_cases(b)
        rows=[single_row(ia.get(k),ib.get(k)) for k in sorted(set(ia)|set(ib))]
        groups=aggregates(rows,ia,ib)
    else:
        rows=compare_parallel(a,b)
        groups=[]
    ea,eb=a["environment"],b["environment"]
    differences=[key for key in ("python","packages","architecture","system","wsl","git")
                 if ea.get(key)!=eb.get(key)]
    return {"schema_version":1,"kind":"comparison","source_kind":ka,"scored":False,
            "reference_sha256":reference_sha,"candidate_sha256":candidate_sha,
            "reference_environment":ea,"candidate_environment":eb,
            "environment_differences":differences,"rows":rows,"aggregates":groups,
            "warnings":["Calibration indices only; reference = 1000; not official scores.",
                        "Library builds and environment may differ; this is system performance, not isolated CPU performance.",
                        "Self-reported results are not independently authenticated."]}
