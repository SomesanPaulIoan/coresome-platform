"""Film time remains independent of the model's training rate."""
from importlib.util import find_spec
from fractions import Fraction
import unittest


@unittest.skipUnless(all(find_spec(k) for k in ("av","numpy","cv2","PIL")),"Needs media environment")
class CadenceTests(unittest.TestCase):
    def test_exact_native_and_intermediate_times(self):
        from scripts.phase30.cadence import ticks
        for seconds in (3,15):
            table=list(ticks(seconds))
            self.assertEqual(len(table),30*seconds)
            self.assertEqual(sum(r==0 for t,j,r in table),6*seconds)
            self.assertEqual(table[-1],(30*seconds-1,24*seconds-1,1))
            for t,j,r in table:
                self.assertEqual(Fraction(t,30),Fraction(5*j+r,120))
        with self.assertRaises(ValueError):
            list(ticks(30))

    def test_reversed_fraction_and_reject_duplicate(self):
        import numpy as np
        from scripts.phase30.cadence import midpoint
        from PIL import Image
        calls=[]
        class Stub:
            def render(self,a,b,f):
                calls.append((a.getpixel((0,0))[0],f))
                return Image.blend(a,b,f)
        a=np.zeros((8,8,3),dtype=np.uint8)
        m=midpoint(Stub(),a,a+100,1)
        self.assertEqual(calls,[(0,.2),(100,.8)])
        self.assertTrue(np.all(m==20))
        with self.assertRaises(ValueError):
            midpoint(Stub(),a,a,1)

    def test_fractional_motion_alerts(self):
        import numpy as np
        from scripts.phase30.cadence_review import inspect
        a=np.zeros((32,32),dtype=np.uint8)
        b=a+100
        for r in range(1,5):
            self.assertIn("near hold",inspect(a,a,b,r)["inspect"])
            self.assertIn("near hold",inspect(a,b,b,r)["inspect"])
            self.assertEqual(inspect(a,a+20*r,b,r)["inspect"],["near linear blend"])
            self.assertEqual(inspect(a,a+20*r+8,b,r)["inspect"],[])
        self.assertIn("little movement",inspect(a,a,a,1)["inspect"])
