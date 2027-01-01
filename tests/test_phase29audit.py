"""Private qualification controls. No fleet, external checkpoint or network access."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from importlib.util import find_spec
import tempfile
import unittest

from scripts.phase29audit.trials import reserve
from scripts.phase29audit.cases import observe,worker


class AuditTests(unittest.TestCase):
    def test_one_targeted_correction_uses_only_unspent_scene_allowance(self):
        import json
        from scripts.phase29audit.retake import admit, MAX_READY
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            rows=[]
            def place(i,seconds):
                host,n=("rig2",4) if i%2==0 else ("rig4",5)
                mode="horizon" if i<2 else f"test{i}"
                interval=dict(started_at=i,stopped_at=i+seconds,count=n,seconds=seconds)
                d=dict(closed_intervals=1,guard=False,exact_devices=True,mode=mode,phase="returned",
                       rig=host,count=n,billing_group="video29audit-",ready_seconds=seconds,
                       storage_released=True,mining_restored=True,intervals=[interval])
                p=root/(host+"-"+mode)
                p.mkdir(exist_ok=True)
                (p/"trial.json").write_text(json.dumps(d))
                return dict(name="video29audit-"+host+"-id",gpu_count=n,started_at=i,
                            stopped_at=i+seconds,billable_seconds=seconds)
            for i in range(20):
                rows.append(place(i,17304 if not i else 25000 if i==1 else 2500))
            args=(root,"rig2",4,MAX_READY-180)
            self.assertEqual(admit(rows,*args),4*(17304+9*2500))
            for bad in (rows[:-1],rows+rows[:1],[dict(rows[0],stopped_at=None),*rows[1:]]):
                with self.assertRaises(ValueError):
                    admit(bad,*args)
            for shape in (("rig4",5,MAX_READY-180),("rig2",1,MAX_READY-180),("rig2",4,MAX_READY)):
                with self.assertRaises(ValueError):
                    admit(rows,root,*shape)
            rows[1]=place(1,27000)
            with self.assertRaises(ValueError):
                admit(rows,*args)
            rows[1]=place(1,25000)
            rows[5]=place(5,30000)
            with self.assertRaises(ValueError):
                admit(rows,*args)

    def test_stop_if_open_or_over_budget(self):
        def row(seconds=300,closed=True,count=4):
            return dict(name="video29audit-rig2-foo",gpu_count=count,billable_seconds=seconds,stopped_at=closed)
        self.assertEqual(reserve([row(1.03)],"rig2",4,90),8)
        for bad in (row(300,False),row(1,count=5),row(-1),row(14131),row(float("nan"))):
            with self.assertRaises(ValueError):
                reserve([bad],"rig2",4,90)
        with self.assertRaises(ValueError):
            reserve([],"rig4",4,90)

    def test_cumulative_quality_limit(self):
        prior=dict(name="video29audit-rig4-past",stopped_at=3,billable_seconds=14200,gpu_count=5)
        with self.assertRaises(ValueError):
            reserve([prior],"rig4",5,40)
        self.assertEqual(reserve([prior],"rig4",5,7600,tranche=2),71000)
        for t in (0,1.0,True,3,200):
            with self.assertRaises(ValueError):
                reserve([prior],"rig4",5,7600,tranche=t)
        for change in (dict(stopped_at=None),dict(billable_seconds=21021)):
            with self.assertRaises(ValueError):
                reserve([{**prior,**change}],"rig4",5,7600,tranche=2)

    def test_thermal_and_worker(self):
        from types import SimpleNamespace
        root=Path(__file__).resolve().parents[1]/"scripts"
        t=SimpleNamespace(probe=(root/"phase297/probe.py").read_text().replace("< 82","< 80"),add=lambda _:None)
        observe(t)
        compile(t.probe,"probe.py","exec")
        self.assertIn("for x in values.values()) < 80",t.probe)
        self.assertIn("set(values) == set(expected)",t.probe)
        compile(worker((root/"phase29/wan.py").read_bytes()),"control.py","exec")
        with self.assertRaises(ValueError):
            worker(b"changed runtime")

    @unittest.skipUnless(find_spec("numpy"),"Array dependency required")
    def test_exchange(self):
        import numpy as np
        from scripts.phase29audit.exchange import packet
        x=np.ones((1,2,3,4),dtype=np.float32)
        with tempfile.TemporaryDirectory() as td,ThreadPoolExecutor(2) as pool:
            folder=Path(td)
            for mismatch in (False,True):
                futures=[pool.submit(packet,folder,0,i,bytes([i if mismatch else 0])*32,x*(i+1),2) for i in (0,1)]
                for i,future in enumerate(futures):
                    if mismatch:
                        with self.assertRaisesRegex(ValueError,"Divergent"):
                            future.result()
                    else:
                        np.testing.assert_array_equal(future.result(),x*(2-i))
            with self.assertRaises(TimeoutError):
                packet(folder,1,1,bytes(32),x,.02)

    def test_missing_traffic(self):
        from scripts.phase29audit.traffic import stats
        self.assertIsNone(stats([None]))
        self.assertEqual(stats([None,[20,10],[40,20]])["median_kB_s"],[30,15])

    @unittest.skipUnless(all(find_spec(k) for k in ("torch","av","PIL","numpy")),"Media environment required")
    def test_all_shards(self):
        from scripts.phase29audit.expert import layout
        for n in (4,5):
            self.assertEqual(layout(n),[i for i in range(n) for _ in range(40//n)])
        self.assertEqual([layout(5,True).count(i) for i in range(5)],[6,9,9,8,8])
        self.assertEqual(layout(4,True),layout(4))
        with self.assertRaises(ValueError):
            layout(3)


@unittest.skipUnless(find_spec("torch"),"Torch required")
class DenseVideoTests(unittest.TestCase):
    def test_schedule_axis_order_and_condition_memory(self):
        import torch
        from scripts.phase29audit.longcat import step_schedule,history,unpatch,placement,rotary,rotation,guidance
        times=step_schedule(50)
        self.assertEqual((len(times),times[0],times[-1]),(51,1.0,0.0))
        self.assertTrue(all(u>v for u,v in zip(times,times[1:])))
        seq=torch.arange(16*4*12).reshape(12,64)
        result=unpatch(seq,(2,2,3))
        self.assertEqual(result.shape,(1,16,2,4,6))
        self.assertEqual(result[0,2,1,1,3],seq[7,50])
        coords=rotary((2,2,3),"cpu")
        vec=torch.randn(12,1,128)
        rotated=rotation(vec,coords)
        torch.testing.assert_close(rotated[0],vec[0])
        torch.testing.assert_close(rotated.norm(dim=-1),vec.norm(dim=-1))
        self.assertEqual(set(placement(4,0))|set(placement(4,1)),set(range(4)))
        self.assertEqual(set(placement(5,0))&set(placement(5,1)),{4})
        x=torch.arange(11.).view(1,1,11,1,1)
        self.assertEqual(history(x[:,:,:1],x).flatten().tolist(),[0,7,8,9,10])
        torch.testing.assert_close(guidance(x,x,4.),x)

    def test_context_isolated_and_partition_invariant(self):
        import torch
        from unittest.mock import patch
        from scripts.phase29audit import longcat as lc
        g=torch.Generator().manual_seed(307)
        def noise(*shape):
            return torch.randn(*shape,generator=g)*.12
        p={}
        for k,r,c in (("adaLN_modulation.1",768,8),("attn.qkv",384,128),("attn.proj",128,128),
                    ("cross_attn.kv_linear",256,128),("cross_attn.q_linear",128,128),("cross_attn.proj",128,128),
                    ("ffn.w1",192,128),("ffn.w3",192,128),("ffn.w2",128,192)):
            p[k+".weight"]=noise(r,c)
            if not k.startswith("ffn."):
                p[k+".bias"]=noise(r)
        p["pre_crs_attn_norm.weight"]=torch.ones(128)
        p["pre_crs_attn_norm.bias"]=torch.zeros(128)
        for k in ("attn","cross_attn"):
            for name in ("q","k"):
                p[k+"."+name+"_norm.weight"]=torch.ones(128)
        x,y,c=noise(12,128),noise(7,128),noise(3,8)
        f=lc.rotary((3,2,2),"cpu")
        ref=lc.block(x.clone(),y,c,f,4,4,p)
        changed=x.clone()
        changed[4:]=noise(8,128)
        alt=lc.block(changed,-y,c,f,4,4,p)
        torch.testing.assert_close(ref[:4],alt[:4])
        self.assertFalse(torch.allclose(ref[4:],alt[4:]))
        with patch.object(lc,"BATCH",3):
            result=lc.block(x.clone(),y,c,f,4,4,p)
        torch.testing.assert_close(ref,result,atol=1.e-5,rtol=1.e-4)


@unittest.skipUnless(all(find_spec(k) for k in ("av","numpy","PIL","cv2")),"Media environment required")
class QualityEvidenceTests(unittest.TestCase):
    def test_correct_conditioning(self):
        from scripts.phase2912.lanes import worker as chain
        from scripts.phase29audit.audit import negative
        from scripts.phase29audit.playback import validate
        raw=(Path(__file__).resolve().parents[1]/"scripts/phase29/wan.py").read_bytes()
        self.assertIn(negative("chain.py").encode(),chain(raw))
        self.assertIn(negative(None).encode(),raw)
        self.assertNotEqual(negative("chain.py"),negative(None))
        with self.assertRaises(ValueError):
            negative("unreviewed")
        item=dict(prompt="same",seed=3,reference="a",conditioning="source",negative=negative(None))
        validate([item,item],())
        with self.assertRaises(ValueError):
            validate([item,dict(item,negative=negative("chain.py"))],())

    def test_native_clock(self):
        from scripts.phase29audit.playback import timeline
        for fps in (15,16,24):
            rate,schedule=timeline([dict(fps=f,grid=[10,20,5*f+1]) for f in (24,fps)],5)
            self.assertEqual(len(schedule),rate*5)
            self.assertEqual([r[1] for r in schedule],[i for i in range(fps*5) for j in range(rate//fps)])
            self.assertEqual(schedule[-1][0],119)
        with self.assertRaises(ValueError):
            timeline([dict(fps=24,grid=[10,20,119])]*2,5)
        context=dict(fps=24,grid=[10,20,137],history=17)
        self.assertEqual(len(timeline([context]*2,5)[1]),120)
        with self.assertRaises(ValueError):
            timeline([dict(context,history=18)]*2,5)

    def test_no_gait_claim_across_missing_bodies(self):
        from scripts.phase29audit.performance import describe,sequence
        self.assertEqual(sequence([.1,None,None,None,None,None,-.1],24),[])
        self.assertEqual(sequence([.1,0.,-.1],24),[2])
        r=describe([dict(bodies=[],faces=4,identical=True,luma=0)],24)
        self.assertEqual(r["ankle_correlations"],[None]*3)
        for k in ("unexpected_counts","dark","exact_duplicates"):
            self.assertEqual(r[k],[0])


@unittest.skipUnless(all(find_spec(k) for k in ("av","numpy","PIL","cv2")),"Media environment required")
class MemoryStudyTests(unittest.TestCase):
    def test_strip_only_known_context(self):
        from scripts.phase29audit.memory import sequence,MOVES,anchor_worker
        from scripts.phase29audit.continuous import coverage
        from scripts.phase29audit.audit import negative
        code=anchor_worker((Path(__file__).resolve().parents[1]/"scripts/phase29/wan.py").read_bytes())
        self.assertIn(negative("memory.py").encode(),code)
        for enabled in (True,False):
            rows=sequence("shore","origin.png",31100,MOVES,enabled)
            for i,r in enumerate(rows):
                prefix=bool(i and enabled)
                cells=35 if i else 31
                r.update(context_frames=r["overlap"],native_fps=24,latent=[1,48,cells,46,80],lane=0,
                      fixed_prefix=prefix,context_grid=[1,48,cells+int(prefix),46,80],initial_sha="original",
                      sha256=str(i),history_sha256=str(i-1),tail_sha256=str(i),inherited_tail=str(i-1))
            self.assertEqual(coverage(rows),[1,17,17,17,17,17])
            for k,v in (("initial_sha","changed"),("lane",1),("inherited_tail",None),
                ("history_sha256","other"),("fixed_prefix",not enabled),("context_frames",16)):
                with self.assertRaises(ValueError):
                    coverage(rows[:3]+[dict(rows[3],**{k:v})]+rows[4:])
            with self.assertRaises(ValueError):
                coverage(rows[:-1])


@unittest.skipUnless(find_spec("torch"),"Torch required")
class CameraTests(unittest.TestCase):
    def test_camera_preserves_history_and_distinct_original(self):
        import torch
        from scripts.phase29audit.camera import clock,condition,pose
        times=[clock(i,137,17) for i in range(137)]
        self.assertEqual(times[:17],[0.]*17)
        self.assertTrue(all(b>a for a,b in zip(times[16:],times[17:])))
        self.assertEqual(times[-1],1.)
        self.assertGreater(pose("sweep",1.)[1],pose("pan",1.)[1])
        original=torch.arange(35.).view(1,1,35,1,1)
        mask=(original>=5).float()
        latent={"samples":original,"noise_mask":mask}
        anchor=torch.full_like(original[:,:,:1],-9.)
        rgb,cells=condition(latent,torch.full_like(original,-1.),anchor,17)
        self.assertEqual(cells,6)
        self.assertEqual(rgb.flatten().tolist(),[-9.,0.,1.,2.,3.,4.]+[-1.]*30)
        self.assertEqual(latent["noise_mask"].flatten().tolist(),[0.]*6+[1.]*30)
        torch.testing.assert_close(latent["samples"][:,:,1:],original)
        with self.assertRaises(ValueError):
            condition(latent,rgb,None,17)
        with self.assertRaises(ValueError):
            clock(137,137,17)

    def test_ray_moments_and_focus(self):
        import torch
        import math
        from scripts.phase29audit.camera import pose,moments,embedding
        self.assertEqual(moments(0),[0]*4)
        self.assertEqual(moments(30),[117,118,119,120])
        for name in ("static","dolly","orbit","approach","pan","pass","arc"):
            self.assertEqual(pose(name,0),((0.,0.,0.),0.))
            delta=embedding(name,[0,40,80,120],121,32,64,"cpu").reshape(6,4,32,64)
            m,d=delta[:3],delta[3:]
            torch.testing.assert_close(d.norm(dim=0),torch.ones_like(d[0]))
            torch.testing.assert_close((m*d).sum(dim=0),torch.zeros_like(d[0]),atol=1.e-6,rtol=0.)
            self.assertEqual(bool(m.any()),name not in ("static","pan"))
            self.assertEqual(torch.equal(d[:,0],d[:,-1]),name not in ("pan","orbit","pass","arc"))
        for t in (0,.25,.5,.75,1):
            (x,y,z),yaw=pose("orbit",t)
            self.assertAlmostEqual(x+2.2*math.sin(yaw),0)
            self.assertAlmostEqual(z+2.2*math.cos(yaw),2.2)
            (x,y,z),yaw=pose("pass",t)
            self.assertAlmostEqual(x+(3.8-z)*math.tan(yaw),0)
        self.assertAlmostEqual(math.degrees(pose("arc",1)[1]),-16.)

    def test_project_before_diffusion(self):
        import torch
        import torch.nn.functional as F
        from scripts.phase29audit.camera import split
        from scripts.phase29audit.cases import optics_worker
        raw=(Path(__file__).resolve().parents[1]/"scripts/phase29/wan.py").read_bytes()
        self.assertIn(b"model,motion=load",optics_worker(worker(raw)))
        rng=torch.Generator().manual_seed(74)
        x=torch.randn(1,100,2,6,8,generator=rng,dtype=torch.float64)
        w=torch.randn(4,100,1,2,2,generator=rng,dtype=torch.float64)
        a,b=split(w)
        bias=torch.randn(4,generator=rng,dtype=torch.float64)
        conv=lambda x,w,b=None:F.conv3d(x,w,b,stride=(1,2,2))
        torch.testing.assert_close(conv(x,w,bias),conv(x[:,:48],a,bias)+conv(x[:,48:],b))


@unittest.skipUnless(all(find_spec(k) for k in ("av","numpy","cv2")),"Media environment required")
class ShapeTests(unittest.TestCase):
    def test_long_scene_clocks(self):
        from scripts.phase29audit.duet import schedule
        for rates,samples in (((24,15),1080),((15,15),450)):
            clock,durations=schedule(rates)
            self.assertEqual(len(durations),samples)
            self.assertEqual(sum(durations.values()),30*clock)
            self.assertTrue(all(n>0 for n in durations.values()))
            for rate in rates:
                tick=clock//rate
                self.assertEqual([i for i in durations if i%tick==0],list(range(0,30*clock,tick)))
        with self.assertRaises(ValueError):
            schedule((24,12))

    def test_fixed_product_aperture(self):
        import numpy as np
        from scripts.phase29audit.product import color
        image=np.full((736,1280,3),255,np.uint8)
        self.assertEqual(color(image),0)
        image[490:625,560:720]=[255,128,0]
        self.assertEqual(color(image),1)
        self.assertEqual(color(image[8:-8]),1)

    def test_zoom_and_parallax_controls(self):
        import numpy as np
        from scripts.phase29audit.geometry import fit
        xy=np.mgrid[35:935:50,25:535:50].reshape(2,-1).T.astype(np.float32)
        zoom=fit(xy,xy*1.05-[24,13.5],960,540)
        self.assertAlmostEqual(zoom["scale_percent"],5,places=3)
        self.assertEqual(zoom["similarity"],1)
        self.assertEqual(zoom["outside_2px"],0)
        x=xy.copy()
        x[::4,0]+=10
        result=fit(xy,x,960,540)
        self.assertGreater(result["outside_2px"],.2)
        self.assertIsNone(fit(xy[:12],xy[:12],960,540))


@unittest.skipUnless(all(find_spec(k) for k in ("av","numpy","cv2")),"Media environment required")
class MeterTests(unittest.TestCase):
    def test_require_actual_calls_and_count_cfg_only_once(self):
        from scripts.phase29audit.meter import execution
        d=dict(rig="rig2",count=4,mode="expert",models=["NVIDIA GeForce RTX 4090"],
               devices=["a","b","c","d"],exact_devices=True,guard=False,ready_seconds=300,
               mining_restored=True,storage_released=True,closed_intervals=1,unaffected_miners=1,
               intervals=[dict(count=4,seconds=300,started_at=1,stopped_at=301)],
               stages={k:dict(block_calls=[10]*4,evaluations=[[t,12]]) for k,t in (("high",900),("low",800))},
               phase="returned",artifacts={"stride.mp4":"sample"},request={"output":"stride.mp4"},sample_s=24)
        self.assertEqual(execution(d)["block_calls"],[20]*4)
        d["stages"]["low"]["block_calls"]=[20,10,10,0]
        with self.assertRaises(AssertionError):
            execution(d)
        d["mode"]="cross"
        d["batches"]=[dict(boards=[dict(peak_mib=100,peak_c=53)]*4,peak_cgroup_bytes=10,wall_s=120,samples=60,
                     shots=[dict(output=str(i),branch=i,sha256="same",execution=dict(transactions=20,last_input="abc")) for i in range(2)])]
        result=execution(d)
        self.assertTrue(result["paired_outputs_equal"])
        self.assertEqual(result["trajectory_count"],1)
        self.assertIsNone(result["accepted"])
        d["batches"][0]["shots"][1]["execution"]["last_input"]="other"
        with self.assertRaises(AssertionError):
            execution(d)


@unittest.skipUnless(find_spec("torch"),"Torch required")
class PlacementTests(unittest.TestCase):
    def test_only_shared_shard_aliases(self):
        from scripts.phase29audit.longcat import Tower
        left,right=[Tower(5,i,None) for i in range(2)]
        for name in ("blocks.38.attn.qkv.weight","blocks.47.ffn.w1.weight","final_layer.linear.bias"):
            dest,key,i=left.destination(name)
            self.assertEqual(i,4)
            dest[key]=object()
            right.tensor(name,None,left)
            self.assertIs(right.destination(name)[0][key],dest[key])
            self.assertFalse(right.nbytes)
        for name in ("blocks.37.attn.qkv.weight","x_embedder.proj.weight"):
            self.assertNotEqual(left.destination(name)[2],right.destination(name)[2])


@unittest.skipUnless(all(find_spec(k) for k in ("av","numpy","cv2")),"Media environment required")
class ExitTests(unittest.TestCase):
    def test_departure_requires_edge_approach_and_no_returns(self):
        from scripts.phase29audit.exit_review import examine,spans
        def person(x):
            return dict(box=[x,30,x+80,300],joints=[[x+25,100,0]]*17)
        def row(xs):
            return dict(bodies=list(map(person,xs)),color=["green","white","burgundy"][:len(xs)],
                        faces=len(xs),identical=False,luma=90)
        samples=[row([100,230,380]) for _ in range(15)]+[row([1,100,230]),row([1,100]),row([1])]+[row([]) for _ in range(12)]
        result=examine(samples,1)
        self.assertEqual(result["count_events"],[])
        self.assertEqual(result["empty_tail_frames"],12)
        self.assertEqual(spans([0,0,1]),[[0,1,0],[2,2,1]])
        samples[6]=row([])
        samples[-1]=row([214])
        flags=examine(samples,1)
        self.assertIn([6,"loss away from left border"],flags["count_events"])
        self.assertIn([7,"appearance"],flags["count_events"])
        self.assertEqual(flags["final_visible"],1)
        with self.assertRaises(ValueError):
            examine(samples[:-1],1)

    def test_garment_abstains_when_hidden(self):
        from scripts.phase29audit.exit_review import wardrobe
        import numpy as np
        b=dict(joints=[[0.,0.,0.]]*17)
        image=np.full((64,64,3),[72,199,92],dtype="uint8")
        self.assertIsNone(wardrobe(image,b))
        for i,x,y in [(5,10,5),(6,50,5),(11,10,45),(12,50,45)]:
            b["joints"][i]=[x,y,.9]
        self.assertEqual(wardrobe(image,b),"green")
        image[:]=[140,200,75]
        self.assertIsNone(wardrobe(image,b))


@unittest.skipUnless(find_spec("torch"),"Torch required")
class HorizonTests(unittest.TestCase):
    def test_exact_conditional_coverage(self):
        import torch
        from scripts.phase29audit.longcat import volume,history
        reference=torch.arange(114,dtype=torch.float).view(1,1,114,1,1)
        anchor=reference[:,:,:1]
        prefix=anchor
        parts=[]
        start=1
        for n in (19,19,19,19,19,18):
            x=torch.cat([prefix,reference[:,:,start:start+n]],2)
            parts.append((x,prefix.size(2)))
            prefix=history(anchor,x,keep=3)
            start+=n
        self.assertTrue(torch.equal(volume(anchor,parts),reference))
        with self.assertRaises(ValueError):
            volume(anchor,parts[:-1])
        for frame in [0,1,2,3]:
            parts[4][0][:,:,frame]+=1
            with self.assertRaises(ValueError):
                volume(anchor,parts)
            parts[4][0][:,:,frame]-=1
        parts[-1][0][0,0,-1]=float("nan")
        with self.assertRaises(ValueError):
            volume(anchor,parts)

    def test_extra_allowance_is_limited_to_one_full_scene_after_controls(self):
        from scripts.phase29audit.trials import SCENE_SECONDS,PRO
        for rig,n in PRO.items():
            previous=dict(name="video29audit-"+rig+"-past",stopped_at=3,billable_seconds=28800,gpu_count=n)
            seconds=SCENE_SECONDS[rig]-180
            self.assertEqual(reserve([previous],rig,n,seconds,tranche=2,scene=True),28800*n)
            for count,delta,scene in ((n,1,True),(1,0,True),(n,0,False),(n,-1,True)):
                with self.assertRaises(ValueError):
                    reserve([previous],rig,count,seconds+delta,tranche=2,scene=scene)
            previous["billable_seconds"]+=.01
            with self.assertRaises(ValueError):
                reserve([previous],rig,n,seconds,tranche=2,scene=True)
        self.assertLess((24000*1.40+32000*1.35)/3600,22)


@unittest.skipUnless(all(find_spec(k) for k in ("av","numpy","cv2")),"Media environment required")
class QualityAuditTests(unittest.TestCase):
    def test_padding_is_not_a_person_and_partial_departures_count(self):
        from scripts.phase29audit.performance import visible_boxes
        boxes=[[267,454,344,558,.48],[-4,70,2,100,.74],[12,367,32,371,.6]]
        row={"bodies":[{"box":b} for b in boxes]}
        r=visible_boxes(row,1280,736)
        self.assertEqual(visible_boxes(r,1280,736),r)
        self.assertEqual([x["box"] for x in r["bodies"]],boxes[1:])
        self.assertEqual([x["box"] for x in r["outside_picture"]],boxes[:1])
        self.assertEqual(len(row["bodies"]),3)
        self.assertEqual(len(visible_boxes(row,1280,720)["bodies"]),1)

    def test_brightness_is_measured_independently_of_edges(self):
        import numpy as np
        from scripts.phase29audit.exposure import metrics
        a=np.full((64,64),255,dtype="uint8")
        self.assertEqual(metrics(a)["texture_p90"],0)
        self.assertEqual(metrics(a)["white"],1.)
        self.assertIsNone(metrics(a)["midtone_contrast"])
        a[::2]=96
        self.assertEqual(metrics(a)["white"],.5)
        self.assertGreater(metrics(a)["texture_p90"],0)


@unittest.skipUnless(all(find_spec(k) for k in ("torch","av","PIL","numpy")),"Media environment required")
class PixelTests(unittest.TestCase):
    def test_keep_time_and_crop_to_destination(self):
        import av
        import numpy as np
        from scripts.phase29audit.reencode import frames
        with tempfile.TemporaryDirectory() as work:
            src=Path(work)/"source.mp4"
            with av.open(str(src),"w") as out:
                v=out.add_stream("libx264",rate=24)
                v.width,v.height,v.pix_fmt=1280,736,"yuv420p"
                for i in range(3):
                    frame=av.VideoFrame.from_ndarray(np.full((736,1280,3),40+80*i,np.uint8),format="rgb24")
                    frame.pts=i
                    out.mux(v.encode(frame))
                out.mux(v.encode())
            output=list(frames(src,3,1920,1088))
            self.assertEqual(len(output),3)
            for i,image in enumerate(output):
                self.assertEqual(tuple(image.shape),(1088,1920,3))
                self.assertLess(abs(int(image[0,0,0])-40-80*i),6)
            with self.assertRaises(AssertionError):
                list(frames(src,4,1920,1088))


@unittest.skipUnless(all(find_spec(k) for k in ("numpy","av","cv2","PIL")),"Media environment required")
class CrossRigTests(unittest.TestCase):
    def test_landmark_direction_excludes_foreground_and_uncertain_tracks(self):
        import numpy as np
        from scripts.phase29audit.landmarks import background, motion
        mask=background({"bodies":[{"box":[250,15,440,355,.9]}]})
        pattern=np.random.default_rng(16).integers(0,255,(360,640),dtype=np.uint8)
        self.assertEqual(mask[175,238],0)
        self.assertEqual(mask[175,237],255)
        self.assertEqual(mask[180,150],0)
        for delta,label in ((-3,"left"),(3,"right"),(0,"mixed or small")):
            frames=[np.roll(pattern,delta*i,axis=1) for i in range(6)]
            self.assertEqual(motion(frames,[mask]*6)["direction"],label)
            self.assertIsNone(motion(frames,[mask]*2+[np.zeros_like(mask)]+[mask]*3))
        frames=[np.zeros_like(mask) for _ in range(6)]
        for i,image in enumerate(frames):
            image[25:140,280+i:406+i]=pattern[25:140,280:406]
        self.assertIsNone(motion(frames,[mask]*6))

    def test_compare_new_content_only(self):
        import numpy as np
        from scripts.phase29audit.divergence import new_cells
        a=np.ones((1,2,23,2,2),dtype=np.float32)
        b=a.copy()
        b[:,:,:4]*=-5
        self.assertEqual(new_cells(a,b,4),{"cells":19,"relative_rms":0.0})
        b[:,:,4:]*=-1
        self.assertEqual(new_cells(a,b,4)["relative_rms"],2)
        self.assertEqual(new_cells(a,b,4),new_cells(b,a,4))
        with self.assertRaises(ValueError):
            new_cells(a,b,23)
        with self.assertRaises(ValueError):
            new_cells(a,a[:,:,:22],4)

    def test_segment_by_time_in_original_cadence(self):
        import numpy as np
        from scripts.phase29audit.divergence import compare_frames
        for fps in (15,24):
            a=np.zeros((fps*30,2,2),dtype=np.uint8)
            b=a.copy()
            b[5*fps:10*fps]=255
            result=compare_frames(a,b,fps)
            self.assertEqual(result["five_second_mae"],[0,255,0,0,0,0])
            self.assertEqual(result["worst_frame"],5*fps)
            self.assertEqual(result,compare_frames(b,a,fps))
            for wrong in (a[1:],a[:,:,:1],a.astype(np.float32)):
                with self.assertRaises(ValueError):
                    compare_frames(a,wrong,fps)
            with self.assertRaises(ValueError):
                compare_frames(a[1:],b[1:],fps)


@unittest.skipUnless(find_spec("numpy"),"Array dependency required")
class ScratchTests(unittest.TestCase):
    def test_release_slots_without_changing_denoiser(self):
        from scripts.phase29audit.exchange import scratch_slot
        with tempfile.TemporaryDirectory() as td:
            a,b=scratch_slot(Path(td)),scratch_slot(Path(td))
            with a,b:
                self.assertNotEqual(a.name,b.name)
                with self.assertRaises(TimeoutError):
                    scratch_slot(Path(td),timeout=0)
                a.close()
                with scratch_slot(Path(td)) as c:
                    self.assertEqual(a.name,c.name)
