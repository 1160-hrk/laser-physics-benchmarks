"""Unranked method comparison on a common analytically solvable driven chain."""
from dataclasses import replace
import math
from pathlib import Path
from statistics import median
from time import perf_counter

from .registry import get_case
from .quantum_dynamics import (tdse_prepare, tdse_compute, radau_compute,
                               tdse_validate, envelope, real_rhs, real_jacobian)
from .comparison import single_metric, positive
from .environment import metadata
from .parallel import cpu_limit
from .runner import run_case, save_json

METHODS=("dop853-csr","dop853-dense","dop853-stencil","radau-csc","radau-dense")
CHAIN="driven-open-chain-v1"
from .noncommuting_tdse import MODEL as NONCOMMUTING, REF_TOL


def dense_prepare(p):
    p,d,diag,k,x=tdse_prepare(p)
    return p,d,diag,k.toarray(),x


def stencil_prepare(p):
    p,d,_,_,x=tdse_prepare(p)
    return p,d,x


def stencil_compute(data):
    import numpy as np
    from scipy.integrate import solve_ivp
    p,d,x=data
    def rhs(t,y):
        phase=np.exp(1j*d*t)
        z=phase*y
        ky=np.zeros_like(z)
        ky[:-1]+=z[1:]
        ky[1:]+=z[:-1]
        return -1j*(d*y+envelope(t,p["duration"])*phase.conj()*ky)
    sol=solve_ivp(rhs,(0,p["duration"]),x,method="DOP853",
                  rtol=p["rtol"],atol=p["atol"],t_eval=[p["duration"]])
    y=sol.y[:,-1] if sol.success else None
    return p,d,x,y,sol.success,sol.nfev,sol.njev,sol.nlu


def dense_radau_compute(data):
    import numpy as np
    from scipy.integrate import solve_ivp
    p,d,diag,k,x=data
    n=len(x)
    # Same RHS as sparse Radau: isolate Jacobian representation / factorization.
    sol=solve_ivp(lambda t,y:real_rhs(t,y,data),(0,p["duration"]),
                  np.concatenate((x.real,x.imag)),method="Radau",
                  jac=lambda t,y:real_jacobian(t,data).toarray(),
                  rtol=p["rtol"],atol=p["atol"],t_eval=[p["duration"]])
    y=sol.y[:n,-1]+1j*sol.y[n:,-1] if sol.success else None
    return p,d,x,y,sol.success,sol.nfev,sol.njev,sol.nlu


def tdse_case(n,bandwidth,duration,method,model=CHAIN,coupling=1.):
    if type(n) is not int or not 4<=n<=262144 or method not in METHODS:
        raise ValueError("invalid TDSE dimension or method")
    if not positive(bandwidth) or not positive(duration) or bandwidth>10000 or duration>10000:
        raise ValueError("bandwidth and duration must be positive, at most 10000")
    if bandwidth*duration>1e6:
        raise ValueError("bandwidth-duration product exceeds diagnostic bound")
    if model not in (CHAIN,NONCOMMUTING) or not positive(coupling) or coupling>10000:
        raise ValueError("invalid model or coupling")
    if model==CHAIN and coupling!=1.:
        raise ValueError("custom coupling requires noncommuting model")
    if coupling*duration>1e6:
        raise ValueError("coupling-duration product exceeds diagnostic bound")
    # Dimensionless hbar=1. Identical model and tolerances for all algorithms.
    params={"n":n,"bandwidth":float(bandwidth),"duration":float(duration),
            "initial":"distributed","rtol":1e-8,"atol":1e-10,"validation_tol":2e-6,
            "method":method}
    prep,compute,estimate={
        "dop853-csr":(tdse_prepare,tdse_compute,4096*n),
        "dop853-dense":(dense_prepare,tdse_compute,64*n*n+4096*n),
        "dop853-stencil":(stencil_prepare,stencil_compute,4096*n),
        "radau-csc":(tdse_prepare,radau_compute,65536*n),
        "radau-dense":(tdse_prepare,dense_radau_compute,384*n*n+65536*n),
    }[method]
    algorithm="custom-chain-"+method
    validator=tdse_validate
    if model==NONCOMMUTING:
        from .noncommuting_tdse import prepare,compute as compute_noncommuting,validate
        params.update(model=model,coupling=float(coupling))
        prep,compute,validator=prepare,compute_noncommuting,validate
        algorithm=model+"-"+method
        estimate+=4096*n  # checkpoint outputs and reference vectors
    return replace(get_case("QD01","standard"),profile="custom-tdse",
                   algorithm=algorithm,parameters=params,
                   precision="float64" if method.startswith("radau") else "complex128",
                   prepare=prep,compute=compute,validate=validator,
                   scored=False,timed_scope="custom-tdse-compute-v1",estimated_bytes=estimate)


def reconstruct(params):
    return tdse_case(params["n"],params["bandwidth"],params["duration"],params["method"],
                     params.get("model",CHAIN),params.get("coupling",1.))


