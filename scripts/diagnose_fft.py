"""Run the local FFT shape diagnostic with the pinned development environment."""
import argparse
import hashlib
import importlib.metadata
from pathlib import Path

from first_run import ROOT, preflight
from laserbench.fft_diagnostic import diagnose, FFTW_PIN


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit", required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--budget", type=int, default=300)
    p.add_argument("--worker-timeout", type=int, default=45)
    p.add_argument("--tiers", type=int, choices=(1,2), default=2)
    p.add_argument("--fftw", action="store_true", help="include separately installed pinned pyFFTW")
    a = p.parse_args(argv)
    try:
        output = a.output_dir.resolve()
        if output.is_relative_to(ROOT.resolve()):
            raise ValueError("use an output directory outside the checkout")
        info = preflight(ROOT, False)
        if info["commit"] != a.commit:
            raise ValueError("measurement checkout mismatch")
        if a.fftw:
            if importlib.metadata.version("pyfftw") != FFTW_PIN:
                raise ValueError("install the exact optional pyFFTW pin in a separate environment")
            info["optional_fftw_requirements_sha256"] = hashlib.sha256(
                (ROOT/"diagnostics"/"fftw-requirements.txt").read_bytes()).hexdigest()
        report = diagnose(output,budget_s=a.budget,
                          worker_timeout_s=a.worker_timeout,tiers=a.tiers,
                          provenance=info,include_fftw=a.fftw)
    except (OSError, ValueError, importlib.metadata.PackageNotFoundError) as exc:
        p.error(str(exc))
    print(f"Local report: {output / 'fft-diagnostic.html'}",flush=True)
    print("State: "+report["state"],flush=True)
    return 130 if report["state"]=="interrupted" else 0


if __name__=="__main__":
    raise SystemExit(main())
