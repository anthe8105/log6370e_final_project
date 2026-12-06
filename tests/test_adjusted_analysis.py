import unittest
import numpy as np
from src.adjusted_analysis import fit_logistic, sigmoid, objective, derivatives, standardize, FitError, ci


class AdjustedAnalysisTests(unittest.TestCase):
    def test_intercept_matches_weighted_proportion_and_scale_invariance(self):
        x=np.ones((5,1));y=np.array([0,1,0,1,1]);w=np.array([1,2,4,3,2.])
        b,_=fit_logistic(x,y,w)
        b2,_=fit_logistic(x,y,123*w)
        self.assertAlmostEqual(float(sigmoid(b)[0]),np.average(y,weights=w),places=8)
        np.testing.assert_allclose(b,b2,atol=1e-10)

    def test_gradient_and_hessian_match_finite_differences(self):
        x=np.array([[1,0,-1],[1,1,.3],[1,0,.7],[1,1,2.]])
        y=np.array([0,1,1,0]);w=np.array([.1,.2,.3,.4]);b=np.array([.2,-.5,.7]);eps=1e-5
        g,h=derivatives(b,x,y,w)
        fdg=np.array([(objective(b+eps*e,x,y,w)-objective(b-eps*e,x,y,w))/(2*eps) for e in np.eye(3)])
        fdh=np.column_stack([(derivatives(b+eps*e,x,y,w)[0]-derivatives(b-eps*e,x,y,w)[0])/(2*eps) for e in np.eye(3)])
        np.testing.assert_allclose(g,fdg,atol=1e-9)
        np.testing.assert_allclose(h,fdh,atol=1e-9)

    def test_group_model_recovers_weighted_group_means(self):
        a=np.array([0,0,0,1,1,1]);y=np.array([0,0,1,0,1,1]);w=np.array([1,2,3,2,3,4.])
        x=np.column_stack([np.ones(6),a]);b,_=fit_logistic(x,y,w)
        p1,p0,rd=standardize(b,x,w)
        self.assertAlmostEqual(p1,7/9,places=8);self.assertAlmostEqual(p0,.5,places=8)
        self.assertAlmostEqual(rd,7/9-.5,places=8)

    def test_rank_failure_does_not_silently_penalize(self):
        with self.assertRaises(FitError):fit_logistic(np.ones((4,2)),[0,1,0,1],np.ones(4))

    def test_separation_is_explicit_failure(self):
        with self.assertRaises(FitError):fit_logistic(np.column_stack([np.ones(4),[0,0,1,1]]),[0,0,1,1],np.ones(4))

    def test_quasi_separation_is_rejected_as_unstable(self):
        with self.assertRaises(FitError):fit_logistic(np.column_stack([np.ones(6),[0,0,0,1,1,1]]),[0,1,0,1,1,1],np.ones(6))

    def test_interval_refuses_insufficient_valid_fits(self):
        self.assertEqual(ci(np.r_[np.arange(90),np.full(10,np.nan)])[:2],('',''))


if __name__=='__main__':unittest.main()
