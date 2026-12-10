"""Noncommuting driven chain and independent interaction-picture RK4 reference."""
from functools import lru_cache
import math

MODEL="noncommuting-chain-v1"
REF_TOL=1e-7
MAX_STEPS=65536
MAX_STATE_STEPS=100_000_000


def prepare(p):
    import numpy as np
    from .quantum_dynamics import chain
    n=p["n"]
    d=np.linspace(-p["bandwidth"]/2,p["bandwidth"]/2,n)
    x=np.exp(.13j*np.arange(n))/np.sqrt(n)
    k=chain(n)*p["coupling"]
    if p["method"]=="dop853-dense":
        k=k.toarray().astype(np.complex128)
    return p,d,k,x


def compute(data):
    import numpy as np
    from scipy.integrate import solve_ivp
    from scipy.sparse import bmat,diags
    from .quantum_dynamics import envelope
    p,d,k,x=data
    n=len(x)
    end=p["duration"]
    times=end*np.arange(1,5)/4
    def complex_rhs(t,z):
        if p["method"]=="dop853-stencil":
            v=np.zeros_like(z)
            v[:-1]+=z[1:]
            v[1:]+=z[:-1]
            v*=p["coupling"]
        else:
            v=k@z
        return -1j*(d*z+envelope(t,end)*v)
    if p["method"].startswith("radau"):
        def rhs(t,y):
            f=complex_rhs(t,y[:n]+1j*y[n:])
            return np.concatenate((f.real,f.imag))
        def jac(t,y):
            h=diags(d,format="csc")+envelope(t,end)*k
            zero=h*0.
            j=bmat([[zero,h],[-h,zero]],format="csc")
            return j.toarray() if p["method"]=="radau-dense" else j
        sol=solve_ivp(rhs,(0,end),np.concatenate((x.real,x.imag)),method="Radau",
                      jac=jac,rtol=p["rtol"],atol=p["atol"],t_eval=times)
        y=sol.y[:n]+1j*sol.y[n:] if sol.success else None
    else:
        sol=solve_ivp(complex_rhs,(0,end),x,method="DOP853",
                      rtol=p["rtol"],atol=p["atol"],t_eval=times)
        y=sol.y if sol.success else None
    return p,d,x,y,sol.success,sol.nfev,sol.njev,sol.nlu


def rk4_reference(n,bandwidth,duration,coupling,steps):
    """Independent fixed-step interaction-picture stencil; four checkpoints."""
    import numpy as np
    if steps<4 or steps%4:
        raise ValueError("reference steps must be a multiple of four")
    d=np.linspace(-bandwidth/2,bandwidth/2,n)
    z=np.exp(.13j*np.arange(n))/np.sqrt(n)
    gap=bandwidth/(n-1)
    h=duration/steps
    def rhs(t,v):
        phase=np.exp(1j*gap*t)
        a=-1j*coupling*(.6+.4*math.cos(2*math.pi*t/duration))
        out=np.zeros_like(v)
        out[:-1]=a*phase.conjugate()*v[1:]
        # Interior sites receive both neighbors; do not overwrite the upper band.
        out[1:]+=a*phase*v[:-1]
        return out
    snapshots=[]
    for i in range(steps):
        t=i*h
        k1=rhs(t,z)
        k2=rhs(t+h/2,z+h*k1/2)
        k3=rhs(t+h/2,z+h*k2/2)
        k4=rhs(t+h,z+h*k3)
        z=z+h*(k1+2*k2+2*k3+k4)/6
        if (i+1)%(steps//4)==0:
            snapshots.append(np.exp(-1j*d*((i+1)*h))*z)
    return np.stack(snapshots,axis=1)


@lru_cache(maxsize=1)
def reference(n,bandwidth,duration,coupling):
    """Convergence evidence, not a rigorous a priori error bound.

    Two consecutive differences below REF_TOL are required. Count all
    attempted state-steps, including coarser grids; never relax the gate.
    """
    import numpy as np
    scale=duration*(2*coupling+bandwidth/(n-1))
    steps=max(16,4*math.ceil(scale/4))
    previous=None
    consecutive=0
    work=0
    history=[]
    while steps<=MAX_STEPS and work+n*steps<=MAX_STATE_STEPS:
        current=rk4_reference(n,bandwidth,duration,coupling,steps)
        work+=n*steps
        if not np.isfinite(current).all():
            return None,{"converged":False,"reason":"nonfinite_reference","history":history}
        norm=float(np.max(np.abs(np.sum(np.abs(current)**2,axis=0)-1)))
        delta=None if previous is None else float(np.max(np.linalg.norm(current-previous,axis=0)))
        history.append({"steps":steps,"max_checkpoint_difference":delta,"max_norm_error":norm})
        consecutive=consecutive+1 if delta is not None and delta<=REF_TOL and norm<=REF_TOL else 0
        if consecutive>=2:
            current.flags.writeable=False
            return current,{"converged":True,"steps":steps,"history":history,"state_steps":work,
                            "reference_tolerance":REF_TOL}
        previous=current
        steps*=2
    return None,{"converged":False,"reason":"reference_budget_exhausted","history":history,
                 "state_steps":work,"reference_tolerance":REF_TOL}


def validate(result):
    import numpy as np
    p,d,x,y,success,nfev,njev,nlu=result
    counts={"solver_success":bool(success),"nfev":int(nfev),"njev":int(njev),"nlu":int(nlu)}
    if not success or y is None or y.shape!=(p["n"],4) or not np.isfinite(y).all():
        return {"passed":False,**counts}
    ref,info=reference(p["n"],p["bandwidth"],p["duration"],p["coupling"])
    if ref is None:
        return {"passed":False,"reference":info,**counts}
    errors=np.linalg.norm(y-ref,axis=0)
    norms=np.abs(np.sum(np.abs(y)**2,axis=0)-1)
    error=float(np.max(errors))
    norm=float(np.max(norms))
    tol=p["validation_tol"]
    # Reserve the reference convergence margin; this is a conservative
    # empirical gate, not a certified bound on the true solution error.
    return {"passed":error+REF_TOL<=tol and norm<=tol,
            "state_l2_error":error,"norm_error":norm,"tolerance":tol,
            "checkpoint_state_errors":[float(x) for x in errors],
            "checkpoint_norm_errors":[float(x) for x in norms],
            "reference":info,**counts}
