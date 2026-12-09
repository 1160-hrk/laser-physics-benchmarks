"""Offline, provisional leaderboard from explicitly selected Standard bundles.

No server, automatic submission, official scores or claims of authenticated timing.
"""
from hashlib import sha256
from html import escape
import json
import math
from pathlib import Path
import re
import zlib
from zipfile import ZipFile, BadZipFile, ZIP_STORED, ZIP_DEFLATED

from .collection import ALIAS
from .comparison import (parse_result, index_cases, index_configs, identity,
                         single_metric, parallel_metric, require)
from .registry import cases, get_case
from .release_review import environment_review, review_single

MAX_ZIP=8*1024*1024
MAX_MEMBER=4*1024*1024
MAX_EXPANDED=16*1024*1024
MAX_ENTRIES=100
FILES={"core.json","native.json","chemistry.json","parallel.json","guidance.json"}
REQUIRED={"core.json","parallel.json","guidance.json"}
HASH=re.compile(r"[0-9a-f]{64}")
CPU=re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()+@,\-]{0,127}")
ARCHES={"arm64","aarch64","x86_64","AMD64","x86","i386"}
LABELS={"numerical-kernels":"Numerical kernels","quantum-dynamics":"Quantum dynamics",
        "nonlinear-optics":"Nonlinear pulse propagation","parametric-optics":"Frequency conversion and gain",
        "laser-dynamics":"Laser dynamics"}


def read_bundle(path):
    """Read only named files in memory; never extract archive paths."""
    with Path(path).open("rb") as f:
        raw=f.read(MAX_ZIP+1)
    return read_bundle_bytes(raw)


def read_bundle_bytes(raw):
    from io import BytesIO
    require(isinstance(raw,bytes) and len(raw)<=MAX_ZIP,"bundle exceeds compressed size limit")
    digest=sha256(raw).hexdigest()
    with ZipFile(BytesIO(raw)) as archive:
        infos=archive.infolist()
        names=[i.filename for i in infos]
        require(len(names)==len(set(names)) and set(names)<=(FILES|{"manifest.json"})
                and ({"manifest.json"}|REQUIRED)<=set(names),"unexpected, duplicate or missing bundle members")
        require(all(not i.is_dir() and not i.flag_bits&1 and
                    i.compress_type in (ZIP_STORED,ZIP_DEFLATED) and
                    0<i.file_size<=MAX_MEMBER for i in infos)
                and sum(i.file_size for i in infos)<=MAX_EXPANDED,"unsupported or oversized ZIP member")
        data={}
        for i in infos:
            with archive.open(i) as f:
                data[i.filename]=f.read(MAX_MEMBER+1)
            require(len(data[i.filename])==i.file_size,"member size mismatch")
    manifest,_=parse_result(data.pop("manifest.json"))
    files=manifest.get("files")
    require(isinstance(files,dict) and set(files)==set(data),"manifest file list mismatch")
    objects={}
    for name,value in data.items():
        obj,h= parse_result(value)
        require(files[name]==h,"manifest file digest mismatch")
        objects[name]=obj
    return manifest,objects,digest


def checked_alias(alias):
    require(isinstance(alias,str) and ALIAS.fullmatch(alias) and alias.strip()==alias,
            "use a nonpersonal ASCII machine alias (1-64 characters)")
    return alias


def safe_machine(env):
    require(env["system"] in ("Windows","Darwin","Linux") and env["architecture"] in ARCHES,
            "unsupported system or architecture")
    require(CPU.fullmatch(env["cpu_model"]) is not None,"unsupported CPU model text")
    n=env["logical_cpus"]
    p=env.get("physical_cpus")
    require(1<=n<=1024 and (p is None or type(p) is int and 1<=p<=n)
            and 0<env["ram_bytes"]<=2**60,"invalid machine resource metadata")
    return {k:env.get(k) for k in ("system","architecture","cpu_model","logical_cpus",
                                   "physical_cpus","ram_bytes","wsl")}


def inspect_bundle(path,alias):
    with Path(path).open("rb") as f:
        raw=f.read(MAX_ZIP+1)
    return inspect_bundle_bytes(raw,alias)


