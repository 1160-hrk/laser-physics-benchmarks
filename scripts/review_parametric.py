"""Untimed independent Standard three-wave mixing and cavity-map review."""
import json

import numpy as np
from scipy.integrate import solve_ivp

from laserbench.registry import get_case


def mixing(y):
    pump,signal,idler=y
    return 1j*np.array([signal*idler,pump*np.conjugate(idler),
                        pump*np.conjugate(signal)])


def cw_initial(p):
    q=np.arange(p["n"],dtype=float)/p["n"]
    return np.array([1.2+0.2*q,0.2*np.exp(2j*np.pi*q),
                     0.1j*np.exp(-1j*np.pi*q)],dtype=complex)


def cw_reference(initial,length,rtol):
    shape=initial.shape
    sol=solve_ivp(lambda z,x:mixing(x.reshape(shape)).ravel(),
                  (0.,length),initial.ravel(),method="DOP853",
                  rtol=rtol,atol=rtol/100,t_eval=[length])
    if not sol.success:
        raise RuntimeError("adaptive reference failed")
    return sol.y[:,-1].reshape(shape)


def pulse_model(p):
    dt=p["window"]/p["n"]
    t=np.arange(p["n"])*dt-p["window"]/2
    w=2*np.pi*np.fft.fftfreq(p["n"],dt)
    initial=np.array([p["pump"]*np.exp(-t*t/(2*p["pump_width"]**2)),
                      p["seed"]/np.cosh(t),np.zeros_like(t)],dtype=complex)
    generator=-1j*(np.asarray(p["walkoff"])[:,None]*w+
                    np.asarray(p["beta2"])[:,None]*w*w/2)
    return w,initial,generator


def propagator(p,generator,steps):
    """RK4 on the interaction-picture field relative to each step's start."""
    h=p["length"]/steps
    half=np.exp(generator*h/2)
    full=half*half

    def rhs(s):
        return np.fft.fft(mixing(np.fft.ifft(s,axis=-1)),axis=-1)

    def propagate(initial):
        s=np.fft.fft(initial,axis=-1)
        for _ in range(steps):
            k1=rhs(s)
            k2=rhs(half*(s+h*k1/2))/half
            k3=rhs(half*(s+h*k2/2))/half
            k4=rhs(full*(s+h*k3))/full
            s=full*(s+h*(k1+2*k2+2*k3+k4)/6)
        return np.fft.ifft(s,axis=-1)
    return propagate


def pulse_reference(p,steps):
    w,initial,generator=pulse_model(p)
    return propagator(p,generator,steps)(initial)


def cavity_reference(p,steps):
    w,initial,generator=pulse_model(p)
    propagate=propagator(p,generator,steps)
    pump,signal,idler=initial
    phase=p["retention"]*np.exp(1j*p["detuning"]-1j*w*p["delay"])
    history=[]
    for _ in range(p["roundtrips"]):
        outgoing=propagate(np.stack((pump,signal,idler)))
        signal=np.fft.ifft(phase*np.fft.fft(outgoing[1]))
        history.append(np.sum(np.abs(signal)**2))
        if not np.isfinite(signal).all():
            raise RuntimeError("nonfinite cavity reference")
    return signal,np.asarray(history)


def relative_error(a,b):
    if a.shape!=b.shape or not np.isfinite(a).all() or not np.isfinite(b).all():
        raise RuntimeError("nonfinite or incompatible reference")
    norm=np.linalg.norm(b)
    if not np.isfinite(norm) or norm<=0:
        raise RuntimeError("invalid reference norm")
    return float(np.linalg.norm(a-b)/norm)


def review_case(ident):
    case=get_case(ident,"standard")
    p=dict(case.parameters)
    result=case.compute(case.prepare(p))
    validation=case.validate(result)
    tol=p["validation_tol"]
    steps=p["steps"]
    extra={}
    if ident=="OP01":
        initial=cw_initial(p)
        coarse=cw_reference(initial,p["length"],1e-10)
        fine=cw_reference(initial,p["length"],1e-11)
        errors={"field":relative_error(result[-1],fine)}
        refinement={"field":relative_error(coarse,fine)}
        extra["reference_rtol"]=[1e-10,1e-11]
    elif ident=="OP02":
        coarse=pulse_reference(p,2*steps)
        fine=pulse_reference(p,4*steps)
        errors={"field":relative_error(result[-1],fine),
                "signal_idler":relative_error(result[-1][1:],fine[1:])}
        refinement={"field":relative_error(coarse,fine),
                    "signal_idler":relative_error(coarse[1:],fine[1:])}
        extra["reference_steps"]=[2*steps,4*steps]
    elif ident=="OP03":
        coarse,coarse_history=cavity_reference(p,2*steps)
        fine,fine_history=cavity_reference(p,4*steps)
        signal,history,_,_=result[-1]
        errors={"field":relative_error(signal,fine),
                "history":relative_error(history,fine_history)}
        refinement={"field":relative_error(coarse,fine),
                    "history":relative_error(coarse_history,fine_history)}
        extra.update(reference_steps=[2*steps,4*steps],roundtrips=p["roundtrips"])
    else:
        raise ValueError("unknown case")
    passed=bool(validation["passed"] and max(errors.values())<=tol
                and max(refinement.values())<=tol/4)
    return {"id":ident,"profile":"standard","n":p["n"],"steps":steps,
            "independent_errors":errors,"reference_refinement_errors":refinement,
            "validation_tol":tol,"reference_refinement_limit":tol/4,
            "production_validator_passed":bool(validation["passed"]),"passed":passed,**extra}


def main():
    rows=[review_case(ident) for ident in ("OP01","OP02","OP03")]
    report={"kind":"untimed-parametric-reference-review","schema_version":1,
            "official":False,"rows":rows,"passed":all(r["passed"] for r in rows),
            "limitations":["Synthetic phase-matched photon-flux models.",
                           "Same temporal grid; no continuum convergence claim.",
                           "OPO fixed-length history, not a steady-state or threshold determination.",
                           "No timings or hardware scores."]}
    print(json.dumps(report,indent=2,allow_nan=False),flush=True)
    return 0 if report["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
