"""Run the optional local diagnostic suite from a reviewed clean checkout."""
import argparse
import hashlib
import importlib.metadata
from pathlib import Path

from first_run import ROOT, preflight
from laserbench.fft_diagnostic import FFTW_PIN
from laserbench.integrated_diagnostics import PROFILES, STAGES, run_suite


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit",required=True)
    p.add_argument("--alias",required=True,help="short nonpersonal machine label")
    p.add_argument("--output-dir",required=True,type=Path)
    p.add_argument("--profile",choices=tuple(PROFILES),default="focused")
    p.add_argument("--budget",type=int,help="total best-effort seconds")
    p.add_argument("--stages",nargs="+",choices=STAGES)
    p.add_argument("--fftw",action="store_true",
                   help="include separately installed pinned pyFFTW; no installation")
    a=p.parse_args(argv)
    try:
        output=a.output_dir.resolve()
        if output.is_relative_to(ROOT.resolve()) or output.exists():
            raise ValueError("use a new output directory outside the checkout")
        info=preflight(ROOT,False)
        if info["commit"]!=a.commit:
            raise ValueError("measurement checkout mismatch")
        if a.fftw:
            if importlib.metadata.version("pyfftw")!=FFTW_PIN:
                raise ValueError("install the exact optional pyFFTW pin separately")
            info["optional_fftw_requirements_sha256"]=hashlib.sha256(
                (ROOT/"diagnostics"/"fftw-requirements.txt").read_bytes()).hexdigest()
        result=run_suite(output,alias=a.alias,provenance=info,profile=a.profile,
                         budget_s=a.budget,stages=a.stages,include_fftw=a.fftw)
    except (OSError,ValueError,importlib.metadata.PackageNotFoundError) as exc:
        p.error(str(exc))
    print("Local diagnostic index: "+str(output/"index.html"),flush=True)
    print("State: "+result["state"],flush=True)
    return 130 if result["state"]=="interrupted" else 0


if __name__=="__main__":
    raise SystemExit(main())
