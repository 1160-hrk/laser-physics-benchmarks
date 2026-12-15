"""Local fresh-series hardware rehearsal; no ranking connection or automatic upload."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from time import perf_counter

from first_run import preflight, ROOT
from laserbench.adaptive_suite import run_adaptive_suite
from laserbench.adaptive_validation import pack_directory, inspect_archive, COMMIT
from laserbench.comparison import require
from laserbench.runner import save_json


def utc():
    return datetime.now(timezone.utc).isoformat()


def summarize(projections):
    """Descriptive repeatability, never select the fastest run as a reference."""
    if not projections:
        return {}
    keys = set(projections[0]["metrics"])
    require(all(set(p["metrics"]) == keys for p in projections), "incompatible metric sets")
    summary = {}
    for key in sorted(keys):
        rows = [p["metrics"][key] for p in projections]
        values = [r["value"] for r in rows if r["state"] == "valid"]
        summary[key] = {
            "unit": rows[0]["unit"], "valid_runs": len(values), "total_runs": len(rows),
            "values": [r["value"] if r["state"] == "valid" else None for r in rows],
            "selected_parallelism": [r.get("parallelism") for r in rows],
            "median": median(values) if values else None,
            "max_to_min_ratio": max(values)/min(values) if len(values) >= 2 else None,
        }
    return summary


def calibrate(directory, commit, *, repeats=2, ac="unknown", power_mode="unknown",
              root=ROOT, check=preflight, execute=run_adaptive_suite):
    root = Path(root).resolve()
    directory = Path(directory).resolve()
    require(isinstance(commit, str) and COMMIT.fullmatch(commit), "explicit full reviewed commit required")
    require(type(repeats) is int and 1 <= repeats <= 3, "choose 1 to 3 complete suite runs")
    require(ac in ("yes", "no", "unknown") and power_mode in
            ("normal", "performance", "power-saving", "unknown"), "invalid declared conditions")
    require(not directory.is_relative_to(root), "use a new output directory outside the checkout")
    env = check(root, False)
    require(env["commit"] == commit, "checkout does not match requested measurement commit")
    directory.mkdir(parents=True, exist_ok=False)
    report = {"kind": "adaptive-hardware-calibration", "revision": 1, "scored": False,
              "started_utc": utc(), "commit": commit, "lock_sha256": env["lock_sha256"],
              "environment": env, "conditions_self_reported": {"ac": ac, "power_mode": power_mode},
              "requested_runs": repeats, "runs": [], "state": "running",
              "reference_selected": False, "metrics": {}}
    projections = []
    start = perf_counter()
    def checkpoint():
        report["metrics"] = summarize(projections)
        save_json(report, directory/"calibration.json")
    checkpoint()
    try:
        for i in range(1, repeats+1):
            require(check(root, False) == env, "preflight changed between runs")
            name = f"run-{i:02d}"
            path = directory/name
            entry = {"run": i, "directory": name, "state": "running"}
            report["runs"].append(entry)
            checkpoint()
            print(f"=== Fresh adaptive calibration {i}/{repeats} ===", flush=True)
            t0 = perf_counter()
            m = execute(path)
            entry.update(state=m["state"], wall_s=perf_counter()-t0, cpu_scope=m["cpu_scope"])
            archive = path/"adaptive.zip"
            pack_directory(path, archive)
            entry["archive"] = name+"/adaptive.zip"
            if m["state"] == "interrupted":
                report["state"] = "interrupted"
                break
            if m["state"] in ("completed", "partial"):
                try:
                    p = inspect_archive(archive.read_bytes(), approved_commit=commit,
                                        approved_lock=env["lock_sha256"])
                except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
                    entry.update(state="validation_error", reason=type(exc).__name__)
                else:
                    entry.update(valid=p["valid"], expected=p["expected"],
                                 archive_sha256=p["archive_sha256"],
                                 reference_candidate=p["valid"] == p["expected"] == 25)
                    projections.append(p)
                    save_json(p, path/"projection.json")
            checkpoint()
        else:
            report["state"] = ("completed" if len(projections)==repeats and
                                all(p["valid"]==25 for p in projections) else
                                "partial" if any(p["valid"]>0 for p in projections) else "unavailable")
    except KeyboardInterrupt:
        report["state"] = "interrupted"
    except BaseException:
        report["state"] = "error"
        raise
    finally:
        report["finished_utc"] = utc()
        report["wall_s"] = perf_counter()-start
        checkpoint()
        print("Local calibration report: "+str(directory/"calibration.json"), flush=True)
    return report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--commit", required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--repeats", type=int, default=2, choices=(1,2,3))
    p.add_argument("--ac", choices=("yes","no","unknown"), default="unknown")
    p.add_argument("--power-mode", choices=("normal","performance","power-saving","unknown"), default="unknown")
    a = p.parse_args(argv)
    try:
        r = calibrate(a.output_dir, a.commit, repeats=a.repeats, ac=a.ac, power_mode=a.power_mode)
    except (OSError, ValueError, KeyError) as exc:
        p.error(str(exc))
    return 130 if r["state"]=="interrupted" else 0 if r["state"] in ("completed","partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
