import io
import json
import math
import os
import shutil
import tempfile
import threading
import time
import unittest
import uuid
import wave
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from coresome import application_server, creator_media, creator_storyboard_cpu
from coresome.creator_queue import Conflict, CreatorQueue
from examples.training_dataset import load_dataset


def uid():
    return str(uuid.uuid4())


class StudioProjects(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.queue = CreatorQueue(Path(root.name) / "ComfyUI", None, None, start=False)
        self.addCleanup(self.queue.close)

    def test_project_archive_copy_and_variant_selection(self):
        project = self.queue.save_project({
            "request_id": uid(), "title": "Original", "target_duration": 15, "canvas": {"aspect": "9:16"},
            "language": "ro", "platform": "reels", "characters": "A keeper in a blue coat.",
            "scenes": [{"id": uid(), "title": "A lighthouse", "visual_prompt": "Walk toward the lighthouse.", "seed": 12}],
        })
        self.assertEqual(project["created_at"], project["updated_at"])
        ids = []
        for i in range(2):
            selection = self.queue.generate_project({"request_id": uid(), "id": project["id"],
                                                     "version": project["version"], "scene_id": project["scenes"][0]["id"]})
            job = self.queue._take()
            self.assertEqual(job["id"], selection["jobs"][0])
            self.assertEqual(job["settings"]["seed"], 12)
            self.assertIn("A keeper in a blue coat.", job["settings"]["prompt"])
            ids.append(job["id"])
            with self.queue.transaction():
                self.queue._finish(job, "completed")
            project = self.queue.project(project["id"])
        self.assertEqual([item["id"] for item in project["scenes"][0]["variants"]], ids[::-1])
        selected = self.queue.select_variant({
            "request_id": uid(), "id": project["id"], "version": project["version"],
            "scene_id": project["scenes"][0]["id"], "job_id": ids[0],
        })
        self.assertEqual(self.queue.project(project["id"])["scenes"][0]["job_id"], ids[0])
        archived = self.queue.manage_project({**selected, "request_id": uid(), "action": "archive"})
        with self.assertRaises(Conflict):
            self.queue.generate_project({"request_id": uid(), "id": archived["id"], "version": archived["version"]})
        duplicate = {"request_id": uid(), "action": "duplicate", "id": archived["id"],
                     "version": archived["version"], "title": "Copy"}
        copied = self.queue.manage_project(duplicate)
        self.assertEqual(self.queue.manage_project(duplicate)["id"], copied["id"])
        self.assertNotEqual(copied["scenes"][0]["id"], archived["scenes"][0]["id"])
        self.assertIsNone(copied["scenes"][0]["job_id"])
        self.assertEqual(copied["target_duration"], 15)
        self.assertEqual((copied["language"], copied["platform"]), ("ro", "reels"))
        with self.assertRaises(ValueError):
            self.queue.manage_project({**duplicate, "request_id": uid(), "action": "delete"})
        deletion = {"request_id": uid(), "action": "delete", "confirm": True,
                    "id": archived["id"], "version": archived["version"]}
        self.assertEqual(self.queue.manage_project(deletion), {"id": archived["id"], "deleted": True})
        self.assertEqual(self.queue.manage_project(deletion)["deleted"], True)
        with self.assertRaises(FileNotFoundError):
            self.queue.project(archived["id"])
        self.assertEqual(self.queue.get_job(ids[0])["state"], "completed")

    def test_pause_cancel_waiting_and_deterministic_storyboard(self):
        self.queue.submit({"request_id": uid(), "prompt": "The water glows."})
        self.assertTrue(self.queue.pause()["paused"])
        self.assertIsNone(self.queue._take())
        self.assertEqual(self.queue.cancel_queued()["cancelled"], 1)
        self.assertEqual(self.queue.cancel_queued()["cancelled"], 0)
        with patch.object(creator_storyboard_cpu, "available", return_value=True), patch.object(
            creator_storyboard_cpu, "propose", return_value=None,
        ):
            request = {"request_id": uid(), "prompt": "A glass lighthouse", "lengths": [49, 49]}
            result = self.queue.plan_storyboard(request)
            self.assertEqual(result["source"], "fallback")
            self.assertEqual(result, self.queue.plan_storyboard({**request, "request_id": uid()}))

    def test_mixed_mp4_captions_and_frame_rate_conversion(self):
        try:
            import av
        except ImportError:
            self.skipTest("PyAV is supplied by the signed creative runtime")
        base = self.queue.base
        clip = Path(__file__).parent.parent / "docs/evidence/phase21/vertical.mp4"
        with wave.open(str(base / "input/dialogue.wav"), "wb") as track:
            track.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            track.writeframes(b"".join(int(600 * math.sin(index / 10)).to_bytes(2, "little", signed=True)
                                       for index in range(24000)))
        options = self.queue._export_options({
            "audio": [{"file": "dialogue.wav", "kind": "narration", "length_ms": 1000, "fade_out_ms": 50}],
            "burn": True, "style": "boxed", "fps": 30, "preset": "vertical", "resolution": 720,
        })
        cue = {"text": "<script>Amber & teal</script>", "start_ms": 200, "end_ms": 1500}
        output = base / "output" / "test.mp4"
        result = creator_media.encode_mp4([(clip, (468, 832), 49, 24)], output, (720, 1280), 30,
                                          lambda: None, edit={**options, "captions": [cue]}, audio_root=base)
        self.assertEqual((result["width"], result["height"], result["frames"]), (720, 1280, 61))
        with av.open(str(output)) as media:
            self.assertEqual([item.codec_context.name for item in media.streams], ["h264", "aac"])
        with output.open("rb") as source:
            seam = creator_media.assess_loop_seam(source)
        self.assertGreaterEqual(seam["mean_rgb_delta"], 0)
        self.assertEqual(seam["visible_cut_likely"], seam["mean_rgb_delta"] > 18)
        loop = base / "output" / "loop.mp4"
        result = creator_media.loop_mp4(lambda: output.open("rb"), loop, 4, result, lambda: None)
        self.assertEqual(result["frames"], 244)
        self.assertTrue(result["exported_audio"])
        self.assertIn("00:00:00,200 --> 00:00:01,500", creator_media.subtitle_text([cue], vtt=False))
        self.assertIn("&lt;script&gt;Amber &amp; teal", creator_media.subtitle_text([cue], vtt=True))

    def test_extensions_are_atomic_idempotent_and_preserve_sources(self):
        source = self.queue.submit({"request_id": uid(), "prompt": "Glide over the lagoon.",
                                    "aspect": "9:16", "length": 81})
        with self.queue.transaction():
            source["output"] = {"last_frame_url": "last-frame", "duration_seconds": 81 / 24}
            self.queue._finish(source, "completed")
        requested = {"request_id": uid(), "source_id": source["id"], "length": 81}
        result = self.queue.extend(requested)
        self.assertEqual(result, self.queue.extend(requested))
        continuation = self.queue._take()
        self.assertEqual(continuation["settings"]["continue_from"], source["id"])
        self.queue.cancel(continuation["id"])
        with self.queue.transaction():
            self.queue._finish(self.queue._get(continuation["id"]), "cancelled")
        self.assertIsNone(self.queue._take())
        self.assertEqual(self.queue.get_job(result["assembly_id"])["state"], "failed")
        self.assertEqual(self.queue.get_job(source["id"])["state"], "completed")

    def test_targeted_extension_uses_only_native_lengths_and_replaces_the_whole_tail(self):
        source = self.queue.submit({"request_id": uid(), "prompt": "Glide.", "aspect": "9:16", "length": 49})
        source = self.queue._take()
        with self.queue.transaction():
            source["output"] = {"last_frame_url": "last-frame", "duration_seconds": 49 / 24}
            self.queue._finish(source, "completed")
        query = {"source_id": source["id"], "length": 49}
        options = self.queue.estimate_extension(query)["sequence_options"]
        self.assertEqual([(o["target_seconds"], o["count"]) for o in options], [(5, 2), (10, 5), (15, 7)])
        for invalid in (True, 16, 0, "5", None):
            with self.assertRaises(ValueError):
                self.queue.extend({**query, "request_id": uid(), "target_seconds": invalid})
        request = {**query, "request_id": uid(), "target_seconds": 10}
        result = self.queue.extend(request)
        self.assertEqual(self.queue.extend(request), result)
        self.assertEqual(len(result["clip_ids"]), 5)
        previous = source["id"]
        for clip in result["clip_ids"]:
            take = self.queue._take()
            self.assertEqual(take["id"], clip)
            self.assertEqual(take["settings"]["continue_from"], previous)
            self.assertEqual(take["settings"]["length"], 49)
            with self.queue.transaction():
                take["output"] = source["output"]
                self.queue._finish(take, "completed")
            previous = clip
        export = self.queue._take()
        self.assertEqual(export["settings"]["clips"], [source["id"], *result["clip_ids"]])
        with self.queue.transaction():
            export["output"] = {"duration_seconds": 12}
            self.queue._finish(export, "completed")
        retry = self.queue.extend({"source_id": export["id"], "request_id": uid(), "replace_last": True,
                                   "length": 49, "target_seconds": 5})
        self.assertEqual(self.queue.get_job(retry["assembly_id"])["settings"]["clips"],
                         [source["id"], *retry["clip_ids"]])
        self.queue.cancel(retry["clip_id"])
        self.assertIsNone(self.queue._take())
        self.assertEqual(self.queue.get_job(export["id"])["state"], "completed")
        self.assertEqual(self.queue.get_job(retry["assembly_id"])["state"], "failed")

    def test_mp4_preserves_exact_duration_for_121_native_frames(self):
        try:
            import av
        except ImportError:
            self.skipTest("PyAV is supplied by the signed creative runtime")
        from fractions import Fraction

        source = self.queue.base / "input" / "duration.mkv"
        size = (96, 64)
        with av.open(str(source), "w", format="matroska") as output:
            video = output.add_stream("ffv1", rate=16)
            video.codec_context.width, video.codec_context.height = size
            video.codec_context.pix_fmt = "yuv420p"
            for index in range(121):
                frame = av.VideoFrame(*size, format="yuv420p")
                for plane in frame.planes:
                    plane.update(bytes([16 + index]) * plane.buffer_size)
                for packet in video.encode(frame):
                    output.mux(packet)
            for packet in video.encode():
                output.mux(packet)
        target = self.queue.base / "output" / "duration.mp4"
        opening = target.parent / "opening.png"
        final = target.parent / "final.png"
        result = creator_media.encode_mp4([(source, size, 121, 16)], target, size, 16, lambda: None,
                                          opening=opening, continuity=final)
        self.assertEqual(result["frames"], 121)
        self.assertNotEqual(opening.read_bytes(), final.read_bytes())
        with av.open(str(target)) as verified:
            stream = verified.streams.video[0]
            self.assertEqual(stream.duration * stream.time_base, Fraction(121, 16))

    def test_extension_assembly_appends_completed_clips(self):
        try:
            import av  # noqa: F401
        except ImportError:
            self.skipTest("PyAV is supplied by the signed creative runtime")
        clip = Path(__file__).parent.parent / "docs/evidence/phase21/vertical.mp4"
        source = self.queue.submit({"request_id": uid(), "prompt": "Glide.", "aspect": "9:16", "length": 49})
        output = {"width": 468, "height": 832, "fps": 24, "frames": 49, "filename": "source.mp4",
                  "last_frame_url": "last-frame", "duration_seconds": 49 / 24}
        shutil.copyfile(clip, self.queue.outputs / output["filename"])
        with self.queue.transaction():
            source["output"] = output
            self.queue._finish(source, "completed")
        result = self.queue.extend({"request_id": uid(), "source_id": source["id"], "length": 49})
        continuation = self.queue._take()
        with self.queue.transaction():
            continuation["output"] = output
            self.queue._finish(continuation, "completed")
        assembly = self.queue._take()
        self.assertEqual(assembly["id"], result["assembly_id"])
        self.queue._process(assembly)
        finished = self.queue.get_job(assembly["id"])
        self.assertEqual(finished["state"], "completed")
        self.assertEqual(finished["output"]["frames"], 98)
        loop = self.queue.ambient_loop({"request_id": uid(), "source_id": assembly["id"], "repeats": 3})
        scheduled_loop = self.queue._take()
        self.assertEqual(scheduled_loop["id"], loop["id"])
        self.queue._process(scheduled_loop)
        finished_loop = self.queue.get_job(loop["id"])
        self.assertEqual(finished_loop["state"], "completed")
        self.assertEqual(finished_loop["output"]["frames"], 294)


class AdvancedWorkflows(unittest.TestCase):
    def test_dataset_formats_deduplication_split_and_validation(self):
        records = [{"instruction": f"Prompt {i}", "output": f"Answer {i}"} for i in range(8)]
        with tempfile.TemporaryDirectory() as root:
            data = Path(root) / "data.jsonl"
            data.write_text("\n".join(map(json.dumps, records + records[:1])) + '\n{"instruction": "broken"}\n')
            train, validation, report = load_dataset(data, validation_percent=25)
            self.assertEqual((len(train), len(validation), report["duplicates"], report["invalid"]), (6, 2, 1, 1))
            self.assertTrue(all(item not in train for item in validation))
            self.assertEqual((train, validation, report), load_dataset(data, validation_percent=25))
            csv = Path(root) / "data.csv"
            csv.write_text('question,answer\n"one, two",three\n')
            rows, _, _ = load_dataset(csv, columns=("question", "answer"))
            self.assertEqual(rows[0][0]["content"], "one, two")
            alias = Path(root) / "symlink.jsonl"
            alias.symlink_to(data)
            with self.assertRaises(OSError):
                load_dataset(alias)

    def test_stream_payload_and_real_terminal_metrics(self):
        model = "qwen2.5:0.5b"
        body = {"model": model, "messages": [{"role": "user", "content": "Hello."}],
                "max_tokens": 64, "temperature": 0.1, "seed": 7}
        payload = application_server._playground_payload(body, {model})
        self.assertEqual(payload["options"]["num_ctx"], 1024)
        for invalid in (
            {**body, "url": "http://localhost:9000"},
            {**body, "messages": [{"role": "assistant", "content": "Invalid"}]},
            {**body, "seed": True}, {**body, "temperature": float("nan")},
        ):
            with self.assertRaises(ValueError):
                application_server._playground_payload(invalid, {model})
        events = io.BytesIO(b'{"message":{"content":"Hello"}}\n'
                            b'{"done":true,"eval_count":2,"prompt_eval_count":17,"eval_duration":200000000}\n')
        delta, done = application_server._playground_events(payload, events, time.monotonic())
        self.assertEqual(delta["text"], "Hello")
        self.assertEqual((done["input_tokens"], done["output_tokens"], done["tokens_per_second"]), (17, 2, 10.0))

    def test_playground_live_http_framing_and_completed_metrics(self):
        release = threading.Event()
        observed = []
        model = "qwen2.5:0.5b"

        class Upstream(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def reply(self, body):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def do_GET(self):
                self.reply({"models": []})

            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                observed.append((self.path, data))
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.end_headers()
                self.wfile.write(b'{"message":{"content":"first"}}\n')
                release.wait(timeout=5)
                self.wfile.write(b'{"done":true,"eval_count":2,"prompt_eval_count":17,"eval_duration":200000000}\n')

        upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        app = application_server.Server(("127.0.0.1", 0), application_server.Handler)
        for server in (upstream, app):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        with patch.dict(os.environ, {"CORESOME_APPLICATION_KIND": "ollama",
                                     "CORESOME_UPSTREAM_PORT": str(upstream.server_port)}), patch.object(
            application_server, "_ollama_models", return_value=[{"id": model, "state": "ready"}],
        ):
            request = urllib.request.Request(
                f"http://127.0.0.1:{app.server_port}/api/chat/stream",
                data=json.dumps({"model": model, "messages": [{"role": "user", "content": "Hello."}]}).encode(),
                headers={"Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(request, timeout=5) as response:
                    self.assertEqual(json.loads(response.readline())["type"], "loading")
                    token = json.loads(response.readline())
                    self.assertEqual((token["type"], token["text"]), ("delta", "first"))
                    release.set()
                    result = json.loads(response.readline())
                    self.assertEqual((result["type"], result["tokens_per_second"]), ("done", 10.0))
            finally:
                release.set()
        self.assertEqual([path for path, _ in observed], ["/api/chat"])
        self.assertTrue(observed[0][1]["stream"])
