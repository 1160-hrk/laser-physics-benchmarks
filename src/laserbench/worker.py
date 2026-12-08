"""Execute one case in a fresh process. JSON is the only stdout protocol."""
import argparse
import json
from statistics import median
from time import perf_counter_ns

from .environment import peak_rss
from .registry import get_case


def execute(case, repeats, warmup):
    timings = []
    checks = []
    setup = []
    validation = []
    for i in range(repeats + int(warmup)):
        start = perf_counter_ns()
        prepared = case.prepare(dict(case.parameters))
        t0 = perf_counter_ns()
        value = case.compute(prepared)
        t1 = perf_counter_ns()
        check = case.validate(value)
        t2 = perf_counter_ns()
        is_warmup = warmup and i == 0
        checks.append({"warmup": is_warmup, **check})
        if not is_warmup:
            timings.append((t1 - t0) / 1e9)
            setup.append((t0 - start) / 1e9)
            validation.append((t2 - t1) / 1e9)
        if check.get("passed") is not True:
            return {"status": "invalid", "reason": "numerical_validation_failed",
                    "checks": checks, "times_s": timings, "peak_rss": peak_rss()}
    return {
        "status": "passed", "reason": None, "checks": checks,
        "times_s": timings, "median_s": median(timings),
        "min_s": min(timings), "max_s": max(timings),
        "setup_times_s": setup, "validation_times_s": validation,
        "peak_rss": peak_rss(), "warmup": warmup,
        "effective_native_threads": None,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("case")
    p.add_argument("profile")
    p.add_argument("--repeats", type=int, required=True)
    p.add_argument("--warmup", type=int, choices=(0, 1), required=True)
    a = p.parse_args()
    try:
        result = execute(get_case(a.case, a.profile), a.repeats, bool(a.warmup))
    except Exception as exc:
        # Avoid exposing private filesystem paths from exception messages.
        result = {"status": "error", "reason": type(exc).__name__}
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
