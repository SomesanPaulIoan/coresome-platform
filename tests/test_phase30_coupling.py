"""The spatial coupling preserves the marginal and cannot mix time or patch channels."""
import unittest
from importlib.util import find_spec


@unittest.skipUnless(find_spec("torch"),"Requires CPU torch")
class CouplingTests(unittest.TestCase):
    def test_isometry(self):
        import torch
        from scripts.phase30.coupling import to_patches,lift,basis
        g=torch.Generator().manual_seed(4103)
        low=torch.randn(1,3,4,8,12,dtype=torch.float64,generator=g)
        high=torch.randn(1,3,4,12,16,dtype=torch.float64,generator=g)
        actual=lift(low,high)
        def coefficients(x):
            z=to_patches(x)
            h,w=z.shape[-2:]
            return basis(h)@z@basis(w).T
        shared=coefficients(low)
        untouched=coefficients(high)
        untouched[:,:4,:6]=shared
        torch.testing.assert_close(coefficients(actual),untouched,atol=2e-13,rtol=0.)
        # Exhaustive identity covariance in a small test. Each basis vector is one independent input.
        axes=torch.eye(16+36,dtype=torch.float64)
        matrix=lift(axes[:,:16].reshape(52,4,4),axes[:,16:].reshape(52,6,6)).reshape(52,36)
        torch.testing.assert_close(matrix.T@matrix,torch.eye(36,dtype=torch.float64),atol=2e-13,rtol=0.)

    def test_preserve_layout(self):
        import torch
        from scripts.phase30.coupling import lift,generate
        lo=torch.zeros(1,3,2,8,12)
        lo[0,2,1,1::2,::2]=1.
        hi=lift(lo,torch.zeros(1,3,2,12,16))
        self.assertEqual(torch.count_nonzero(hi).item(),48)
        self.assertTrue(torch.all(hi[0,2,1,1::2,::2]>0))
        for args in ((31100,22),(31106,23)):
            with self.assertRaises(ValueError):
                generate(*args)
        with self.assertRaises(ValueError):
            lift(lo,torch.zeros(1,3,3,12,16))

    def test_only_random_field_changes_and_both_builds_compile(self):
        from scripts.phase30.native import worker,continue_worker,shared_field
        from scripts.phase30.checkpoint import original
        raw=original("phase29audit/longcat.py")
        for build in (worker,continue_worker):
            control=build(raw)
            field=shared_field(control)
            self.assertIn(b'generate(s["seed"],1+(n-1)//4)',field)
            self.assertNotIn(b'torch.randn',field)
            self.assertEqual(field[field.index(b"    count=context.shape[2]"):field.index(b"def text_pair")],
                             control[control.index(b"    count=context.shape[2]"):control.index(b"def text_pair")])
            self.assertEqual(field[field.index(b'    report["phase"]="decode"'):],
                             control[control.index(b'    report["phase"]="decode"'):])
            with self.assertRaises(ValueError):
                shared_field(field)
