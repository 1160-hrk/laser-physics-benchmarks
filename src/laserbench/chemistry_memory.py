"""Controlled PySCF memory/lifecycle experiment (diagnostic only)."""
from pathlib import Path

MEMORY_MB=(128,256,512,1024,2048,4096)


def memory_snapshot():
    """Observe memory without forcing GC or trimming the allocator."""
    import math
    import psutil
    from pyscf import lib
    sample={"rss_bytes":None,"pyscf_current_memory_mb":None,
            "pyscf_current_memory_second_mb":None}
    try:
        sample["rss_bytes"]=int(psutil.Process().memory_info().rss)
    except (psutil.Error,OSError):
        pass
    try:
        # Preserve the library's own pair without assuming it equals psutil RSS.
        current=lib.current_memory()
        for key,value in zip(("pyscf_current_memory_mb","pyscf_current_memory_second_mb"),current):
            value=float(value)
            if math.isfinite(value):
                sample[key]=value
    except (OSError,ValueError,TypeError,AttributeError):
        pass
    return sample


def scf_snapshot(mf):
    eri=getattr(mf,"_eri",None)
    return {**memory_snapshot(),"mf_max_memory_mb":float(mf.max_memory),
            "mol_max_memory_mb":float(mf.mol.max_memory),
            "mol_incore_anyway":bool(mf.mol.incore_anyway),
            "direct_scf":bool(mf.direct_scf),
            "cached_ao_eri_bytes":int(eri.nbytes) if hasattr(eri,"nbytes") else None}


def mp2_snapshot(solver):
    return {**memory_snapshot(),"mp2_max_memory_mb":float(solver.max_memory),
            "mol_incore_anyway":bool(solver.mol.incore_anyway),
            "cached_ao_eri_bytes":int(solver._scf._eri.nbytes)
            if hasattr(getattr(solver._scf,"_eri",None),"nbytes") else None}


def validate_budget(memory_mb):
    if type(memory_mb) is not int or memory_mb not in MEMORY_MB:
        raise ValueError("unsupported diagnostic memory budget")
    return memory_mb


def run_memory_experiment(profile,threads,repeats,timeout,budgets,idents,output):
    from .registry import get_case
    from .runner import run_case,save_json
    from .environment import metadata
    if not budgets or len(set(budgets))!=len(budgets):
        raise ValueError("memory budgets must be nonempty and unique")
    for budget in budgets:
        validate_budget(budget)
    if not idents or any(i not in ("CH01","CH02") for i in idents):
        raise ValueError("memory experiment requires CH01 and/or CH02")
    if not 1<=repeats<=10 or threads<1 or timeout<=0:
        raise ValueError("invalid repeat/thread/timeout policy")
    output=Path(output)
    if output.exists():
        raise ValueError("output already exists; choose a new file")
    report={"schema_version":1,"kind":"chemistry-memory-diagnostic","revision":1,
            "scored":False,"environment":metadata(),"profile":profile,
            "budgets_mb":list(budgets),"requested_native_threads":threads,
            "repeats":repeats,"timeout_s":timeout,"case_ids":list(idents),
            "complete":False,"configurations":[]}
    save_json(report,output)
    for ident in idents:
        case=get_case(ident,profile)
        for budget in budgets:
            for lifecycle in ("reused","fresh"):
                row={"case_id":ident,"base_case":case.metadata(),"memory_mb":budget,
                     "lifecycle":lifecycle,"runs":[],"complete":False}
                report["configurations"].append(row)
                save_json(report,output)
                # Reused: one worker, validated warmup, N timed reps.
                # Fresh: N workers, no previous chemistry within each worker.
                for _ in range(1 if lifecycle=="reused" else repeats):
                    run=run_case(case,threads=threads,
                                 repeats=repeats if lifecycle=="reused" else 1,
                                 warmup=lifecycle=="reused",timeout=timeout,
                                 diagnostic=True,diagnostic_memory_mb=budget)
                    row["runs"].append(run)
                    save_json(report,output)
                row["complete"]=True
                row["all_passed"]=all(r["status"]=="passed" for r in row["runs"])
                save_json(report,output)
    report["complete"]=True
    report["all_passed"]=all(r["all_passed"] for r in report["configurations"])
    report["environment_after"]=metadata()
    save_json(report,output)
    return report
