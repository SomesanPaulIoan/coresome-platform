"""No scheduler calls or model weights. Check the matched clock and continuation history."""
from importlib.util import find_spec
import unittest

from scripts.phase30.quick_take import plan,reserve,PREFIX,LIMITS,PRO


class QuickTests(unittest.TestCase):
    def test_comparison_scopes(self):
        for rig,count in PRO.items():
            closed=dict(name=PREFIX+rig+"-run",stopped_at=3,gpu_count=count)
            self.assertEqual(reserve([],rig,count,LIMITS[rig]),0)
            for args in (([],rig,count+1,LIMITS[rig]),([],rig,count,LIMITS[rig]+1),([closed],rig,count,LIMITS[rig]),
                         ([dict(closed,stopped_at=None)],rig,count,LIMITS[rig])):
                with self.assertRaises(ValueError):
                    reserve(*args)

    def test_same_controls_with_model_specific_time(self):
        control=[dict(seed=31100+i,fps=15,source="cast0.png",steps=50,negative_prompt="still",
                      target=[1920,1088,89 if i else 77],prompt=f"walk {i}") for i in range(3)]
        for rig,count in PRO.items():
            lanes=plan(rig,control)
            self.assertEqual(len(lanes),count)
            self.assertEqual(len({j["output"] for lane in lanes for j in lane}),3*count)
            for lane in lanes:
                self.assertEqual(sum(j["target"][2]-j["overlap"] for j in lane),361)
                for i,(job,original) in enumerate(zip(lane,control,strict=True)):
                    for key in ("seed","prompt","negative_prompt"):
                        self.assertEqual(job[key],original[key])
                    self.assertEqual(job["release_denoiser"],i==2)
                    self.assertEqual(job["source"],lane[i-1]["output"] if i else original["source"])
                    self.assertEqual(job["target"][:2],[1920,1088])
                    self.assertTrue(job["persistent"])
        for bad in (dict(seed=7),dict(source="a.png"),dict(fps=24),dict(negative_prompt="changed")):
            with self.assertRaises(ValueError):
                plan("rig2",control[:2]+[dict(control[2],**bad)])

    @unittest.skipUnless(find_spec("torch"),"Requires the CPU media environment")
    def test_one_decode_grid_without_repeated_context(self):
        import torch
        from scripts.phase30.quick_take import append_cells
        torch.set_num_threads(2)
        trajectory=[]
        for i in range(3):
            times=torch.arange(31 if not i else 35,dtype=torch.float32)+(30*i-4 if i else 0)
            samples=times[None,None,:,None,None].expand(1,48,-1,68,120)
            out=append_cells(trajectory,samples,i)
            if i<2:
                self.assertIs(out,samples)
            times.fill_(-1)
        self.assertEqual(out[0,0,:,0,0].tolist(),list(range(91)))
        with self.assertRaises(ValueError):
            append_cells(trajectory,samples,2)
        with self.assertRaises(ValueError):
            append_cells([],out,0)

    @unittest.skipUnless(all(find_spec(k) for k in ("av","numpy","cv2","PIL")),"Needs media environment")
    def test_receipt_requires_latent_history_and_original_condition(self):
        from scripts.phase30.quick_review import validate_step
        prior=dict(sha256="context",tail_sha256="tail",initial_sha="ref")
        job=dict(prompt="next",overlap=17,sampling=["uni_pc","simple",3.5],shift=5)
        step=dict(job,context_grid=[1,48,36,68,120],step_grid=[1,48,35,68,120],latent=[1,48,91,68,120],
                  decoded_shape=[361,1088,1920,3],decoded=361,native_fps=24,enhancement=None,context_frames=17,
                  warm=True,fixed_prefix=True,initial_sha="ref",volume_sha="all",sampler="uni_pc",scheduler="simple",
                  guidance=3.5,shift_used=5,history_sha256="context",inherited_tail="tail")
        validate_step(job,step,2,prior)
        for k,v in (("latent",[1,48,35,68,120]),("fixed_prefix",False),("volume_sha",None),
                    ("initial_sha","changed"),("inherited_tail","wrong"),("native_fps",30),("prompt","different")):
            with self.assertRaises(ValueError):
                validate_step(job,dict(step,**{k:v}),2,prior)
