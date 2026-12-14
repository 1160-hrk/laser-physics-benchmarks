"""Run the local process/thread throughput map in a reviewed locked checkout."""
import argparse
from pathlib import Path
from first_run import ROOT, preflight
from laserbench.hybrid_map import characterize, KINDS


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit",required=True)
    p.add_argument("--output-dir",required=True,type=Path)
    p.add_argument("--budget",type=int,default=1800)
    p.add_argument("--trial-timeout",type=int,default=60)
    p.add_argument("--tiers",type=int,choices=(1,2,3),default=2)
    p.add_argument("--kinds",nargs="+",choices=KINDS,default=KINDS)
    p.add_argument("--screen-seconds",type=float,default=1)
    p.add_argument("--confirm-seconds",type=float,default=3)
    a=p.parse_args(argv)
    try:
        root=a.output_dir.resolve()
        if root.is_relative_to(ROOT.resolve()):
            raise ValueError("use a new output directory outside the checkout")
        info=preflight(ROOT,False)
        if info["commit"]!=a.commit:
            raise ValueError("measurement checkout mismatch")
        report=characterize(root,tiers=a.tiers,kinds=a.kinds,budget_s=a.budget,
            trial_timeout_s=a.trial_timeout,screen_s=a.screen_seconds,
            confirm_s=a.confirm_seconds,provenance=info)
    except (OSError,ValueError) as exc:
        p.error(str(exc))
    print("Local report: "+str(root/"hybrid-map.html"),flush=True)
    print("State: "+report["state"],flush=True)
    return 130 if report["state"]=="interrupted" else 0


if __name__=="__main__":
    raise SystemExit(main())
