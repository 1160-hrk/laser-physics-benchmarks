"""Versioned calibration contract and conservative pre-release audit.

This is a review aid, not a signature verifier or official score issuer.
"""
import hashlib
import json
import re

from .registry import cases,get_case
from .comparison import (identity,index_cases,index_configs,parallel_metric,
                         positive,single_metric,validate_header)
from .parallel import PROFILE_JOBS

POLICY_VERSION=1
PACKAGE_PINS={"numpy":"2.2.6","scipy":"1.15.3","threadpoolctl":"3.6.0","psutil":"7.0.0"}
RELEASE_BLOCKERS=("full_size_scientific_validation_and_calibration",
                  "reviewed_frozen_reference_snapshot",
                  "lock_and_measurement_provenance_review",
                  "explicit_maintainer_release_approval")


def catalog():
    records=sorted((c.metadata() for c in cases()),key=lambda x:(x["profile"],x["id"]))
    contract={"catalog_version":1,"review_policy_version":POLICY_VERSION,
              "cases":records,"parallel_protocols":{
                  "PS01":{"mode":"sweep","timed_scope":"cold-job-batch-wall-v1","cases":["QD01"]},
                  "PS02":{"mode":"sweep","timed_scope":"warm-job-batch-wall-v1","cases":["QD01","QD02"]},
                  "EN01":{"mode":"endurance","timed_scope":"cold-job-batch-wall-v1"},
                  "EN02":{"mode":"endurance","timed_scope":"warm-job-batch-wall-v1","cases":["QD01","QD02"]}},
              "official_scoring_enabled":False}
    digest=hashlib.sha256(json.dumps(contract,sort_keys=True,separators=(",",":"),
                                    allow_nan=False).encode()).hexdigest()
    return {**contract,"catalog_sha256":digest}


def environment_review(env):
    reasons=[]
    notes=[]
    git=env.get("git")
    if not isinstance(git,dict) or not isinstance(git.get("commit"),str) or not re.fullmatch(
            r"[0-9a-f]{40}",git["commit"]):
        reasons.append("missing_commit")
    if not isinstance(git,dict) or git.get("dirty") is not False:
        reasons.append("checkout_not_confirmed_clean")
    if not isinstance(env.get("python"),str) or not re.fullmatch(r"3\.12\.\d+",env["python"]):
        reasons.append("python_minor_not_supported")
    packages=env.get("packages")
    if not isinstance(packages,dict) or any(packages.get(k)!=v for k,v in PACKAGE_PINS.items()):
        reasons.append("core_dependency_versions_mismatch")
    for key in ("system","architecture","cpu_model"):
        if not isinstance(env.get(key),str) or not env[key]:
            reasons.append("missing_"+key)
    if type(env.get("logical_cpus")) is not int or env["logical_cpus"]<1:
        reasons.append("missing_logical_cpus")
    if type(env.get("ram_bytes")) is not int or env["ram_bytes"]<=0:
        reasons.append("missing_ram_bytes")
    if type(env.get("wsl")) is not bool:
        reasons.append("missing_wsl_flag")
    notes.extend(["environment_is_self_reported","lock_digest_and_power_conditions_require_separate_review"])
    return reasons,notes


def review_row(label,reasons,notes=()):
    return {"id":label,"record_passes_review_checks":not reasons,
            "reasons":list(reasons),"notes":list(notes),"official_eligible":False}


def review_single(obj,profile):
    if profile not in ("quick","standard","extended"):
        raise ValueError("single-job audit requires quick, standard or extended")
    index=index_cases(obj)
    rows=[]
    expected=sorted((c for c in cases() if c.profile==profile and
                     c.category not in ("quantum-chemistry","infrastructure")),key=lambda c:c.id)
    for case in expected:
        reasons=[]
        notes=[]
        row=index.get((case.id,profile))
        if row is None:
            rows.append(review_row(case.id,["missing_case"]))
            continue
        if identity(row["case"])!=identity(case.metadata()):
            reasons.append("not_current_catalog_identity")
        _,error=single_metric(row)
        if error:
            reasons.append(error)
        if type(row.get("requested_native_threads")) is not int or row["requested_native_threads"]!=1:
            reasons.append("not_serial_thread_policy")
        if row.get("requested_warmup") is not True:
            reasons.append("warmup_required")
        reps=row.get("requested_repeats")
        if type(reps) is not int or reps<(1 if profile=="extended" else 3):
            reasons.append("insufficient_repetitions")
        pools=row.get("native_threadpools")
        if not isinstance(pools,list) or not pools:
            notes.append("native_pools_unobserved_manual_review")
        elif any(not isinstance(p,dict) or type(p.get("num_threads")) is not int
                 or p["num_threads"]!=1 for p in pools):
            reasons.append("observed_native_pool_count_mismatch")
        rows.append(review_row(case.id,reasons,notes))
    excluded=[{"id":i,"profile":p,"reason":"chemistry_pending_path_and_reference_review"
               if r["case"]["category"]=="quantum-chemistry" else "outside_selected_core_profile"}
              for (i,p),r in sorted(index.items()) if (i,p) not in {(c.id,profile) for c in expected}]
    # A complete core audit also requires a common measurement policy.
    policies={(index[(c.id,profile)].get("requested_repeats")) for c in expected
              if (c.id,profile) in index and type(index[(c.id,profile)].get("requested_repeats")) is int}
    return rows,excluded,["mixed_repetition_policy"] if len(policies)>1 else []


