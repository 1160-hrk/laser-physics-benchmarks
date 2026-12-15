"""Bounded, offline fresh-series archive validation and metric projection.

Never extract ZIP paths or trust a submitted best-confirmed summary.
The projection is provisional consistency evidence, not authenticated timing.
"""
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import re
from statistics import median
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED

from .adaptive_suite import serial_metric
from .capacity import (worker_grid, refine_grid, SCREEN_SECONDS, CONFIRM_SECONDS,
                       CONFIRM_REPEATS)
from .comparison import identity, index_configs, parallel_metric, positive, require
from .guidance import NATIVE_PROBES, pool_state
from .memory_capacity import PROFILES, TRIAL_TIMEOUT, bandwidth_metric
from .native_capacity import (trial_metric, trial_settings, expensive, finalists_for,
                              NATIVE_PROTOCOL, NATIVE_REVISION)
from .registry import cases, get_case
from .release_review import environment_review
from .parallel import WORKER_HEADROOM
from .measurement_policy import SUITE_REVISION
from .process_evidence import metric as process_metric, PROCESS_PROTOCOL, CAPACITY_REVISION

MAX_ARCHIVE = 32 * 1024**2
MAX_EXPANDED = 128 * 1024**2
MAX_MEMBER = 8 * 1024**2
MAX_MEMBERS = 1024
MAX_CPUS = 1024
HASH = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
NAME = re.compile(
    r"(?:manifest|core)\.json|"
    r"process/(?:capacity|(?:screen|confirm)-[1-9][0-9]{0,3}-[123])\.json|"
    r"native-(?:standard|extended)/(?:native-capacity|NM0[124]-(?:screen|confirm)-[1-9][0-9]{0,3}-[123])\.json|"
    r"memory-(?:standard|extended)/(?:memory-capacity|(?:screen|confirm)-[1-9][0-9]{0,3}-[123])\.json"
)
STAGES = ("core", "process", "native-standard", "memory-standard",
          "native-extended", "memory-extended")


def parse_json(raw):
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            require(k not in obj, "duplicate JSON key")
            obj[k] = v
        return obj
    def finite(token):
        value = float(token)
        require(math.isfinite(value), "nonfinite JSON number")
        return value
    def invalid(token):
        raise ValueError("nonfinite JSON constant")
    obj = json.loads(raw, object_pairs_hook=unique, parse_float=finite,
                     parse_constant=invalid)
    require(isinstance(obj, dict), "expected JSON object")
    return obj


def read_archive(raw, *, name_pattern=NAME):
    require(isinstance(raw, bytes) and len(raw) <= MAX_ARCHIVE,
            "archive exceeds compressed limit")
    with ZipFile(BytesIO(raw)) as z:
        infos = z.infolist()
        names = [i.filename for i in infos]
        require(1 <= len(names) <= MAX_MEMBERS and len(names) == len(set(names))
                and "manifest.json" in names and all(name_pattern.fullmatch(n) for n in names),
                "invalid archive member list")
        require(all(not i.is_dir() and not i.flag_bits & 1
                    and i.compress_type in (ZIP_STORED, ZIP_DEFLATED)
                    and 0 < i.file_size <= MAX_MEMBER for i in infos)
                and sum(i.file_size for i in infos) <= MAX_EXPANDED,
                "archive exceeds member/expanded limits")
        data = {}
        for i in infos:
            with z.open(i) as f:
                content = f.read(MAX_MEMBER + 1)
            require(len(content) == i.file_size, "archive member size mismatch")
            data[i.filename] = content
    manifest = parse_json(data.pop("manifest.json"))
    require(manifest.get("files") == {k: sha256(v).hexdigest() for k, v in data.items()},
            "manifest file digests mismatch")
    return manifest, {k: parse_json(v) for k, v in data.items()}


def pack_directory(root, output):
    root, output = Path(root), Path(output)
    require(not output.exists(), "output already exists")
    with (root / "manifest.json").open("rb") as f:
        manifest_raw = f.read(MAX_MEMBER + 1)
    require(len(manifest_raw) <= MAX_MEMBER, "manifest too large")
    manifest = parse_json(manifest_raw)
    hashes = manifest.get("files")
    require(isinstance(hashes, dict) and len(hashes) < MAX_MEMBERS
            and all(NAME.fullmatch(k) and k != "manifest.json" for k in hashes),
            "invalid manifest paths")
    data = {"manifest.json": manifest_raw}
    total = len(manifest_raw)
    for name, digest in hashes.items():
        path = root / name
        require(path.resolve().is_relative_to(root.resolve()), "file outside result directory")
        with path.open("rb") as f:
            raw = f.read(MAX_MEMBER + 1)
        total += len(raw)
        require(0 < len(raw) <= MAX_MEMBER and total <= MAX_EXPANDED
                and sha256(raw).hexdigest() == digest, "invalid result file or digest")
        data[name] = raw
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as z:
        for name, raw in sorted(data.items()):
            z.writestr(name, raw)
    raw = buffer.getvalue()
    read_archive(raw)
    with output.open("xb") as f:
        f.write(raw)


