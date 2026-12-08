"""Dimensionless rate equations and phenomenological laser cavity maps."""
from .registry import Case


def rate_prepare(p):
    import numpy as np
    n = p["n"]
    pump = np.linspace(0.75,0.85,n)
    active = np.arange(n)%2 == 1
    # Alternate small CW perturbations and an initially high-loss Q switch.
    equilibrium = (pump/p["loss"]-1)/p["tau_g"]
    photons = np.where(active,1e-6,1.3*equilibrium)
    gain = np.where(active,pump,p["loss"])
    y = np.stack((photons,gain))
    t = np.linspace(0,p["duration"],p["samples"])
    return p,pump,active,y,t


def rate_rhs(t,y,data):
    import numpy as np
    from scipy.special import expit
    p,pump,active,_,_ = data
    s,g = y.reshape(2,-1)
    loss = p["loss"] + active*p["extra_loss"]*expit((p["switch_time"]-t)/p["switch_width"])
    return np.stack(((g-loss)*s,(pump-g)/p["tau_g"]-g*s)).ravel()


def log_rate_rhs(t,y,data):
    import numpy as np
    from scipy.special import expit
    p,pump,active,_,_ = data
    log_s,g = y.reshape(2,-1)
    loss = p["loss"] + active*p["extra_loss"]*expit((p["switch_time"]-t)/p["switch_width"])
    return np.stack((g-loss,(pump-g)/p["tau_g"]-g*np.exp(log_s))).ravel()


def integrate_rates(data,rtol,atol):
    import numpy as np
    from scipy.integrate import solve_ivp
    p,pump,active,y,t = data
    initial = y.copy()
    initial[0] = np.log(initial[0])
    sol = solve_ivp(lambda t,y:log_rate_rhs(t,y,data),(0,p["duration"]),initial.ravel(),
                    t_eval=t,method="DOP853",rtol=rtol,atol=atol)
    sol.y[:p["n"]] = np.exp(sol.y[:p["n"]])
    return sol


def reference_rates(data):
    import numpy as np
    from scipy.integrate import solve_ivp
    p,pump,active,y,t = data
    # Independent coordinates: physical S, G; resolve the small photon seed
    # throughout the high-loss stage rather than merely the final pulse.
    atol = np.r_[np.full(p["n"],1e-18),np.full(p["n"],1e-12)]
    return solve_ivp(lambda t,y:rate_rhs(t,y,data),(0,p["duration"]),y.ravel(),
                     t_eval=t,method="RK45",rtol=1e-10,atol=atol)


def rate_compute(data):
    p = data[0]
    return data,integrate_rates(data,p["rtol"],p["atol"])


def rate_validate(result):
    import numpy as np
    data,sol = result
    p,pump,active,y,t = data
    if not sol.success or not np.isfinite(sol.y).all():
        return {"passed":False,"reason":"integration_failed"}
    ref = reference_rates(data)
    if not ref.success or not np.isfinite(ref.y).all():
        return {"passed":False,"reason":"reference_failed"}
    # Normalize each trajectory separately so low-amplitude channels count.
    norm = np.maximum(np.linalg.norm(ref.y,axis=1),1e-30)
    err = float(np.max(np.linalg.norm(sol.y-ref.y,axis=1)/norm))
    photons,gain = sol.y.reshape(2,p["n"],-1)
    equilibrium = (pump/p["loss"]-1)/p["tau_g"]
    peak_ratio = float(np.min(photons[active].max(axis=1)/equilibrium[active]))
    cw_final = float(np.max(np.abs(photons[~active,-1]/equilibrium[~active]-1)))
    minimum = float(sol.y.min())
    tol = p["validation_tol"]
    return {"passed":err<=tol and minimum>=-p["atol"]*10 and peak_ratio>2 and cw_final<0.01,
            "max_relative_trajectory_error":err,"tolerance":tol,"minimum_state":minimum,
            "min_q_switch_peak_to_cw":peak_ratio,"max_cw_final_relative_error":cw_final,
            "nfev":int(sol.nfev),"reference_nfev":int(ref.nfev)}


