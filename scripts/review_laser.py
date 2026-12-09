"""Untimed independent Standard laser dynamics reference checks."""
import json

import numpy as np
from scipy.integrate import solve_ivp
from scipy.signal import resample

from laserbench.registry import get_case


def rate_initial(p):
    pump=np.linspace(.75,.85,p["n"])
    active=np.arange(p["n"])%2==1
    equilibrium=(pump/p["loss"]-1)/p["tau_g"]
    s=np.where(active,1e-6,1.3*equilibrium)
    g=np.where(active,pump,p["loss"])
    return pump,active,np.array([s,g])


def rate_reference(p,rtol):
    pump,active,initial=rate_initial(p)
    n=p["n"]
    def rhs(t,y):
        s,g=y.reshape(2,n)
        high_loss=1/(1+np.exp(np.clip((t-p["switch_time"])/p["switch_width"],-700,700)))
        loss=p["loss"]+active*p["extra_loss"]*high_loss
        return np.concatenate(((g-loss)*s,(pump-g)/p["tau_g"]-g*s))
    sol=solve_ivp(rhs,(0,p["duration"]),initial.ravel(),method="DOP853",
                  t_eval=np.linspace(0,p["duration"],p["samples"]),rtol=rtol,
                  atol=np.r_[np.full(n,rtol*1e-9),np.full(n,rtol*.01)])
    if not sol.success or not np.isfinite(sol.y).all() or np.any(sol.y<=0):
        raise RuntimeError("invalid physical-coordinate rate reference")
    return sol.y


def trajectory_error(a,b):
    if a.shape!=b.shape or not np.isfinite(a).all() or not np.isfinite(b).all():
        raise RuntimeError("invalid trajectory")
    norm=np.linalg.norm(b,axis=1)
    if np.any(norm<=0):
        raise RuntimeError("zero reference trajectory")
    return float(np.max(np.linalg.norm(a-b,axis=1)/norm))


def rate_review():
    case=get_case("LS01","standard")
    p=dict(case.parameters)
    result=case.compute(case.prepare(p))
    checks=case.validate(result)
    actual=result[-1].y
    coarse=rate_reference(p,1e-10)
    fine=rate_reference(p,1e-11)
    err=trajectory_error(actual,fine)
    refine=trajectory_error(coarse,fine)
    # Relative error of every photon sample: diagnostic, not a new workload gate.
    photon_error=float(np.max(np.abs(actual[:p["n"]]/fine[:p["n"]]-1)))
    tol=p["validation_tol"]
    return {"id":"LS01","profile":"standard","n":p["n"],"samples":p["samples"],
            "independent_error":err,"reference_refinement_error":refine,
            "max_pointwise_photon_relative_error_diagnostic":photon_error,
            "reference_rtol":[1e-10,1e-11],"validation_tol":tol,
            "reference_refinement_limit":tol/4,"production_validator_passed":bool(checks["passed"]),
            "passed":bool(checks["passed"] and err<=tol and refine<=tol/4)}


def cavity_initial(p):
    n=p["n"]
    t=np.arange(n)*p["window"]/n-p["window"]/2
    if not p["dynamic"]:
        return (.08/np.cosh(t)).astype(complex)
    modes=np.arange(-16,17)
    rng=np.random.Generator(np.random.PCG64(p["seed"]))
    coeff=rng.standard_normal(33)+1j*rng.standard_normal(33)
    # Build the exact sampled Fourier series via inverse FFT instead of
    # multiplying a dense matrix of time-domain complex exponentials.
    spectrum=np.zeros(n,dtype=complex)
    spectrum[modes%n]=n*coeff*np.exp(-1j*np.pi*modes)
    return p["noise"]*np.fft.ifft(spectrum)/np.sqrt(66)


def reservoir_update(value,baseline,energy,scale,recovery):
    # Equivalent affine recovery form, avoiding subtraction near equilibrium.
    return np.exp(-recovery-energy/scale)*value-baseline*np.expm1(-recovery)


