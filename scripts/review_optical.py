"""Untimed full-size optical reference and grid-refinement diagnostics.

The GNLSE reference uses Strang linear/nonlinear splitting with an explicit
time-domain RK4 nonlinear flow, rather than the production RK4IP algorithm.
"""
import json

import numpy as np
from laserbench.registry import get_case


def reference_grid(p):
    n=p["n"]
    dt=p["window"]/n
    t=np.linspace(-p["window"]/2,p["window"]/2,n,endpoint=False)
    w=2*np.pi*np.fft.fftfreq(n,d=dt)
    return t,w,dt


def response_spectrum(p,dt):
    lag=np.arange(p["n"])*dt
    # The analytic prefactor cancels on normalization.
    kernel=np.exp(-lag/p["tau2"])*np.sin(lag/p["tau1"])
    return np.fft.fft(kernel/kernel.sum())


def nonlinear_flow(p,w,response):
    f=p["raman_fraction"]
    shock_multiplier=1-p["shock"]*w

    def rhs(u):
        intensity=u.real**2+u.imag**2
        if f:
            delayed=np.fft.ifft(np.fft.fft(intensity)*response).real
            intensity=(1-f)*intensity+f*delayed
        product=u*intensity
        if p["shock"]:
            product=np.fft.ifft(shock_multiplier*np.fft.fft(product))
        return 1j*product

    return rhs


def split_reference(p,steps):
    t,w,dt=reference_grid(p)
    u=(p["order"]/np.cosh(t)).astype(np.complex128)
    h=p["distance"]/steps
    linear=np.exp(-1j*h*(w**2/2+p["beta3"]*w**3/6)/2)
    response=response_spectrum(p,dt) if p["raman_fraction"] else None
    rhs=nonlinear_flow(p,w,response)
    for _ in range(steps):
        u=np.fft.ifft(linear*np.fft.fft(u))
        k1=rhs(u)
        k2=rhs(u+h*k1/2)
        k3=rhs(u+h*k2/2)
        k4=rhs(u+h*k3)
        u=u+h*(k1+2*k2+2*k3+k4)/6
        u=np.fft.ifft(linear*np.fft.fft(u))
    if not np.isfinite(u).all():
        raise RuntimeError("nonfinite split-step reference")
    return u


def relative_error(actual,expected):
    if actual.shape!=expected.shape or not np.isfinite(actual).all() or not np.isfinite(expected).all():
        raise RuntimeError("incompatible or nonfinite field")
    norm=np.linalg.norm(expected)
    if not np.isfinite(norm) or norm<=0:
        raise RuntimeError("invalid reference norm")
    return float(np.linalg.norm(actual-expected)/norm)


def soliton_review():
    case=get_case("NL01","standard")
    p=dict(case.parameters)
    t,_,_=reference_grid(p)
    expected=np.exp(0.5j*p["distance"])/np.cosh(t)
    original=case.compute(case.prepare(p))
    checks=case.validate(original)
    refined_p={**p,"steps":2*p["steps"]}
    refined=case.compute(case.prepare(refined_p))
    err=relative_error(original[-1],expected)
    fine_err=relative_error(refined[-1],expected)
    energy=float(abs(np.vdot(original[-1],original[-1]).real/np.vdot(expected,expected).real-1))
    return {"id":"NL01","profile":"standard","n":p["n"],"steps":p["steps"],
            "independent_error":err,"refined_error":fine_err,"relative_energy_error":energy,
            "refined_error_ratio":fine_err/err if err>0 else None,
            "validation_tol":p["validation_tol"],"production_validator_passed":bool(checks["passed"]),
            "passed":bool(checks["passed"] and max(err,fine_err,energy)<=p["validation_tol"])}


def gnlse_review():
    case=get_case("NL02","standard")
    p=dict(case.parameters)
    result=case.compute(case.prepare(p))
    checks=case.validate(result)
    steps=p["steps"]
    coarse=split_reference(p,4*steps)
    fine=split_reference(p,8*steps)
    reference_change=relative_error(coarse,fine)
    agreement=relative_error(result[-1],fine)
    # The candidate is compared on the exact same discrete grid. Separately
    # sample the doubled-grid reference at the original grid coordinates.
    grid_p={**p,"n":2*p["n"]}
    grid_fine=split_reference(grid_p,8*steps)
    grid_change=relative_error(fine,grid_fine[::2])
    tol=p["validation_tol"]
    # Keep the original candidate accuracy target. Require reference
    # self-refinement to consume no more than one quarter of that budget.
    passed=bool(checks["passed"] and agreement<=tol and reference_change<=tol/4)
    return {"id":"NL02","profile":"standard","n":p["n"],"steps":steps,
            "independent_error":agreement,"reference_steps":[4*steps,8*steps],
            "reference_refinement_error":reference_change,"reference_refinement_limit":tol/4,
            "doubled_grid_error_diagnostic":grid_change,"doubled_grid_n":grid_p["n"],
            "validation_tol":tol,"production_validator_passed":bool(checks["passed"]),
            "passed":passed}


def main():
    rows=[soliton_review(),gnlse_review()]
    report={"kind":"untimed-optical-reference-review","schema_version":1,
            "official":False,"passed":all(row["passed"] for row in rows),"rows":rows,
            "limitations":["Synthetic periodic envelope models, no experimental validation.",
                           "Split-step reference uses the same discrete model but a distinct propagation algorithm.",
                           "Grid-doubling error is diagnostic; no continuum convergence gate inferred.",
                           "No timings or hardware scores."]}
    print(json.dumps(report,indent=2,allow_nan=False),flush=True)
    return 0 if report["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
