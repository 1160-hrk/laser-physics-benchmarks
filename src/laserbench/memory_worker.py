"""Isolated memory-bandwidth worker. stdout is JSON only."""
import argparse
from contextlib import redirect_stdout
import json
import sys

from .memory_capacity import measure_bandwidth


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("elements", type=int)
    parser.add_argument("iterations", type=int)
    parser.add_argument("workers", type=int)
    args = parser.parse_args()
    try:
        with redirect_stdout(sys.stderr):
            row = measure_bandwidth(args.elements, args.iterations, args.workers)
    except Exception as exc:
        row = {"status": "error", "reason": type(exc).__name__}
    print(json.dumps(row, allow_nan=False))


if __name__ == "__main__":
    main()