def cavity_reference(p):
    n=p["n"]
    dt=p["window"]/n
    w=2*np.pi*np.fft.fftfreq(n,dt)
    transfer=np.exp(-w*w/(2*p["filter_width"]**2))*np.exp(-.5j*p["dispersion"]*w*w)
    u=cavity_initial(p)
    g,q=p["g0"],p["q0"]
    history=np.empty((p["roundtrips"],3))
    for k in range(p["roundtrips"]):
        incident=float(dt*np.sum(np.abs(u)**2))
        gain=g if p["dynamic"] else p["g0"]/(1+incident/p["gain_energy"])
        # Uniform scalar gain commutes with the linear filter.
        u=np.fft.ifft(transfer*np.fft.fft(u))*np.exp(gain/2)
        intensity=u.real**2+u.imag**2
        filtered=float(dt*np.sum(intensity))
        loss=p["loss"]+(q if p["dynamic"] else p["q0"])/(1+intensity/p["sat_intensity"])
        u=u*np.exp(-loss/2+1j*p["kerr"]*intensity)
        if p["dynamic"]:
            g=reservoir_update(g,p["g0"],incident,p["gain_energy"],p["gain_recovery"])
            q=reservoir_update(q,p["q0"],filtered,p["absorber_energy"],p["absorber_recovery"])
        history[k]=dt*np.sum(np.abs(u)**2),g,q
    if not np.isfinite(u).all() or not np.isfinite(history).all():
        raise RuntimeError("nonfinite cavity reference")
    return u,history


def cavity_errors(u,h,ref,ref_h):
    if u.shape!=ref.shape or h.shape!=ref_h.shape or not all(np.isfinite(x).all() for x in (u,h,ref,ref_h)):
        raise RuntimeError("incompatible or nonfinite cavity outputs")
    field_norm=np.linalg.norm(ref)
    energy_norm=np.linalg.norm(ref_h[:,0])
    if field_norm<=0 or energy_norm<=0:
        raise RuntimeError("zero cavity reference norm")
    phase=np.exp(1j*np.angle(np.vdot(ref,u)))
    return {"field":float(np.linalg.norm(u-phase*ref)/field_norm),
            "history":float(np.linalg.norm(h[:,0]-ref_h[:,0])/energy_norm),
            "reservoir":float(np.max(np.abs(h[:,1:]-ref_h[:,1:])))}


def cavity_review(ident):
    case=get_case(ident,"standard")
    p=dict(case.parameters)
    result=case.compute(case.prepare(p))
    checks=case.validate(result)
    u,h,_=result[-1]
    same,same_h=cavity_reference(p)
    fine,fine_h=cavity_reference({**p,"n":2*p["n"]})
    finer,finer_h=cavity_reference({**p,"n":4*p["n"]})
    same_errors=cavity_errors(u,h,same,same_h)
    fine_errors=cavity_errors(u,h,resample(fine,p["n"]),fine_h)
    refine=cavity_errors(fine,fine_h,resample(finer,2*p["n"]),finer_h)
    tol=p["validation_tol"]
    return {"id":ident,"profile":"standard","n":p["n"],"roundtrips":p["roundtrips"],
            "same_grid_errors":same_errors,"independent_errors":fine_errors,
            "reference_refinement_errors":refine,"reference_grids":[p["n"],2*p["n"],4*p["n"]],
            "validation_tol":tol,"reference_refinement_limit":tol/4,
            "production_validator_passed":bool(checks["passed"]),
            "passed":bool(checks["passed"] and max(same_errors.values())<=tol
                          and max(fine_errors.values())<=tol and max(refine.values())<=tol/4)}


def main():
    rows=[rate_review(),cavity_review("LS02"),cavity_review("LS03")]
    report={"kind":"untimed-laser-reference-review","schema_version":1,"official":False,
            "rows":rows,"passed":all(row["passed"] for row in rows),
            "limitations":["Synthetic rate equations and discrete phenomenological cavity maps.",
                           "Global phase alignment only; no cyclic time-shift fitting.",
                           "Deterministic seed agreement does not establish robustness to arbitrary noise.",
                           "No experimental validation, hardware timing or official scores."]}
    print(json.dumps(report,indent=2,allow_nan=False),flush=True)
    return 0 if report["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
