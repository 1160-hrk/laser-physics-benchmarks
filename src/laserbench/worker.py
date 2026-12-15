"""Execute one case in a fresh process. JSON is the only stdout protocol."""
import argparse
import json
import os
import sys
import traceback
from pathlib import Path
from contextlib import redirect_stdout
from contextlib import nullcontext
from statistics import median
from time import perf_counter_ns, process_time_ns

from .environment import peak_rss
from .registry import get_case


def execute(case, repeats, warmup, diagnostic=False, diagnostic_memory_mb=None):
    if diagnostic_memory_mb is not None and not diagnostic:
        raise ValueError("memory override requires chemistry diagnostics")
    if diagnostic:
        from .chemistry_diagnostics import diagnostic_case
        case=diagnostic_case(case,diagnostic_memory_mb)
    if case.backend == "pyscf":
        import importlib.util
        from importlib.metadata import version
        if importlib.util.find_spec("pyscf") is None:
            return {"status": "skipped", "reason": "optional_pyscf_not_installed"}
        if version("pyscf") != case.parameters["pyscf_version"]:
            return {"status": "skipped", "reason": "optional_pyscf_version_mismatch"}
        # Scratch and configuration belong to the parent and survive
        # until the worker has exited and all native handles are closed.
        from pyscf import lib, gto, scf, dft, mp, ao2mo
        lib.num_threads(int(os.environ.get("LASERBENCH_NATIVE_THREADS", "1")))
        result = _with_thread_limits(case, repeats, warmup)
        result["pyscf_threads"] = int(lib.num_threads())
        return result
    return _with_thread_limits(case, repeats, warmup)


def _with_thread_limits(case, repeats, warmup):
    numerical = case.category != "infrastructure"
    if numerical:
        # Load libraries outside the timed region and before applying pool limits.
        import numpy
        import scipy.fft
        import scipy.sparse
        import scipy.integrate
        import scipy.linalg
        import scipy.special
        import scipy.signal
        from threadpoolctl import threadpool_limits
        limit = int(os.environ.get("LASERBENCH_NATIVE_THREADS", "1"))
        context = threadpool_limits(limits=limit)
    else:
        context = nullcontext()
    with context:
        result = _execute(case, repeats, warmup, numerical)
        if case.timed_scope in ("chemistry-instrumented-v1","chemistry-memory-instrumented-v1"):
            from .chemistry_diagnostics import build_metadata
            result["diagnostic_build"]=build_metadata()
        return result


