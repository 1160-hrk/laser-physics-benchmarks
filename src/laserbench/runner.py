"""Parent-side isolation, thread policy, timeout and atomic JSON output."""
import json
import os
from pathlib import Path
from contextlib import nullcontext
import subprocess
import sys
import tempfile
from time import perf_counter, time

from .environment import metadata

THREAD_VARS = (
    "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS", "BLIS_NUM_THREADS", "NUMEXPR_NUM_THREADS",
    "LASERBENCH_NATIVE_THREADS",
)


def run_case(case, repeats=3, threads=1, timeout=300, warmup=True, isolate_interrupt=False,
             diagnostic=False, diagnostic_memory_mb=None):
    if repeats < 1 or threads < 1 or timeout <= 0:
        raise ValueError("repeats, threads and timeout must be positive")
    if case.profile=="custom":
        from .custom_tuning import custom_case
        expected=custom_case(case.id,case.parameters["n"],case.parameters.get("side"))
        if case.metadata()!=expected.metadata() or diagnostic or diagnostic_memory_mb is not None:
            raise ValueError("invalid custom worker contract")
    if case.profile=="custom-tdse":
        from .tdse_tuning import reconstruct
        if case.metadata()!=reconstruct(case.parameters).metadata() or diagnostic or diagnostic_memory_mb is not None:
            raise ValueError("invalid custom TDSE worker contract")
    case_info = case.metadata()
    estimated_bytes=case.estimated_bytes
    if diagnostic_memory_mb is not None and not diagnostic:
        raise ValueError("memory override requires chemistry diagnostics")
    if diagnostic:
        from .chemistry_diagnostics import diagnostic_case
        instrumented=diagnostic_case(case,diagnostic_memory_mb)
        case_info=instrumented.metadata()
        estimated_bytes=instrumented.estimated_bytes
    import psutil
    available = int(psutil.virtual_memory().available)
    # Preserve half of the currently available RAM; no adaptive resizing.
    budget = available // 2
    if estimated_bytes > budget:
        return {
            "status": "skipped", "reason": "estimated_memory_exceeds_budget",
            "case": case_info, "requested_native_threads": threads,
            "requested_repeats": repeats, "requested_warmup": warmup,
            "memory_available_bytes": available, "memory_budget_bytes": budget,
            "worker_wall_s": 0.0, "timeout_s": timeout,
        }
    env = dict(os.environ)
    env.update({key: str(threads) for key in THREAD_VARS})
    env.update({"OMP_DYNAMIC": "FALSE", "MKL_DYNAMIC": "FALSE"})
    start = perf_counter()
    cmd = [sys.executable, "-m", "laserbench.worker", case.id, case.profile,
           "--repeats", str(repeats), "--warmup", str(int(warmup))]
    if case.profile=="custom":
        cmd += ["--custom-n",str(case.parameters["n"])]
        if "side" in case.parameters:
            cmd += ["--custom-side",str(case.parameters["side"])]
    if case.profile=="custom-tdse":
        cmd += ["--custom-n",str(case.parameters["n"]),
                "--tdse-bandwidth",str(case.parameters["bandwidth"]),
                "--tdse-duration",str(case.parameters["duration"]),
                "--tdse-method",case.parameters["method"]]
        if "model" in case.parameters:
            cmd += ["--tdse-model",case.parameters["model"],"--tdse-coupling",str(case.parameters["coupling"])]
    if diagnostic:
        cmd.append("--chemistry-diagnostic")
    if diagnostic_memory_mb is not None:
        cmd += ["--diagnostic-memory-mb",str(diagnostic_memory_mb)]
    if "sweep_variant" in case.parameters:
        cmd += ["--variant", str(case.parameters["sweep_variant"])]
    # Isolate worker from parent Ctrl-C; timeout still kills the direct child.
    process_group = {}
    if isolate_interrupt:
        process_group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
                         if os.name == "nt" else {"start_new_session": True})
    try:
        # Own scratch in the parent. On Windows native libraries can hold
        # handles until process exit, so never delete from inside the worker.
        scratch_context = (tempfile.TemporaryDirectory(prefix="laserbench-chem-")
                           if case.backend == "pyscf" else nullcontext())
        with scratch_context as scratch:
            if scratch is not None:
                config = Path(scratch) / "pyscf_config.py"
                config.write_text("scf_hf_SCF_mute_chkfile = True\n", encoding="utf-8")
                env.update(PYSCF_CONFIG_FILE=str(config), PYSCF_TMPDIR=scratch,
                           TMPDIR=scratch, TMP=scratch, TEMP=scratch)
            process = subprocess.run(cmd, env=env, capture_output=True, text=True,
                                     encoding="utf-8", errors="replace", timeout=timeout, **process_group)
        if process.returncode:
            result = {"status": "error", "reason": "worker_exit",
                      "returncode": process.returncode}
        else:
            result = json.loads(process.stdout)
            if not isinstance(result, dict) or result.get("status") not in (
                "passed", "invalid", "error", "skipped", "timeout"
            ):
                result = {"status": "error", "reason": "invalid_worker_protocol"}
    except subprocess.TimeoutExpired:
        result = {"status": "timeout", "reason": "worker_wall_timeout"}
    except (OSError, ValueError):
        result = {"status": "error", "reason": "worker_launch_or_protocol_error"}
    return {
        **result, "case": case_info, "requested_native_threads": threads,
        "requested_repeats": repeats, "requested_warmup": warmup,
        "worker_wall_s": perf_counter() - start, "timeout_s": timeout,
        "memory_available_bytes": available, "memory_budget_bytes": budget,
    }


def run(cases, **kwargs):
    return {"schema_version": 1, "started_unix_s": time(),
            "environment": metadata(),
            "cases": [run_case(c, **kwargs) for c in cases]}


def save_json(data, path, *, indent=2):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                         dir=path.parent, delete=False) as out:
            temp = Path(out.name)
            json.dump(data, out, indent=indent, separators=(",",":") if indent is None else None, allow_nan=False)
            out.write("\n")
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
