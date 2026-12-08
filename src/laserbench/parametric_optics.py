"""Photon-flux normalized, dimensionless three-wave mixing and cavity maps."""
from .registry import Case


def mixing_rhs(y):
    import numpy as np
    p,s,i = y
    return np.stack((1j*s*i,1j*p*i.conj(),1j*p*s.conj()))


def rk4_step(y,h):
    k1 = mixing_rhs(y)
    k2 = mixing_rhs(y+h*k1/2)
    k3 = mixing_rhs(y+h*k2/2)
    k4 = mixing_rhs(y+h*k3)
    return y+h*(k1+2*k2+2*k3+k4)/6


def invariants(y):
    import numpy as np
    powers = np.sum(np.abs(y.reshape(3,-1))**2,axis=1)
    return np.array([powers[0]+powers[1],powers[0]+powers[2]])


def balance_error(a,b):
    import numpy as np
    ref = invariants(a)
    return float(np.max(np.abs(invariants(b)-ref)/np.maximum(ref,1e-30)))


def cw_prepare(p):
    import numpy as np
    # Independent phase and amplitude conditions; vectorized ensemble.
    q = np.linspace(0.,1.,p["n"],endpoint=False)
    y = np.stack((1.2+0.2*q,0.2*np.exp(2j*np.pi*q),
                  0.1j*np.exp(-1j*np.pi*q))).astype(np.complex128)
    return p,y


def cw_propagate(y,length,steps):
    h = length/steps
    for _ in range(steps):
        y = rk4_step(y,h)
    return y


def cw_compute(data):
    p,y = data
    return data,cw_propagate(y,p["length"],p["steps"])


def cw_validate(result):
    import numpy as np
    (p,y),out = result
    if not np.isfinite(out).all():
        return {"passed":False,"reason":"nonfinite_field"}
    ref = cw_propagate(y,p["length"],2*p["steps"])
    if not np.isfinite(ref).all():
        return {"passed":False,"reason":"nonfinite_reference"}
    err = float(np.linalg.norm(out-ref)/np.linalg.norm(ref))
    balance = balance_error(y,out)
    # Check individual ensembles too, not only the integrated invariant.
    a = np.abs(y)**2
    b = np.abs(out)**2
    per_sample = float(np.max(np.abs((b[0]+b[1])-(a[0]+a[1]))/(a[0]+a[1])))
    per_sample = max(per_sample,float(np.max(np.abs((b[0]+b[2])-(a[0]+a[2]))/(a[0]+a[2]))))
    tol = p["validation_tol"]
    return {"passed":max(err,balance,per_sample)<=tol,
            "relative_refinement_error":err,"manley_rowe_error":balance,
            "max_sample_balance_error":per_sample,"tolerance":tol}


