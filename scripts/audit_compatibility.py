"""Conservative endpoint tree comparison for a proposed ranking series.

Does not execute historical code, generate a series policy or approve a commit.
An unchanged production tree is necessary for this narrow automatic screen,
not proof of numerical equivalence or provenance of a submitted measurement.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]
SHA=re.compile(r"[0-9a-f]{40}")
# Exact files reviewed as non-measurement support in this repository.
# New or renamed paths default to manual review, not automatic acceptance.
SUPPORT=frozenset("""
DECISIONS.md
ROADMAP.md
docs/kernel_review.md
docs/laser_dynamics.md
docs/laser_review.md
docs/parametric_optics.md
docs/parametric_review.md
docs/ranking_deployment.md
docs/release_review.md
docs/scientific_review.md
docs/staging_tls.md
docs/leaderboard.md
docs/compatibility_audit.md
scripts/review_quantum.py
scripts/review_optical.py
scripts/review_parametric.py
scripts/review_laser.py
scripts/review_kernels.py
scripts/review_evidence.py
scripts/staging_tls_check.py
scripts/staging_browser_check.py
docs/staging_browser.md
.github/workflows/staging-browser.yml
scripts/audit_compatibility.py
scripts/preflight_ranking.py
tests/test_ranking_preflight.py
docs/ranking_preflight.md
docs/ranking_rehearsal.md
tests/test_quantum_review.py
tests/test_optical_review.py
tests/test_parametric_review.py
tests/test_laser_review.py
tests/test_kernel_review.py
tests/test_review_evidence.py
tests/test_compatibility_audit.py
.github/workflows/scientific-review.yml
.github/workflows/parametric-review.yml
.github/workflows/laser-review.yml
.github/workflows/kernel-review.yml
.github/workflows/compatibility-audit.yml
""".split())


def git(root,*args):
    return subprocess.check_output(["git","--no-replace-objects","-C",str(root),*args],
                                   timeout=60,stderr=subprocess.PIPE)


def tree(root,commit):
    if not isinstance(commit,str) or SHA.fullmatch(commit) is None:
        raise ValueError("specify a full lowercase commit SHA")
    if git(root,"rev-parse","--verify",commit+"^{commit}").strip().decode()!=commit:
        raise ValueError("not an exact commit")
    entries={}
    for raw in git(root,"ls-tree","-r","-z","--full-tree",commit).split(b"\0"):
        if not raw:
            continue
        metadata,path=raw.split(b"\t",1)
        mode,kind,oid=metadata.decode("ascii").split()
        name=path.decode("utf-8",errors="strict")
        if name in entries:
            raise ValueError("duplicate tree path")
        entries[name]=(mode,kind,oid)
    return entries


def compare(before,after):
    changes=[]
    for name in sorted(set(before)|set(after)):
        old,new=before.get(name),after.get(name)
        if old==new:
            continue
        allowed=name in SUPPORT and all(
            e is None or e[:2]==("100644","blob") for e in (old,new))
        changes.append({"path":name,"before":old,"after":new,
                        "classification":"review_support" if allowed else "manual_review_required"})
    return changes


def audit(root,base,head):
    if git(root,"rev-parse","--is-shallow-repository").strip()!=b"false":
        raise ValueError("full Git history required")
    before,after=tree(root,base),tree(root,head)
    try:
        git(root,"merge-base","--is-ancestor",base,head)
    except subprocess.CalledProcessError as exc:
        if exc.returncode==1:
            raise ValueError("base must be an ancestor of head") from exc
        raise
    locks={}
    for label,commit,entries in (("base",base,before),("head",head,after)):
        lock=entries.get("uv.lock")
        if lock is None or lock[:2]!=("100644","blob"):
            raise ValueError("regular tracked uv.lock required")
        locks[label]=hashlib.sha256(git(root,"show",commit+":uv.lock")).hexdigest()
    changes=compare(before,after)
    blocked=[c["path"] for c in changes if c["classification"]=="manual_review_required"]
    ok=not blocked and locks["base"]==locks["head"]
    return {"schema_version":1,"kind":"ranking-compatibility-screen",
            "base_commit":base,"head_commit":head,"lock_sha256":locks,
            "screen_passed":ok,"changes":changes,"manual_review_paths":blocked,
            "approved":False,"official":False,
            "limitations":["Endpoint Git trees only, not historical execution or measurement authentication.",
                           "Exact support-path list is a conservative screen, not a proof of noninterference.",
                           "Manual source/contract review and original bundle inspection remain necessary.",
                           "No compatibility-series policy or database mutation."]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",required=True)
    p.add_argument("--head",required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    result=audit(ROOT,args.base,args.head)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")
    print("Compatibility screen:", "pass; approval still required" if result["screen_passed"]
          else "manual review required")
    return 0 if result["screen_passed"] else 2


if __name__=="__main__":
    raise SystemExit(main())
