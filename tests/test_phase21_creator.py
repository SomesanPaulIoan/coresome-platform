"""Regression cases for measured capabilities, private media, and queue recovery."""

import io
import json
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from coresome import application_server, creator_capabilities as caps, creator_media, creator_storyboard, creator_storyboard_cpu
from coresome import creator_qwen_image, creator_wan_i2v
from coresome.creator_queue import Conflict, CreatorQueue


def uid():
    return str(uuid.uuid4())


class CreatorCapabilitiesTests(unittest.TestCase):
    def test_fixed_image_canvas_does_not_require_video_frame_fields(self):
        self.assertEqual(caps.dimensions(creator_qwen_image.MODEL, {}), (1024, 1024, None))
        with self.assertRaises(ValueError):
            caps.dimensions(creator_qwen_image.MODEL, {"width": 960, "height": 1024})

    def test_portrait_api_and_wan_graph_use_the_same_measured_canvas(self):
        with patch.object(application_server, "_comfy_model_state", return_value={"state": "ready"}):
            for preset in caps.capability(caps.WAN, studio=True)["presets"]:
                chosen = caps.studio_resolution({"aspect": preset["id"]})
                _, graph = application_server._comfy_workflow({
                    **chosen, "model_id": caps.WAN, "workflow": "text_to_video", "prompt": "Amber river",
                }, studio=True)
                latent = graph["40"]["inputs"]
                self.assertEqual((latent["width"], latent["height"]), preset["native"])
                self.assertEqual(latent["length"], 49)
                self.assertEqual(graph["47"]["inputs"]["fps"], 24)
            _, graph = application_server._comfy_workflow({
                "width": 672, "height": 896, "model_id": caps.WAN, "workflow": "text_to_video", "prompt": "Portrait",
            }, studio=True)
            self.assertEqual(graph["40"]["inputs"]["height"], 896)

    def test_studio_scope_is_exact_and_fails_closed(self):
        spec = {
            "model_id": caps.WAN_SCOPE, "gpu_uuids": ["GPU-fixture"], "image_id": caps.WAN_IMAGE,
            "vcpus": 8, "memory_mb": 20480,
            "model_cache_mounts": [{"cache_id": "wan2.2-ti2v-5b", "revision": caps.WAN_REVISION}],
            "template_qualification": {
                "template_id": "comfyui-video", "registry_digest": caps.WAN_IMAGE, "driver_min": "580.178.04",
                "driver_max_exclusive": "581.0.0", "gpu_model": "NVIDIA GeForce RTX 4090",
                "signature_required": True, "sbom_required": True,
            },
        }
        self.assertTrue(caps.qualified_scope("rig2", spec))
        self.assertFalse(caps.qualified_scope("rig1", spec))
        self.assertFalse(caps.qualified_scope("rig2", {**spec, "image_id": "sha256:wrong"}))
        self.assertFalse(caps.qualified_scope("rig2", {**spec, "gpu_uuids": ["first", "second"]}))

    def test_resolution_and_native_duration_cannot_be_widened_in_client(self):
        for body in (
            {"aspect": "custom", "width": 672, "height": 897},
            {"aspect": "custom", "width": 832, "height": 704},
            {"aspect": "3:4", "length": 81},
            {"aspect": "9:16", "length": 121},
        ):
            with self.subTest(body=body), self.assertRaises(ValueError):
                caps.studio_resolution(body)
        self.assertEqual(caps.studio_resolution({"aspect": "9:16", "length": 81})["output_width"], 468)

    def test_premium_scope_requires_four_distinct_devices_and_both_revision_pins(self):
        mounts = [{"cache_id": name, "revision": caps.WAN_REVISION}
                  for name in ("wan2.2-ti2v-5b", caps.A14B_CACHE)]
        spec = {
            "model_id": caps.A14B_SCOPE, "gpu_uuids": ["one", "two", "three", "four"],
            "image_id": caps.WAN_IMAGE, "vcpus": 32, "memory_mb": 81920, "model_cache_mounts": mounts,
            "template_qualification": {
                "template_id": "comfyui-video", "registry_digest": caps.WAN_IMAGE,
                "driver_min": "580.178.04", "driver_max_exclusive": "581.0.0",
                "gpu_model": "NVIDIA GeForce RTX 4090", "signature_required": True, "sbom_required": True,
            },
        }
        self.assertTrue(caps.qualified_scope("rig2", spec))
        for change in ({"gpu_uuids": ["one"] * 4}, {"model_cache_mounts": mounts[:1]},
                       {"memory_mb": 81919}, {"vcpus": 31}):
            self.assertFalse(caps.qualified_scope("rig2", {**spec, **change}))
        self.assertFalse(caps.qualified_scope("rig3", spec))

    def test_blackwell_t2v_scope_exposes_only_its_measured_native_preset(self):
        mounts = [{"cache_id": name, "revision": revision} for name, revision in
                  ((caps.A14B_CACHE, caps.WAN_REVISION), (creator_wan_i2v.CACHE, creator_wan_i2v.REVISION))]
        for count, model in caps.A14B_BLACKWELL.items():
            spec = {
                "model_id": caps.A14B_SCOPE, "gpu_uuids": list(map(str, range(count))),
                "image_id": caps.CLASSIC_CREATIVE_IMAGE, "model_cache_mounts": mounts,
                "vcpus": 7 * count, "memory_mb": 16384 * count,
                "template_qualification": {
                    "template_id": "comfyui-video", "registry_digest": caps.WAN_IMAGE,
                    "driver_min": "580.178.04", "driver_max_exclusive": "581.0.0",
                    "gpu_model": "NVIDIA GeForce RTX 5080", "signature_required": True, "sbom_required": True,
                },
            }
            self.assertEqual(caps.runtime_config("rig3", spec), {"creator_studio": True, "creator_model": model})
            self.assertEqual(caps.runtime_config("rig4", spec), {})
            self.assertEqual(caps.runtime_config("rig3", {**spec, "model_cache_mounts": mounts[:1]}), {})
            self.assertEqual(caps.runtime_config("rig3", {**spec, "gpu_uuids": ["one"] * count}), {})
            self.assertEqual(caps.capability(model)["native_sizes"], [
                {"size": (832, 480), "frames": (49, 81) if count == 5 else (49,)}
            ])
            with self.assertRaises(ValueError):
                caps.studio_resolution({"aspect": "9:16", "length": 81}, model)
            with self.assertRaises(ValueError):
                caps.studio_resolution({"aspect": "16:9", "length": 121}, model)


class CreatorQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name) / "ComfyUI"
        self.queue = self.open()

    def open(self):
        queue = CreatorQueue(self.base, None, None, start=False)
        self.addCleanup(queue.close)
        return queue

    def request(self, prompt):
        return {"request_id": uid(), "prompt": prompt, "aspect": "9:16"}

    def test_local_storyboard_waits_for_exclusive_runtime_and_reuses_confirmed_request(self):
        body = {"request_id": uid(), "prompt": "The amber lantern floats over a basalt lagoon.",
                "canvas": {"aspect": "9:16"}, "lengths": [49, 81]}
        proposed = [
            {"title": "Lantern rises", "visual_prompt": "Amber lantern rises over the mist.", "camera": "Wide shot"},
            {"title": "Lantern settles", "visual_prompt": "Its reflection settles on the water.", "camera": "Close-up"},
        ]
        with (
            patch.object(creator_storyboard_cpu, "available", return_value=True),
            patch.object(creator_storyboard_cpu, "propose", side_effect=[None, proposed]) as planner,
        ):
            with self.queue.execution_slot, self.assertRaises(Conflict):
                self.queue.plan_storyboard(body)
            result = self.queue.plan_storyboard(body)
            self.assertEqual(self.queue.plan_storyboard(body), result)
            self.assertEqual(planner.call_count, 2)
        self.assertEqual([scene["duration_seconds"] for scene in result["scenes"]], [2.0417, 3.375])
        self.assertEqual(result["scenes"][1]["reference_strategy"], "previous_frame")
        self.assertEqual(self.queue.snapshot()["jobs"], [])

    def test_premium_contract_limits_inputs_and_uses_native_frame_rate(self):
        workspace = self.base.parent / "premium"
        workspace.mkdir()
        queue = CreatorQueue(workspace / "ComfyUI", None, None, model=caps.A14B, start=False)
        self.addCleanup(queue.close)
        for options in ({"aspect": "9:16", "length": 49}, {"length": 161}, {"aspect": "9:16", "length": 121},
                        {"aspect": "16:9 HD", "length": 81}, {"aspect": "16:9 HD", "length": 121}, {"steps": 16},
                        {"reference": uid()}, {"continue_from": uid()}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                queue.submit({"request_id": uid(), "prompt": "Floating lantern", **options})
        job = queue.submit({"request_id": uid(), "prompt": "Floating lantern"})
        settings = job["settings"]
        self.assertEqual((settings["length"], settings["fps"], settings["steps"]), (49, 16, 20))
        self.assertEqual((settings["width"], settings["height"]), (832, 480))
        for length in (49, 81, 121):
            landscape = queue.submit({"request_id": uid(), "prompt": "Floating lantern",
                                      "aspect": "16:9", "length": length})["settings"]
            self.assertEqual((landscape["length"], landscape["fps"]), (length, 16))
            self.assertEqual((landscape["output_width"], landscape["output_height"]), (832, 468))
        vertical = queue.submit({"request_id": uid(), "prompt": "Floating lantern", "aspect": "9:16"})["settings"]
        self.assertEqual((vertical["length"], vertical["fps"]), (81, 16))
        compact = queue.submit({"request_id": uid(), "prompt": "Floating lantern", "aspect": "9:16 Compact"})["settings"]
        self.assertEqual((compact["length"], compact["fps"]), (161, 16))
        self.assertEqual((compact["output_width"], compact["output_height"]), (378, 672))
        hd = queue.submit({"request_id": uid(), "prompt": "Floating lantern", "aspect": "16:9 HD"})["settings"]
        self.assertEqual((hd["width"], hd["height"], hd["length"], hd["fps"]), (1280, 720, 49, 16))
        self.assertEqual((vertical["width"], vertical["height"], vertical["output_width"], vertical["output_height"]),
                         (480, 832, 468, 832))

    def test_premium_image_to_video_requires_image_conditioning(self):
        workspace = self.base.parent / "image-to-video"
        workspace.mkdir()
        queue = CreatorQueue(workspace / "ComfyUI", None, None, model=creator_wan_i2v.MODEL, start=False)
        self.addCleanup(queue.close)
        with self.assertRaisesRegex(ValueError, "Choose a reference image"):
            queue.submit(self.request("An amber lantern moves through mist."))
        with patch.object(queue, "_asset", return_value={"id": "test"}):
            job = queue.submit({**self.request("An amber lantern moves through mist."), "reference": uid()})
        settings = job["settings"]
        self.assertEqual((settings["output_width"], settings["output_height"], settings["fps"]), (468, 832, 16))
        self.assertEqual(settings["steps"], 20)

    def complete(self, job):
        job["started_at"] = job["created_at"]
        with self.queue.transaction():
            self.queue._finish(job, "completed")

    def test_deduplication_under_concurrent_submissions_and_fifo_cancel_retry(self):
        options = self.request("First")
        with ThreadPoolExecutor(max_workers=8) as pool:
            jobs = list(pool.map(self.queue.submit, [options] * 16))
        self.assertEqual(len({job["id"] for job in jobs}), 1)
        with self.assertRaises(Conflict):
            self.queue.submit({**options, "prompt": "Different"})
        first = jobs[0]
        second = self.queue.submit(self.request("Second"))
        third = self.queue.submit(self.request("Third"))
        self.assertEqual(self.queue.cancel(second["id"])["state"], "cancelled")
        repeated = {"request_id": uid()}
        retry = self.queue.retry(second["id"], repeated)
        self.assertEqual(retry["id"], self.queue.retry(second["id"], repeated)["id"])
        for expected in [first, third, retry]:
            taken = self.queue._take()
            self.assertEqual(taken["id"], expected["id"])
            self.complete(taken)
        self.assertIsNone(self.queue._take())

    def test_recovery_keeps_pending_jobs_paused_and_marks_interrupted_jobs(self):
        interrupted = self.queue.submit(self.request("First"))
        ready = self.queue.submit(self.request("Second"))
        self.queue._take()
        recovered = self.open()
        self.assertEqual(recovered.get_job(interrupted["id"])["state"], "failed")
        self.assertTrue(recovered.snapshot()["paused"])
        self.assertIsNone(recovered._take())
        recovered.resume()
        self.assertEqual(recovered._take()["id"], ready["id"])

    def test_regeneration_marks_all_linked_downstream_scenes_stale(self):
        project = self.queue.save_project({
            "request_id": uid(), "title": "River", "canvas": {"aspect": "9:16"},
            "scenes": [{"id": uid(), "title": f"Scene {index + 1}", "visual_prompt": "Amber river",
                        "reference_strategy": "previous_frame" if index else "none"} for index in range(3)],
        })
        result = self.queue.generate_project({"request_id": uid(), "id": project["id"], "version": project["version"]})
        for expected_id in result["jobs"]:
            job = self.queue._take()
            self.assertEqual(job["id"], expected_id)
            self.complete(job)
        current = self.queue.project(project["id"])
        self.assertTrue(all(not scene["stale"] for scene in current["scenes"]))
        self.queue.generate_project({"request_id": uid(), "id": current["id"], "version": current["version"],
                                     "scene_id": current["scenes"][0]["id"]})
        updated = self.queue.project(project["id"])
        self.assertEqual([scene["stale"] for scene in updated["scenes"]], [False, True, True])
        self.assertEqual(updated["scenes"][2]["job"]["state"], "completed")
        with self.assertRaises(Conflict):
            self.queue.assemble({"request_id": uid(), "id": updated["id"], "version": updated["version"]})

    def test_two_private_workspaces_cannot_read_each_others_references_or_jobs(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is supplied by the signed creative runtime")
        source = io.BytesIO()
        Image.new("RGB", (200, 320), "#f8961e").save(source, "PNG")
        asset = self.queue.import_reference(data=source.getvalue())
        job = self.queue.submit(self.request("Owner's clip"))
        with tempfile.TemporaryDirectory() as second_root:
            other = CreatorQueue(Path(second_root) / "ComfyUI", None, None, start=False)
            try:
                with self.assertRaises(FileNotFoundError):
                    other.open_media(asset["id"], "reference")
                with self.assertRaises(FileNotFoundError):
                    other.get_job(job["id"])
            finally:
                other.close()
        (self.base / "input" / "outside.png").symlink_to(self.queue.references / (asset["id"] + ".png"))
        with self.assertRaises(OSError):
            self.queue.import_reference(source={"folder": "input", "name": "outside.png"})

    def test_generation_preserves_workspace_storage_reserve(self):
        with patch("coresome.creator_queue.shutil.disk_usage", return_value=type("Usage", (), {
            "free": 210_000_000, "total": 1_000_000_000,
        })()):
            with self.assertRaisesRegex(ValueError, "20%"):
                self.queue.submit(self.request("Insufficient headroom"))


class CreatorStoryboardTests(unittest.TestCase):
    def test_invalid_provider_output_is_retried_and_validated(self):
        duration = 2.0417
        scene = {key: key for key in creator_storyboard.SCENE_FIELDS}
        scene.update(number=1, duration_seconds=duration, reference_strategy="none")
        payload = {"scenes": [scene]}
        answers = iter(("invalid", json.dumps(payload)))
        result = creator_storyboard.plan_storyboard(lambda *_: next(answers), "Amber river", 1, [duration])
        self.assertEqual(result, payload)

    def test_first_scene_cannot_request_a_preceding_frame(self):
        scene = {key: key for key in creator_storyboard.SCENE_FIELDS}
        scene.update(number=1, duration_seconds=2.0417, reference_strategy="previous_frame")
        with self.assertRaises(ValueError):
            creator_storyboard.validate({"scenes": [scene]}, 1, [2.0417])


class CreatorMediaTests(unittest.TestCase):
    def test_streaming_mp4_normalizes_fps_and_retains_native_final_frame(self):
        try:
            import av
            from PIL import Image
        except ImportError:
            self.skipTest("PyAV and Pillow are supplied by the signed creative runtime")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sources = []
            for index, (fps, count, color) in enumerate([(12, 4, "#ee4020"), (24, 6, "#1042b0")]):
                path = root / f"source-{index}.mp4"
                with av.open(str(path), "w") as container:
                    stream = container.add_stream("libx264", rate=fps)
                    stream.codec_context.width, stream.codec_context.height = 96, 128
                    stream.codec_context.pix_fmt = "yuv420p"
                    for _ in range(count):
                        frame = av.VideoFrame.from_image(Image.new("RGB", (96, 128), color))
                        for packet in stream.encode(frame):
                            container.mux(packet)
                    for packet in stream.encode():
                        container.mux(packet)
                sources.append((path, (96, 128), count, fps))
            target, continuity = root / "final.mp4", root / "final.png"
            result = creator_media.encode_mp4(sources, target, (72, 128), 24, lambda: None, continuity=continuity)
            self.assertEqual((result["width"], result["height"], result["frames"]), (72, 128, 14))
            raw = target.read_bytes()
            self.assertLess(raw.index(b"moov"), raw.index(b"mdat"))
            with Image.open(continuity) as last:
                self.assertEqual(last.size, (96, 128))
                self.assertGreater(last.getpixel((12, 12))[2], 100)


if __name__ == "__main__":
    unittest.main()
