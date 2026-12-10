"""Candidate workload-specific native-thread capacity, independent of process throughput."""
from pathlib import Path
from statistics import median

from .capacity import worker_grid, refine_grid
from .comparison import identity, single_metric
from .environment import metadata
from .guidance import NATIVE_PROBES, pool_state
from .parallel import cpu_limit
from .registry import get_case
from .runner import run_case, save_json

CONFIRM_REPEATS = 3


def trial_metric(case, row, threads):
    if (identity(row["case"]) != identity(case.metadata())
            or row.get("requested_native_threads") != threads
            or row.get("requested_repeats") != 1
            or row.get("requested_warmup") is not True):
        return None, "trial_contract_mismatch"
    return single_metric(row)


def run_native_capacity(output_dir, profile="standard", timeout=300, *,
                        environment=metadata, available_cpus=cpu_limit, execute=run_case):
    if profile not in ("standard", "extended") or timeout <= 0:
        raise ValueError("native capacity requires standard/extended and positive timeout")
    env = environment()
    limit = available_cpus()
    initial = worker_grid(limit, env.get("physical_cpus"))
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=False)
    report = {
        "kind": "native-capacity-candidate", "revision": 1, "scored": False,
        "profile": profile, "environment": env, "cpu_limit": limit,
        "initial_thread_grid": initial, "timeout_s": timeout,
        "confirm_repeats": CONFIRM_REPEATS, "state": "running", "cases": [],
    }

    def checkpoint():
        save_json(report, directory / "native-capacity.json")

    checkpoint()
    try:
        for ident in NATIVE_PROBES:
            case = get_case(ident, profile)
            result = {"case": case.metadata(), "trials": [], "confirmed": [],
                      "best_confirmed": None, "state": "running"}
            report["cases"].append(result)

            def trial(n, phase, index):
                print(f"Native {ident} {phase}: {n} requested threads", flush=True)
                raw = execute(case, repeats=1, threads=n, timeout=timeout, warmup=True)
                elapsed, reason = trial_metric(case, raw, n)
                name = f"{ident}-{phase}-{n}-{index}.json"
                save_json(raw, directory / name)
                result["trials"].append({
                    "phase": phase, "requested_threads": n, "median_s": elapsed,
                    "reason": reason, "pool_state": pool_state(raw), "report": name,
                })
                checkpoint()
                return elapsed

            screened, rates = set(), {}
            for n in initial:
                screened.add(n)
                elapsed = trial(n, "screen", 1)
                if elapsed is not None:
                    rates[n] = 1 / elapsed
            for n in refine_grid(screened, rates, limit):
                screened.add(n)
                elapsed = trial(n, "screen", 1)
                if elapsed is not None:
                    rates[n] = 1 / elapsed

            finalists = sorted(rates, key=lambda n: (-rates[n], n))[:2]
            # Alternate finalist order within confirmation rounds to reduce
            # systematic drift caused by always running one finalist first.
            samples = {n: [] for n in finalists}
            for i in range(CONFIRM_REPEATS):
                order = finalists if i % 2 == 0 else list(reversed(finalists))
                for n in order:
                    samples[n].append(trial(n, "confirm", i + 1))
            for n in finalists:
                if all(v is not None for v in samples[n]):
                    result["confirmed"].append({
                        "requested_threads": n, "median_s": median(samples[n]),
                        "samples_s": samples[n],
                    })
            if result["confirmed"]:
                result["best_confirmed"] = min(result["confirmed"],
                    key=lambda r: (r["median_s"], r["requested_threads"]))
                result["state"] = "completed"
            else:
                result["state"] = "unavailable"
                result["reason"] = "no_fully_valid_confirmation"
            checkpoint()
        count = sum(r["best_confirmed"] is not None for r in report["cases"])
        report["state"] = ("completed" if count == len(NATIVE_PROBES)
                           else "partial" if count else "unavailable")
        return report
    except KeyboardInterrupt:
        report["state"] = "interrupted"
        if report["cases"] and report["cases"][-1]["state"] == "running":
            report["cases"][-1]["state"] = "interrupted"
        raise
    except BaseException:
        report["state"] = "error"
        if report["cases"] and report["cases"][-1]["state"] == "running":
            report["cases"][-1]["state"] = "error"
        raise
    finally:
        checkpoint()