def inspect_bundle_bytes(raw,alias):
    alias=checked_alias(alias)
    m,objects,digest=read_bundle_bytes(raw)
    require(m.get("kind")=="benchmark-suite" and type(m.get("suite_revision")) is int
            and m["suite_revision"]==1 and m.get("profile")=="standard"
            and m.get("state") in ("completed","completed_with_issues")
            and m.get("scored") is False,"not a completed Standard suite revision 1")
    env=m["environment"]
    errors,_=environment_review(env)
    require(not errors,"unsupported or incomplete environment: "+", ".join(errors))
    require(env==m.get("environment_after"),"environment changed during suite")
    machine=safe_machine(env)
    lock=m.get("lock_sha256")
    require(isinstance(lock,str) and HASH.fullmatch(lock),"missing lock digest")
    core=objects["core.json"]
    require(core["environment"]==env,"core environment differs from manifest")
    expected={(c.id,c.profile):c for c in cases() if c.profile=="standard"
              and c.category not in ("quantum-chemistry","infrastructure")}
    indexed=index_cases(core)
    require(set(indexed)==set(expected),"incomplete or unexpected core coverage")
    review,_,reasons=review_single(core,"standard")
    require(not reasons and all(r["record_passes_review_checks"] for r in review),
            "core review failed")
    metrics={}
    unknown=[]
    for key,row in indexed.items():
        require(row["requested_repeats"]==3,"Standard requires exactly three timed repetitions")
        value,error=single_metric(row)
        require(error is None and 1e-9<=value<=1e7,"core time out of bounds")
        metrics[key[0]]={"category":expected[key].category,"median_s":value}
        if not row.get("native_threadpools"):
            unknown.append(key[0])
    conditions=m.get("conditions_self_reported",{})
    require(isinstance(conditions,dict) and conditions.get("ac") in ("yes","no","unknown")
            and conditions.get("power_mode") in ("normal","performance","power-saving","unknown"),
            "invalid self-reported conditions")
    # This is a separate capacity metric, not part of the core index.
    par=objects["parallel.json"]
    require(par["environment"]==env,"parallel environment differs from manifest")
    require(par.get("id")=="PS02" and par.get("revision")==1 and par.get("mode")=="sweep"
            and par.get("timed_scope")=="warm-job-batch-wall-v1"
            and par.get("threads_per_job")==1 and par.get("target_jobs")==32
            and par.get("target_active_s") is None
            and par.get("variant_scheme")=="qd02-relative-bandwidth-duration-v1"
            and par.get("timeout_s")==1800
            and identity(par["case"])==identity(get_case("QD02","quick").metadata()),
            "incompatible short sweep identity")
    configs=index_configs(par)
    options=par.get("worker_options")
    require(isinstance(options,list) and len(options)==len(configs)
            and set(options)==set(configs) and "1" in configs,
            "parallel configuration list mismatch")
    auto=None
    auto_reason="auto_not_tested"
    _,_,baseline_error=parallel_metric(par,configs["1"])
    if baseline_error:
        auto_reason="invalid_one_worker_baseline"
    elif "auto" in configs:
        rate,n,error=parallel_metric(par,configs["auto"])
        if not error:
            require(1e-9<=rate<=1e9 and n<=machine["logical_cpus"],"parallel metric out of bounds")
            auto={"jobs_per_s":rate,"workers":n}
            auto_reason=None
        else:
            auto_reason=error
    return {"alias":alias,"bundle_sha256":digest,"commit":env["git"]["commit"],
            "lock_sha256":lock,"machine":machine,
            "conditions":{"ac":conditions["ac"],"power_mode":conditions["power_mode"]},
            "core":metrics,"native_pools_unobserved":sorted(unknown),
            "auto":auto,"auto_unavailable_reason":auto_reason}


def geometric(values):
    return math.exp(math.fsum(math.log(x) for x in values)/len(values))


