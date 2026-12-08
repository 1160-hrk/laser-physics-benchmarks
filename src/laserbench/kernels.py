"""Fixed-workload numerical kernels; numerical imports are worker-local."""
import os
from .registry import Case


def _rng(seed):
    import numpy as np
    return np.random.Generator(np.random.PCG64(seed))


def _complex(rng, shape):
    return rng.standard_normal(shape) + 1j * rng.standard_normal(shape)


def _check(error, tolerance=1e-10, **extra):
    import math
    return {"passed": math.isfinite(error) and error <= tolerance,
            "relative_error": error if math.isfinite(error) else None,
            "tolerance": tolerance, **extra}


def dense_prepare(p):
    rng = _rng(101)
    n = p["n"]
    return _complex(rng, (n, n)), _complex(rng, (n, n)), p["iterations"]


def dense_compute(data):
    a, b, iterations = data
    for _ in range(iterations):
        c = a @ b
    return a, b, c


def dense_validate(result):
    import numpy as np
    a, b, c = result
    rng = _rng(102)
    v = _complex(rng, (a.shape[0], 3))
    ref = a @ (b @ v)
    err = np.linalg.norm(c @ v - ref) / max(np.linalg.norm(ref), 1e-30)
    return _check(float(err))


def eigh_prepare(p):
    rng = _rng(201)
    a = _complex(rng, (p["n"], p["n"]))
    return (a + a.conj().T) / 2


def eigh_compute(a):
    import numpy as np
    w, v = np.linalg.eigh(a)
    return a, w, v


def eigh_validate(result):
    import numpy as np
    a, w, v = result
    n = len(w)
    idx = np.unique(np.linspace(0, n-1, min(n, 12), dtype=int))
    u = v[:, idx]
    scale = max(float(np.linalg.norm(a)), 1e-30)
    residual = np.linalg.norm(a @ u - u * w[idx]) / scale
    ortho = np.linalg.norm(u.conj().T @ u - np.eye(len(idx)))
    trace = abs(w.sum() - np.trace(a).real) / (scale * np.sqrt(n))
    norm = abs(np.dot(w, w) / scale**2 - 1)
    return _check(float(max(residual, ortho, trace, norm)),
                  eigenpair_residual=float(residual), orthogonality=float(ortho),
                  trace_error=float(trace), spectral_norm_error=float(norm)) if (
                      np.isfinite(w).all() and np.isfinite(v).all()
                  ) else _check(float("inf"))


def sparse_prepare(p):
    import numpy as np
    from scipy.sparse import diags
    n = p["n"]
    offsets = (-2, -1, 0, 1, 2)
    weights = (.05j, .1, .7, .1, -.05j)
    a = diags(weights, offsets, shape=(n, n), format="csr", dtype=np.complex128)
    return a, _complex(_rng(301), n), p["iterations"]


def sparse_compute(data):
    a, x, iterations = data
    for _ in range(iterations):
        y = a @ x
    return x, y


def sparse_validate(result):
    import numpy as np
    x, y = result
    ref = .7*x
    ref[2:] += .05j*x[:-2]
    ref[1:] += .1*x[:-1]
    ref[:-1] += .1*x[1:]
    ref[:-2] -= .05j*x[2:]
    return _check(float(np.linalg.norm(y-ref)/max(np.linalg.norm(ref), 1e-30)))


def fft_prepare(p):
    rng = _rng(401)
    return (_complex(rng, p["n"]), _complex(rng, (p["side"], p["side"])),
            p["iterations"])


def fft_compute(data):
    from scipy import fft
    x, y, iterations = data
    workers = int(os.environ.get("LASERBENCH_NATIVE_THREADS", "1"))
    for _ in range(iterations):
        fx = fft.fft(x, workers=workers)
        fy = fft.fft2(y, workers=workers)
        rx = fft.ifft(fx, workers=workers)
        ry = fft.ifft2(fy, workers=workers)
    return x, y, fx, fy, rx, ry


