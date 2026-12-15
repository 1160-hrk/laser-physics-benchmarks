"""Local Level 2 diagnostic; run with the locked environment in a clean checkout."""
import argparse
from pathlib import Path
from first_run import ROOT, preflight
from laserbench.native_map import characterize


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit", required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--budget", type=int, default=900)
    p.add_argument("--worker-timeout", type=int, default=60)
    p.add_argument("--tiers", type=int, choices=(1,2,3,4), default=3)
    p.add_argument("--cases", nargs="+", choices=("NM01","NM02","NM04"),
                   default=("NM04","NM01","NM02"))
    p.add_argument("--dimensions", nargs="+", type=int,
                   help="select fixed dimensions within --tiers and --cases")
    a = p.parse_args(argv)
    try:
        output = a.output_dir.resolve()
        if output.is_relative_to(ROOT.resolve()):
            raise ValueError("use an output directory outside the checkout")
        info = preflight(ROOT, False)
        if info["commit"] != a.commit:
            raise ValueError("measurement checkout mismatch")
        report = characterize(output, budget_s=a.budget,
                              worker_timeout_s=a.worker_timeout, tiers=a.tiers,
                              cases=a.cases, dimensions=a.dimensions, provenance=info)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    print(f"Local report: {output / 'native-map.html'}", flush=True)
    print("State: " + report["state"], flush=True)
    return 130 if report["state"] == "interrupted" else 0


if __name__ == "__main__":
    raise SystemExit(main())
