"""Local preflight of existing Standard result archives without rerunning workloads."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from zipfile import BadZipFile
import zlib

from audit_compatibility import ROOT, audit, git, tree
from rehearse_ranking import prepare
from laserbench.leaderboard import inspect_bundle_bytes, checked_alias

# Keep archive failures distinct from missing/unreviewed source history.
ARCHIVE_ERRORS=(ValueError,KeyError,TypeError,AttributeError,OverflowError,
                OSError,BadZipFile,RecursionError,RuntimeError,EOFError,zlib.error)
SOURCE_ERRORS=(ValueError,OSError,subprocess.SubprocessError)


def check_entry(root,head,alias,path,expected,allow_wrapper=False):
    row={"alias":checked_alias(alias),"archive_valid":False,
         "source":None,"recorded_commit":None,"recorded_lock_sha256":None,
         "source_screen":None,"issues":[],"warnings":[]}
    try:
        raw,source=prepare(path,expected,allow_wrapper)
        item=inspect_bundle_bytes(raw,alias)
    except ARCHIVE_ERRORS:
        # Never export arbitrary ZIP contents, exception text or local paths.
        row["issues"].append("archive_digest_format_or_intake_failed")
        return row
    row.update(archive_valid=True,source=source,recorded_commit=item["commit"],
               recorded_lock_sha256=item["lock_sha256"],core_cases=len(item["core"]),
               auto_available=item["auto"] is not None,
               native_pools_unobserved=item["native_pools_unobserved"],
               conditions=item["conditions"])
    if item["auto"] is None:
        # The reason in an arbitrary archive need not be safe to export.
        row["warnings"].append("auto_capacity_metric_unavailable")
    if item["native_pools_unobserved"]:
        row["warnings"].append("native_pool_observation_incomplete")
    if item["conditions"]["ac"]!="yes" or item["conditions"]["power_mode"]=="unknown":
        row["warnings"].append("power_conditions_require_review")
    if source["omitted_diagnostics"]:
        row["warnings"].append("derived_rehearsal_input_only")
    try:
        # The historical lock check is independent of the ancestry screen.
        entries=tree(root,item["commit"])
        if entries.get("uv.lock",())[:2]!=("100644","blob"):
            row["issues"].append("historical_lock_not_regular_blob")
            return row
        actual=hashlib.sha256(git(root,"show",item["commit"]+":uv.lock")).hexdigest()
        row["historical_lock_sha256"]=actual
        if actual!=item["lock_sha256"]:
            row["issues"].append("recorded_lock_differs_from_historical_git_lock")
            return row
        screen=audit(root,item["commit"],head)
    except SOURCE_ERRORS:
        row["issues"].append("source_history_unavailable_or_not_ancestor")
        return row
    row["source_screen"]={"screen_passed":screen["screen_passed"],
                          "target_lock_sha256":screen["lock_sha256"]["head"],
                          "manual_review_paths":screen["manual_review_paths"]}
    if screen["lock_sha256"]["head"]!=actual:
        row["issues"].append("target_lock_differs")
    if not screen["screen_passed"]:
        row["issues"].append("source_changes_require_manual_review")
    return row


def preflight(root,head,reference,entries,allow_wrapper=False):
    # The current target is a real committed tree, not an arbitrary archive field.
    tree(root,head)
    selected=[reference,*entries]
    aliases=[checked_alias(x[0]) for x in selected]
    if len(aliases)>101 or len({a.lower() for a in aliases})!=len(aliases):
        raise ValueError("use distinct aliases, at most 100 candidates")
    rows=[check_entry(root,head,alias,path,digest,allow_wrapper)
          for alias,path,digest in selected]
    ref=rows[0]
    seen=set()
    for row in rows:
        if not row["archive_valid"]:
            row["pair_status"]="intake_failed"
            continue
        digest=row["source"]["input_sha256"]
        if digest in seen:
            row["issues"].append("duplicate_canonical_bundle")
        seen.add(digest)
        if not ref["archive_valid"]:
            row["pair_status"]="reference_intake_failed"
        elif row["recorded_lock_sha256"]!=ref["recorded_lock_sha256"]:
            row["pair_status"]="different_recorded_lock"
        elif row["recorded_commit"]!=ref["recorded_commit"]:
            row["pair_status"]="cross_commit_explicit_review_required"
        else:
            row["pair_status"]="exact_recorded_commit_and_lock"
    # Rehearsal eligibility is independent of the target source screen.
    # Both archives must still pass current intake and the historical lock
    # check, and be distinct exact-commit/lock inputs. A later source change
    # is not a reason to rerun these historical measurements for rehearsal.
    exact_pair_ready=all(r["archive_valid"] and
                         r.get("historical_lock_sha256")==r["recorded_lock_sha256"] and
                         "duplicate_canonical_bundle" not in r["issues"] and
                         r["pair_status"]=="exact_recorded_commit_and_lock" for r in rows)
    # Preserve the stricter existing preflight result and exit status.
    ready=all(r["archive_valid"] and not r["issues"]
              and r["pair_status"]=="exact_recorded_commit_and_lock" for r in rows)
    return {"schema_version":1,"kind":"local-ranking-bundle-preflight",
            "target_commit":head,"reference_alias":ref["alias"],"entries":rows,
            "preflight_passed":ready,"exact_pair_rehearsal_ready":exact_pair_ready,
            "official":False,"approved":False,
            "limitations":["Checks recorded data and local Git history only.",
                           "Does not establish actual execution or approve cross-commit comparisons.",
                           "Warnings require human review; no automatic ranking, upload or database write.",
                           "Exact-pair readiness does not approve the target revision or a reference.",
                           "Failed preflight does not by itself require repeating a measurement."]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",nargs=3,required=True,metavar=("ALIAS","ZIP","SHA256"))
    p.add_argument("--entry",nargs=3,action="append",required=True,metavar=("ALIAS","ZIP","SHA256"))
    p.add_argument("--target",required=True,help="full target Git commit SHA")
    p.add_argument("--allow-diagnostic-wrapper",action="store_true")
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    result=preflight(ROOT,args.target,args.reference,args.entry,args.allow_diagnostic_wrapper)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")
    print("Local bundle preflight:", "pass; review still required" if result["preflight_passed"]
          else "manual review required")
    return 0 if result["preflight_passed"] else 2


if __name__=="__main__":
    raise SystemExit(main())
