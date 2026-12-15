"""Integrated fresh-series candidate; independent metric eligibility, no ranking upload."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from .capacity import run_capacity
from .process_evidence import PROCESS_PROTOCOL
from .comparison import identity, single_metric
from .cpu_scope import describe_cpu_scope
from .environment import metadata
from .memory_capacity import run_memory_capacity
from .native_capacity import run_native_capacity, NATIVE_PROTOCOL
from .registry import cases
from .runner import run_case, save_json
from .measurement_policy import SUITE_REVISION, execution_issue, timing_issue

PROFILES = ("standard", "extended")


def utc():
    return datetime.now(timezone.utc).isoformat()


def serial_metric(case, row):
    if (identity(row["case"]) != identity(case.metadata())
            or type(row.get("requested_native_threads")) is not int
            or row.get("requested_native_threads") != 1
            or row.get("requested_repeats") != 3
            or row.get("requested_warmup") is not True):
        return None, "serial_contract_mismatch"
    value,reason=single_metric(row)
    if value is None:
        return None,reason
    issue=execution_issue(case,row,1) or timing_issue(row)
    return (None,issue) if issue else (value,None)


def run_adaptive_suite(output_dir, timeout=1800, *,
                       environment=metadata, scope=describe_cpu_scope,
                       serial=run_case, process=run_capacity,
                       native=run_native_capacity, memory=run_memory_capacity):
    if type(timeout) is not int or timeout < 1:
        raise ValueError("positive integer timeout required")
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=False)
    env = environment()
    core = [c for c in cases() if c.profile == "standard"
            and c.category not in ("quantum-chemistry", "infrastructure")]
    lock = Path(__file__).resolve().parents[2] / "uv.lock"
    manifest = {
        "schema_version": 1, "kind": "adaptive-suite-candidate",
        "suite_revision": SUITE_REVISION, "scored": False,
        "environment": env, "cpu_scope": scope(),
        "lock_sha256": sha256(lock.read_bytes()).hexdigest() if lock.is_file() else None,
        "started_utc": utc(), "state": "running", "stages": [],
        "plan": {"core_cases": [c.metadata() for c in core],
                 "core_threads": 1, "core_repeats": 3, "core_warmup": True,
                 "native_profiles": list(PROFILES), "memory_profiles": list(PROFILES),
                 "native_protocol": NATIVE_PROTOCOL,
                 "process_case": "QD02/quick", "process_evidence_protocol":PROCESS_PROTOCOL,
                 "core_native_timeout_s": timeout,
                 "process_worker_timeout_s": timeout,
                 "memory_trial_timeout_s": 300},
    }
    start = perf_counter()

    def checkpoint():
        save_json(manifest, root / "manifest.json")

    def stage(name, action):
        entry = {"name": name, "state": "running"}
        manifest["stages"].append(entry)
        checkpoint()
        print(f"=== {name} ===", flush=True)
        stage_start = perf_counter()
        try:
            entry.update(action())
            if entry.get("state") == "interrupted":
                raise KeyboardInterrupt
        except KeyboardInterrupt:
            entry["state"] = "interrupted"
            raise
        except (OSError, RuntimeError, ValueError, MemoryError) as exc:
            # Preserve earlier independent results and expose an explicit failure.
            # Do not publish exception text, which may contain private paths.
            entry.update(state="error", reason=type(exc).__name__)
        finally:
            entry["wall_s"] = perf_counter() - stage_start
            checkpoint()

    def core_action():
        report = {"schema_version": 1, "environment": env, "cases": []}
        valid = 0
        for c in core:
            print(f"Core {c.id}", flush=True)
            row = serial(c, repeats=3, threads=1, timeout=timeout, warmup=True)
            value, reason = serial_metric(c, row)
            report["cases"].append({"result": row, "median_s": value,
                                    "reason": reason})
            valid += value is not None
            save_json(report, root / "core.json")
        return {"state": "completed" if valid == len(core) else
                "partial" if valid else "unavailable", "valid": valid,
                "expected": len(core), "report": "core.json"}

    def capacity_action():
        report = process(root / "process", timeout)
        return {"state": report["state"], "report": "process/capacity.json",
                "valid": int(report["best_confirmed"] is not None), "expected": 1}

    def native_action(profile):
        report = native(root / f"native-{profile}", profile, timeout)
        count = sum(r["best_confirmed"] is not None for r in report["cases"])
        return {"state": report["state"], "valid": count, "expected": 3,
                "report": f"native-{profile}/native-capacity.json"}

    def memory_action(profile):
        report = memory(root / f"memory-{profile}", profile)
        return {"state": report["state"], "report": f"memory-{profile}/memory-capacity.json",
                "valid": int(report["best_confirmed"] is not None), "expected": 1}

    checkpoint()
    try:
        stage("core", core_action)
        stage("process", capacity_action)
        for profile in PROFILES:
            stage(f"native-{profile}", lambda p=profile: native_action(p))
            stage(f"memory-{profile}", lambda p=profile: memory_action(p))
        complete = all(s["state"] == "completed" for s in manifest["stages"])
        any_valid = any(s.get("valid", 0) > 0 for s in manifest["stages"])
        manifest["state"] = "completed" if complete else "partial" if any_valid else "unavailable"
    except KeyboardInterrupt:
        manifest["state"] = "interrupted"
    except BaseException:
        manifest["state"] = "error"
        raise
    finally:
        after = environment()
        manifest["environment_after"] = after
        manifest["environment_unchanged"] = after == env
        manifest["finished_utc"] = utc()
        manifest["wall_s"] = perf_counter() - start
        # Only portable relative JSON paths; never include local SQLite journals
        # or the manifest's own digest.
        manifest["files"] = {
            p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*.json")) if p != root / "manifest.json"
        }
        checkpoint()
    return manifest
