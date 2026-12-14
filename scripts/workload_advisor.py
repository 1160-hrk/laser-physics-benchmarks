"""Build a local advisor from explicitly supplied diagnostic result directories."""
import argparse
from pathlib import Path
from first_run import ROOT
from laserbench.workload_advisor import write


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",nargs=2,action="append",required=True,
                   metavar=("MACHINE_ALIAS","DIRECTORY"))
    p.add_argument("--output-dir",type=Path,required=True)
    a=p.parse_args(argv)
    try:
        root=a.output_dir.resolve()
        if root.is_relative_to(ROOT.resolve()) or root.exists():
            raise ValueError("use a new output directory outside the checkout")
        result=write(a.source,root)
    except (ValueError,OSError,KeyError,TypeError) as exc:
        p.error(str(exc))
    print("Local report: "+str(root/"workload-advisor.html"),flush=True)
    print("Eligible comparison groups: "+str(len(result["comparisons"])),flush=True)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
