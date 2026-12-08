"""Instrumented chemistry runs, separate from benchmark scores."""
from contextlib import ExitStack,contextmanager
from dataclasses import replace
from functools import wraps
from time import perf_counter_ns,process_time_ns
from unittest.mock import patch

from .quantum_chemistry import make_scf,scf_validate,mp2_validate


class Timings:
    def __init__(self):
        self.phases={}
        self.stack=[]

    @contextmanager
    def phase(self,name):
        record=self.phases.setdefault(name,{"calls":0,"wall_s":0.,"process_cpu_s":0.,
                                           "exclusive_wall_s":0.,"exclusive_process_cpu_s":0.})
        frame=[0,0]
        self.stack.append(frame)
        w,c=perf_counter_ns(),process_time_ns()
        try:
            yield
        finally:
            dw,dc=perf_counter_ns()-w,process_time_ns()-c
            self.stack.pop()
            if self.stack:
                self.stack[-1][0]+=dw
                self.stack[-1][1]+=dc
            record["calls"]+=1
            record["wall_s"]+=dw/1e9
            record["process_cpu_s"]+=dc/1e9
            record["exclusive_wall_s"]+=max(0,dw-frame[0])/1e9
            record["exclusive_process_cpu_s"]+=max(0,dc-frame[1])/1e9

    def instrument(self,stack,obj,attribute,name,observe=None,before=None):
        original=getattr(obj,attribute)
        @wraps(original)
        def wrapped(*args,**kwargs):
            if before is not None:
                before()
            with self.phase(name):
                result=original(*args,**kwargs)
            if observe is not None:
                observe(result)
            return result
        stack.enter_context(patch.object(obj,attribute,wrapped))


def scf_profile(mol,p,method,timing,details,trace_memory=False):
    with timing.phase(method+".total"):
        with timing.phase(method+".construct"):
            mf=make_scf(mol,p,method)
        with ExitStack() as stack:
            if trace_memory:
                from .chemistry_memory import scf_snapshot
                events=[]
                details[method+"_memory"]={"before_kernel":scf_snapshot(mf),"get_jk_calls":events}
                def before_jk():
                    events.append({"before":scf_snapshot(mf)})
                def after_jk(_):
                    events[-1]["after"]=scf_snapshot(mf)
            for attr in ("get_init_guess","get_hcore","get_ovlp","get_jk","get_veff","eig"):
                if trace_memory and attr=="get_jk":
                    timing.instrument(stack,mf,attr,method+"."+attr,after_jk,before_jk)
                else:
                    timing.instrument(stack,mf,attr,method+"."+attr)
            if method=="rks":
                timing.instrument(stack,mf.grids,"build","rks.grid_build")
                timing.instrument(stack,mf._numint,"nr_rks","rks.nr_rks")
            with timing.phase(method+".kernel"):
                mf.kernel()
            if trace_memory:
                details[method+"_memory"]["after_kernel"]=scf_snapshot(mf)
        eri=getattr(mf,"_eri",None)
        details[method]={"converged":bool(mf.converged),
                         "cycles":int(mf.cycles) if getattr(mf,"cycles",None) is not None else None,
                         "cached_ao_eri_bytes":int(eri.nbytes) if hasattr(eri,"nbytes") else None}
        if method=="rks":
            coords=mf.grids.coords
            details[method]["grid_points"]=len(coords) if coords is not None else None
    return mf