def read_series(path,expected_sha256):
    """Administrator-controlled compatibility policy, never read from submissions."""
    require(isinstance(expected_sha256,str) and HASH.fullmatch(expected_sha256),
            "pin the full series policy SHA-256")
    with Path(path).open("rb") as stream:
        raw=stream.read(65537)
    require(len(raw)<=65536,"series policy exceeds size limit")
    policy,digest=parse_result(raw)
    require(digest==expected_sha256,"series policy digest mismatch")
    require(set(policy)=={"schema_version","kind","series_id","reference_bundle_sha256",
                          "lock_sha256","approved_commits"} and
            policy.get("kind")=="leaderboard-series","invalid series policy fields")
    require(type(policy["schema_version"]) is int,"invalid series schema version")
    require(isinstance(policy["series_id"],str) and
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}",policy["series_id"]),
            "invalid series identifier")
    for name in ("reference_bundle_sha256","lock_sha256"):
        require(isinstance(policy[name],str) and HASH.fullmatch(policy[name]),
                "invalid series digest")
    commits=policy["approved_commits"]
    require(isinstance(commits,list) and 1<=len(commits)<=256 and
            all(isinstance(c,str) and re.fullmatch(r"[0-9a-f]{40}",c) for c in commits)
            and len(set(commits))==len(commits),"invalid approved commits")
    return policy,digest


def score(reference,candidate,approved_commits=None):
    compatible=(reference["commit"]==candidate["commit"] if approved_commits is None
                else reference["commit"] in approved_commits and candidate["commit"] in approved_commits)
    require(compatible and reference["lock_sha256"]==candidate["lock_sha256"],
            "unapproved benchmark commit or different dependency lock")
    ratios={i:1000*reference["core"][i]["median_s"]/v["median_s"]
            for i,v in candidate["core"].items()}
    categories={}
    for i,v in candidate["core"].items():
        categories.setdefault(v["category"],[]).append(ratios[i])
    auto=(1000*candidate["auto"]["jobs_per_s"]/reference["auto"]["jobs_per_s"]
          if candidate["auto"] and reference["auto"] else None)
    return {**candidate,"core_index":geometric(list(ratios.values())),
            "category_indices":{k:geometric(v) for k,v in sorted(categories.items())},
            "case_indices":ratios,"auto_index":auto}


def build(reference_path,reference_digest,reference_alias,entries,*,series_path=None,series_sha256=None):
    require(isinstance(reference_digest,str) and HASH.fullmatch(reference_digest),
            "pin the full reference bundle SHA-256")
    require(len(entries)<=MAX_ENTRIES,"too many entries")
    ref=inspect_bundle(reference_path,reference_alias)
    require(ref["bundle_sha256"]==reference_digest,"reference digest mismatch")
    require((series_path is None)==(series_sha256 is None),"provide series policy and digest together")
    policy=None
    approved=None
    if series_path is not None:
        policy,_=read_series(series_path,series_sha256)
        require(policy["reference_bundle_sha256"]==reference_digest and
                policy["lock_sha256"]==ref["lock_sha256"],"series reference or lock mismatch")
        approved=set(policy["approved_commits"])
        require(ref["commit"] in approved,"reference commit not approved")
    rows=[score(ref,ref,approved)]
    seen={reference_alias}
    digests={reference_digest}
    excluded=[]
    for alias,path in entries:
        alias=checked_alias(alias)
        require(alias not in seen,"duplicate machine alias")
        seen.add(alias)
        try:
            candidate=inspect_bundle(path,alias)
            require(candidate["bundle_sha256"] not in digests,"duplicate bundle bytes")
            row=score(ref,candidate,approved)
        except (ValueError,KeyError,TypeError,AttributeError,OverflowError,OSError,
                BadZipFile,RecursionError,RuntimeError,EOFError,zlib.error):
            # Avoid publishing arbitrary exception text or local paths.
            excluded.append({"alias":alias,"reason":"bundle_or_compatibility_check_failed"})
            continue
        digests.add(candidate["bundle_sha256"])
        rows.append(row)
    return assemble(ref,rows,excluded,policy,series_sha256)


