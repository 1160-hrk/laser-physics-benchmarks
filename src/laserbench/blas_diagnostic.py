"""Local unranked BLAS environment comparison on existing native size cases."""
import json
from html import escape
from pathlib import Path
from statistics import median

from . import native_map
from .comparison import positive
from .custom_tuning import custom_case, trial_value
from .runner import run_case, save_json
from .workload_guidance import choose

FAMILIES = ("openblas", "mkl", "accelerate")
MACHINE_FIELDS = ("system", "release", "architecture", "cpu_model", "logical_cpus",
                  "physical_cpus", "ram_bytes", "wsl", "python")
PACKAGE_FIELDS = ("numpy", "scipy", "threadpoolctl", "psutil")


def backend_evidence(raw, expected):
    """Observe loaded BLAS pools and build declarations, not actual call dispatch."""
    if expected not in FAMILIES:
        raise ValueError("unknown BLAS family")
    obs = raw.get("native_observation") or {}
    builds = obs.get("build_dependencies") or {}
    pools = raw.get("native_threadpools")
    if not isinstance(pools,list) or any(not isinstance(p,dict) for p in pools):
        return None
    if any(not isinstance(builds.get(lib),dict) or
           any(not isinstance(builds[lib].get(k),dict) for k in ("blas","lapack"))
           for lib in ("numpy","scipy")):
        return None
    families = [builds[lib][k].get("family") for lib in ("numpy","scipy")
                for k in ("blas","lapack")]
    if any(f not in (expected,"generic","unknown") for f in families):
        return None
    blas = [p for p in pools if p.get("user_api")=="blas"]
    if expected == "accelerate":
        # threadpoolctl cannot generally observe Accelerate's native pool.
        # Require both NumPy build declarations, not inferred from OS alone.
        if blas or any(builds["numpy"][k].get("family")!="accelerate"
                       for k in ("blas","lapack")):
            return None
        grade = "build_declared_only"
    else:
        if not blas or any(p.get("internal_api")!=expected for p in blas):
            return None
        grade = "loaded_pool_observed"
    # Exclude requested/effective count from identity but retain other fields.
    # No library path or process identifiers in this report.
    pool_ids = sorted({json.dumps({k:p.get(k) for k in
                       ("user_api","internal_api","version","threading_layer","architecture")},
                        sort_keys=True) for p in blas})
    return {"family":expected,"grade":grade,"builds":builds,
            "pool_identities":[json.loads(s) for s in pool_ids]}


def characterize_blas(output, *, family, provenance, execute=run_case, **kwargs):
    if family not in FAMILIES:
        raise ValueError("unknown BLAS family")
    if not isinstance(provenance,dict) or not provenance.get("commit"):
        raise ValueError("source provenance required")
    def guarded(case, **options):
        raw = execute(case, **options)
        if raw.get("status")!="passed":
            return raw
        observed = backend_evidence(raw,family)
        if observed is None:
            # Preserve the original successful numerical record, but exclude
            # from the requested-backend timing search.
            return {**raw,"worker_status":raw["status"],"status":"invalid",
                    "reason":"backend_family_unverified","backend_evidence":None}
        return {**raw,"backend_evidence":observed}
    output = Path(output)
    report = native_map.characterize(output,cases=("NM01","NM02"),
                provenance=provenance,execute=guarded,**kwargs)
    # Require a consistent observed backend identity across the whole run.
    # The comparison reader separately reconstructs confirmed medians.
    identities = set()
    for point in report["points"]:
        for t in point["trials"]:
            raw = json.loads((output/t["file"]).read_text(encoding="utf-8"))
            observed = backend_evidence(raw,family) if raw.get("status")=="passed" else None
            if observed is not None:
                identities.add(json.dumps(observed,sort_keys=True))
    identity = json.loads(next(iter(identities))) if len(identities)==1 else None
    report["kind"] = "blas-environment-map"
    report["requested_family"] = family
    report["backend_identity"] = identity
    report["backend_identity_consistent"] = identity is not None
    report["limitations"] += [
        "Backend family is evidence from loaded pools or build metadata, not verified dispatch of every routine.",
        "Accelerate is build-declared only; its effective thread count is not observed.",
        "Different package builds are different software environments; no isolated causal estimate of a BLAS replacement.",
        "No distribution, ranking or v4 dependency changes."]
    if not identity:
        for p in report["points"]:
            p["recommendation"] = None
        if report["state"]=="completed":
            report["state"]="partial"
    save_json(report,output/"blas-map.json")
    # Replace the generic derived report with the backend-gated report as well.
    # The original numerical worker records are retained unchanged except
    # for the explicitly labelled backend eligibility fields.
    save_json(report,output/"native-map.json")
    page = native_map.render(report).replace("Native size map — unranked",
        "BLAS environment map — "+escape(family)+" — unranked").replace(
        "NM04 combines 1D and 2D FFT round trips.",
        "Backend evidence: "+escape(identity["grade"] if identity else "unavailable")+".")
    (output/"native-map.html").write_text(page,encoding="utf-8")
    return report


