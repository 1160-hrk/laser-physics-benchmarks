"""Dimensionless NLSE/GNLSE candidate workloads. FFT convention: exp(-i*w*t)."""
from .registry import Case


def grid(p):
    import numpy as np
    n = p["n"]
    dt = p["window"]/n
    t = (np.arange(n)-n//2)*dt
    w = 2*np.pi*np.fft.fftfreq(n,dt)
    return t,w,dt


def nlse_prepare(p):
    import numpy as np
    t,w,dt = grid(p)
    a = (1/np.cosh(t)).astype(np.complex128)
    h = p["distance"]/p["steps"]
    return p,t,w,dt,a,np.exp(-0.25j*h*w*w)


def nlse_compute(data):
    import numpy as np
    from scipy.fft import fft,ifft
    import os
    p,t,w,dt,a,half = data
    workers = int(os.environ.get("LASERBENCH_NATIVE_THREADS","1"))
    h = p["distance"]/p["steps"]
    u = a.copy()
    for _ in range(p["steps"]):
        u = ifft(half*fft(u,workers=workers),workers=workers)
        u *= np.exp(1j*h*np.abs(u)**2)
        u = ifft(half*fft(u,workers=workers),workers=workers)
    return p,t,a,u


def nlse_validate(result):
    import numpy as np
    p,t,a,u = result
    ref = a*np.exp(0.5j*p["distance"])
    err = float(np.linalg.norm(u-ref)/np.linalg.norm(ref))
    energy = float(abs(np.vdot(u,u).real/np.vdot(a,a).real-1))
    finite = bool(np.isfinite(u).all())
    tol = p["validation_tol"]
    return {"passed":finite and max(err,energy)<=tol,
            "relative_field_error":err if finite else None,
            "relative_energy_error":energy if finite else None,"tolerance":tol}


def raman_kernel(p,dt):
    import numpy as np
    # Causal response on the nonnegative lag grid; periodic convolution.
    tau = np.arange(p["n"])*dt
    t1,t2 = p["tau1"],p["tau2"]
    response = (t1*t1+t2*t2)/(t1*t2*t2)*np.exp(-tau/t2)*np.sin(tau/t1)
    response /= np.sum(response)*dt
    return response


def gnlse_prepare(p):
    import numpy as np
    from scipy.fft import fft
    t,w,dt = grid(p)
    a = p["order"]/np.cosh(t)
    a = a.astype(np.complex128)
    # dA/dz = i*d(w)*A in Fourier space.
    d = -0.5*w*w-p["beta3"]*w**3/6
    response = (fft(raman_kernel(p,dt))*dt
                if p["raman_fraction"] else None)
    return p,t,w,dt,a,1j*d,response


def nonlinear_spectrum(s,data,workers=1):
    import numpy as np
    from scipy.fft import fft,ifft
    p,t,w,dt,a,d,response = data
    u = ifft(s,workers=workers)
    intensity = np.abs(u)**2
    f = p["raman_fraction"]
    if f:
        delayed = ifft(fft(intensity,workers=workers)*response,workers=workers).real
        intensity = (1-f)*intensity+f*delayed
    # Fourier derivative is +i*w, hence 1+i*s0*d/dt -> 1-s0*w.
    return 1j*(1-p["shock"]*w)*fft(u*intensity,workers=workers)


def rk4ip(data,steps,workers=1):
    import numpy as np
    from scipy.fft import fft,ifft
    p,t,w,dt,a,d,response = data
    h = p["distance"]/steps
    e = np.exp(d*h/2)
    s = fft(a,workers=workers)
    for _ in range(steps):
        mid = e*s
        k1 = h*e*nonlinear_spectrum(s,data,workers)
        k2 = h*nonlinear_spectrum(mid+k1/2,data,workers)
        k3 = h*nonlinear_spectrum(mid+k2/2,data,workers)
        k4 = h*nonlinear_spectrum(e*(mid+k3),data,workers)
        s = e*(mid+(k1+2*k2+2*k3)/6)+k4/6
    return ifft(s,workers=workers)


def gnlse_compute(data):
    import os
    p = data[0]
    workers = int(os.environ.get("LASERBENCH_NATIVE_THREADS","1"))
    return data,rk4ip(data,p["steps"],workers)


def gnlse_validate(result):
    import numpy as np
    from scipy.fft import fft
    data,u = result
    p,t,w,dt,a,d,response = data
    if not np.isfinite(u).all():
        return {"passed":False,"reason":"nonfinite_field"}
    # Untimed fixed refinement on the same temporal grid. This checks
    # longitudinal discretization, not continuum/grid convergence.
    ref = rk4ip(data,2*p["steps"],1)
    if not np.isfinite(ref).all():
        return {"passed":False,"reason":"nonfinite_reference"}
    err = float(np.linalg.norm(u-ref)/max(np.linalg.norm(ref),1e-30))
    spectrum = np.abs(fft(u))**2
    edge = np.abs(t)>0.4*p["window"]
    tail = np.abs(w)>0.8*np.max(np.abs(w))
    temporal_edge = float(np.sum(np.abs(u[edge])**2)/np.sum(np.abs(u)**2))
    spectral_edge = float(np.sum(spectrum[tail])/np.sum(spectrum))
    energy_ratio = float(np.vdot(u,u).real/np.vdot(a,a).real)
    # Raman + shock can change pulse energy in this envelope convention;
    # do not impose NLSE energy conservation on the full model.
    return {"passed":err<=p["validation_tol"] and temporal_edge<=p["edge_tol"]
                     and spectral_edge<=p["edge_tol"],
            "relative_refinement_error":err,"tolerance":p["validation_tol"],
            "temporal_edge_fraction":temporal_edge,"spectral_edge_fraction":spectral_edge,
            "edge_tolerance":p["edge_tol"],"energy_ratio":energy_ratio}


def optical_cases():
    result = []
    configs = {"smoke":(256,80,1.,512,120,0.5),
               "quick":(2048,400,4.,2048,400,1.),
               "standard":(8192,1200,8.,8192,1000,2.),
               "extended":(32768,2400,8.,16384,2000,2.)}
    for profile,(n,steps,distance,ng,sg,dg) in configs.items():
        p = {"n":n,"window":40.,"steps":steps,"distance":distance,
             "validation_tol":3e-4}
        result.append(Case("NL01",1,"nonlinear-optics",profile,
                           "nlse-strang-ssfm","complex128","scipy-pocketfft",
                           p,nlse_prepare,nlse_compute,nlse_validate,
                           estimated_bytes=512*n))
        p = {"n":ng,"window":40.,"steps":sg,"distance":dg,
             "order":2.,"beta3":0.025,"raman_fraction":0.18,
             "tau1":0.12,"tau2":0.32,"shock":0.025,
             "validation_tol":3e-4,"edge_tol":1e-5}
        result.append(Case("NL02",2 if profile=="extended" else 1,"nonlinear-optics",profile,
                           "gnlse-rk4ip","complex128","scipy-pocketfft",
                           p,gnlse_prepare,gnlse_compute,gnlse_validate,
                           estimated_bytes=1024*ng))
    return tuple(result)
