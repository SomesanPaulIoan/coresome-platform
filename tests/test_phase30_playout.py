"""Frame timing, exact endpoint custody and held-out motion tests, with no scheduler or model access."""
import hashlib
from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest


class LastIntervalTests(unittest.TestCase):
    def test_only_retains_extra_sample_after_decode(self):
        from scripts.phase30.checkpoint import original
        from scripts.phase30.native import continue_worker,retain_endpoint
        raw=original("phase29audit/longcat.py")
        old=continue_worker(raw)
        new=retain_endpoint(old)
        self.assertIn(b'endpoint=frames[451]',new)
        self.assertIn(b'assert take=="scene"',new)
        self.assertEqual(new.split(b"frames=frames.cpu()")[0],old.split(b"frames=frames.cpu()")[0])
        self.assertEqual(new.split(b'frames=frames[1:1+length]')[1],old.split(b'frames=frames[1:1+length]')[1])
        with self.assertRaises(ValueError):
            retain_endpoint(new)

    @unittest.skipUnless(all(find_spec(k) for k in ("numpy","av","cv2")),"Media environment required")
    def test_guard_sample_provenance(self):
        import numpy as np
        from scripts.phase30.verify import endpoint
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            data=np.full((1088,1920,3),133,np.uint8)
            data[:4]=data[-4:]=0
            name="endpoint.npz"
            np.savez(folder/name,rgb=data)
            d=dict(artifacts={name:hashlib.sha256((folder/name).read_bytes()).hexdigest()},
                endpoint=dict(file=name,decode_index=451,at_seconds=30,sha256=hashlib.sha256(data).hexdigest()))
            x=endpoint(folder,d)
            self.assertEqual(x.shape,(1080,1920,3))
            self.assertTrue(np.all(x==133))
            d["endpoint"]["decode_index"]=450
            with self.assertRaises(ValueError):
                endpoint(folder,d)


@unittest.skipUnless(all(find_spec(k) for k in ("torch","av","numpy","cv2","PIL")),"Needs CPU media stack")
class PlaybackTests(unittest.TestCase):
    def test_motion_audit_detects_compression_disguised_holds_and_blends(self):
        import numpy as np
        from scripts.phase30.midpoints import measure
        a=np.full((64,64),80,np.uint8)
        b=a.copy()
        b[:16]+=80
        for midpoint in (a+2,b-2):
            self.assertIn("near hold",measure(a,midpoint,b)["inspect"])
        self.assertIn("near linear blend",measure(a,(a+b)//2,b)["inspect"])
        m=a.copy()
        m[:8]=b[:8]
        self.assertEqual(measure(a,m,b)["inspect"],[])
        self.assertIn("little movement",measure(a,a+1,a+2)["inspect"])

    def test_receipt_requires_two_predictions_per_insert_and_no_holds(self):
        from scripts.phase30.reference import validate
        counts=dict(intermediate_frames=900,cut_holds=0,duplicate_holds=0,endpoint_holds=0,
                    restored_frames=0,upscaled_frames=0)
        validate(counts,450)
        for k in counts:
            with self.assertRaises(ValueError):
                validate(dict(counts,**{k:1}),450)

    def test_synchronized_preview_uses_only_the_common_interval(self):
        import av
        import numpy as np
        from scripts.phase30.sync import clock
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"preview.mp4"
            with av.open(str(path),"w") as out:
                v=out.add_stream("libx264",rate=15)
                v.width,v.height,v.pix_fmt=64,64,"yuv420p"
                for i in range(16):
                    rgb=np.full((64,64,3),12*i,np.uint8)
                    out.mux(v.encode(av.VideoFrame.from_ndarray(rgb,format="rgb24")))
                out.mux(v.encode())
            means=[round(float(x.mean())) for x in clock(path,15,30)]
            self.assertEqual(len(means),30)
            self.assertEqual(means[::2],means[1::2])
            self.assertEqual(len(set(means)),15)
            self.assertLess(means[-1],174)
            for fps,n in ((15,60),(30,30),(15,31)):
                with self.assertRaises(ValueError):
                    next(clock(path,fps,n))

    def test_guard_and_original_clock(self):
        import av
        import numpy as np
        from scripts.phase30.playout import intervals,pair_stats
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/"sample.mp4"
            with av.open(str(path),"w") as out:
                v=out.add_stream("libx264",rate=15)
                v.width,v.height,v.pix_fmt=64,64,"yuv420p"
                for i in range(3):
                    a=np.full((64,64,3),16+44*i,np.uint8)
                    out.mux(v.encode(av.VideoFrame.from_ndarray(a,format="rgb24")))
                out.mux(v.encode())
            self.assertEqual(len(list(intervals(path,2,None))),2)
            with self.assertRaises(ValueError):
                list(intervals(path,3,None))
            guard=np.full_like(a,148)
            r=list(intervals(path,3,guard))
            self.assertEqual([x[0] for x in r],[0,1,2])
            self.assertTrue(np.array_equal(r[-1][3],guard))
            self.assertTrue(np.array_equal(r[0][3],r[1][2]))
            with self.assertRaises(ValueError):
                list(intervals(path,3,r[-1][2]))
            x=np.zeros((10,20),np.uint8)
            self.assertEqual(pair_stats(x,x,x+100)["balance"],0)
            self.assertEqual(pair_stats(x,x+50,x+100)["balance"],1)

    def test_no_interpolated_sample_changes_a_source(self):
        import numpy as np
        from scripts.phase30.timing import predict,MODES
        from PIL import Image
        calls=[]
        class Stub:
            def render(self,a,b,f):
                calls.append((a.getpixel((0,0))[0],b.getpixel((0,0))[0],f))
                return Image.fromarray(np.full((64,64,3),56,np.uint8))
        data=np.zeros((64,64,3),np.uint8)
        out=predict(Stub(),data,data+112,MODES)
        self.assertEqual(set(out),set(MODES))
        self.assertEqual(calls,[(0,112,.5),(112,0,.5)])
        self.assertFalse(data.any())
        self.assertTrue(all(np.all(v==56) for v in out.values()))