def sample(case,row,threads,*,warmup=True):
    if (row.get("case")!=case.metadata() or row.get("requested_native_threads")!=threads
            or row.get("requested_repeats")!=1 or row.get("requested_warmup") is not warmup):
        return None
    obs=row.get("native_observation") or {}
    if obs.get("pool_observation")=="reported_mismatch":
        return None
    elapsed,_=single_metric(row)
    if elapsed is None:
        return None
    # Do not trust a bare passed flag for the common accuracy requirement.
    tol=case.parameters["validation_tol"]
    for c in row["checks"]:
        if (c.get("solver_success") is not True or c.get("tolerance")!=tol
            or any(type(c.get(k)) not in (float,int) or not math.isfinite(c[k])
                   or not 0<=c[k]<=tol for k in ("state_l2_error","norm_error"))):
            return None
        if case.parameters.get("model")==NONCOMMUTING:
            ref=c.get("reference") or {}
            errors=c.get("checkpoint_state_errors")
            norms=c.get("checkpoint_norm_errors")
            if ref.get("converged") is not True or ref.get("reference_tolerance")!=REF_TOL:
                return None
            if not all(isinstance(a,list) and len(a)==4 and all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in a) for a in (errors,norms)):
                return None
            if max(errors)!=c["state_l2_error"] or max(norms)!=c["norm_error"] or max(errors)+REF_TOL>tol:
                return None
    setup=row.get("setup_times_s")
    if not isinstance(setup,list) or len(setup)!=1 or not positive(setup[0]):
        return None
    return {"compute_s":elapsed,"setup_s":setup[0],"setup_plus_compute_s":setup[0]+elapsed,
            "state_l2_error":row["checks"][-1]["state_l2_error"],
            "norm_error":row["checks"][-1]["norm_error"],"nfev":row["checks"][-1]["nfev"],
            "njev":row["checks"][-1]["njev"],"nlu":row["checks"][-1]["nlu"]}


def compare_tdse(n,bandwidth,duration,output_dir,*,threads=1,timeout=300,
                 methods=METHODS,model=CHAIN,coupling=1.,execute=run_case,environment=metadata,available=cpu_limit):
    if type(threads) is not int or not 1<=threads<=available() or type(timeout) is not int or timeout<1:
        raise ValueError("invalid thread count or timeout")
    if not methods or len(set(methods))!=len(methods) or any(m not in METHODS for m in methods):
        raise ValueError("invalid method list")
    cases={m:tdse_case(n,bandwidth,duration,m,model,coupling) for m in methods}
    env=environment()
    root=Path(output_dir)
    root.mkdir(parents=True,exist_ok=False)
    report={"kind":"custom-tdse-method-comparison","revision":1,"scored":False,
            "model":model,"problem":{k:v for k,v in next(iter(cases.values())).parameters.items() if k!="method"},
            "environment":env,"requested_threads":threads,"timeout_s":timeout,
            "methods":[c.metadata() for c in cases.values()],"trials":[],"confirmed":[],
            "recommendation":None,"state":"running",
            "limitations":[("Noncommuting uniform chain; empirical reference convergence, not a rigorous bound." if model==NONCOMMUTING else "Analytically reducible uniform chain, not a general molecular Hamiltonian."),
                           ("Four complex-state/norm checkpoints, not a uniform trajectory error bound." if model==NONCOMMUTING else "Fixed numerical tolerances, final complex-state error and norm only."),
                           "Fixed requested thread count; no claim of globally optimal algorithm.",
                           "Setup plus compute excludes validation, process startup and warmup.",
                           "Memory estimates are not peak-RSS guarantees; timeout is per worker."]}
    start=perf_counter()
    def checkpoint():
        save_json(report,root/"tdse-methods.json")
    checkpoint()
    try:
        samples={m:[] for m in methods}
        for i in range(3):
            for m in methods if i%2==0 else reversed(methods):
                c=cases[m]
                print(f"TDSE {m}: n={n}, repetition {i+1}/3",flush=True)
                raw=execute(c,repeats=1,threads=threads,timeout=timeout,warmup=True)
                s=sample(c,raw,threads)
                name=f"{m}-{i+1}.json"
                save_json(raw,root/name)
                report["trials"].append({"method":m,"repeat":i+1,"status":raw.get("status"),
                                         "sample":s,"report":name})
                samples[m].append(s)
                checkpoint()
        for m,rows in samples.items():
            if all(r is not None for r in rows):
                report["confirmed"].append({"method":m,"samples":rows,
                    "median_compute_s":median(r["compute_s"] for r in rows),
                    "median_setup_plus_compute_s":median(r["setup_plus_compute_s"] for r in rows),
                    "max_state_l2_error":max(r["state_l2_error"] for r in rows),
                    "max_norm_error":max(r["norm_error"] for r in rows)})
        report["environment_after"]=environment()
        report["environment_unchanged"]=env==report["environment_after"]
        if report["confirmed"] and report["environment_unchanged"]:
            rows=report["confirmed"]
            report["recommendation"]={"fastest_compute":min(rows,key=lambda r:(r["median_compute_s"],r["method"])),
                "fastest_setup_plus_compute":min(rows,key=lambda r:(r["median_setup_plus_compute_s"],r["method"]))}
        report["state"]="completed" if report["recommendation"] and len(report["confirmed"])==len(methods) else "partial" if report["recommendation"] else "unavailable"
    except KeyboardInterrupt:
        report["state"]="interrupted"
    except BaseException:
        report["state"]="error"
        raise
    finally:
        report["wall_s"]=perf_counter()-start
        checkpoint()
    return report
