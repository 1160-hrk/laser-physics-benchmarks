"""Run a local, unranked quantum size map from the reviewed locked environment."""
import argparse
from pathlib import Path
from first_run import ROOT, preflight
from laserbench.quantum_map import characterize, KINDS


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit",required=True)
    p.add_argument("--output-dir",required=True,type=Path)
    p.add_argument("--budget",type=int,default=900)
    p.add_argument("--worker-timeout",type=int,default=60)
    p.add_argument("--tiers",type=int,choices=(1,2,3,4),default=3)
    p.add_argument("--kinds",nargs="+",choices=KINDS,default=KINDS)
    p.add_argument("--threads",type=int,default=1)
    a=p.parse_args(argv)
    try:
        root=a.output_dir.resolve()
        if root.is_relative_to(ROOT.resolve()):
            raise ValueError("use a new output directory outside the checkout")
        info=preflight(ROOT,False)
        if info["commit"]!=a.commit:
            raise ValueError("measurement checkout mismatch")
        report=characterize(root,tiers=a.tiers,kinds=a.kinds,threads=a.threads,
            budget_s=a.budget,worker_timeout_s=a.worker_timeout,provenance=info)
    except (OSError,ValueError) as exc:
        p.error(str(exc))
    print("Local report: "+str(root/"quantum-map.html"),flush=True)
    print("State: "+report["state"],flush=True)
    return 130 if report["state"]=="interrupted" else 0


if __name__=="__main__":
    raise SystemExit(main())
