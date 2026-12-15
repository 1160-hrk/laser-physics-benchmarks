"""Full short-pilot fixture: real orchestration and replay, synthetic timings only."""
from hashlib import sha256
from pathlib import Path

from laserbench.participant_pilot import run_pilot
from laserbench.participant_validation import pack, inspect
from laserbench.memory_capacity import logical_bytes
from laserbench.parallel import WORKER_HEADROOM
from laserbench.release_review import PACKAGE_PINS
from laserbench.runner import save_json
from laserbench.measurement_policy import FFT_CASES
from laserbench.process_evidence import COLUMNS,PROCESS_PROTOCOL

COMMIT = "a"*40


def make_archive(root, *, partial=False, factor=1.0, cpus=2, native_limit=None, simulate_wall=False):
    root = Path(root)
    assert factor in (1.,2.) and cpus in (2,36)
    assert native_limit is None or 1<=native_limit<cpus
    env = {"system": "Linux", "architecture": "x86_64", "cpu_model": "Synthetic fixture",
           "logical_cpus": cpus, "physical_cpus": cpus if cpus==2 else cpus//2, "ram_bytes": 2**36,
           "python": "3.12.1", "wsl": False, "packages": PACKAGE_PINS,
           "git": {"commit": COMMIT, "dirty": False}}
    def environment():
        return env.copy()
    def available():
        return cpus
    def admit(case, requested):
        return {"workers": cpus, "cpu_limit": cpus, "available_bytes": 2**36,
                "memory_budget_bytes": 2**35,
                "estimated_bytes_per_worker": case.estimated_bytes + WORKER_HEADROOM}
    now=[0.]
    def serial(case, *, repeats, threads, timeout, warmup):
        effective=min(threads,native_limit) if native_limit and case.id in ("NM01","NM02") else threads
        elapsed = factor / effective
        row = {"case": case.metadata(), "status": "passed", "timeout_s": timeout,
               "requested_native_threads": threads, "requested_repeats": repeats,
               "requested_warmup": warmup, "times_s": [elapsed]*repeats, "median_s": elapsed,
               "checks": [{"passed": True, "warmup": warmup and i == 0} for i in range(repeats+int(warmup))],
               "native_threadpools": [{"num_threads": threads}],
               "requested_fft_workers":threads if case.id in FFT_CASES else None}
        if native_limit is not None and case.id in ("NM01","NM02"):
            row["native_threadpools"]=[{"user_api":"blas","internal_api":"openblas",
                                       "num_threads":effective} for _ in range(2)]
            row["native_observation"]={"requested_threads":threads,
                "pool_observation":"reported_match" if threads==effective else "reported_mismatch"}
        if simulate_wall:
            # Synthetic worker wall time includes startup, warm-up and checks.
            cost=4.5 if case.id=="NM02" else .1
            now[0]+=min(cost,timeout)
            if cost>timeout:
                row.update(status="timeout",reason="worker_wall_timeout")
        if partial and case.id == "NM02" and case.profile == "standard":
            row.update(status="skipped", reason="synthetic_memory_skip")
        return row
    def parallel(mode, case, options, target, timeout, output, engine, evidence=False):
        n = int(options[0])
        # A slower synthetic worker completes fewer full batches before
        # crossing the same fixed active-time target.
        dt=factor/2
        elapsed=0.
        batches=0
        while elapsed<target:
            elapsed+=dt
            batches+=1
        count=n*batches
        tol=case.parameters["validation_tol"]
        warm=serial(case,repeats=1,threads=1,timeout=timeout,warmup=False)
        warm["times_s"]=[.1]
        warm["median_s"]=.1
        warm["checks"]=[{"passed":True,"warmup":False,"solver_success":True,
                         "tolerance":tol,"state_l2_error":1e-8,"norm_error":1e-9}]
        seg = {"state": "completed", "elapsed_s": elapsed,
               "admission": {"workers": n, "requested_workers": str(n),
                   "resolved_requested_workers": n, "capped": False,
                   "cpu_limit":cpus,"available_bytes":2**36,"memory_budget_bytes":2**35,
                   "estimated_bytes_per_worker":case.estimated_bytes+WORKER_HEADROOM,
                   "warm_pool_startup": {"pool_startup_wall_s": 1.,
                     "workers": [{"startup_wall_s": 1.,
                         "warmup": warm}
                         for _ in range(n)]}}}
        config = {"requested_workers": str(n), "complete": True,
                  "uninterrupted_uncapped_valid": True, "valid_jobs": count,
                  "attempted_jobs": count, "counts": {"passed": count},
                  "elapsed_s": elapsed, "valid_jobs_per_s": count/elapsed, "segments": [seg]}
        config["job_evidence"]={"state":"complete","protocol":PROCESS_PROTOCOL,"columns":COLUMNS,
             "batches":[{"elapsed_s":dt,"jobs":[[.1,.2,1e-8,1e-9,[1],1] for _ in range(n)]}
                        for _ in range(count//n)]}
        raw = {"schema_version": 1, "kind": "parallel", "id": "EN02", "revision": 1,
               "process_evidence_protocol":PROCESS_PROTOCOL,
               "mode": mode, "case": case.metadata(), "variant_scheme": None,
               "target_jobs": None, "target_active_s": float(target), "threads_per_job": 1,
               "timeout_s": timeout, "worker_options": options, "environment": env,
               "timed_scope": "warm-job-batch-wall-v1", "configurations": [config]}
        save_json(raw, output)
        return raw
    def bandwidth(n, iterations, workers, *, timeout):
        elapsed = factor / workers
        row = {"status": "passed", "validation_passed": True,
               "elements": n, "iterations": iterations, "workers": workers, "timeout_s": timeout,
               "array_bytes":24*n,"estimated_bytes":24*n+workers*8*1024**2,
               "available_bytes":2**36,"memory_budget_bytes":2**35,
               "logical_bytes": logical_bytes(n, iterations), "elapsed_s": elapsed,
               "bandwidth_bytes_s": logical_bytes(n, iterations)/elapsed}
        if partial:
            row.update(status="skipped", validation_passed=False, reason="synthetic_memory_skip")
        return row
    clock_args={"clock":lambda:now[0]} if simulate_wall else {}
    report=run_pilot(root,serial=serial,parallel=parallel,bandwidth=bandwidth,
                     environment=environment,available=available,
                     scope=lambda:{"search_cpu_limit":cpus},admit=admit,**clock_args)
    archive=root/"participant.zip"
    pack(root,archive)
    projection=inspect(archive.read_bytes(),approved_commit=COMMIT,approved_lock=report["lock_sha256"])
    assert report["valid"]==projection["valid"]==(10 if partial else 12), (report,projection)
    return archive,report["lock_sha256"],projection
