"""Untimed Standard-size numerical kernel review; no performance scoring."""
import json
import math

import numpy as np
from scipy.linalg import eigh

from laserbench.registry import get_case

TOL=1e-10  # Existing kernel validation threshold.


def relative(a,b):
    if a.shape!=b.shape or not np.isfinite(a).all() or not np.isfinite(b).all():
        raise RuntimeError("nonfinite or incompatible arrays")
    norm=np.linalg.norm(b)
    if not np.isfinite(norm) or norm<=0:
        raise RuntimeError("invalid reference norm")
    return float(np.linalg.norm(a-b)/norm)


def complex_sum(values):
    return complex(math.fsum(values.real),math.fsum(values.imag))


def gemm_samples(a,b,c):
    if not all(np.isfinite(x).all() for x in (a,b,c)):
        raise RuntimeError("nonfinite GEMM arrays")
    # Deterministic stratified indices, including both matrix boundaries.
    rows=np.unique(np.linspace(0,a.shape[0]-1,min(9,a.shape[0]),dtype=int))
    cols=np.unique(np.linspace(0,b.shape[1]-1,min(9,b.shape[1]),dtype=int))
    errors=[]
    for i in rows:
        for j in cols:
            products=a[i,:]*b[:,j]
            expected=complex_sum(products)
            scale=float(np.sum(np.abs(products)))
            errors.append(abs(c[i,j]-expected)/max(scale,1e-30))
    return {"max_sampled_dot_scaled_error":float(max(errors))},len(errors)


def eigen_checks(a,w,v):
    if not all(np.isfinite(x).all() for x in (a,w,v)):
        raise RuntimeError("nonfinite eigenproblem")
    # LAPACK evr rather than NumPy's divide-and-conquer evd. The underlying
    # vendor library may still be shared; independent eigenvalues, not a
    # fully independent implementation of LAPACK.
    expected=eigh(a,eigvals_only=True,driver="evr",check_finite=True)
    scale=np.linalg.norm(a)
    if scale<=0:
        raise RuntimeError("zero matrix")
    return {"all_eigenpair_residual":float(np.linalg.norm(a@v-v*w)/scale),
            "all_eigenvector_orthogonality":float(np.linalg.norm(v.conj().T@v-np.eye(len(w)))),
            "eigenvalue_relative_error":relative(w,expected)}


def sparse_reference(x):
    # Linear convolution, not circular. Five-diagonal Hermitian stencil,
    # including truncated boundaries. No SciPy sparse object or matvec.
    return np.convolve(x,np.array([-.05j,.1,.7,.1,.05j]),mode="full")[2:2+len(x)]


def phase_vector(n,k):
    # Reduce integer phase modulo n before converting to float.
    return np.exp(-2j*np.pi*((k*np.arange(n,dtype=np.int64))%n)/n)


def fft_checks(x,y,fx,fy,rx,ry):
    n=x.size
    m,l=y.shape
    bins=sorted({0,1,3,n//4,n//2,n-1,n-3})
    bins2=sorted({(0,0),(1,2),(m//2,l//2),(m-1,0),(0,l-1),(m-2,l-3)})
    xscale=np.linalg.norm(x)*np.sqrt(n)
    yscale=np.linalg.norm(y)*np.sqrt(y.size)
    dx=max(abs(fx[k]-complex_sum(x*phase_vector(n,k)))/xscale for k in bins)
    dy=max(abs(fy[i,j]-complex_sum(phase_vector(m,i)*(y@phase_vector(l,j))))/yscale
           for i,j in bins2)
    return {"direct_dft_1d_scaled_error":float(dx),"direct_dft_2d_scaled_error":float(dy),
            "full_fft_1d_relative_error":relative(fx,np.fft.fft(x)),
            "full_fft_2d_relative_error":relative(fy,np.fft.fft2(y)),
            "full_inverse_1d_relative_error":relative(rx,x),
            "full_inverse_2d_relative_error":relative(ry,y)},[len(bins),len(bins2)]


def stream_checks(b,c,a,iterations):
    # Wider precision on the Linux reference runner, then round once.
    # Not an assertion of bitwise equality to the two-rounding production path.
    if np.finfo(np.longdouble).nmant<=np.finfo(np.float64).nmant:
        raise RuntimeError("wider-than-binary64 longdouble required for this review")
    max_error=0.
    for start in range(0,a.size,65536):
        sl=slice(start,start+65536)
        expected=(b[sl].astype(np.longdouble)+3*c[sl].astype(np.longdouble)).astype(np.float64)
        if not np.isfinite(a[sl]).all():
            raise RuntimeError("nonfinite stream")
        max_error=max(max_error,float(np.max(np.abs(a[sl]-expected))))
    return {"max_absolute_error":max_error},int(a.size*iterations*40)


def review_case(ident):
    case=get_case(ident,"standard")
    p=case.parameters
    result=case.compute(case.prepare(p))
    checks=case.validate(result)
    extra={}
    if ident=="NM01":
        errors,count=gemm_samples(*result)
        extra["sampled_entries"]=count
    elif ident=="NM02":
        errors=eigen_checks(*result)
        extra["eigenpairs_checked"]=p["n"]
    elif ident=="NM03":
        x,y=result
        expected=sparse_reference(x)
        errors={"full_vector_relative_error":relative(y,expected),
                "boundary_scaled_error":float(np.max(np.abs(y[[0,1,-2,-1]]-expected[[0,1,-2,-1]]))
                                              /max(np.max(np.abs(expected)),1e-30))}
    elif ident=="NM04":
        errors,counts=fft_checks(*result)
        extra["direct_dft_bin_counts"]=counts
    elif ident=="NM05":
        errors,logical_bytes=stream_checks(*result)
        extra.update(logical_bytes=logical_bytes,reference_mantissa_bits=int(np.finfo(np.longdouble).nmant+1),
                     logical_byte_count_matches=checks.get("logical_bytes")==logical_bytes)
    else:
        raise ValueError("unknown kernel")
    passed=bool(checks["passed"] and all(math.isfinite(v) and v<=TOL for v in errors.values())
                and extra.get("logical_byte_count_matches",True))
    return {"id":ident,"profile":"standard","parameters":p,"independent_errors":errors,
            "validation_tol":TOL,"production_validator_passed":bool(checks["passed"]),"passed":passed,**extra}


def main():
    rows=[review_case(i) for i in ("NM01","NM02","NM03","NM04","NM05")]
    report={"kind":"untimed-kernel-reference-review","schema_version":1,"official":False,
            "rows":rows,"passed":all(r["passed"] for r in rows),
            "limitations":["GEMM direct dot products are sampled, not all entries.",
                           "LAPACK drivers and full FFT cross-checks may share vendor implementations.",
                           "Direct DFT bins and full eigenpair residuals supplement those checks.",
                           "Logical stream bytes are not measured physical memory traffic.",
                           "No timings or hardware scores."]}
    print(json.dumps(report,indent=2,allow_nan=False),flush=True)
    return 0 if report["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