def review_parallel(obj):
    indexed=index_configs(obj)
    current=catalog()["parallel_protocols"].get(obj["id"])
    reasons=[]
    c=obj["case"]
    try:
        base=get_case(c["id"],c["profile"])
        if identity(c)!=identity(base.metadata()):
            reasons.append("not_current_catalog_identity")
    except ValueError:
        reasons.append("not_current_catalog_identity")
    if c["category"] in ("quantum-chemistry","infrastructure"):
        reasons.append("outside_reviewed_core_workloads")
    if c["profile"] not in PROFILE_JOBS or c["profile"]=="smoke":
        reasons.append("unsupported_performance_profile")
    if (current is None or obj["revision"]!=1 or obj["mode"]!=current["mode"]
        or obj["timed_scope"]!=current["timed_scope"]
        or c["id"] not in current.get("cases",[c["id"]])):
        reasons.append("not_current_parallel_protocol")
    if obj["mode"]=="sweep":
        scheme="qd02-relative-bandwidth-duration-v1" if c["id"]=="QD02" else "qd01-bandwidth-duration-v1"
        if (type(obj["target_jobs"]) is not int or obj["target_jobs"]!=PROFILE_JOBS.get(c["profile"])
            or obj["variant_scheme"]!=scheme or obj["target_active_s"] is not None):
            reasons.append("not_full_fixed_sweep")
        required={"1","2","4","8","auto"}
    else:
        if obj["variant_scheme"] is not None or obj["target_jobs"] is not None:
            reasons.append("invalid_endurance_identity")
        # Endurance budgets are purpose-specific; report them, do not invent a release minimum.
        required=set(indexed)
        if len(required)!=1:
            reasons.append("one_endurance_configuration_required")
    options=obj.get("worker_options")
    if (not isinstance(options,list) or any(not isinstance(x,str) for x in options)
        or len(options)!=len(set(options)) or set(options)!=set(indexed)):
        reasons.append("worker_options_mismatch")
    rows=[]
    for key in sorted(required|set(indexed),key=lambda x:(x=="auto",0 if x=="auto" else int(x))):
        errors=[]
        if key not in indexed:
            errors.append("missing_configuration")
        else:
            _,_,error=parallel_metric(obj,indexed[key])
            if error:
                errors.append(error)
        rows.append(review_row(key,errors,["raw_job_journal_requires_separate_review"]))
    return rows,[],reasons


def audit(obj,source_sha256=None,profile=None):
    kind=validate_header(obj)
    if kind not in ("single","parallel"):
        raise ValueError("audit requires a raw single or parallel result")
    environment_reasons,notes=environment_review(obj["environment"])
    if kind=="single":
        rows,excluded,reasons=review_single(obj,profile)
    else:
        if profile is not None and profile!=obj["case"]["profile"]:
            raise ValueError("selected profile differs from parallel result")
        rows,excluded,reasons=review_parallel(obj)
    passed=bool(rows) and not environment_reasons and not reasons and all(
        r["record_passes_review_checks"] for r in rows)
    blockers=list(RELEASE_BLOCKERS)
    blockers.append("chemistry_path_and_external_reference_review")
    return {"schema_version":1,"kind":"release-review","policy_version":POLICY_VERSION,
            "catalog_sha256":catalog()["catalog_sha256"],"source_sha256":source_sha256,
            "source_kind":kind,"profile":profile if kind=="single" else obj["case"]["profile"],
            "scope":"core-serial" if kind=="single" else "parallel",
            "environment_reasons":environment_reasons,"notes":notes,"policy_reasons":reasons,
            "rows":rows,"excluded":excluded,"passes_recorded_review_checks":passed,
            "release_blockers":blockers,"official_eligible":False,"scored":False}
