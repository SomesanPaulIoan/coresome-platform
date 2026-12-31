"""Private campaign diagnostics must not hide a changed subject or an unmatched run."""
import unittest
try:
    import av
    import cv2
    import numpy as np
except ImportError:
    cv2=None


@unittest.skipUnless(cv2 is not None, "requires the offline analysis runtime")
class Evidence(unittest.TestCase):
    def test_patch_wrap_white_and_loss(self):
        from scripts.phase299.continuity import garment, patch
        a=np.array([[179,200,200],[3,200,200],[110,200,200]])
        self.assertAlmostEqual(garment(a,[1,200,200]),2/3)
        self.assertEqual(garment(a,[1,10,200]),0)
        self.assertEqual(garment(np.array([[110,6,209]]),[10,12,200]),1)
        with self.assertRaises(ValueError):
            patch(np.zeros((120,120,3)),(2,20,60))

    def test_pairing_and_time_accounting(self):
        from scripts.phase299.benchmark import reuse
        takes=[]
        for lane in (0,1):
            for warm in (False,True):
                takes.append(dict(lane=lane,warm=warm,seconds=15 if warm else 10,
                    preparation=dict(text_s=.1,vae_load_s=.1,diffusion_load_s=.2),prep_s=1))
        self.assertAlmostEqual(reuse(takes,2,30)["accounted_lane_fraction"],5/6,places=4)
        for group in (takes[:3],takes[::-1]):
            with self.assertRaises(ValueError):
                reuse(group,2,30)
        with self.assertRaises(ValueError):
            reuse(takes,2,16)

    def test_tall_change_requires_space_outside_the_cast(self):
        from scripts.phase299.continuity import outside
        before=np.zeros((200,320,3),np.uint8)
        after=before.copy()
        heads=[(100,30,30),(150,30,30),(210,30,30)]
        after[5:190,115:146]=255
        after[5:9,260:311]=255
        self.assertIsNone(outside(before,after,heads))
        after[30:130,254:275,0]=70
        self.assertEqual(outside(before,after,heads),[254,30,21,100,2100])


class Panel(unittest.TestCase):
    def test_ballots_do_not_count_disagreement_or_missing_votes_as_passes(self):
        from scripts.phase299.panel import order, tally
        keys=list("abcdef")
        bench={"rig2-wave":{"configuration":4,"takes":{k+".mp4":{"sha256":k} for k in keys}}}
        def seat(which,answers):
            labels=order(keys,which)
            return dict(reviewer=which,phase="29.9",votes=[
                dict(source=k,title=f"Take {labels.index(k)+1:02d}",comparison=None,verdict=v)
                for k,v in zip(keys,answers)])
        a=seat("A",["Accept","Reject","Accept","Hold","Accept"])
        b=seat("B",["Accept","Reject","Reject","Accept","Unreviewed"])
        result=tally(bench,a,b)
        self.assertFalse(result["release"])
        self.assertEqual(result["counts"]["4"],{"attempts":6,"Accept":1,"Reject":1,"Hold":2,"Unreviewed":2})
        for bad in [a,seat("B",["Paid"]),dict(b,votes=b["votes"]*2)]:
            with self.assertRaises(ValueError):
                tally(bench,a,bad)
        b["votes"][0]["source"]="different"
        with self.assertRaises(ValueError):
            tally(bench,a,b)

    def test_duplicate_or_failed_sources_cannot_be_silently_removed(self):
        from scripts.phase299.panel import sources
        for take in [dict(sha256="same"),dict(error="OOM")]:
            with self.assertRaises(ValueError):
                sources({"take":{"configuration":5,"takes":{"a.mp4":dict(sha256="same"),"b.mp4":take}}})
