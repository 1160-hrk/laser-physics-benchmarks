"""Untimed quantum-dynamics validation, independent of the timed validator.

Explicit sine eigenvectors (no FFT/DST or production reference helpers).
No result here is a hardware measurement or an official score.
"""
import json
import math

import numpy as np
from laserbench.registry import get_case


def open_chain_reference(initial,theta):
    """Direct orthonormal eigenvector expansion, bounded block storage.

    K_j,j+1=K_j+1,j=1, zero diagonal and open boundaries.
    V_jk=sqrt(2/(n+1))*sin(pi*j*k/(n+1)), j,k=1,...,n.
    """
    n=len(initial)
    j=np.arange(1,n+1,dtype=float)
    out=np.zeros(n,dtype=complex)
    for first in range(1,n+1,128):
        k=np.arange(first,min(first+128,n+1),dtype=float)
        v=np.sqrt(2/(n+1))*np.sin(np.pi*np.outer(j,k)/(n+1))
        out+=v@(np.exp(-2j*theta*np.cos(np.pi*k/(n+1)))*(v.T@initial))
    return out


def reference(ident,p):
    n,t=p["n"],p["duration"]
    theta=0.6*t # integral over one full modulation period
    if ident in ("QD01","QD02"):
        if ident=="QD01":
            initial=np.zeros(n,dtype=complex)
            initial[n//2]=1.
        else:
            initial=np.exp(0.13j*np.arange(n))/math.sqrt(n)
        d=p["bandwidth"]*(np.arange(n)/(n-1)-0.5)
        return np.exp(-1j*d*t)*open_chain_reference(initial,theta)
    if ident!="QD03":
        raise ValueError("unknown quantum case")
    # Independently construct the density blocks. Equal total populations initially.
    initial=np.zeros(n-1,dtype=complex)
    initial[(n-1)//2]=1j/math.sqrt(2)
    excited=open_chain_reference(initial,theta)
    decay=math.exp(-p["gamma"]*t)
    rho=np.zeros((n,n),dtype=complex)
    rho[0,0]=1-0.5*decay
    rho[1:,1:]=decay*np.outer(excited,excited.conj())
    rho[1:,0]=math.sqrt(decay/2)*excited
    rho[0,1:]=rho[1:,0].conj()
    return rho


def evaluate(ident,profile,scale=1.):
    case=get_case(ident,profile)
    p=dict(case.parameters)
    p["rtol"]*=scale
    p["atol"]*=scale
    result=case.compute(case.prepare(p))
    checks=case.validate(result)
    actual=result[2] if ident=="QD03" else result[3]
    if actual is None or not np.isfinite(actual).all():
        raise RuntimeError(f"{ident}: solver failed or nonfinite output")
    expected=reference(ident,p)
    error=float(np.linalg.norm(actual-expected))
    passed=bool(checks["passed"] and error<=p["validation_tol"])
    extra={}
    if ident=="QD03":
        sink=float(abs(actual[0,0]-expected[0,0]))
        coherence=float(np.linalg.norm(actual[1:,0]-expected[1:,0]))
        trace=float(abs(np.trace(actual)-1))
        extra={"sink_population_error":sink,"sink_coherence_l2_error":coherence,
               "trace_error":trace}
        passed=passed and max(sink,coherence,trace)<=p["validation_tol"]
    return {"id":ident,"profile":profile,"dimension":p["n"],
            "solver_tolerance_scale":scale,"rtol":p["rtol"],"atol":p["atol"],
            "validation_tol":p["validation_tol"],"independent_error":error,
            "production_validator_passed":bool(checks["passed"]),"passed":passed,**extra}


def review():
    rows=[]
    for ident in ("QD01","QD02","QD03"):
        rows.append(evaluate(ident,"standard"))
        ordinary=evaluate(ident,"quick")
        refined=evaluate(ident,"quick",0.1)
        rows.extend([ordinary,refined])
        # This is a diagnostic comparison, not an assumption of monotonic
        # global error under adaptive local-tolerance changes.
        refined["error_ratio_to_ordinary"]=(refined["independent_error"]/ordinary["independent_error"]
                                             if ordinary["independent_error"]>0 else None)
    return {"kind":"untimed-quantum-reference-review","schema_version":1,
            "official":False,"passed":all(r["passed"] for r in rows),"rows":rows,
            "limitations":["Independent eigenvector expansion of the documented synthetic models.",
                           "No full-size tolerance convergence study or external experimental reference.",
                           "Quick tolerance refinement is diagnostic; no required monotonic error reduction.",
                           "No timings or hardware scores."]}


def main():
    report=review()
    print(json.dumps(report,indent=2,allow_nan=False),flush=True)
    return 0 if report["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
