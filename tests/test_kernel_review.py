"""Sanity and corruption checks for independent numerical references."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import unittest

import numpy as np

SPEC=spec_from_file_location("review_kernels",Path(__file__).resolve().parents[1]/"scripts"/"review_kernels.py")
review=module_from_spec(SPEC)
SPEC.loader.exec_module(review)


class KernelReviewTests(unittest.TestCase):
    def test_sampled_gemm_detects_boundary_corruption(self):
        a=np.arange(16).reshape(4,4).astype(complex)+1j
        b=a.T.copy()
        c=a@b
        good,count=review.gemm_samples(a,b,c)
        self.assertEqual(count,16)
        self.assertLess(max(good.values()),1e-14)
        c[-1,0]+=1
        self.assertGreater(max(review.gemm_samples(a,b,c)[0].values()),review.TOL)

    def test_all_eigenpairs_detect_corruption(self):
        a=np.array([[2.,1j],[-1j,3.]])
        w,v=np.linalg.eigh(a)
        self.assertLess(max(review.eigen_checks(a,w,v).values()),1e-12)
        v[:,0]*=2
        self.assertGreater(review.eigen_checks(a,w,v)["all_eigenvector_orthogonality"],review.TOL)

    def test_sparse_boundaries_and_sign(self):
        x=np.array([1,0,0,0,0],dtype=complex)
        np.testing.assert_allclose(review.sparse_reference(x),[.7,.1,.05j,0,0])
        x=x[::-1]
        np.testing.assert_allclose(review.sparse_reference(x),[0,0,-.05j,.1,.7])

    def test_fft_direct_checks(self):
        x=np.exp(2j*np.pi*3*np.arange(16)/16)
        y=np.outer(x,x)
        fx,fy=np.fft.fft(x),np.fft.fft2(y)
        self.assertLess(max(review.fft_checks(x,y,fx,fy,x,y)[0].values()),1e-12)
        fx[3]+=1
        self.assertGreater(review.fft_checks(x,y,fx,fy,x,y)[0]["direct_dft_1d_scaled_error"],review.TOL)

    @unittest.skipUnless(np.finfo(np.longdouble).nmant>np.finfo(np.float64).nmant,
                         "wider longdouble not available")
    def test_stream_reference_and_logical_bytes(self):
        b=np.array([0.,.5,1.])
        c=np.array([.1,.2,.3])
        a=b+3*c
        errors,logical_bytes=review.stream_checks(b,c,a,4)
        self.assertLess(errors["max_absolute_error"],1e-14)
        self.assertEqual(logical_bytes,480)
        a[1]+=1e-3
        self.assertGreater(review.stream_checks(b,c,a,4)[0]["max_absolute_error"],review.TOL)


if __name__=="__main__":
    unittest.main()