def fft_validate(result):
    import numpy as np
    x, y, fx, fy, rx, ry = result
    errors = [np.linalg.norm(rx-x)/np.linalg.norm(x),
              np.linalg.norm(ry-y)/np.linalg.norm(y)]
    # Independent checks of nonzero frequency bins and Parseval.
    for data, transformed in ((x, fx), (y, fy)):
        errors.append(abs(np.linalg.norm(transformed)/np.sqrt(data.size)
                          /np.linalg.norm(data)-1))
    n = x.size
    direct = np.dot(x, np.exp(-2j*np.pi*3*np.arange(n)/n))
    errors.append(abs(fx[3]-direct)/max(np.linalg.norm(x)*np.sqrt(n), 1e-30))
    rows, cols = y.shape
    direct = np.exp(-2j*np.pi*np.arange(rows)/rows) @ y @ np.exp(-4j*np.pi*np.arange(cols)/cols)
    errors.append(abs(fy[1,2]-direct)/max(np.linalg.norm(y)*np.sqrt(y.size), 1e-30))
    return _check(float(np.max(errors)))


def stream_prepare(p):
    import numpy as np
    rng = _rng(501)
    n = p["n"]
    return rng.random(n), rng.random(n), np.empty(n), p["iterations"]


def stream_compute(data):
    import numpy as np
    b, c, a, iterations = data
    for _ in range(iterations):
        np.multiply(c, 3.0, out=a)
        np.add(b, a, out=a)
    return b, c, a, iterations


def stream_validate(result):
    import numpy as np
    b, c, a, iterations = result
    # Chunk validation avoids a second full-size allocation.
    error = 0.
    for start in range(0, a.size, 65536):
        sl = slice(start, start+65536)
        ref = b[sl] + 3*c[sl]
        error = float(np.maximum(error, np.max(np.abs(a[sl]-ref))))
    return _check(error, logical_bytes=int(5*8*a.size*iterations))


def kernel_cases():
    cases = []
    configs = {
        "smoke": (32, 1, 16, 128, 2, 256, 16, 1, 1024, 2),
        "quick": (512, 4, 256, 100000, 20, 16384, 128, 5, 1000000, 10),
        "standard": (1536, 3, 1024, 1000000, 50, 262144, 512, 10, 8000000, 20),
        "extended": (4096, 3, 4096, 4000000, 50, 1048576, 2048, 10, 64000000, 20),
    }
    for profile, (d, dr, e, s, sr, f, side, fr, m, mr) in configs.items():
        entries = (
            ("NM01", "complex-gemm", "complex128", "numpy",
             {"n":d, "iterations":dr, "seed":101}, dense_prepare, dense_compute, dense_validate, 100*d*d),
            ("NM02", "hermitian-eigh", "complex128", "numpy",
             {"n":e, "seed":201}, eigh_prepare, eigh_compute, eigh_validate, 160*e*e),
            ("NM03", "csr-spmv-5-diagonal", "complex128", "scipy",
             {"n":s, "iterations":sr, "seed":301}, sparse_prepare, sparse_compute, sparse_validate, 300*s),
            ("NM04", "fft-1d-2d-round-trip", "complex128", "scipy-pocketfft",
             {"n":f, "side":side, "iterations":fr, "seed":401}, fft_prepare, fft_compute, fft_validate, 160*(f+side*side)),
            ("NM05", "stream-two-pass-triad", "float64", "numpy",
             {"n":m, "iterations":mr, "seed":501}, stream_prepare, stream_compute, stream_validate, 32*m),
        )
        for ident, alg, precision, backend, params, prep, comp, val, memory in entries:
            cases.append(Case(ident, 1, "numerical-kernels", profile, alg,
                              precision, backend, params, prep, comp, val,
                              scored=False, estimated_bytes=memory))
    return tuple(cases)