def _validated_choice(root, point, family, identity):
    if point.get("state")!="completed" or not point.get("recommendation"):
        return None
    meta = point["case"]
    case = custom_case(meta["id"],meta["parameters"]["n"])
    if case.metadata()!=meta or meta["id"] not in ("NM01","NM02"):
        raise ValueError("incompatible case identity")
    samples = {}
    for t in point["trials"]:
        if t["phase"]!="confirm":
            continue
        file = t["file"]
        if Path(file).name!=file or not file.endswith(".json"):
            raise ValueError("unsafe raw evidence filename")
        raw = json.loads((root/file).read_text(encoding="utf-8"))
        n, rep = t["threads"], t["repeat"]
        if (type(n) is not int or type(rep) is not int or not 1<=rep<=3
                or backend_evidence(raw,family)!=identity):
            return None
        value = trial_value(case,raw,n)
        if not positive(value) or value!=t["value_s"]:
            return None
        by_rep = samples.setdefault(n,{})
        if rep in by_rep:
            raise ValueError("duplicate confirmation sample")
        by_rep[rep] = value
    if set(samples)!=set(point.get("finalists",[])) or any(set(s)!={1,2,3} for s in samples.values()):
        return None
    confirmed = [{"parallelism":n,"samples":[s[i] for i in (1,2,3)],
                  "value":median(s.values())} for n,s in sorted(samples.items())]
    result = choose({"state":"valid","confirmations":confirmed},point["candidate_limit"],False)
    if result != point["recommendation"]:
        raise ValueError("recommendation differs from raw confirmations")
    return result


def compare(left, right):
    roots = [Path(left),Path(right)]
    reports = [json.loads((root/"blas-map.json").read_text(encoding="utf-8")) for root in roots]
    for r in reports:
        if (r.get("kind")!="blas-environment-map" or r.get("revision")!=1
                or r.get("scored") is not False or r.get("environment_unchanged") is not True
                or r.get("backend_identity_consistent") is not True
                or r.get("state") not in ("completed","partial")
                or not isinstance(r.get("backend_identity"),dict)
                or r["backend_identity"].get("family")!=r.get("requested_family")
                or not r.get("provenance",{}).get("commit")):
            raise ValueError("ineligible or incomplete environment evidence")
    a,b = reports
    for key in MACHINE_FIELDS:
        if (key not in a["environment"] or key not in b["environment"]
                or a["environment"].get(key)!=b["environment"].get(key)):
            raise ValueError("machine metadata mismatch: "+key)
    for key in PACKAGE_FIELDS:
        if (not a["environment"]["packages"].get(key)
                or a["environment"]["packages"].get(key)!=b["environment"]["packages"].get(key)):
            raise ValueError("package version mismatch: "+key)
    if a["cpu_scope"]!=b["cpu_scope"] or a["initial_grid"]!=b["initial_grid"]:
        raise ValueError("CPU scope or initial grid mismatch")
    if a["provenance"].get("runtime_profile","uv-default")!=b["provenance"].get("runtime_profile","uv-default"):
        raise ValueError("runtime profile mismatch")
    if a["provenance"]["commit"]!=b["provenance"]["commit"]:
        raise ValueError("source commit mismatch")
    if [p["case"] for p in a["points"]]!=[p["case"] for p in b["points"]]:
        raise ValueError("size plans differ")
    rows = []
    for pa,pb in zip(a["points"],b["points"]):
        choices = [_validated_choice(root,p,r["requested_family"],r["backend_identity"])
                   for root,p,r in zip(roots,(pa,pb),reports)]
        row = {"case":pa["case"],"left":choices[0],"right":choices[1],
               "matched_requested_counts":[],"best_confirmed_speedup":None}
        if all(choices):
            ca,cb = choices
            va = {c["parallelism"]:c["value"] for c in ca["confirmed"]}
            vb = {c["parallelism"]:c["value"] for c in cb["confirmed"]}
            row["matched_requested_counts"] = [{"requested_threads":n,
                "left_s":va[n],"right_s":vb[n],"left_over_right":va[n]/vb[n]}
                for n in sorted(va.keys() & vb.keys())]
            row["best_confirmed_speedup"] = ca["fastest"]["value"]/cb["fastest"]["value"]
        rows.append(row)
    return {"kind":"blas-environment-comparison","revision":1,"scored":False,
            "commit":a["provenance"]["commit"],"left_backend":a["backend_identity"],
            "right_backend":b["backend_identity"],"rows":rows,
            "limitations":["Matching metadata does not authenticate the same physical machine.",
                           "Only identical case and confirmed settings are compared; missing stays null.",
                           "Best-confirmed ratio can use different requested counts.",
                           "Environment comparisons, not a pure CPU or BLAS causal comparison."]}