def diagnostic_compute(data,ident,trace_memory=False):
    from pyscf import mp
    p,mol=data
    timer=Timings()
    details={}
    with timer.phase("compute.total"):
        hf=scf_profile(mol,p,"rhf",timer,details,trace_memory)
        if ident=="CH01":
            ks=scf_profile(mol,p,"rks",timer,details,trace_memory)
            result=data,hf,ks
        else:
            solver=None
            if hf.converged:
                with timer.phase("mp2.construct"):
                    solver=mp.MP2(hf,frozen=None)
                    solver.verbose=0
                    solver.max_memory=p["max_memory_mb"]
                def observe(eris):
                    ovov=getattr(eris,"ovov",None)
                    details["mp2_ovov_storage"]=(type(ovov).__module__+"."+type(ovov).__name__
                                                if ovov is not None else None)
                    details["mp2_ovov_shape"]=[int(x) for x in ovov.shape] if hasattr(ovov,"shape") else None
                if trace_memory:
                    from .chemistry_memory import mp2_snapshot
                    events=[]
                    details["mp2_memory"]={"before_kernel":mp2_snapshot(solver),"ao2mo_calls":events}
                    def before_ao2mo():
                        events.append({"before":mp2_snapshot(solver)})
                    def after_ao2mo(eris):
                        observe(eris)
                        events[-1]["after"]=mp2_snapshot(solver)
                        events[-1]["ovov_storage"]=details["mp2_ovov_storage"]
                with ExitStack() as stack:
                    if trace_memory:
                        timer.instrument(stack,solver,"ao2mo","mp2.ao2mo",after_ao2mo,before_ao2mo)
                    else:
                        timer.instrument(stack,solver,"ao2mo","mp2.ao2mo",observe)
                    with timer.phase("mp2.kernel"):
                        solver.kernel(with_t2=True)
                if trace_memory:
                    details["mp2_memory"]["after_kernel"]=mp2_snapshot(solver)
                details["mp2_ao2mo_observed"]=timer.phases.get("mp2.ao2mo",{}).get("calls",0)>0
            result=data,hf,solver
    return result,{"phases":timer.phases,"details":details}


def diagnostic_case(case,memory_mb=None):
    if case.id not in ("CH01","CH02") or case.backend!="pyscf":
        raise ValueError("chemistry diagnostics require CH01 or CH02")
    if memory_mb is not None:
        from .chemistry_memory import validate_budget
        validate_budget(memory_mb)
        case=replace(case,parameters={**case.parameters,"max_memory_mb":memory_mb},
                     estimated_bytes=max(case.estimated_bytes,2*memory_mb*10**6))
    def compute(data):
        return diagnostic_compute(data,case.id,trace_memory=memory_mb is not None)
    def validate(value):
        result,profile=value
        check=case.validate(result)
        return {**check,"diagnostic":profile}
    return replace(case,compute=compute,validate=validate,scored=False,
                   timed_scope=("chemistry-instrumented-v1" if memory_mb is None else
                                "chemistry-memory-instrumented-v1"))


def build_metadata():
    """Allowlist BLAS/LAPACK metadata; never export installation/build paths."""
    import numpy
    import scipy
    from pyscf import lib,dft
    from threadpoolctl import threadpool_info
    def safe_text(value):
        if isinstance(value,(int,float,bool)):
            return value
        # Build paths can occur in arbitrary configuration values.
        if isinstance(value,str) and len(value)<=300 and not any(x in value for x in ("/","\\","\n","\r")):
            return value
        return None
    def config(module):
        try:
            deps=module.show_config(mode="dicts").get("Build Dependencies",{})
            return {key:{k:safe_text(deps[key].get(k)) for k in
                         ("name","version","found","detection method","openblas configuration")}
                    for key in ("blas","lapack") if isinstance(deps.get(key),dict)}
        except (AttributeError,TypeError,ValueError):
            return None
    keys=("user_api","internal_api","num_threads","version","threading_layer","architecture")
    return {"numpy_build":config(numpy),"scipy_build":config(scipy),
            "pyscf_threads":int(lib.num_threads()),
            "libxc_version":safe_text(getattr(dft.libxc,"__version__",None)),
            "native_threadpools":[{k:safe_text(pool.get(k)) for k in keys} for pool in threadpool_info()]}


def run_diagnostics(profile,threads,repeats,timeout):
    from .registry import get_case
    from .runner import run_case
    from .environment import metadata
    rows=[]
    for ident in ("CH01","CH02"):
        rows.append(run_case(get_case(ident,profile),threads=threads,repeats=repeats,
                             timeout=timeout,diagnostic=True))
    return {"schema_version":1,"kind":"chemistry-diagnostic","revision":1,
            "scored":False,"environment":metadata(),"cases":rows}
