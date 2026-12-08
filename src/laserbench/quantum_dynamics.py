"""Driven sparse TDSE and Lindblad calibration cases with analytic reductions."""
from .registry import Case


def envelope(t, duration):
    import numpy as np
    return 0.6 + 0.4*np.cos(2*np.pi*t/duration)


def area(t, duration):
    import numpy as np
    return 0.6*t + 0.4*duration/(2*np.pi)*np.sin(2*np.pi*t/duration)


def chain(n):
    import numpy as np
    from scipy.sparse import diags
    return diags([np.ones(n-1), np.ones(n-1)], [-1, 1],
                 shape=(n,n), format="csr", dtype=np.float64)


def chain_exact(x, pulse_area):
    """Open uniform chain, diagonalized by the type-I discrete sine transform."""
    import numpy as np
    from scipy.fft import dst
    n = len(x)
    eigenvalues = 2*np.cos(np.pi*np.arange(1,n+1)/(n+1))
    coeff = dst(x, type=1, norm="ortho")
    return dst(coeff*np.exp(-1j*eigenvalues*pulse_area), type=1, norm="ortho")


def tdse_prepare(p):
    import numpy as np
    from scipy.sparse import diags
    n = p["n"]
    # H(t) = D + a(t) exp(-iDt) K exp(iDt).
    # In the interaction picture K is a fixed nearest-neighbor chain.
    d = np.linspace(-p["bandwidth"]/2, p["bandwidth"]/2,n)
    x = np.zeros(n,dtype=np.complex128)
    if p.get("initial") == "distributed":
        x = np.exp(0.13j*np.arange(n))/np.sqrt(n)
    else:
        x[n//2] = 1
    return p, d, diags(d,format="csr"), chain(n), x


def tdse_compute(data):
    import numpy as np
    from scipy.integrate import solve_ivp
    p,d,diag,k,x = data
    t_end = p["duration"]
    def rhs(t,y):
        phase = np.exp(1j*d*t)
        return -1j*(d*y + envelope(t,t_end)*phase.conj()*(k@(phase*y)))
    sol = solve_ivp(rhs,(0,t_end),x,method="DOP853",
                    rtol=p["rtol"],atol=p["atol"],t_eval=[t_end])
    y = sol.y[:,-1] if sol.success else None
    return p,d,x,y,sol.success,sol.nfev,sol.njev,sol.nlu


def real_rhs(t,y,data):
    import numpy as np
    p,d,diag,k,x = data
    n = len(x)
    phase = np.exp(1j*d*t)
    z = y[:n]+1j*y[n:]
    f = -1j*(d*z+envelope(t,p["duration"])*phase.conj()*(k@(phase*z)))
    return np.concatenate((f.real,f.imag))


def real_jacobian(t,data):
    import numpy as np
    from scipy.sparse import bmat, diags
    p,d,diag,k,x = data
    phase = np.exp(1j*d*t)
    h = diag + envelope(t,p["duration"])*(diags(phase.conj())@k@diags(phase))
    a = h.real
    b = h.imag
    return bmat([[b,a],[-a,b]],format="csc")


def radau_compute(data):
    import numpy as np
    from scipy.integrate import solve_ivp
    p,d,diag,k,x = data
    n = len(x)
    t_end = p["duration"]
    sol = solve_ivp(lambda t,y:real_rhs(t,y,data),(0,t_end),
                    np.concatenate((x.real,x.imag)),method="Radau",
                    jac=lambda t,y:real_jacobian(t,data),
                    rtol=p["rtol"],atol=p["atol"],t_eval=[t_end])
    y = sol.y[:n,-1]+1j*sol.y[n:,-1] if sol.success else None
    return p,d,x,y,sol.success,sol.nfev,sol.njev,sol.nlu


def tdse_validate(result):
    import numpy as np
    p,d,x,y,success,nfev,njev,nlu = result
    metrics = {"solver_success":bool(success),"nfev":int(nfev),
               "njev":int(njev),"nlu":int(nlu)}
    if not success or y is None or not np.isfinite(y).all():
        return {"passed":False,**metrics}
    t = p["duration"]
    ref = np.exp(-1j*d*t)*chain_exact(x,area(t,t))
    error = float(np.linalg.norm(y-ref))
    norm_error = float(abs(np.vdot(y,y).real-1))
    tol = p["validation_tol"]
    return {"passed":error<=tol and norm_error<=tol,
            "state_l2_error":error,"norm_error":norm_error,"tolerance":tol,**metrics}


def lindblad_prepare(p):
    import numpy as np
    from scipy.sparse import block_diag, csr_matrix
    n = p["n"]
    # State 0 is a dark sink; all other states form a coherently coupled chain.
    k = block_diag((csr_matrix((1,1)),chain(n-1)),format="csr")
    x = np.zeros(n,dtype=np.complex128)
    x[0] = 1/np.sqrt(2)
    x[1+(n-1)//2] = 1j/np.sqrt(2)
    rho = np.outer(x,x.conj())
    return p,k,x,rho


def lindblad_compute(data):
    import numpy as np
    from scipy.integrate import solve_ivp
    p,k,x,rho0 = data
    n = len(x)
    t_end = p["duration"]
    gamma = p["gamma"]
    decay = np.full(n,gamma)
    decay[0] = 0.
    anticommutator = (decay[:,None]+decay[None,:])/2
    def rhs(t,y):
        rho = y.reshape(n,n)
        # K real symmetric: (K rho.T).T = rho K.
        f = -1j*envelope(t,t_end)*(k@rho-(k@rho.T).T)
        f -= anticommutator*rho
        f[0,0] += gamma*np.trace(rho[1:,1:])
        return f.ravel()
    sol = solve_ivp(rhs,(0,t_end),rho0.ravel(),method="DOP853",
                    rtol=p["rtol"],atol=p["atol"],t_eval=[t_end])
    rho = sol.y[:,-1].reshape(n,n) if sol.success else None
    return p,x,rho,sol.success,sol.nfev,sol.njev,sol.nlu


def lindblad_validate(result):
    import numpy as np
    p,x,rho,success,nfev,njev,nlu = result
    metrics = {"solver_success":bool(success),"nfev":int(nfev),
               "njev":int(njev),"nlu":int(nlu)}
    if not success or rho is None or not np.isfinite(rho).all():
        return {"passed":False,**metrics}
    t = p["duration"]
    # Independent exact solution for uniform decay to a dark sink:
    # no-jump amplitude evolves unitarily in the excited subspace
    # and decays as exp(-gamma*t/2); jumps populate the sink.
    z = x.copy()
    z[1:] = np.exp(-p["gamma"]*t/2)*chain_exact(x[1:],area(t,t))
    ref = np.outer(z,z.conj())
    ref[0,0] += (1-np.exp(-p["gamma"]*t))*np.vdot(x[1:],x[1:]).real
    err = float(np.linalg.norm(rho-ref))
    trace_error = float(abs(np.trace(rho)-1))
    herm_error = float(np.linalg.norm(rho-rho.conj().T))
    min_eig = float(np.linalg.eigvalsh((rho+rho.conj().T)/2)[0])
    tol = p["validation_tol"]
    return {"passed":max(err,trace_error,herm_error,-min_eig)<=tol,
            "density_frobenius_error":err,"trace_error":trace_error,
            "hermiticity_error":herm_error,"min_eigenvalue":min_eig,
            "tolerance":tol,**metrics}


def quantum_cases():
    cases = []
    # Fixed candidate sizes; no hardware-dependent scaling.
    configs = {
        "smoke": (12, 2., 8, 8., 6, 2.),
        "quick": (256, 20., 128, 20., 48, 15.),
        "standard": (2048, 40., 1024, 60., 192, 30.),
        "extended": (16384, 40., 4096, 60., 768, 30.),
    }
    for profile,(n,t,nr,bw,nrho,trho) in configs.items():
        p = {"n":n,"duration":t,"bandwidth":2.,
             "rtol":1e-8,"atol":1e-10,"validation_tol":2e-6}
        cases.append(Case("QD01",1,"quantum-dynamics",profile,
                          "sparse-tdse-dop853","complex128","scipy",
                          p,tdse_prepare,tdse_compute,tdse_validate,
                          estimated_bytes=max(4096*n,256*1024**2) if profile=="extended" else 4096*n))
        p = {"n":nr,"duration":t,"bandwidth":bw,"initial":"distributed",
             "rtol":1e-7,"atol":1e-9,"validation_tol":2e-5}
        cases.append(Case("QD02",1,"quantum-dynamics",profile,
                          "real-split-sparse-radau","float64","scipy",
                          p,tdse_prepare,radau_compute,tdse_validate,
                          estimated_bytes=max(16384*nr,512*1024**2) if profile=="extended" else 16384*nr))
        p = {"n":nrho,"duration":trho,"gamma":0.08,
             "rtol":1e-8,"atol":1e-10,"validation_tol":2e-6}
        cases.append(Case("QD03",1,"quantum-dynamics",profile,
                          "matrix-free-lindblad-dop853","complex128","scipy",
                          p,lindblad_prepare,lindblad_compute,lindblad_validate,
                          estimated_bytes=1024*nrho*nrho))
    return tuple(cases)