def cavity_prepare(p):
    import numpy as np
    n = p["n"]
    dt = p["window"]/n
    t = (np.arange(n)-n//2)*dt
    w = 2*np.pi*np.fft.fftfreq(n,dt)
    if p["dynamic"]:
        # Fixed band-limited complex noise: same Fourier coefficients for every grid.
        modes = np.arange(-16,17)
        rng = np.random.Generator(np.random.PCG64(p["seed"]))
        c = rng.standard_normal(len(modes))+1j*rng.standard_normal(len(modes))
        a = p["noise"]*(np.exp(2j*np.pi*t[:,None]*modes/p["window"])@c)/np.sqrt(2*len(modes))
    else:
        a = (0.08/np.cosh(t)).astype(np.complex128)
    filt = np.exp(-w*w/(2*p["filter_width"]**2)-0.5j*p["dispersion"]*w*w)
    return p,t,w,dt,a,filt


def recover(value,baseline,energy,saturation,recovery):
    import math
    return baseline+(value*math.exp(-energy/saturation)-baseline)*math.exp(-recovery)


def cavity_step(a,g,q,data,workers=1):
    import numpy as np
    from scipy.fft import fft,ifft
    p,t,w,dt,initial,filt = data
    energy = float(dt*np.vdot(a,a).real)
    gain = g if p["dynamic"] else p["g0"]/(1+energy/p["gain_energy"])
    amplified = a*np.exp(gain/2)
    u = ifft(filt*fft(amplified,workers=workers),workers=workers)
    e_filtered = float(dt*np.vdot(u,u).real)
    # SPM changes phase only. Absorber is fast intensity-dependent loss,
    # with a phenomenological slow modulation-depth state in LS03.
    u *= np.exp(1j*p["kerr"]*np.abs(u)**2)
    absorber = q if p["dynamic"] else p["q0"]
    u *= np.exp(-0.5*(p["loss"]+absorber/(1+np.abs(u)**2/p["sat_intensity"])))
    e_out = float(dt*np.vdot(u,u).real)
    if p["dynamic"]:
        g = recover(g,p["g0"],energy,p["gain_energy"],p["gain_recovery"])
        q = recover(q,p["q0"],e_filtered,p["absorber_energy"],p["absorber_recovery"])
    # Passive components cannot increase total pulse energy.
    e_amp = energy*np.exp(gain)
    violation = max(0.,e_filtered-e_amp,e_out-e_filtered)/max(e_amp,1e-30)
    return u,g,q,e_out,float(violation)


def cavity_evolve(data,workers=1):
    import numpy as np
    p,t,w,dt,a,filt = data
    u = a.copy()
    g,q = p["g0"],p["q0"]
    history = np.empty((p["roundtrips"],3))
    violation = 0.
    for i in range(p["roundtrips"]):
        u,g,q,energy,v = cavity_step(u,g,q,data,workers)
        history[i] = energy,g,q
        violation = max(violation,v)
        if not np.isfinite(history[i]).all() or not np.isfinite(u).all():
            return u,history[:i+1],float("inf")
    return u,history,violation


def cavity_compute(data):
    import os
    return data,cavity_evolve(data,int(os.environ.get("LASERBENCH_NATIVE_THREADS","1")))


def cavity_validate(result):
    import numpy as np
    from scipy.signal import resample
    from scipy.fft import fft
    data,(u,history,violation) = result
    p,t,w,dt,a,filt = data
    if not np.isfinite(u).all() or not np.isfinite(history).all() or not np.isfinite(violation):
        return {"passed":False,"reason":"nonfinite_field"}
    # Untimed finer temporal grid, identical physical parameters and
    # Fourier seed; compare phase-invariant complex field and history.
    fine = cavity_prepare({**p,"n":2*p["n"]})
    ref,ref_history,ref_v = cavity_evolve(fine)
    if not np.isfinite(ref).all() or not np.isfinite(ref_history).all() or not np.isfinite(ref_v):
        return {"passed":False,"reason":"nonfinite_reference"}
    ref = resample(ref,len(u))
    overlap = np.vdot(ref,u)
    phase = np.exp(1j*np.angle(overlap))
    error = float(np.linalg.norm(u-phase*ref)/max(np.linalg.norm(ref),1e-30))
    hist_error = float(np.linalg.norm(history[:,0]-ref_history[:,0])/max(np.linalg.norm(ref_history[:,0]),1e-30))
    state_error = float(np.max(np.abs(history[:,1:]-ref_history[:,1:])))
    intensity = np.abs(u)**2
    contrast = float(intensity.max()/max(intensity.mean(),1e-30))
    peaks = int(np.sum((intensity>np.roll(intensity,1)) &
                       (intensity>np.roll(intensity,-1)) &
                       (intensity>0.3*intensity.max())))
    spectrum = np.abs(fft(u))**2
    edge = float(spectrum[np.abs(w)>0.8*np.max(np.abs(w))].sum()/max(spectrum.sum(),1e-30))
    tail = history[-min(20,len(history)):,0]
    drift = float(np.ptp(tail)/max(tail.max(),1e-30))
    tol = p["validation_tol"]
    bounded = bool(np.all(history[:,1]>=0) and np.all(history[:,1]<=p["g0"]+1e-12)
                   and np.all(history[:,2]>=0) and np.all(history[:,2]<=p["q0"]+1e-12))
    return {"passed":max(error,hist_error,state_error)<=tol and violation<=1e-10
                     and bounded and contrast>5 and peaks==1 and drift<0.02
                     and edge<1e-5 and float(history[-1,0])>1e-3,
            "relative_field_refinement_error":error,"relative_history_error":hist_error,
            "max_gain_absorber_error":state_error,"tolerance":tol,
            "passive_energy_violation":violation,"gain_absorber_bounded":bounded,
            "final_energy":float(history[-1,0]),"peak_to_mean_intensity":contrast,
            "significant_pulse_peaks":peaks,"last_twenty_roundtrip_relative_range":drift,
            "spectral_edge_fraction":edge}


def laser_cases():
    result = []
    configs = {"smoke":(8,128,250,256,250),
               "quick":(128,1024,800,1024,800),
               "standard":(1024,4096,3000,4096,5000),
               "extended":(8192,16384,3000,16384,5000)}
    for profile,(nr,n,rt,nd,rtd) in configs.items():
        p = {"n":nr,"duration":180.,"samples":361,"loss":0.2,
             "extra_loss":0.9,"switch_time":30.,"switch_width":0.4,"tau_g":30.,
             "rtol":1e-8,"atol":1e-10,"validation_tol":1e-5}
        result.append(Case("LS01",2,"laser-dynamics",profile,
                           "laser-log-photon-rate-equations-dop853","float64","scipy",p,
                           rate_prepare,rate_compute,rate_validate,estimated_bytes=65536*nr))
        common = {"window":40.,"g0":0.75,"q0":0.35,"loss":0.12,
                  "gain_energy":2.,"sat_intensity":0.15,"filter_width":3.,
                  "dispersion":0.05,"kerr":0.1,"gain_recovery":0.15,
                  "absorber_recovery":1.,"absorber_energy":4.,"seed":123,
                  "noise":1e-4,"validation_tol":0.02}
        p = {**common,"n":n,"roundtrips":rt,"dynamic":False}
        result.append(Case("LS02",1,"laser-dynamics",profile,
                           "fast-absorber-cavity-map","complex128","scipy-pocketfft",p,
                           cavity_prepare,cavity_compute,cavity_validate,
                           estimated_bytes=4096*n+128*rt))
        p = {**common,"n":nd,"roundtrips":rtd,"dynamic":True}
        result.append(Case("LS03",1,"laser-dynamics",profile,
                           "noise-seeded-dynamic-cavity-map","complex128","scipy-pocketfft",p,
                           cavity_prepare,cavity_compute,cavity_validate,
                           estimated_bytes=4096*nd+128*rtd))
    return tuple(result)
