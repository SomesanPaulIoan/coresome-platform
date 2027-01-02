from importlib.util import find_spec
import unittest


@unittest.skipUnless(all(find_spec(k) for k in ("torch","av","cv2","numpy")),"Requires private media tools")
class Paired(unittest.TestCase):
    def group(self):
        d=dict(boards=2,rig="test",family="i2v",weights=[],runs=[],seeds=[1,2],ready_seconds=200,usd_equivalent=1)
        for stage in ("high","low"):
            for name,m in [("bf16",10),("mixed",8),("fp8",6)]:
                d["weights"].append(dict(precision=name,expert=stage,weights=[dict(w=m*2**20),dict(w=m*2**20)]))
        for seed in d["seeds"]:
            for name,s in [("bf16",20),("mixed",16),("fp8",10)]:
                gpu=dict(peak_mib=100+s,observed_joules=3600,observed_seconds=s-1,
                         block_calls=40,peak_allocated_bytes=90,peak_reserved_bytes=110,peak_extra_allocator_bytes=80,
                         peak_c=70,raw_by_stage=[dict(mean_driver_util=u,profile=dict(samples=n)) for u,n in [(20,3),(80,1)]])
                stats=dict(steps=2,wall_s=s,median_step_s=s/2,boards=[gpu,gpu],
                         gpu_event_details=[dict(wall_s=10,self_s=6,cross_s=1)],bridges_s=1,staged_bytes_each_direction=35)
                d["runs"].append(dict(precision=name,seed=seed,diagnostic=False,decode_s=2,encode_s=1,
                                      denoising=stats,initial=str(seed),latent="last",shape=[1920,1088,17]))
        return d

    def test_avoid_double_counting_cards_and_experts(self):
        from scripts.phase30profile.scorecard import compare,summary
        group=self.group()
        self.assertEqual(len(compare(group)),12)
        self.assertEqual(compare(group)[0]["mean_driver_load_pct"],35)
        fp8=summary(group)[2]
        self.assertEqual(fp8["complete"],2)
        self.assertEqual(fp8["weights_mib"],[6,6])
        self.assertEqual(fp8["paired_speed_ratio"],2)
        self.assertEqual(fp8["observed_Wh"],2)
        self.assertEqual(fp8["compute_s_per_display_s"],13)
        self.assertEqual(fp8["attention_pct_sample"],60)
        group["runs"][1]["initial"]="changed"
        with self.assertRaises(ValueError):
            compare(group)

    def test_device_table_requires_measured_order_to_join_samples(self):
        from csv import DictReader
        from io import StringIO
        from scripts.phase30profile.scorecard import device_table
        group = self.group()
        def rows():
            return list(DictReader(StringIO(device_table(group).decode())))
        before = rows()
        self.assertEqual(len(before), 30)
        self.assertEqual([x["row_type"] for x in before[:5]], ["run", "cuda", "driver", "cuda", "driver"])
        self.assertFalse(any(x["cuda_slot"] and x["selection_slot"] for x in before))
        self.assertEqual(sum(bool(x["denoise_s"]) for x in before), 6)
        self.assertTrue(all(not x["peak_used_MiB"] for x in before if x["row_type"] == "cuda"))
        self.assertTrue(all(not x["peak_allocated_MiB"] for x in before if x["row_type"] == "driver"))
        group["cuda_to_selection"] = [1, 0]
        after = rows()
        self.assertEqual(len(after), 18)
        self.assertEqual([x["selection_slot"] for x in after[1:3]], ["1", "0"])
        self.assertEqual(after[1]["weight_MiB"], before[1]["weight_MiB"])
        self.assertEqual(after[1]["observed_board_Wh"], before[2]["observed_board_Wh"])
        group["cuda_to_selection"] = [1, 1]
        with self.assertRaises(ValueError):
            rows()
