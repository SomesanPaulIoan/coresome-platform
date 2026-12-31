import unittest
from scripts.phase299.trials import reserve, SHAPES, PREFIX, shot


class Billing(unittest.TestCase):
    def test_independent_serial_ledgers(self):
        def row(rig,count,seconds,closed=True):
            return dict(name=PREFIX+rig+"-abc",gpu_count=count,billable_seconds=seconds,stopped_at=closed)
        ledger=[row("rig2",4,321.001),row("rig4",5,102,False)]
        self.assertEqual(reserve(ledger,"rig2",4,1200),4*322)
        for args in (("rig2",5,10),("rig3",5,1),("rig4",5,1200),("rig2",4,9399)):
            with self.assertRaises(ValueError):
                reserve(ledger,*args)
        for value in (float("inf"),-1,float('nan')):
            with self.assertRaises(ValueError):
                reserve([row("rig2",4,value)],"rig2",4,1)
        self.assertEqual(sum(price*9900/3600 for _,price in SHAPES.values()),7.5625)

    def test_full_frame(self):
        settings=shot("test","Light on the water",None,12)
        self.assertEqual(settings["target"],[1920,1088,121])
        self.assertTrue(settings["stream_decode"])
        self.assertNotIn("refine",settings)


class Inference(unittest.TestCase):
    def test_pinned_instrumentation(self):
        from scripts.phase299.build import instrument
        from scripts.phase29.qualify import HERE
        raw=(HERE/"wan.py").read_bytes()
        new=instrument(raw)
        self.assertIn(b'peak.values()',new)
        self.assertIn(b'checkpoint("diffusion")',new)
        with self.assertRaises(ValueError):
            instrument(raw+b' ')

    def test_rotary_and_feedforward_keep_token_order(self):
        try:
            import torch
        except ModuleNotFoundError:
            self.skipTest("Torch required for the inference parity check")
        from scripts.phase299.window import slices
        nn=torch.nn
        with torch.random.fork_rng(devices=[]),torch.inference_mode():
            torch.manual_seed(29)
            mlp=nn.Sequential(nn.Linear(32,112),nn.GELU(approximate='tanh'),nn.Linear(112,32))
            t=torch.randn(2,32,61).transpose(1,2)
            p=torch.randn(1,61,1,4,2,2)
            rotate=lambda x,r:(r@x.unflatten(-1,(4,2)).unsqueeze(-1)).squeeze(-1).flatten(-2)
            q=t.reshape(2,61,4,8)
            for width in (1,12,61,63):
                torch.testing.assert_close(slices(mlp,t,width=width),mlp(t))
                torch.testing.assert_close(slices(rotate,q,p,width=width),rotate(q,p))
            with self.assertRaises(ValueError):
                slices(rotate,q,p[:,:60])
            with self.assertRaises(ValueError):
                slices(lambda z:z[...,0],t)


class WindowJoin(unittest.TestCase):
    def test_alignment_and_warmup(self):
        try:
            import torch
        except ModuleNotFoundError:
            self.skipTest("Torch required for the VAE test")
        from scripts.phase299.decode import coherent
        def decoder(block):
            i = int(block[0,0,0])*4
            data=torch.arange(i,i+4*(block.shape[2]-1)+1,dtype=torch.float32)
            if i:
                data[:5]=float("nan")
            return data[:,None,None,None]
        for n in (1,8,12,13,19,20,31,33,61,64):
            samples = torch.arange(n)[None,None,:]
            got=torch.stack(list(coherent(samples,decoder))).flatten()
            torch.testing.assert_close(got,torch.arange(4*(n-1)+1,dtype=torch.float32))
        for kw in [dict(warm=0),dict(warm=17),dict(stride=0),dict(stride=12)]:
            with self.assertRaises(ValueError):
                list(coherent(samples,decoder,**kw))
        with self.assertRaises(ValueError):
            list(coherent(samples,lambda x:decoder(x)[1:]))

    def test_control_and_candidate_use_one_sample(self):
        from scripts.phase299.build import paired, paired_probe
        from scripts.phase29.qualify import HERE
        from scripts.phase297.trials import HERE as probe
        worker=paired((HERE/"wan.py").read_bytes()).decode()
        self.assertEqual(worker.count("nodes.KSampler().sample("),1)
        self.assertIn('write(settings["control"], decoded_frames())',worker)
        self.assertIn('write(settings["output"], coherent(samples,section))',worker)
        script=paired_probe((probe/"probe.py").read_text())
        self.assertIn('artifact(item["control"])',script)
        compile(script,"probe.py","exec")
        self.assertEqual(reserve([],"rig1",1,2460),0)
        with self.assertRaises(ValueError):
            reserve([],"rig1",1,3000)


class TailTiming(unittest.TestCase):
    def test_fill_only_the_held_tail(self):
        from fractions import Fraction
        from coresome import creator_timeline as t
        for speed in (.25, .5, .75, 1, 1.5, 2):
            for target in (30, 60):
                for offset in (0, 3.25):
                    frames = 120
                    duration = round(frames/speed)
                    clip=dict(offset=offset,sourceEnd=offset+frames,duration=duration,speed=speed)
                    source=dict(frames=180,fps=24)
                    stride=Fraction(24,target)
                    count=round(duration/stride)
                    last=(count-1)*stride
                    path=[]
                    for i in range(count):
                        natural=t.position(clip,source,i*stride,24,final=i==count-1)
                        p = natural if i==count-1 else t.motion_position(clip,source,i*stride,24,stride,last)
                        self.assertTrue(0<=p[1]<1)
                        if natural[0] < int(offset)+118:
                            self.assertEqual(p,natural)
                        path.append(sum(p))
                    self.assertTrue(all(b>a for a,b in zip(path,path[1:])),(speed,target,offset,path[-6:]))
                    self.assertEqual(path[-1], int(offset)+119+(offset%1>0))
                    if (speed,target,offset)==(1,60,0):
                        self.assertEqual(path[-5:],[118,118.25,118.5,118.75,119])

    def test_final_cut_retains_real_timing(self):
        from fractions import Fraction
        from PIL import Image
        from coresome import creator_timeline as t
        frames=[Image.new("RGB",(32,32),color) for color in ("black","white")]
        class Reader:
            def frame(self, i, check):
                return frames[i]
        class Engine:
            motion=True
            spatial=False
            metrics={}
            def render(self,*args):
                raise AssertionError("Interpolation across an embedded edit")
        source=dict(frames=2,fps=24)
        clip=dict(offset=0,speed=1,duration=2)
        reader,engine=Reader(),Engine()
        for i,k in enumerate([0,0,0,1,1]):
            im=t.enhanced_layer(reader,clip,source,Fraction(i*2,5),24,engine,lambda:None,
                                final=i==4,delivery=(Fraction(2,5),Fraction(8,5)))
            self.assertIs(im,frames[k])
        for speed in (0,1):
            single=dict(clip,speed=speed,sourceEnd=1)
            self.assertEqual(t.motion_position(single,source,Fraction(1,2),24,Fraction(1,4),Fraction(3,4)),(0,0))
