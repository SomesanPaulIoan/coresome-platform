import unittest

from scripts.phase30profile.instrument import summarize


class Sampling(unittest.TestCase):
    def test_time_weighting_and_missing_edges(self):
        rows=[[[100,50,73,power,4,8,f,10001,None,t]]
              for t,power,f in ((1,160,1300),(2,240,1600),(5,260,1700))]
        r=summarize(rows,0,0,6)
        self.assertEqual(r["observed_joules"],950)
        self.assertEqual(r["observed_seconds"],4)
        self.assertEqual(r["uncovered_seconds"],2)
        self.assertEqual(r["sm_mhz"],dict(low=1300,median=1600,high=1700))
        with self.assertRaises(ValueError):
            summarize(rows[::-1],0,0,6)
        self.assertIsNone(summarize([],0,0,6))
