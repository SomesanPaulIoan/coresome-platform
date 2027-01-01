"""CPU checks for bounded continuation. No live scheduler, network or GPU."""
from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest

from scripts.phase30.trial import PREFIX,confirm_prior,next_limit


class StageTests(unittest.TestCase):
    def test_only_exact_closed_sessions(self):
        for rig,n in (("rig2",4),("rig4",5)):
            row=dict(name=PREFIX+rig+"-a",started_at=3,stopped_at=14.1,gpu_count=n,billable_seconds=11.1)
            earlier=[dict(started_at=3,stopped_at=14.1,seconds=11.1)]
            self.assertEqual(confirm_prior([row],rig,n,earlier),12*n)
            for rows in ([],[row,row],[dict(row,gpu_count=n-1)],[dict(row,stopped_at=None)],
                         [dict(row,billable_seconds=9)],[dict(row,started_at=2)]):
                with self.assertRaises(ValueError):
                    confirm_prior(rows,rig,n,earlier)
            self.assertEqual(next_limit(rig,"walk",10000),33000)
            self.assertEqual(next_limit(rig,"scene",10000),38400)
            for t in (0,-1,float("inf"),float("nan"),72000):
                with self.assertRaises(ValueError):
                    next_limit(rig,"walk",t)

    @unittest.skipUnless(find_spec("numpy"),"Requires numpy")
    def test_transport(self):
        from scripts.phase30.history import emit,recover,sha
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            report=dict(delivery=dict(output="scene.mp4"),artifacts={})
            raw=bytes(range(256))*134
            src=folder/"scene.mp4"
            src.write_bytes(raw)
            def capture(name):
                report["artifacts"][name]=sha((folder/name).read_bytes())
            from contextlib import chdir
            with chdir(folder):
                emit(src,report,capture,lambda:None)
                src.rename(folder/"source.mp4")
            recover(folder,report)
            self.assertEqual(raw,src.read_bytes())
            with self.assertRaises(FileExistsError):
                recover(folder,report)
            report["delivery"]["output"]="walk.mp4"
            with (folder/"part0.npz").open("ab") as stream:
                stream.write(b"altered")
            with self.assertRaisesRegex(ValueError,"damaged"):
                recover(folder,report)

    @unittest.skipUnless(find_spec("torch") and find_spec("numpy"),"Requires CPU torch and numpy")
    def test_carry_58_native_cells_and_reject_one_changed_byte(self):
        from types import ModuleType
        import numpy as np
        import torch
        from scripts.phase30.native import continue_worker
        from scripts.phase30.history import pack,sha,restore
        from scripts.phase30.checkpoint import original
        raw=original("phase29audit/longcat.py")
        core=ModuleType("study")
        exec(continue_worker(raw),core.__dict__)
        with tempfile.TemporaryDirectory() as work:
            from contextlib import chdir
            with chdir(work):
                prefix=[]
                anchor=torch.full((1,16,1,136,240),.125)
                prev=anchor
                shots=[dict(seed=31100+i) for i in range(6)]
                for i in range(3):
                    x=torch.cat([prev,torch.full((1,16,19,136,240),float(i+1))],2)
                    path=Path(f"latent{i}.npz")
                    np.savez(path,samples=x.numpy())
                    files={}
                    info=pack(path,files,i,sha(path.read_bytes()))
                    self.assertEqual(len(files),2)
                    for name,data in files.items():
                        Path(name).write_bytes(data)
                    prev=core.history(anchor,x,keep=3)
                    info.update(next_sha256=core.latent_hash(prev),latent_sha256=core.latent_hash(x))
                    prefix.append(info)
                    params=dict(take="walk" if not i else "scene",prior=prefix,shots=shots)
                    if i==1:
                        with self.assertRaises(ValueError):
                            restore(core,params,{},lambda:None)
                        continue
                    a,pieces,context=restore(core,params,dict(segments=[]),lambda:None)
                    self.assertTrue(torch.equal(prev,context))
                    self.assertTrue(torch.equal(anchor,a))
                y=core.volume(a,pieces)
                self.assertEqual(y.shape,(1,16,58,136,240))
                for i in range(3):
                    self.assertTrue(torch.all(y[:,:,1+i*19:1+(i+1)*19]==i+1))
                with Path("state1_1.bin").open("ab") as f:
                    f.write(b"x")
                with self.assertRaisesRegex(ValueError,"changed"):
                    restore(core,params,dict(segments=[]),lambda:None)

    @unittest.skipUnless(all(find_spec(k) for k in ("numpy","av","cv2","PIL")),"Media environment required")
    def test_lossless_conform_and_source_alignment(self):
        import av
        import numpy as np
        import os
        from shutil import which
        from scripts.phase30.aperture import crop
        from scripts.phase30.compare import aligned
        executable=os.environ.get("FFMPEG") or which("ffmpeg")
        if not executable:
            self.skipTest("ffmpeg not available")
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            src,dst=folder/"control.mp4",folder/"display.mp4"
            with av.open(str(src),"w") as enc:
                v=enc.add_stream("libx264",rate=15)
                v.width,v.height,v.pix_fmt=1920,1088,"yuv420p"
                v.options={"threads":"2"}
                for i in range(5):
                    frame=np.zeros((1088,1920,3),np.uint8)
                    frame[:,:,0]=((np.arange(1088)+3*i)%256)[:,None]
                    frame[:,:,1]=(np.arange(1920)+10*i)%256
                    frame[:,:,2]=37*i
                    enc.mux(v.encode(av.VideoFrame.from_ndarray(frame,format="rgb24")))
                enc.mux(v.encode())
            info=crop(src,dst,Path(executable),5,15)
            self.assertEqual(len(set(info["yuv420p_sha256"])),5)
            self.assertEqual([i for i,*_ in aligned(src,dst,4)],[0,1,2,3])
            with self.assertRaisesRegex(ValueError,"Truncated"):
                list(aligned(src,dst,6))
