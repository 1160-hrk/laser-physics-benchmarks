"""Candidate adaptive CPU capacity protocol (not the legacy PS02 ranking).

Time-budgeted, fixed-input QD02 warm jobs avoid the finite variant/job ceiling.
A search estimates a good worker count; independent repeats estimate its rate.
"""
from pathlib import Path
from statistics import median

from .process_evidence import metric as parallel_metric, CAPACITY_REVISION, PROCESS_PROTOCOL
from .parallel import admission, run_parallel, cpu_limit
from .registry import get_case
from .runner import save_json
from .environment import metadata

SCREEN_SECONDS = 5
CONFIRM_SECONDS = 15
CONFIRM_REPEATS = 3


def worker_grid(limit, physical=None):
    if type(limit) is not int or limit < 1:
        raise ValueError("positive feasible worker limit required")
    counts = {1, limit}
    if type(physical) is int and 1 <= physical <= limit:
        counts.add(physical)
    n = 2
    while n < limit:
        counts.add(n)
        n *= 2
    return sorted(counts)


def refine_grid(screened, successful, limit):
    """Probe adjacent midpoints around the two strongest measured counts."""
    ordered = sorted(screened)
    best = sorted(successful, key=lambda n: (-successful[n], n))[:2]
    extra = set()
    for n in best:
        i = ordered.index(n)
        for j in (i - 1, i + 1):
            if 0 <= j < len(ordered):
                mid = (n + ordered[j]) // 2
                if 1 <= mid <= limit and mid not in screened:
                    extra.add(mid)
    return sorted(extra)


def run_capacity(output_dir, timeout=300, *, environment=metadata,
                 admit=admission, execute=run_parallel, available_cpus=cpu_limit):
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    case = get_case("QD02", "quick")
    env = environment()
    resources = admit(case, "auto")
    cpu = available_cpus()
    limit = min(cpu, resources["workers"])
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=False)
    report = {
        "kind": "cpu-capacity-candidate", "revision": CAPACITY_REVISION, "scored": False,
        "process_evidence_protocol":PROCESS_PROTOCOL,
        "case": case.metadata(), "environment": env, "cpu_limit": cpu,
        "initial_admission": resources, "feasible_worker_limit": limit,
        "screen_seconds": SCREEN_SECONDS, "confirm_seconds": CONFIRM_SECONDS,
        "confirm_repeats": CONFIRM_REPEATS, "timeout_s": timeout,
        "timed_scope": "warm-job-batch-wall-v1", "state": "running",
        "trials": [], "best_confirmed": None,
    }
    def checkpoint():
        save_json(report, directory / "capacity.json")
    def trial(n, phase, index, seconds):
        name = f"{phase}-{n}-{index}.json"
        print(f"Capacity {phase}: {n} workers, {seconds} active seconds", flush=True)
        raw = execute("endurance", case, [str(n)], seconds, timeout,
                      directory / name, engine="warm", evidence=True)
        row = raw["configurations"][0]
        rate, workers, reason = parallel_metric(raw, row)
        record = {"phase": phase, "requested_workers": n,
                  "actual_workers": row["segments"][-1]["admission"]["workers"]
                  if row.get("segments") else None,
                  "valid_jobs": row.get("valid_jobs"), "elapsed_s": row.get("elapsed_s"),
                  "jobs_per_s": rate, "reason": reason, "report": name}
        report["trials"].append(record)
        checkpoint()
        if any(s.get("state") == "interrupted" for s in row.get("segments", [])):
            raise KeyboardInterrupt
        return rate
    checkpoint()
    try:
        if limit < 1:
            report["state"] = "unavailable"
            report["reason"] = "insufficient_available_memory"
            return report
        screened = set()
        rates = {}
        for n in worker_grid(limit, env.get("physical_cpus")):
            screened.add(n)
            rate = trial(n, "screen", 1, SCREEN_SECONDS)
            if rate is not None:
                rates[n] = rate
        for n in refine_grid(screened, rates, limit):
            screened.add(n)
            rate = trial(n, "screen", 1, SCREEN_SECONDS)
            if rate is not None:
                rates[n] = rate
        finalists = sorted(rates, key=lambda n: (-rates[n], n))[:2]
        confirmed = []
        for n in finalists:
            samples = [trial(n, "confirm", i + 1, CONFIRM_SECONDS)
                       for i in range(CONFIRM_REPEATS)]
            if all(v is not None for v in samples):
                confirmed.append({"workers": n, "median_jobs_per_s": median(samples),
                                  "samples_jobs_per_s": samples})
        report["confirmed"] = confirmed
        if confirmed:
            report["best_confirmed"] = max(confirmed,
                key=lambda r: (r["median_jobs_per_s"], -r["workers"]))
            report["state"] = "completed"
        else:
            report["state"] = "unavailable"
            report["reason"] = "no_fully_valid_confirmation"
        return report
    except KeyboardInterrupt:
        report["state"] = "interrupted"
        raise
    except BaseException:
        report["state"] = "error"
        raise
    finally:
        checkpoint()
