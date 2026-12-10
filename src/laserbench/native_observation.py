"""Privacy-preserving observations of native builds and measured process CPU time.

Build metadata identifies the configured dependency, not the actual number
of threads executing a kernel. Process CPU time includes all host threads,
not accelerator occupancy, and is not a hardware counter.
"""
from functools import lru_cache
import math
import re

FAMILIES = ("accelerate", "openblas", "mkl", "blis", "flexiblas", "atlas", "netlib", "nvpl")


def dependency_info(config, component):
    deps = config.get("Build Dependencies") if isinstance(config, dict) else None
    row = deps.get(component) if isinstance(deps, dict) else None
    if not isinstance(row, dict):
        return {"family": "unknown", "version": None}
    name = row.get("name")
    name = name.lower() if isinstance(name, str) else ""
    # Recognize names, never export paths, compiler arguments or free-form build data.
    # FlexiBLAS may dispatch to another backend, so this is a build identity only.
    family = next((f for f in FAMILIES if re.search(r"(?:^|[^a-z])"+f+r"(?:[^a-z]|$)", name)), None)
    if family is None and "openblas" in name:
        family = "openblas"  # scipy-openblas wheels may use concatenated suffixes
    if family is None and name in ("blas", "lapack"):
        family = "generic"
    version = row.get("version")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9][0-9A-Za-z.+_-]{0,39}", version):
        version = None
    return {"family": family or "unknown", "version": version}


@lru_cache(maxsize=1)
def build_dependencies():
    import numpy
    import scipy
    result = {}
    for name, module in (("numpy", numpy), ("scipy", scipy)):
        try:
            config = module.show_config(mode="dicts")
        except (AttributeError, TypeError, ValueError, RuntimeError):
            config = None
        result[name] = {key: dependency_info(config, key) for key in ("blas", "lapack")}
    return result


def observe(builds, pools, requested):
    """Classify evidence, not compliance inferred from an absent pool."""
    families = {v["family"] for lib in builds.values() for v in lib.values()}
    if not pools:
        state = "unobserved_accelerate_build" if "accelerate" in families else "unobserved"
    elif any(type(p.get("num_threads")) is not int for p in pools):
        state = "incomplete_report"
    elif any(p["num_threads"] != requested for p in pools):
        state = "reported_mismatch"
    elif "accelerate" in families:
        state = "partial_report_accelerate_build"
    else:
        state = "reported_match"
    return {"build_dependencies": builds, "requested_threads": requested,
            "pool_observation": state,
            "cpu_time_scope": "process-all-threads-compute-v1",
            "control_verified": False}


def cpu_sample(cpu_ns, wall_ns):
    if type(cpu_ns) is not int or type(wall_ns) is not int or cpu_ns < 0 or wall_ns <= 0:
        return {"process_cpu_s": None, "cpu_equivalent": None}
    ratio = cpu_ns / wall_ns
    return {"process_cpu_s": cpu_ns / 1e9, "cpu_equivalent": ratio if math.isfinite(ratio) else None}
