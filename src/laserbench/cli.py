"""Command line interface for the infrastructure preview."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .environment import metadata
from .registry import cases
from .runner import run, save_json


def positive_int(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return value


def main(argv=None):
    p = argparse.ArgumentParser(prog="laserbench")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    sub.add_parser("info")
    r = sub.add_parser("run")
    r.add_argument("--profile", default="smoke",
                   choices=("smoke", "quick", "standard", "extended"))
    r.add_argument("--category")
    r.add_argument("--case")
    r.add_argument("--threads", type=positive_int, default=1)
    r.add_argument("--repeats", type=positive_int, default=3)
    r.add_argument("--timeout", type=positive_int, default=300)
    r.add_argument("--no-warmup", action="store_true")
    r.add_argument("--output", type=Path)
    args = p.parse_args(argv)
    if args.command == "list":
        print(json.dumps([c.metadata() for c in cases()], indent=2))
        return 0
    if args.command == "info":
        print(json.dumps(metadata(), indent=2))
        return 0
    selected = [c for c in cases() if c.profile == args.profile
                and (not args.category or c.category == args.category)
                and (not args.case or c.id == args.case)]
    if not selected:
        p.error("No implemented cases match the selection; see laserbench list.")
    output = args.output or Path("results") / (
        datetime.now(timezone.utc).strftime("run-%Y%m%dT%H%M%S-%fZ.json"))
    result = run(selected, threads=args.threads, repeats=args.repeats,
                 timeout=args.timeout, warmup=not args.no_warmup)
    save_json(result, output)
    for item in result["cases"]:
        print(f"{item['case']['id']}: {item['status']}")
    print(f"Results: {output}")
    items = result["cases"]
    optional_reasons = {"optional_pyscf_not_installed", "optional_pyscf_version_mismatch"}
    if any(x["status"] not in ("passed", "skipped") or
           (x["status"] == "skipped" and x.get("reason") not in optional_reasons)
           for x in items):
        return 1
    return 0 if any(x["status"] == "passed" for x in items) else 2
