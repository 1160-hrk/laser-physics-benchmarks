"""Candidate aggregate logical memory bandwidth, with fixed total array sizes."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import subprocess
import sys
from statistics import median
from time import perf_counter

from .capacity import worker_grid, refine_grid
from .comparison import positive
from .environment import metadata
from .parallel import cpu_limit
from .runner import save_json, THREAD_VARS

# Fixed total footprint, independent of number of workers.
PROFILES = {"standard": (2**24, 32), "extended": (2**26, 16)}
CONFIRM_REPEATS = 3
EXPECTED = 8.75
TRIAL_TIMEOUT = 300


def partitions(n, workers):
    if type(n) is not int or type(workers) is not int or not 1 <= workers <= n:
        raise ValueError("invalid array partition")
    q, r = divmod(n, workers)
    return [q + int(i < r) for i in range(workers)]


def logical_bytes(n, iterations):
    # Two passes: c read/a write, then b read/a read/a write.
    return 5 * 8 * n * iterations


def available_memory():
    import psutil
    return int(psutil.virtual_memory().available)


def prepare_chunk(n):
    import numpy as np
    # Allocate and first-touch on executor threads, without claiming NUMA affinity.
    b = np.full(n, 1.25, dtype=np.float64)
    c = np.full(n, 2.5, dtype=np.float64)
    a = np.zeros(n, dtype=np.float64)
    return b, c, a


def compute_chunk(arrays, iterations):
    import numpy as np
    b, c, a = arrays
    for _ in range(iterations):
        np.multiply(c, 3.0, out=a)
        np.add(b, a, out=a)


def reset_output(arrays):
    arrays[2].fill(float('nan'))


def validate_chunk(arrays):
    a = arrays[2]
    # Exact binary-representable inputs; min/max also reject NaN/Inf.
    return bool(a.min() == EXPECTED and a.max() == EXPECTED)


def measure_bandwidth(n, iterations, workers, *, memory_available=available_memory):
    if type(iterations) is not int or iterations < 1:
        raise ValueError("positive iteration count required")
    sizes = partitions(n, workers)
    available = memory_available()
    footprint = 3 * 8 * n
    # Budget includes a small allowance per executor thread.
    estimated = footprint + workers * 8 * 1024**2
    row = {"workers": workers, "elements": n, "iterations": iterations,
           "array_bytes": footprint, "estimated_bytes": estimated,
           "available_bytes": available, "memory_budget_bytes": available // 2,
           "logical_bytes": logical_bytes(n, iterations),
           "elapsed_s": None, "bandwidth_bytes_s": None, "validation_passed": False}
    if estimated > row["memory_budget_bytes"]:
        return {**row, "status": "skipped", "reason": "estimated_memory_exceeds_budget"}
    try:
        # NumPy elementwise kernels are run on separate slices; avoid nested
        # BLAS/OpenMP parallelism. Scheduling and the completion barrier are timed.
        from threadpoolctl import threadpool_limits
        with threadpool_limits(limits=1), ThreadPoolExecutor(max_workers=workers) as pool:
            chunks = list(pool.map(prepare_chunk, sizes))
            list(pool.map(compute_chunk, chunks, [1] * workers))
            if not all(pool.map(validate_chunk, chunks)):
                return {**row, "status": "invalid", "reason": "warmup_validation_failed"}
            # Ensure the timed calculation cannot pass by retaining warmup output.
            list(pool.map(reset_output, chunks))
            start = perf_counter()
            list(pool.map(compute_chunk, chunks, [iterations] * workers))
            elapsed = perf_counter() - start
            valid = all(pool.map(validate_chunk, chunks))
    except (MemoryError, OSError, RuntimeError) as exc:
        return {**row, "status": "error", "reason": type(exc).__name__}
    row.update(elapsed_s=elapsed, validation_passed=valid)
    if not valid or not positive(elapsed):
        return {**row, "status": "invalid", "reason": "validation_or_timing_failed"}
    return {**row, "status": "passed", "reason": None,
            "bandwidth_bytes_s": row["logical_bytes"] / elapsed}


def isolated_bandwidth(n, iterations, workers, *, timeout=TRIAL_TIMEOUT):
    """Run an entire trial in a fresh subprocess; time limit includes setup."""
    env = os.environ.copy()
    env.update({key: "1" for key in THREAD_VARS})
    env.update(OMP_DYNAMIC="FALSE", MKL_DYNAMIC="FALSE")
    command = [sys.executable, "-m", "laserbench.memory_worker",
               str(n), str(iterations), str(workers)]
    def failure(status, reason):
        return {"status": status, "reason": reason, "workers": workers,
                "elements": n, "iterations": iterations,
                "validation_passed": False, "timeout_s": timeout}
    try:
        proc = subprocess.run(command, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
        if proc.returncode:
            return failure("error", "worker_exit")
        row = json.loads(proc.stdout)
        if not isinstance(row, dict) or row.get("status") not in (
                "passed", "invalid", "skipped", "error"):
            return failure("error", "invalid_worker_protocol")
        return {**row, "timeout_s": timeout}
    except subprocess.TimeoutExpired:
        return failure("timeout", "worker_wall_timeout")
    except (OSError, ValueError):
        return failure("error", "worker_launch_or_protocol_error")


def bandwidth_metric(row, n, iterations, workers):
    import math
    if (row.get("status") != "passed" or row.get("validation_passed") is not True
            or row.get("elements") != n or row.get("iterations") != iterations
            or row.get("workers") != workers
            or row.get("logical_bytes") != logical_bytes(n, iterations)
            or not positive(row.get("elapsed_s"))):
        return None
    rate = logical_bytes(n, iterations) / row["elapsed_s"]
    if not positive(row.get("bandwidth_bytes_s")) or not math.isclose(
            rate, row["bandwidth_bytes_s"], rel_tol=1e-12):
        return None
    return rate


def run_memory_capacity(output_dir, profile="standard", *, environment=metadata,
                        available_cpus=cpu_limit, execute=isolated_bandwidth):
    if profile not in PROFILES:
        raise ValueError("unknown memory capacity profile")
    n, iterations = PROFILES[profile]
    env = environment()
    limit = min(available_cpus(), n)
    initial = worker_grid(limit, env.get("physical_cpus"))
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=False)
    report = {
        "kind": "memory-capacity-candidate", "revision": 1, "scored": False,
        "profile": profile, "environment": env, "cpu_limit": limit,
        "elements": n, "iterations": iterations, "array_bytes": 3 * 8 * n,
        "timed_scope": "threaded-two-pass-triad-wall-v1",
        "initial_worker_grid": initial, "confirm_repeats": CONFIRM_REPEATS,
        "state": "running", "trials": [], "confirmed": [], "best_confirmed": None,
    }

    def checkpoint():
        save_json(report, directory / "memory-capacity.json")

    def trial(workers, phase, index):
        print(f"Memory {phase}: {workers} workers", flush=True)
        raw = execute(n, iterations, workers)
        rate = bandwidth_metric(raw, n, iterations, workers)
        name = f"{phase}-{workers}-{index}.json"
        save_json(raw, directory / name)
        report["trials"].append({"phase": phase, "workers": workers,
            "bandwidth_bytes_s": rate, "status": raw.get("status"),
            "reason": raw.get("reason") if rate is None else None, "report": name})
        checkpoint()
        return rate

    checkpoint()
    try:
        screened, rates = set(), {}
        for workers in initial:
            screened.add(workers)
            rate = trial(workers, "screen", 1)
            if rate is not None:
                rates[workers] = rate
        for workers in refine_grid(screened, rates, limit):
            screened.add(workers)
            rate = trial(workers, "screen", 1)
            if rate is not None:
                rates[workers] = rate
        finalists = sorted(rates, key=lambda k: (-rates[k], k))[:2]
        samples = {k: [] for k in finalists}
        for i in range(CONFIRM_REPEATS):
            for k in (finalists if i % 2 == 0 else list(reversed(finalists))):
                samples[k].append(trial(k, "confirm", i + 1))
        for k in finalists:
            if all(v is not None for v in samples[k]):
                report["confirmed"].append({"workers": k,
                    "median_bandwidth_bytes_s": median(samples[k]),
                    "samples_bandwidth_bytes_s": samples[k]})
        if report["confirmed"]:
            report["best_confirmed"] = max(report["confirmed"],
                key=lambda r: (r["median_bandwidth_bytes_s"], -r["workers"]))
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
