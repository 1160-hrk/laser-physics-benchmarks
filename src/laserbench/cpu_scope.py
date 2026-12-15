"""Read-only CPU scope evidence; never expands process affinity."""
import ctypes
import os
import sys


def windows_groups():
    if sys.platform != "win32":
        return None
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        group_count = kernel.GetActiveProcessorGroupCount
        group_count.argtypes = []
        group_count.restype = ctypes.c_ushort
        active = kernel.GetActiveProcessorCount
        active.argtypes = [ctypes.c_ushort]
        active.restype = ctypes.c_uint32
        count = int(group_count())
        sizes = [int(active(i)) for i in range(count)]
        if count < 1 or any(n < 1 or n > 64 for n in sizes):
            return None
        return sizes
    except (AttributeError, OSError):
        return None


def describe_cpu_scope(*, cpu_count=os.cpu_count, group_sizes=windows_groups):
    import psutil
    reported = cpu_count()
    try:
        affinity = len(psutil.Process().cpu_affinity())
    except (AttributeError, NotImplementedError, psutil.Error):
        affinity = None
    groups = group_sizes()
    from .parallel import cpu_limit
    limit = cpu_limit()
    total = sum(groups) if groups else reported
    warnings = []
    if groups and len(groups) > 1:
        warnings.append("windows_multiple_processor_groups_coverage_unverified")
    if total is not None and limit < total:
        warnings.append("search_limit_below_reported_machine_cpu_count")
    if affinity is None:
        warnings.append("process_affinity_unobserved")
    return {"os_logical_cpus": reported, "process_affinity_count": affinity,
            "windows_active_group_sizes": groups, "search_cpu_limit": limit,
            "warnings": warnings}
