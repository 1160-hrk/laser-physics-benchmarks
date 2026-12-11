"""Independent replay of the short participant pilot, not official scoring."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from statistics import median
from zipfile import ZipFile, ZIP_DEFLATED

from .adaptive_validation import (read_archive, parse_json, checked_limit, safe_value,
    MAX_ARCHIVE, MAX_MEMBER, MAX_MEMBERS, MAX_EXPANDED, MAX_CPUS, COMMIT, HASH)
from .comparison import require, index_configs, identity, positive
from .memory_capacity import PROFILES, bandwidth_metric
from .parallel import WORKER_HEADROOM
from .participant_pilot import (PROTOCOL, CORE, NATIVE, BUDGET, CORE_SLOT, NATIVE_SLOT,
    PROCESS_SLOT, MEMORY_SLOT, SCREEN_ACTIVE, CONFIRM_ACTIVE, REPEATS, grid, choose,
    CORE_REPEATS, NATIVE_REPEATS, timed_metric, finalists_for, plan,
    BLAS_CASES, native_cap, native_grid)
from .process_evidence import metric as process_metric, PROCESS_PROTOCOL
from .registry import get_case
from .release_review import environment_review

CORE_NAMES=tuple(f"core-{i}-{p}" for i,p in CORE)
SEARCH_NAMES=tuple(f"native-{i}-{p}" for i,p in NATIVE)+("process-QD02-quick","memory-standard")
NAME=re.compile(r"manifest\.json|(?:"+"|".join(map(re.escape,CORE_NAMES))+
    r")/(?:raw|retry)\.json|(?:"+"|".join(map(re.escape,SEARCH_NAMES))+
    r")/(?:screen-[1-9][0-9]{0,3}-1|confirm-[1-9][0-9]{0,3}-[123])\.json")
KIND="participant-metric-projection"


def expected_plan():
    return plan()


def bounded_file(path,root):
    require(not path.is_symlink() and path.resolve().is_relative_to(root.resolve()),
            "unsafe evidence path")
    with path.open("rb") as f:
        raw=f.read(MAX_MEMBER+1)
    require(0<len(raw)<=MAX_MEMBER,"evidence member limit")
    return raw


def pack(root,output):
    root,output=Path(root),Path(output)
    require(not output.exists(),"output already exists")
    manifest=parse_json(bounded_file(root/"participant-pilot.json",root))
    require(manifest.get("protocol")==PROTOCOL and manifest.get("state") in ("complete","partial"),
            "not a finalized participant pilot")
    data={}
    total=0
    for folder in CORE_NAMES+SEARCH_NAMES:
        directory=root/folder
        if not directory.exists():
            continue
        require(directory.is_dir() and not directory.is_symlink(),"unsafe evidence directory")
        for path in sorted(directory.glob("*.json")):
            name=folder+"/"+path.name
            require(NAME.fullmatch(name),"unexpected evidence filename")
            data[name]=bounded_file(path,root)
            total+=len(data[name])
            require(len(data)<MAX_MEMBERS and total<=MAX_EXPANDED,"evidence archive limit")
    manifest["files"]={k:sha256(v).hexdigest() for k,v in data.items()}
    data["manifest.json"]=json.dumps(manifest,allow_nan=False,separators=(",",":")).encode()
    buffer=BytesIO()
    with ZipFile(buffer,"w",ZIP_DEFLATED) as out:
        for name,raw in sorted(data.items()):
            out.writestr(name,raw)
    raw=buffer.getvalue()
    read_archive(raw,name_pattern=NAME)
    with output.open("xb") as f:
        f.write(raw)


def replay(points,trial,higher,*,extra=True):
    screening=[]
    valid={}
    for n in points:
        v=safe_value(trial(n,"screen",1))
        screening.append({"parallelism":n,"value":v})
        if v is not None:
            valid[n]=v
    finalists=finalists_for(valid,higher,extra=extra)
    confirmed=[]
    for n in finalists:
        samples=[safe_value(trial(n,"confirm",i)) for i in range(1,REPEATS+1)]
        if all(v is not None for v in samples):
            confirmed.append({"parallelism":n,"samples":samples,"value":median(samples)})
    complete=bool(points) and len(valid)==len(points) and bool(finalists) and len(confirmed)==len(finalists)
    choice=choose(confirmed,higher)
    return {"search_complete":complete,"grid":points,"screening":screening,
            "finalists":finalists,"confirmations":confirmed,"choice":choice,
            "value":choice["fastest"]["value"] if complete else None,
            "parallelism":choice["fastest"]["parallelism"] if complete else None,
            "recommended_parallelism":choice["recommended"]["parallelism"] if complete else None}


def inspect(raw,*,approved_commit,approved_lock):
    require(isinstance(approved_commit,str) and COMMIT.fullmatch(approved_commit)
            and isinstance(approved_lock,str) and HASH.fullmatch(approved_lock),"reviewed commit and lock required")
    m,files=read_archive(raw,name_pattern=NAME)
    require(m.get("kind")=="participant-pilot-calibration" and m.get("protocol")==PROTOCOL
            and m.get("scored") is False and m.get("state") in ("complete","partial"),"wrong pilot protocol")
    env=m["environment"]
    require(isinstance(env,dict) and m.get("environment_after")==env
            and m.get("environment_unchanged") is True and not environment_review(env)[0],
            "unsupported or changed environment")
    require(env["git"]["commit"]==approved_commit and m.get("lock_sha256")==approved_lock,
            "pilot provenance mismatch")
    ceiling=checked_limit(env["logical_cpus"],MAX_CPUS)
    limit=checked_limit(m["cpu_limit"],ceiling)
    require(m["cpu_scope"]["search_cpu_limit"]==limit,"CPU scope mismatch")
    physical=env.get("physical_cpus")
    require(physical is None or type(physical) is int and 1<=physical<=ceiling,"physical CPU count")
    require(m["plan"]==expected_plan() and m["expected"]==len(CORE)+len(NATIVE)+2
            and m["target_wall_s"]==BUDGET and positive(m.get("wall_s")),"pilot plan mismatch")
    metrics={}
    def metric(name,unit,higher,action):
        row={}
        try:
            row=action()
        except (KeyError,IndexError,TypeError,ValueError,AttributeError,OverflowError):
            pass
        value=safe_value(row.get("value"))
        metrics[name]={**row,"value":value,"unit":unit,"direction":"higher" if higher else "lower",
                       "state":"valid" if value is not None else "unavailable"}
    def get(folder,n,phase,i):
        return files[f"{folder}/{phase}-{n}-{i}.json"]
    def guarded(fn):
        def trial(*args):
            try:
                return fn(*args)
            except (KeyError,IndexError,TypeError,ValueError,AttributeError,OverflowError):
                return None
        return trial
    def timeout(row,cap):
        return type(row.get("timeout_s")) is int and 1<=row["timeout_s"]<=cap
    def core(ident,profile):
        case=get_case(ident,profile)
        prefix=f"core-{ident}-{profile}"
        row=files[prefix+"/raw.json"]
        first=(ident,profile)==CORE[0]
        require(timeout(row,15 if first else CORE_SLOT),"core timeout")
        if prefix+"/retry.json" in files:
            require(first and row.get("status")=="timeout","unexpected retry")
            require(row.get("case")==case.metadata() and row.get("requested_repeats")==CORE_REPEATS
                    and row.get("requested_native_threads")==1 and row.get("requested_warmup") is True,
                    "retry predecessor contract")
            previous=row
            row=files[prefix+"/retry.json"]
            require(timeout(row,CORE_SLOT) and previous["timeout_s"]+row["timeout_s"]<=CORE_SLOT,"retry budget")
        value,_=timed_metric(case,row,1,CORE_REPEATS)
        return {"value":value,"parallelism":1,"samples":row.get("times_s")}
    for ident,profile in CORE:
        metric(f"core/{ident}-{profile}","s",False,lambda i=ident,p=profile:core(i,p))
    def native(ident,profile):
        case=get_case(ident,profile)
        def trial(n,phase,i):
            row=get(f"native-{ident}-{profile}",n,phase,i)
            require(timeout(row,20),"native timeout")
            value,_=timed_metric(case,row,n,NATIVE_REPEATS,native=True)
            return value
        cap=limit
        if ident in BLAS_CASES:
            probe=get(f"native-{ident}-{profile}",limit,"screen",1)
            require(timeout(probe,20),"native capacity trial timeout")
            cap=native_cap(case,probe,limit)
        return {**replay(native_grid(limit,physical,cap),guarded(trial),False),
                "native_search_limit":cap}
    for ident,profile in NATIVE:
        metric(f"native/{ident}-{profile}","s",False,lambda i=ident,p=profile:native(i,p))
    def process():
        case=get_case("QD02","quick")
        admission=m["metrics"]["process/QD02-quick"]["initial_admission"]
        avail=admission["available_bytes"]
        per=case.estimated_bytes+WORKER_HEADROOM
        require(type(avail) is int and avail>0 and admission["cpu_limit"]==limit
                and admission["estimated_bytes_per_worker"]==per
                and admission["memory_budget_bytes"]==avail//2
                and admission["workers"]==min(limit,avail//2//per),"initial memory admission")
        def trial(n,phase,i):
            row=get("process-QD02-quick",n,phase,i)
            target=SCREEN_ACTIVE if phase=="screen" else CONFIRM_ACTIVE
            require(row["id"]=="EN02" and row["revision"]==1 and row["mode"]=="endurance"
                    and row["environment"]==env and row["variant_scheme"] is None
                    and row["target_jobs"] is None and row["target_active_s"]==target
                    and row["timed_scope"]=="warm-job-batch-wall-v1" and row["worker_options"]==[str(n)]
                    and row["process_evidence_protocol"]==PROCESS_PROTOCOL and timeout(row,20)
                    and identity(row["case"])==identity(case.metadata()),"process trial contract")
            configs=index_configs(row)
            require(set(configs)=={str(n)},"process configuration")
            config=configs[str(n)]
            v,actual,_=process_metric(row,config)
            if v is not None:
                require(config["segments"][0]["admission"]["cpu_limit"]==limit,"process CPU scope")
            return v if actual==n else None
        return replay(grid(admission["workers"],physical),guarded(trial),True,extra=False)
    metric("process/QD02-quick","jobs/s",True,process)
    def memory():
        n,it=PROFILES["standard"]
        def trial(k,phase,i):
            row=get("memory-standard",k,phase,i)
            estimated=24*n+k*8*1024**2
            avail=row["available_bytes"]
            require(timeout(row,15) and row["array_bytes"]==24*n
                    and row["estimated_bytes"]==estimated and type(avail) is int and avail>0
                    and row["memory_budget_bytes"]==avail//2 and estimated<=avail//2,
                    "memory admission")
            return bandwidth_metric(row,n,it,k)
        return replay(grid(limit,physical),guarded(trial),True)
    metric("memory/standard","bytes/s",True,memory)
    return {"kind":KIND,"revision":1,"protocol":PROTOCOL,"scored":False,
            "commit":approved_commit,"lock_sha256":approved_lock,
            "archive_sha256":sha256(raw).hexdigest(),"cpu_scope":m["cpu_scope"],
            "machine":{k:env.get(k) for k in ("system","architecture","cpu_model","logical_cpus",
                                           "physical_cpus","ram_bytes","wsl")},
            "reported_wall_s":m["wall_s"],"expected":len(metrics),
            "valid":sum(r["state"]=="valid" for r in metrics.values()),"metrics":metrics}
