"""Run the local memory working-set map in the reviewed locked environment."""
import argparse
from pathlib import Path
from first_run import ROOT, preflight
from laserbench.memory_map import characterize, EXPONENTS


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit",required=True)
    p.add_argument("--output-dir",required=True,type=Path)
    p.add_argument("--budget",type=int,default=900)
    p.add_argument("--worker-timeout",type=int,default=45)
    p.add_argument("--extended",action="store_true")
    p.add_argument("--exponents",type=int,nargs="+",choices=EXPONENTS)
    a=p.parse_args(argv)
    try:
        root=a.output_dir.resolve()
        if root.is_relative_to(ROOT.resolve()):
            raise ValueError("use a new output directory outside the checkout")
        info=preflight(ROOT,False)
        if info["commit"]!=a.commit:
            raise ValueError("measurement checkout mismatch")
        report=characterize(root,budget_s=a.budget,worker_timeout_s=a.worker_timeout,
                            extended=a.extended,exponents=a.exponents,provenance=info)
    except (OSError,ValueError) as exc:
        p.error(str(exc))
    print("Local report: "+str(root/"memory-map.html"),flush=True)
    print("State: "+report["state"],flush=True)
    return 130 if report["state"]=="interrupted" else 0


if __name__=="__main__":
    raise SystemExit(main())