def checked_limit(n, ceiling):
    require(type(n) is int and 1 <= n <= ceiling <= MAX_CPUS,
            "invalid CPU search limit")
    return n


def checked_policy(report, kind, env, revision=1):
    require(report.get("kind") == kind and report.get("revision") == revision
            and report.get("scored") is False and report.get("environment") == env,
            "incompatible metric report")


def safe_value(value):
    return value if positive(value) and 1e-12 <= value <= 1e18 else None


def replay_search(initial, limit, physical, trial, higher=True):
    """Reconstruct deterministic search and independent confirmations from raw trials."""
    expected = worker_grid(limit, physical)
    require(initial == expected, "search grid mismatch")
    rates = {}
    tested = set()
    for n in expected:
        tested.add(n)
        value = safe_value(trial(n, "screen", 1))
        if value is not None:
            rates[n] = value if higher else 1 / value
    for n in refine_grid(tested, rates, limit):
        tested.add(n)
        value = safe_value(trial(n, "screen", 1))
        if value is not None:
            rates[n] = value if higher else 1 / value
    finalists = sorted(rates, key=lambda n: (-rates[n], n))[:2]
    valid = []
    for n in finalists:
        samples = [safe_value(trial(n, "confirm", i + 1)) for i in range(CONFIRM_REPEATS)]
        if all(v is not None for v in samples):
            valid.append({"parallelism": n, "value": median(samples), "samples": samples})
    if not valid:
        return None
    best = min(valid, key=lambda r: (-r["value"] if higher else r["value"], r["parallelism"]))
    return {**best, "confirmations": valid}


