"""Prepare a private, non-activatable review record for a provisional series."""
import argparse
import json
from pathlib import Path

from audit_compatibility import ROOT, audit
from rehearse_ranking import prepare
from laserbench.comparison import require
from laserbench.leaderboard import inspect_bundle_bytes
from laserbench.ranking_store import contract_sha256


def propose(root,reference,expected,alias,target):
    # No diagnostic-wrapper conversion; pin the canonical original archive.
    raw,_=prepare(reference,expected)
    item=inspect_bundle_bytes(raw,alias)
    screen=audit(root,item["commit"],target)
    require(screen["lock_sha256"]["base"]==item["lock_sha256"]==
            screen["lock_sha256"]["head"],"recorded, historical and target locks must match")
    warnings=[]
    if item["native_pools_unobserved"]:
        warnings.append("native_pool_observation_incomplete")
    if item["conditions"]["ac"]!="yes" or item["conditions"]["power_mode"]=="unknown":
        warnings.append("power_conditions_require_review")
    if item["auto"] is None:
        warnings.append("auto_capacity_metric_unavailable")
    if not screen["screen_passed"]:
        warnings.append("source_changes_require_semantic_review")
    # Deliberately not the active leaderboard-series schema, including nested
    # objects: no approved_commits field or executable policy is emitted.
    return {"schema_version":1,"kind":"provisional-series-review-draft",
            "approved":False,"official":False,
            "reference_bundle_sha256":item["bundle_sha256"],
            "reference_commit":item["commit"],"target_commit":target,
            "lock_sha256":item["lock_sha256"],
            "ranking_contract_sha256":contract_sha256(),
            "proposed_commits":sorted({item["commit"],target}),
            "core_case_count":len(item["core"]),
            "auto_available":item["auto"] is not None,
            "conditions":item["conditions"],
            "native_pools_unobserved":item["native_pools_unobserved"],
            "source_screen":screen,"warnings":warnings,
            "limitations":["Private draft only; not an approved policy or frozen official reference.",
                           "Review source changes, original measurements and journals independently.",
                           "Retain unknown native-pool observations; auxiliary diagnostics do not rewrite history.",
                           "Contract fingerprint describes the reviewing code, not historical execution.",
                           "No ranking, database write, upload or measurement performed."]}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--reference-sha256",required=True)
    p.add_argument("--reference-alias",required=True)
    p.add_argument("--target",required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args(argv)
    result=propose(ROOT,args.reference,args.reference_sha256,args.reference_alias,args.target)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")
    print("Private series review draft; no approval or active policy created.")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