def pulse_prepare(p):
    import numpy as np
    n = p["n"]
    dt = p["window"]/n
    t = (np.arange(n)-n//2)*dt
    w = 2*np.pi*np.fft.fftfreq(n,dt)
    pump = p["pump"]*np.exp(-0.5*(t/p["pump_width"])**2)
    signal = p["seed"]/np.cosh(t)
    y = np.stack((pump,signal,np.zeros(n))).astype(np.complex128)
    # FFT exp(-i*w*t): -v*d/dt + i*beta2*d²/dt²/2.
    v = np.asarray(p["walkoff"])[:,None]
    beta = np.asarray(p["beta2"])[:,None]
    d = -1j*(v*w+0.5*beta*w*w)
    return p,t,w,y,d


def half_operator(data,steps):
    import numpy as np
    p,t,w,y,d = data
    return np.exp(d*p["length"]/(2*steps))


def pulse_propagate(y,length,steps,half,workers=1):
    from scipy.fft import fft,ifft
    h = length/steps
    for _ in range(steps):
        y = ifft(half*fft(y,axis=-1,workers=workers),axis=-1,workers=workers)
        y = rk4_step(y,h)
        y = ifft(half*fft(y,axis=-1,workers=workers),axis=-1,workers=workers)
    return y


def fft_workers():
    import os
    return int(os.environ.get("LASERBENCH_NATIVE_THREADS","1"))


def opa_compute(data):
    p,t,w,y,d = data
    out = pulse_propagate(y,p["length"],p["steps"],half_operator(data,p["steps"]),fft_workers())
    return data,out


def edge_fraction(y,t,window):
    import numpy as np
    intensity = np.abs(y)**2
    edge = np.abs(t)>0.4*window
    return float(np.max(np.sum(intensity[...,edge],axis=-1)/
                        np.maximum(np.sum(intensity,axis=-1),1e-30)))


def opa_validate(result):
    import numpy as np
    data,out = result
    p,t,w,y,d = data
    if not np.isfinite(out).all():
        return {"passed":False,"reason":"nonfinite_field"}
    steps = 2*p["steps"]
    ref = pulse_propagate(y,p["length"],steps,half_operator(data,steps))
    if not np.isfinite(ref).all():
        return {"passed":False,"reason":"nonfinite_reference"}
    err = float(np.linalg.norm(out-ref)/np.linalg.norm(ref))
    signal_error = float(np.linalg.norm(out[1:]-ref[1:])/max(np.linalg.norm(ref[1:]),1e-30))
    balance = balance_error(y,out)
    edge = edge_fraction(out,t,p["window"])
    tol = p["validation_tol"]
    return {"passed":max(err,signal_error)<=tol and balance<=p["balance_tol"] and edge<=p["edge_tol"],
            "relative_refinement_error":err,"signal_idler_error":signal_error,
            "manley_rowe_error":balance,"temporal_edge_fraction":edge,
            "tolerance":tol,"balance_tolerance":p["balance_tol"],"edge_tolerance":p["edge_tol"]}


def cavity(data,steps,workers=1):
    import numpy as np
    from scipy.fft import fft,ifft
    p,t,w,y,d = data
    half = half_operator(data,steps)
    boundary = p["retention"]*np.exp(1j*(p["detuning"]-w*p["delay"]))
    signal = y[1].copy()
    pump = y[0]
    zero = np.zeros_like(pump)
    history = []
    max_balance = 0.
    max_boundary_error = 0.
    for _ in range(p["roundtrips"]):
        incoming = np.stack((pump,signal,zero))
        outgoing = pulse_propagate(incoming,p["length"],steps,half,workers)
        signal = ifft(boundary*fft(outgoing[1],workers=workers),workers=workers)
        # Per-pass crystal photon balance and signal-only boundary loss.
        max_balance = max(max_balance,balance_error(incoming,outgoing))
        expected = p["retention"]**2*np.vdot(outgoing[1],outgoing[1]).real
        actual = np.vdot(signal,signal).real
        max_boundary_error = max(max_boundary_error,float(abs(actual-expected)/max(expected,1e-30)))
        history.append(float(actual))
        if not np.isfinite(signal).all() or not np.isfinite(outgoing).all():
            return signal,np.asarray(history),float("inf"),float("inf")
    return signal,np.asarray(history),max_balance,max_boundary_error


def opo_compute(data):
    p = data[0]
    return data,cavity(data,p["steps"],fft_workers())


def opo_validate(result):
    import numpy as np
    data,(signal,history,balance,boundary_error) = result
    p,t,w,y,d = data
    if not np.isfinite(signal).all() or not np.isfinite(history).all() or not np.isfinite([balance,boundary_error]).all():
        return {"passed":False,"reason":"nonfinite_field"}
    ref,ref_history,ref_balance,ref_boundary = cavity(data,2*p["steps"])
    if not np.isfinite(ref).all() or not np.isfinite(ref_history).all():
        return {"passed":False,"reason":"nonfinite_reference"}
    err = float(np.linalg.norm(signal-ref)/max(np.linalg.norm(ref),1e-30))
    history_error = float(np.linalg.norm(history-ref_history)/max(np.linalg.norm(ref_history),1e-30))
    edge = edge_fraction(signal,t,p["window"])
    tail = history[-min(10,len(history)):]
    drift = float((tail.max()-tail.min())/max(tail.max(),1e-30))
    tol = p["validation_tol"]
    return {"passed":max(err,history_error)<=tol and balance<=p["balance_tol"]
                     and boundary_error<=1e-10 and edge<=p["edge_tol"],
            "relative_refinement_error":err,"relative_history_error":history_error,
            "manley_rowe_error":balance,"boundary_loss_error":boundary_error,
            "temporal_edge_fraction":edge,"last_signal_energy_grid_units":float(history[-1]),
            "last_ten_roundtrip_relative_range":drift,
            "tolerance":tol,"balance_tolerance":p["balance_tol"],"edge_tolerance":p["edge_tol"]}


def parametric_cases():
    result = []
    configs = {"smoke":(64,80,128,12,128,8,24),
               "quick":(2048,150,1024,40,512,12,120),
               "standard":(16384,200,4096,80,2048,20,300),
               "extended":(131072,200,16384,160,8192,40,300)}
    for profile,(nc,sc,na,sa,no,so,rt) in configs.items():
        p = {"n":nc,"length":1.,"steps":sc,"validation_tol":1e-6}
        result.append(Case("OP01",1,"parametric-optics",profile,
                           "cw-three-wave-rk4","complex128","numpy",p,
                           cw_prepare,cw_compute,cw_validate,estimated_bytes=1024*nc))
        common = {"window":24.,"length":0.7,"pump_width":3.,
                  "walkoff":[0.,0.06,-0.08],"beta2":[0.02,-0.015,0.025],
                  "balance_tol":1e-5,"edge_tol":1e-5}
        p = {**common,"n":na,"steps":sa,"pump":1.5,"seed":0.2,
             "validation_tol":3e-4}
        result.append(Case("OP02",1,"parametric-optics",profile,
                           "pulsed-opa-strang-rk4","complex128","scipy-pocketfft",p,
                           pulse_prepare,opa_compute,opa_validate,estimated_bytes=2048*na))
        p = {**common,"n":no,"steps":so,"roundtrips":rt,"pump":0.9,"seed":0.02,
             "retention":0.9,"detuning":0.01,"delay":0.005,
             "validation_tol":0.02}
        result.append(Case("OP03",1,"parametric-optics",profile,
                           "singly-resonant-opo-map","complex128","scipy-pocketfft",p,
                           pulse_prepare,opo_compute,opo_validate,estimated_bytes=2048*no+64*rt))
    return tuple(result)
