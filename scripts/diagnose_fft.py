"""Run the local FFT shape diagnostic with the pinned development environment."""
import argparse
from pathlib import Path

from first_run import ROOT, preflight
from laserbench.fft_diagnostic import diagnose


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit", required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--budget", type=int, default=300)
    p.add_argument("--worker-timeout", type=int, default=45)
    p.add_argument("--tiers", type=int, choices=(1,2), default=2)
    a = p.parse_args(argv)
    try:
        output = a.output_dir.resolve()
        if output.is_relative_to(ROOT.resolve()):
            raise ValueError("use an output directory outside the checkout")
        info = preflight(ROOT, False)
        if info["commit"] != a.commit:
            raise ValueError("measurement checkout mismatch")
        report = diagnose(output,budget_s=a.budget,
                          worker_timeout_s=a.worker_timeout,tiers=a.tiers,
                          provenance=info)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    print(f"Local report: {output / 'fft-diagnostic.html'}",flush=True)
    print("State: "+report["state"],flush=True)
    return 130 if report["state"]=="interrupted" else 0


if __name__=="__main__":
    raise SystemExit(main())