def inspect_archive(raw, *, approved_commit, approved_lock):
    require(isinstance(approved_commit, str) and COMMIT.fullmatch(approved_commit)
            and isinstance(approved_lock, str) and HASH.fullmatch(approved_lock),
            "explicit reviewed commit and lock required")
    m, files = read_archive(raw)
    require(m.get("schema_version") == 1 and m.get("kind") == "adaptive-suite-candidate"
            and m.get("suite_revision") == SUITE_REVISION and m.get("scored") is False
            and m.get("state") in ("completed", "partial"),
            "not a finalized fresh-series candidate")
    env = m["environment"]
    require(isinstance(env, dict) and m.get("environment_after") == env
            and m.get("environment_unchanged") is True, "environment drift")
    errors, _ = environment_review(env)
    require(not errors, "unsupported measurement environment")
    require(env["git"]["commit"] == approved_commit and m.get("lock_sha256") == approved_lock,
            "measurement provenance mismatch")
    ceiling = checked_limit(env["logical_cpus"], MAX_CPUS)
    physical = env.get("physical_cpus")
    require(physical is None or type(physical) is int and 1 <= physical <= ceiling,
            "invalid physical CPU count")
    limit = checked_limit(m["cpu_scope"]["search_cpu_limit"], ceiling)
    plan = m["plan"]
    core = {c.id: c for c in cases() if c.profile == "standard"
            and c.category not in ("quantum-chemistry", "infrastructure")}
    require(plan["core_cases"] == [c.metadata() for c in core.values()]
            and plan["core_threads"] == 1 and plan["core_repeats"] == 3
            and plan["core_warmup"] is True
            and plan["native_profiles"] == ["standard", "extended"]
            and plan["native_protocol"] == NATIVE_PROTOCOL
            and plan["memory_profiles"] == ["standard", "extended"]
            and plan["process_case"] == "QD02/quick"
            and plan["process_evidence_protocol"] == PROCESS_PROTOCOL
            and plan["memory_trial_timeout_s"] == TRIAL_TIMEOUT,
            "incompatible measurement plan")
    timeout = plan["core_native_timeout_s"]
    require(type(timeout) is int and timeout == 1800
            and plan["process_worker_timeout_s"] == timeout, "unsupported trial timeout")
    stages = m["stages"]
    require(isinstance(stages, list) and [s["name"] for s in stages] == list(STAGES),
            "incomplete stage plan")
    metrics = {}
    def metric(name, unit, direction, action):
        try:
            row = action()
            if row is not None and safe_value(row.get("value")) is not None:
                metrics[name] = {**row, "unit": unit, "direction": direction,
                                 "state": "valid"}
                return
            reason = "no_valid_measurement"
        except (KeyError, IndexError, TypeError, ValueError, AttributeError, OverflowError):
            reason = "missing_or_incompatible_evidence"
        metrics[name] = {"state": "unavailable", "value": None, "unit": unit,
                         "direction": direction, "reason": reason}

    def core_value(ident):
        obj = files["core.json"]
        require(obj["schema_version"] == 1 and obj["environment"] == env,
                "core environment mismatch")
        rows = [x["result"] for x in obj["cases"] if x["result"]["case"]["id"] == ident]
        require(len(rows) == 1, "missing or duplicate core record")
        row = rows[0]
        require(row.get("timeout_s") == timeout,
                "core execution policy mismatch")
        value, _ = serial_metric(core[ident], row)
        return {"value": value, "parallelism": 1, "samples": row.get("times_s")}
    for ident in core:
        metric("core/" + ident, "s", "lower", lambda ident=ident: core_value(ident))

    def process_value():
        report = files["process/capacity.json"]
        checked_policy(report, "cpu-capacity-candidate", env, CAPACITY_REVISION)
        case = get_case("QD02", "quick")
        require(identity(report["case"]) == identity(case.metadata())
                and report["cpu_limit"] == limit and report["timeout_s"] == timeout
                and report["screen_seconds"] == SCREEN_SECONDS
                and report["confirm_seconds"] == CONFIRM_SECONDS
                and report["confirm_repeats"] == CONFIRM_REPEATS
                and report["timed_scope"] == "warm-job-batch-wall-v1"
                and report["process_evidence_protocol"]==PROCESS_PROTOCOL,
                "process protocol mismatch")
        feasible = checked_limit(report["feasible_worker_limit"], limit)
        admit = report["initial_admission"]
        available = admit["available_bytes"]
        per_worker = case.estimated_bytes + WORKER_HEADROOM
        require(type(available) is int and available > 0
                and admit["estimated_bytes_per_worker"] == per_worker
                and admit["memory_budget_bytes"] == available // 2
                and admit["cpu_limit"] == limit
                and admit["workers"] == feasible == min(limit, available // 2 // per_worker),
                "inconsistent memory admission")
        def trial(n, phase, i):
            raw = files[f"process/{phase}-{n}-{i}.json"]
            target = SCREEN_SECONDS if phase == "screen" else CONFIRM_SECONDS
            require(raw["id"] == "EN02" and raw["revision"] == 1
                    and raw["mode"] == "endurance" and raw["environment"] == env
                    and raw["variant_scheme"] is None and raw["target_jobs"] is None
                    and raw["target_active_s"] == target and raw["timeout_s"] == timeout
                    and raw["timed_scope"] == "warm-job-batch-wall-v1"
                    and raw["worker_options"] == [str(n)]
                    and identity(raw["case"]) == identity(case.metadata()),
                    "process trial mismatch")
            config = index_configs(raw)
            require(set(config) == {str(n)}, "unexpected configuration")
            value, workers, _ = process_metric(raw, config[str(n)])
            if value is not None:
                require(config[str(n)]["segments"][0]["admission"]["cpu_limit"]==limit,
                        "trial CPU scope mismatch")
            return value if workers == n else None
        return replay_search(worker_grid(feasible, physical), feasible, physical, trial)
    metric("process/QD02", "jobs/s", "higher", process_value)

    def native_value(profile, ident):
        prefix = f"native-{profile}"
        report = files[f"{prefix}/native-capacity.json"]
        checked_policy(report, "native-capacity-candidate", env, NATIVE_REVISION)
        require(report["profile"] == profile and report["cpu_limit"] == limit
                and report["timeout_s"] == timeout and report["confirm_repeats"] == CONFIRM_REPEATS
                and report["protocol"] == NATIVE_PROTOCOL, "native protocol mismatch")
        case = get_case(ident, profile)
        def trial(n, phase, i):
            raw = files[f"{prefix}/{ident}-{phase}-{n}-{i}.json"]
            _, _, trial_timeout = trial_settings(case, phase, timeout)
            require(raw.get("timeout_s") == trial_timeout, "native timeout mismatch")
            value, _ = trial_metric(case, raw, n, phase)
            return raw["times_s"] if safe_value(value) is not None else None
        initial = worker_grid(limit, physical)
        require(report["initial_thread_grid"] == initial, "native search grid mismatch")
        rates, screened = {}, set()
        screening = []
        for n in initial:
            values = trial(n, "screen", 1)
            screened.add(n)
            value = values[0] if values else None
            screening.append({"parallelism": n, "value": value})
            if value is not None:
                rates[n] = 1/value
        for n in refine_grid(screened, rates, limit):
            values = trial(n, "screen", 1)
            value = values[0] if values else None
            screening.append({"parallelism": n, "value": value})
            if value is not None:
                rates[n] = 1/value
        finalists = finalists_for(rates)
        valid = []
        for n in finalists:
            groups = [trial(n, "confirm", i+1)
                      for i in range(1 if expensive(case) else CONFIRM_REPEATS)]
            if all(g is not None for g in groups):
                samples = [x for g in groups for x in g]
                if len(samples) == CONFIRM_REPEATS and all(safe_value(x) is not None for x in samples):
                    valid.append({"parallelism": n, "value": median(samples), "samples": samples})
        if not valid:
            return None
        best = min(valid, key=lambda r: (r["value"], r["parallelism"]))
        baseline = next((r for r in valid if r["parallelism"] == 1), None)
        return {**best, "screening": screening, "confirmations": valid,
                "baseline_value": baseline["value"] if baseline else None,
                "speedup_vs_confirmed_one": baseline["value"]/best["value"] if baseline else None,
                "native_protocol": NATIVE_PROTOCOL}

    def memory_value(profile):
        prefix = f"memory-{profile}"
        report = files[f"{prefix}/memory-capacity.json"]
        checked_policy(report, "memory-capacity-candidate", env)
        n, it = PROFILES[profile]
        require(report["profile"] == profile and report["cpu_limit"] == limit
                and report["elements"] == n and report["iterations"] == it
                and report["array_bytes"] == 24*n
                and report["confirm_repeats"] == CONFIRM_REPEATS
                and report["timed_scope"] == "threaded-two-pass-triad-wall-v1",
                "memory protocol mismatch")
        def trial(k, phase, i):
            raw = files[f"{prefix}/{phase}-{k}-{i}.json"]
            require(raw.get("timeout_s") == TRIAL_TIMEOUT, "memory timeout mismatch")
            return bandwidth_metric(raw, n, it, k)
        return replay_search(report["initial_worker_grid"], limit, physical, trial)

    for profile in ("standard", "extended"):
        for ident in NATIVE_PROBES:
            metric(f"native-{profile}/{ident}", "s", "lower",
                   lambda p=profile, i=ident: native_value(p, i))
        metric(f"memory-{profile}/triad", "bytes/s", "higher",
               lambda p=profile: memory_value(p))
    count = sum(r["state"] == "valid" for r in metrics.values())
    return {"kind": "adaptive-metric-projection", "revision": 1, "scored": False,
            "commit": approved_commit, "lock_sha256": approved_lock,
            "archive_sha256": sha256(raw).hexdigest(), "cpu_scope": m["cpu_scope"],
            "machine": {k: env.get(k) for k in ("system", "architecture", "cpu_model",
                        "logical_cpus", "physical_cpus", "ram_bytes", "wsl")},
            "valid": count, "expected": len(metrics), "metrics": metrics}


def compare_projections(reference, candidate):
    """Fresh-reference ratios only; complete groups or no group index."""
    require(reference["kind"] == candidate["kind"] == "adaptive-metric-projection"
            and reference["revision"] == candidate["revision"] == 1
            and reference["commit"] == candidate["commit"]
            and reference["lock_sha256"] == candidate["lock_sha256"]
            and set(reference["metrics"]) == set(candidate["metrics"]),
            "incompatible fresh projections")
    scores, groups = {}, {}
    for name, ref in reference["metrics"].items():
        row = candidate["metrics"][name]
        group = name.split("/")[0]
        groups.setdefault(group, [])
        require(ref["unit"] == row["unit"] and ref["direction"] == row["direction"],
                "metric contract mismatch")
        index = None
        if (ref["state"] == row["state"] == "valid"
                and safe_value(ref["value"]) is not None and safe_value(row["value"]) is not None):
            ratio = ref["value"] / row["value"] if ref["direction"] == "lower" else row["value"] / ref["value"]
            index = 1000 * ratio
        scores[name] = index
        groups[group].append(index)
    return {"kind": "adaptive-comparison", "revision": 1, "scored": False,
            "reference_archive_sha256": reference["archive_sha256"],
            "candidate_archive_sha256": candidate["archive_sha256"],
            "indices": scores, "groups": {
                name: {"valid": sum(v is not None for v in vals), "expected": len(vals),
                       "index": math.exp(math.fsum(math.log(v) for v in vals)/len(vals))
                       if all(v is not None for v in vals) else None}
                for name, vals in groups.items()}}
