"""Shared fixed-suite eligibility policy, not proof of actual thread residency."""
from .comparison import positive

SUITE_REVISION=3
FFT_CASES=frozenset(("NM04","NL01","NL02","OP02","OP03","LS02","LS03"))


def execution_issue(case,row,threads,*,native=False):
    """Reject explicit contradictions; allow genuinely unobservable pools.

    The standalone native NM04 kernel uses explicit pocketfft workers.
    A loaded BLAS pool is not evidence of its FFT concurrency. Core
    measurements retain the one-requested-thread policy for all pools.
    """
    if case.id in FFT_CASES:
        fft=row.get("requested_fft_workers")
        if type(fft) is not int or fft!=threads:
            return "fft_worker_contract_mismatch"
    pools=row.get("native_threadpools")
    if pools is not None and not isinstance(pools,list):
        return "malformed_pool_evidence"
    if not (native and case.id=="NM04"):
        for pool in pools or []:
            if not isinstance(pool,dict):
                return "malformed_pool_evidence"
            count=pool.get("num_threads")
            if count is not None and (type(count) is not int or count<1):
                return "malformed_pool_evidence"
            if count is not None and count!=threads:
                return "reported_pool_mismatch"
    observation=row.get("native_observation")
    if observation is not None:
        if not isinstance(observation,dict):
            return "malformed_native_observation"
        if type(observation.get("requested_threads")) is not int or observation["requested_threads"]!=threads:
            return "native_observation_contract_mismatch"
        if not (native and case.id=="NM04") and observation.get("pool_observation")=="reported_mismatch":
            return "reported_pool_mismatch"
    return None


def timing_issue(row):
    # Every sample, not merely its median, must satisfy the same bound
    # used by archive projection. This avoids divergent local winners.
    times=row.get("times_s")
    if not isinstance(times,list) or not all(positive(x) and 1e-12<=x<=1e18 for x in times):
        return "timing_out_of_range"
    return None
