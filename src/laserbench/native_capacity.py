"""Candidate workload-specific native-thread capacity, independent of process throughput."""
from pathlib import Path
from statistics import median

from .capacity import worker_grid, refine_grid
from .comparison import identity, single_metric, positive
from .environment import metadata
from .guidance import NATIVE_PROBES, pool_state
from .parallel import cpu_limit
from .registry import get_case
from .runner import run_case, save_json
from .measurement_policy import execution_issue, timing_issue

CONFIRM_REPEATS = 3
NATIVE_REVISION = 3
NATIVE_PROTOCOL = "full-size-screen-confirm-v3"


def expensive(case):
    # Fixed workload-based rule, never dependent on hardware timing.
    return case.id == "NM02" and case.profile == "extended"


def trial_settings(case, phase, timeout):
    if phase == "screen":
        return 1, not expensive(case), timeout
    if phase == "confirm":
        # Keep independent launches for inexpensive kernels; amortize the
        # full-sized warmup of the expensive eigensystem only.
        return (CONFIRM_REPEATS, True, 2 * timeout) if expensive(case) else (1, True, timeout)
    raise ValueError("unknown native trial phase")


def finalists_for(rates):
    # Always confirm the baseline, even if screening was invalid.
    return sorted({1, *sorted(rates, key=lambda n: (-rates[n], n))[:2]})


def trial_metric(case, row, threads, phase="screen"):
    repeats, warmup, _ = trial_settings(case, phase, 1)
    if (identity(row["case"]) != identity(case.metadata())
            or type(row.get("requested_native_threads")) is not int
            or row.get("requested_native_threads") != threads
            or row.get("requested_repeats") != repeats
            or row.get("requested_warmup") is not warmup):
        return None, "trial_contract_mismatch"
    value, reason = single_metric(row)
    if value is None:
        return None, reason
    issue=execution_issue(case,row,threads,native=True) or timing_issue(row)
    return (None,issue) if issue else (value,None)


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
        "kind": "native-capacity-candidate", "revision": NATIVE_REVISION, "scored": False,
        "protocol": NATIVE_PROTOCOL,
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
                repeats, warmup, trial_timeout = trial_settings(case, phase, timeout)
                raw = execute(case, repeats=repeats, threads=n, timeout=trial_timeout, warmup=warmup)
                elapsed, reason = trial_metric(case, raw, n, phase)
                name = f"{ident}-{phase}-{n}-{index}.json"
                save_json(raw, directory / name)
                result["trials"].append({
                    "phase": phase, "requested_threads": n, "median_s": elapsed,
                    "reason": reason, "pool_state": pool_state(raw), "report": name,
                })
                checkpoint()
                return elapsed, (raw["times_s"] if elapsed is not None else None)

            screened, rates = set(), {}
            for n in initial:
                screened.add(n)
                elapsed, _ = trial(n, "screen", 1)
                if elapsed is not None:
                    rates[n] = 1 / elapsed
            for n in refine_grid(screened, rates, limit):
                screened.add(n)
                elapsed, _ = trial(n, "screen", 1)
                if elapsed is not None:
                    rates[n] = 1 / elapsed

            finalists = finalists_for(rates)
            result["finalists"] = finalists
            # Independent launches and alternating order for ordinary cases.
            # For the expensive fixed workload, use one warm worker per
            # finalist, regenerating and validating the input each repetition.
            samples = {n: [] for n in finalists}
            rounds = 1 if expensive(case) else CONFIRM_REPEATS
            for i in range(rounds):
                order = finalists if i % 2 == 0 else list(reversed(finalists))
                for n in order:
                    value, raw_times = trial(n, "confirm", i + 1)
                    if value is None:
                        samples[n].append(None)
                    else:
                        samples[n].extend(raw_times)
            for n in finalists:
                if len(samples[n]) == CONFIRM_REPEATS and all(v is not None for v in samples[n]):
                    result["confirmed"].append({
                        "requested_threads": n, "median_s": median(samples[n]),
                        "samples_s": samples[n],
                    })
            result["baseline_confirmed"] = next(
                (row for row in result["confirmed"] if row["requested_threads"] == 1), None)
            if result["confirmed"]:
                result["best_confirmed"] = min(result["confirmed"],
                    key=lambda r: (r["median_s"], r["requested_threads"]))
                baseline = result["baseline_confirmed"]
                result["speedup_vs_confirmed_one"] = (
                    baseline["median_s"] / result["best_confirmed"]["median_s"] if baseline else None)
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