def assemble(ref,rows,excluded,policy=None,series_sha256=None):
    """Rank validated, scored records (one selected run per alias)."""
    reference_digest=ref["bundle_sha256"]
    reference_alias=ref["alias"]
    approved=set(policy["approved_commits"]) if policy else None
    rows.sort(key=lambda r:(-r["core_index"],r["alias"]))
    for row in rows:
        row["core_rank"]=1+sum(r["core_index"]>row["core_index"] for r in rows)
        row["auto_rank"]=(1+sum(r["auto_index"] is not None and
                                r["auto_index"]>row["auto_index"] for r in rows)
                          if row["auto_index"] is not None else None)
    return {"schema_version":1,"kind":"leaderboard-preview","policy_version":2,
            "official":False,"self_reported":True,"reference_bundle_sha256":reference_digest,
            "reference_alias":reference_alias,"commit":ref["commit"],
            "series_id":policy["series_id"] if policy else None,
            "series_sha256":series_sha256,"approved_commits":sorted(approved) if approved is not None else [ref["commit"]],
            "lock_sha256":ref["lock_sha256"],"entries":rows,"excluded":excluded,
            "limitations":["Preview only; no scientific release approval or authenticated measurements.",
                "Core index: geometric mean of all 16 Standard single-thread time ratios, reference = 1000.",
                "Auto index: uncapped QD02 Quick PS02 jobs/s ratio, separate from core; excludes startup.",
                "Optional chemistry, native-thread probes and endurance do not enter either index.",
                "Power/load conditions are self-reported; approved commits and equal locks do not imply equal OS/library behavior.",
                "One entry per explicit machine alias; exact numerical ties share rank; no statistical tie inference.",
                "Cross-commit compatibility is an explicit administrator review decision, not a proof of identical execution."]}


def render_html(board):
    def e(value):
        return escape(str(value),quote=True)
    def f(value):
        return "—" if value is None else format(value,".1f")
    head=('<!doctype html><html lang="en"><meta charset="utf-8"><title>LaserBench local leaderboard preview</title>'
          '<style>body{font:15px system-ui,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem}'
          'table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccc;padding:.6rem;text-align:left}'
          '.scroll{overflow-x:auto}small{overflow-wrap:anywhere}</style>'
          '<h1>Local leaderboard preview</h1><p>Self-reported, provisional. Reference = 1000; higher is faster.</p>'
          '<p>Reference: '+e(board["reference_alias"])+'<br><small>Bundle SHA-256: '+e(board["reference_bundle_sha256"])
          +'<br>Reference commit: '+e(board["commit"])
          +'<br>Series: '+e(board["series_id"] or "exact commit only")
          +'<br>Series policy SHA-256: '+e(board["series_sha256"] or "not applicable")+'<br>Lock: '+e(board["lock_sha256"])+'</small></p>')
    cats=sorted({k for row in board["entries"] for k in row["category_indices"]})
    head+='<div class="scroll"><table><tr><th>Core rank</th><th>Machine</th><th>Commit</th><th>CPU / RAM</th><th>Core index</th>'
    head+="".join("<th>"+e(LABELS.get(k,k))+"</th>" for k in cats)
    head+='<th>Auto index / rank</th><th>Auto workers</th><th>Conditions</th><th>Native pools unknown</th></tr>'
    for row in board["entries"]:
        m=row["machine"]
        values=[row["core_rank"],row["alias"],row["commit"][:12],m["cpu_model"]+" / "+f(m["ram_bytes"]/2**30)+" GiB",
                f(row["core_index"])]+[f(row["category_indices"].get(k)) for k in cats]
        values += [f(row["auto_index"])+" / "+str(row["auto_rank"] or "—"),
                   row["auto"]["workers"] if row["auto"] else "—",
                   row["conditions"]["ac"]+" / "+row["conditions"]["power_mode"],
                   len(row["native_pools_unobserved"])]
        head+="<tr>"+"".join("<td>"+e(v)+"</td>" for v in values)+"</tr>"
    head+="</table></div><h2>Excluded submissions</h2><ul>"
    head+="".join("<li>"+e(r["alias"])+": "+e(r["reason"])+"</li>" for r in board["excluded"])
    head+="</ul><h2>Scope and limitations</h2><ul>"
    return head+"".join("<li>"+e(x)+"</li>" for x in board["limitations"])+"</ul></html>"


def write_preview(board,output,format):
    output=Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    data=render_html(board) if format=="html" else json.dumps(board,indent=2,allow_nan=False)
    with output.open("x",encoding="utf-8") as f:
        f.write(data+"\n")
