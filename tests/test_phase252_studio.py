import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import uuid

from commercial.service import _portable_project_contract
from coresome import creator_capabilities as caps
from coresome.creator_queue import CreatorQueue
from scripts.phase25_2.qa_scope import scoped


class EssentialQualification(unittest.TestCase):
    def test_intersection_preserves_existing_grants(self):
        for scope in caps.ESSENTIAL_16:
            target = dict(host=scope.host, model=scope.model_id, gpu_count=scope.count)
            pilot = dict(profiles=[target],allow_account_ids=["qa","outsider"])
            policy = dict(release=caps.EDITOR_RELEASE, bundle=caps.EDITOR_RELEASE, profiles=[],
                          enabled=True, allow_account_ids=["qa","customer"], canary=pilot)
            cfg = dict(creator_editor=policy, creator_portability=policy)
            contract = dict(template_id="comfyui-video", signature_required=True, sbom_required=True,
                            driver_min="580.178.04", driver_max_exclusive="581.0.0", gpu_count=1,
                            gpu_model="NVIDIA GeForce "+scope.gpu, registry_digest=caps.WAN_IMAGE,
                            image_digest=scope.image_id, cache_revisions=dict(scope.caches))
            args = (scope.host,scope.model_id,1,contract)
            self.assertTrue(caps.compact_workspace(*args[:3]))
            self.assertFalse(caps.compact_workspace(scope.host,scope.model_id,2))
            for fn in (caps.editor_contract, _portable_project_contract):
                self.assertIsNot(fn(cfg,"qa",*args),contract)
                for subject in ("outsider","customer",None):
                    self.assertIs(fn(cfg,subject,*args),contract)
                self.assertIs(fn(cfg,"qa",scope.host,scope.model_id,2,contract),contract)
                self.assertIs(fn(cfg,"qa",*args[:3],dict(contract,sbom_required=False)).get("creator_editor"),None)
            trusted = caps.editor_contract(cfg,"qa",*args)
            settings = dict(model_id=scope.model_id,vcpus=7,memory_mb=16384,gpu_uuids=["one"],
                            template_qualification=trusted,image_id=scope.image_id,
                            model_cache_mounts=[dict(cache_id=k,revision=v) for k,v in trusted["cache_revisions"].items()])
            runtime = caps.runtime_config(scope.host,settings)
            self.assertEqual(runtime["creator_device"],scope.gpu)
            self.assertTrue(runtime["creator_music"] and runtime["creator_effects"])
            for altered in [dict(memory_mb=16383), dict(vcpus=6), dict(gpu_uuids=["one","two"]),
                            dict(image_id=caps.VOICE_IMAGE), dict(model_cache_mounts=[])]:
                self.assertFalse(caps.runtime_config(scope.host,{**settings,**altered}))
            item = caps.catalog_workspace(scope.host,contract["gpu_model"],1,scope.model_id,
                                          trusted["cache_revisions"],True,grant=trusted)
            self.assertEqual(item["models"][0]["gpu"],scope.gpu)
            self.assertEqual(item["models"][0]["memory_mb"],16384)
            self.assertEqual(item["tier"],"Essential")
            self.assertTrue(item["music"] and item["effects"])
            policy.update(profiles=[target])
            policy.pop("canary")
            self.assertIn("creator_editor",caps.editor_contract(cfg,"customer",*args))
            self.assertNotIn("creator_editor",caps.editor_contract(cfg,"outsider",*args))

    def test_native_limits_apply_to_projects_and_queue(self):
        for scope in caps.ESSENTIAL_16:
            with TemporaryDirectory() as work:
                q=CreatorQueue(Path(work)/"ComfyUI",None,None,start=False,device=scope.gpu)
                try:
                    self.assertEqual(q.benchmarks,{})
                    self.assertEqual(q._settings(dict(prompt="An aerial track"))["length"],49)
                    for width,height in caps.COMPACT_NATIVE[scope.gpu]:
                        for frames in caps.COMPACT_NATIVE[scope.gpu][width,height]:
                            result=q._settings(dict(prompt="A boat",aspect="custom",width=width,height=height,length=frames))
                            self.assertEqual(result["length"],frames)
                    for body in (dict(aspect="3:4"),dict(aspect="custom", width=672, height=896),
                                 dict(aspect="16:9",length=121)):
                        with self.assertRaises(ValueError):
                            q._settings({**body,"prompt":"A boat","device":"RTX 4090"})
                        with self.assertRaises(ValueError):
                            q.save_project(dict(title="Blocked",canvas=body,request_id=str(uuid.uuid4()),
                                                scenes=[dict(id=str(uuid.uuid4()))]))
                    self.assertEqual(q.snapshot()["jobs"],[])
                finally:
                    q.close()

    def test_operator_preserves_both_gates_and_requires_matching_cohort(self):
        profiles = [dict(host=s.host,model=s.model_id,gpu_count=s.count)
                    for s in (*caps.PRO_WORKSPACES,caps.ESSENTIAL_4090)]
        qa=dict(profiles=profiles,allow_account_ids=["x","y"])
        beta=["a","b"]
        gate=dict(enabled=True,allow_account_ids=beta)
        base=dict(creator_portability=gate,inference_api=gate)
        studio=dict(release=caps.EDITOR_RELEASE,bundle=caps.EDITOR_RELEASE,
                    profiles=profiles,allow_account_ids=beta)
        before={"gateway":json.dumps(base),"commercial":json.dumps(dict(base,creator_editor=studio))}
        for role,raw in scoped(before,beta,qa).items():
            data=json.loads(raw)
            self.assertEqual(data["inference_api"],gate)
            self.assertEqual(data["creator_portability"]["allow_account_ids"],["a","b","x","y"])
        with self.assertRaises(RuntimeError):
            scoped(before,["a","x"],qa)

    def test_exact_native_and_benchmark_evidence(self):
        from scripts.phase25_2.catalog import original, stage_sql, disable_sql
        from scripts.phase25_2.release import profiles
        offers = profiles(caps.ESSENTIAL_16)
        self.assertEqual(len(offers), 2)
        self.assertTrue(all(x["gpu_count"] == 1 for x in offers))
        statement = stage_sql()
        self.assertEqual(statement.count("INSERT INTO model_runtime_qualifications"), 2)
        self.assertNotIn("price", statement.lower())
        self.assertIn("evidence_json", disable_sql())
        for s in (*caps.ESSENTIAL_16, caps.ESSENTIAL_4090):
            proof = original(s)
            self.assertEqual(proof["frames"], 49)
            self.assertGreater(proof["generation_seconds"], 0)
        self.assertEqual(caps.capability(caps.WAN, studio=True, device="RTX 4080 SUPER")["fixed_steps"], 20)

    def test_promotion_preserves_scope_and_existing_transfers(self):
        from scripts.phase25_2.promote import promoted, trials
        from scripts.phase25_2.release import profiles
        current = dict(allow_account_ids=["beta1","beta2"], enabled=True,
                       profiles=profiles([caps.ESSENTIAL_4090]))
        before = {"commercial":json.dumps(dict(creator_editor=current, creator_portability=current,
                                                other_feature=current)).encode(),
                  "gateway":json.dumps(dict(creator_portability=current)).encode()}
        after = promoted(before)
        self.assertEqual(promoted(after),after)
        for role, raw in after.items():
            settings=json.loads(raw)
            self.assertEqual(settings["creator_portability"]["allow_account_ids"],current["allow_account_ids"])
            self.assertEqual(len(settings["creator_portability"]["profiles"]),5)
            if role=="gateway":
                self.assertNotIn("creator_editor",settings)
            else:
                self.assertEqual(settings["other_feature"],current)
                self.assertEqual(settings["creator_editor"]["allow_account_ids"],current["allow_account_ids"])
                self.assertEqual(settings["creator_editor"]["profiles"],current["profiles"]+profiles(caps.ESSENTIAL_16))
        for bad in [[],[dict(open_usage_usd=.01)],[dict(open_usage_usd=0,final_state="READY")]]:
            with self.assertRaises(RuntimeError):
                trials(bad)

    def test_trial_gate_binds_receipts_to_model_scope_and_render(self):
        from scripts.phase25_2.promote import trials
        def row(gpu,count,length):
            return dict(gpu=gpu,count=count,duration=length,signed=True,launches=1,ready_intervals=2,
                archive=dict(sha256=f"{count}x{gpu}",files=5,items=5),final_state="TERMINATED",
                open_usage_usd=0,editor=caps.EDITOR_RELEASE,verified_1080p=True,validated_library=True,
                recovered_identical=True,voices=list("abcde"),jobs=[],
                decoded={"score.wav_correlation":.5,"surf.wav_correlation":.25})
        def link(source,target):
            return dict(source=source["archive"]["sha256"],files=5,items=5,to=target["gpu"],
                identical_edit=True,identical_media=True,editable=True,**{"from":source["gpu"]})
        a,b,c=row("RTX 4080 SUPER",1,24),row("RTX 4090",1,4),row("RTX 5080",1,4)
        pro,other=row("RTX 4090",4,32),row("RTX 5080",5,8)
        b.update(transfer=link(a,b),jobs=[dict(file="Film.mp4",sha256="render")])
        b["archive"].update(delivery="render",audio_recipes=2)
        c.update(transfer=link(a,c),additional_transfer=dict(link(b,c),delivery="render",audio_recipes=2),
                 foreign_denied=400,jobs=[dict(file="alternate-score.wav"),dict(file="alternate-surf.wav")])
        other.update(transfer=link(pro,other))
        rows=[a,b,c,pro,other]
        self.assertEqual(trials(rows),5)
        for obj,key,value in [(c,"foreign_denied",200),(b["archive"],"delivery","stale"),
                              (other["transfer"],"source","different"),(a,"verified_1080p",False),
                              (c["additional_transfer"],"audio_recipes",0),(pro,"duration",12)]:
            previous=obj[key]
            obj[key]=value
            with self.assertRaises(RuntimeError):
                trials(rows)
            obj[key]=previous