def _execute(case, repeats, warmup, numerical):
    timings = []
    checks = []
    setup = []
    validation = []
    cpu_samples = []
    trace_memory=case.timed_scope=="chemistry-memory-instrumented-v1"
    if trace_memory:
        from .chemistry_memory import memory_snapshot
    for i in range(repeats + int(warmup)):
        if trace_memory:
            memory={"before_prepare":memory_snapshot()}
        start = perf_counter_ns()
        prepared = case.prepare(dict(case.parameters))
        if trace_memory:
            memory["after_prepare"]=memory_snapshot()
        cpu0 = process_time_ns()
        t0 = perf_counter_ns()
        value = case.compute(prepared)
        t1 = perf_counter_ns()
        cpu1 = process_time_ns()
        if trace_memory:
            memory["after_compute"]=memory_snapshot()
        v0=perf_counter_ns() if trace_memory else t1
        check = case.validate(value)
        t2 = perf_counter_ns()
        if trace_memory:
            memory["after_validation"]=memory_snapshot()
            check["memory_lifecycle"]=memory
        is_warmup = warmup and i == 0
        checks.append({"warmup": is_warmup, **check})
        if not is_warmup:
            timings.append((t1 - t0) / 1e9)
            from .native_observation import cpu_sample
            cpu_samples.append(cpu_sample(cpu1 - cpu0, t1 - t0))
            setup.append((t0 - start) / 1e9)
            validation.append((t2 - v0) / 1e9)
        del prepared, value  # Do not retain arrays across repetitions.
        if trace_memory:
            memory["after_release"]=memory_snapshot()
        if check.get("passed") is not True:
            return {"status": "invalid", "reason": "numerical_validation_failed",
                    "checks": checks, "times_s": timings, "peak_rss": peak_rss()}
    pools = []
    if numerical:
        from threadpoolctl import threadpool_info
        pools = [{key: pool.get(key) for key in (
            "user_api", "internal_api", "num_threads", "version",
            "threading_layer", "architecture"
        )} for pool in threadpool_info()]
    observation = None
    if numerical:
        from .native_observation import build_dependencies, observe
        observation = observe(build_dependencies(), pools, int(os.environ.get("LASERBENCH_NATIVE_THREADS", "1")))
    return {
        "status": "passed", "reason": None, "checks": checks,
        "times_s": timings, "median_s": median(timings),
        "min_s": min(timings), "max_s": max(timings),
        "setup_times_s": setup, "validation_times_s": validation,
        "peak_rss": peak_rss(), "warmup": warmup,
        "effective_native_threads": None,
        "native_observation": observation,
        "compute_cpu_samples": cpu_samples,
        "native_threadpools": pools if numerical else None,
        "requested_fft_workers": int(os.environ.get("LASERBENCH_NATIVE_THREADS", "1")) if case.id in ("NM04", "NL01", "NL02", "OP02", "OP03", "LS02", "LS03") else None,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("case")
    p.add_argument("profile")
    p.add_argument("--repeats", type=int, required=True)
    p.add_argument("--warmup", type=int, choices=(0, 1), required=True)
    p.add_argument("--variant", type=int)
    p.add_argument("--custom-n",type=int)
    p.add_argument("--custom-side",type=int)
    p.add_argument("--tdse-bandwidth",type=float)
    p.add_argument("--tdse-duration",type=float)
    p.add_argument("--tdse-method")
    p.add_argument("--tdse-model")
    p.add_argument("--tdse-coupling",type=float)
    p.add_argument("--chemistry-diagnostic",action="store_true")
    p.add_argument("--diagnostic-memory-mb",type=int)
    a = p.parse_args()
    try:
        with redirect_stdout(sys.stderr):
            tdse_options=(a.tdse_bandwidth,a.tdse_duration,a.tdse_method,a.tdse_model,a.tdse_coupling)
            if a.profile!="custom-tdse" and any(x is not None for x in tdse_options):
                raise ValueError("TDSE options require custom-tdse profile")
            if a.profile=="custom-tdse":
                from .tdse_tuning import tdse_case, CHAIN
                if a.case!="QD01" or a.variant is not None or a.chemistry_diagnostic or a.diagnostic_memory_mb is not None or a.custom_side is not None:
                    raise ValueError("incompatible custom TDSE worker options")
                case=tdse_case(a.custom_n,a.tdse_bandwidth,a.tdse_duration,a.tdse_method,
                               a.tdse_model if a.tdse_model is not None else CHAIN,
                               a.tdse_coupling if a.tdse_coupling is not None else 1.)
            elif a.profile=="custom":
                from .custom_tuning import custom_case
                if a.variant is not None or a.chemistry_diagnostic or a.diagnostic_memory_mb is not None:
                    raise ValueError("incompatible custom worker options")
                case=custom_case(a.case,a.custom_n,a.custom_side)
            else:
                if a.custom_n is not None or a.custom_side is not None:
                    raise ValueError("custom dimensions require custom profile")
                case=get_case(a.case,a.profile,variant=a.variant)
            result = execute(case, a.repeats, bool(a.warmup), diagnostic=a.chemistry_diagnostic,
                             diagnostic_memory_mb=a.diagnostic_memory_mb)
    except Exception as exc:
        # Avoid exposing private filesystem paths from exception messages.
        result = {"status": "error", "reason": type(exc).__name__,
                  "error_frames": [
                      {"file": Path(frame.filename).name, "line": frame.lineno,
                       "function": frame.name}
                      for frame in traceback.extract_tb(exc.__traceback__)[-8:]
                  ]}
        if isinstance(exc, OSError):
            result["errno"] = exc.errno
            result["winerror"] = getattr(exc, "winerror", None)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
