from __future__ import annotations

import tempfile
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from coresome import application_bridge, application_server
from coresome import runtime_supervisor
from coresome.workloads import ENTRYPOINT, InstancesManager


class ApplicationServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name) / "ComfyUI"
        (root / "input").mkdir(parents=True)
        (root / "output").mkdir(parents=True)
        self.base_patch = mock.patch.object(application_server, "COMFY_BASE", root)
        self.base_patch.start()
        self.root = root

    def tearDown(self) -> None:
        self.base_patch.stop()
        self.temporary.cleanup()

    def test_model_manifests_are_pinned_and_licensed(self) -> None:
        for model_id, manifest in application_server.COMFY_MODELS.items():
            self.assertTrue(manifest["license"])
            self.assertIn(manifest["profile"], {"image", "video"})
            self.assertGreater(manifest["required_vram_gb"], 0)
            for item in manifest["files"]:
                self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")
                self.assertRegex(item["revision"], r"^[0-9a-f]{40}$")
                self.assertGreater(item["size"], 0)
        qwen = application_server.OLLAMA_MODELS["qwen2.5:0.5b"]
        self.assertEqual(qwen["license"], "Apache-2.0")

    def test_qualified_image_workflows_use_comfyui_api_nodes(self) -> None:
        with mock.patch.object(
            application_server,
            "_comfy_model_state",
            return_value={"state": "ready"},
        ):
            model_id, graph = application_server._comfy_workflow(
                {
                    "model_id": "sd15",
                    "workflow": "text_to_image",
                    "prompt": "a blue geometric data center",
                    "width": 512,
                    "height": 512,
                    "steps": 20,
                }
            )
            self.assertEqual(model_id, "sd15")
            self.assertEqual(graph["4"]["class_type"], "CheckpointLoaderSimple")
            self.assertEqual(graph["3"]["class_type"], "KSampler")
            self.assertEqual(graph["9"]["class_type"], "SaveImage")
            with self.assertRaises(ValueError):
                application_server._comfy_workflow(
                    {
                        "model_id": "sd15",
                        "workflow": "text_to_image",
                        "prompt": "bad size",
                        "width": 513,
                        "height": 512,
                    }
                )

    def test_image_to_image_and_upscale_require_safe_owned_input(self) -> None:
        image = self.root / "input" / "upload-test.png"
        image.write_bytes(b"test")
        with mock.patch.object(
            application_server,
            "_comfy_model_state",
            return_value={"state": "ready"},
        ):
            _, edit = application_server._comfy_workflow(
                {
                    "model_id": "sd15",
                    "workflow": "image_to_image",
                    "prompt": "make it blue",
                    "image_name": "upload-test.png",
                    "denoise": 0.6,
                }
            )
            self.assertEqual(edit["10"]["class_type"], "LoadImage")
            self.assertEqual(edit["12"]["class_type"], "ImageScale")
            self.assertEqual(edit["12"]["inputs"]["width"], 512)
            self.assertEqual(edit["11"]["class_type"], "VAEEncode")
            _, upscale = application_server._comfy_workflow(
                {
                    "model_id": "sd15",
                    "workflow": "upscale",
                    "image_name": "upload-test.png",
                    "scale_by": 2,
                }
            )
            self.assertEqual(upscale["11"]["class_type"], "ImageScaleBy")
            with self.assertRaises(ValueError):
                application_server._comfy_workflow(
                    {
                        "model_id": "sd15",
                        "workflow": "upscale",
                        "image_name": "../secret.png",
                    }
                )

    def test_wan_video_workflow_is_bounded_and_native(self) -> None:
        with mock.patch.object(
            application_server,
            "_comfy_model_state",
            return_value={"state": "ready"},
        ):
            model_id, graph = application_server._comfy_workflow(
                {
                    "model_id": "wan21-t2v-1.3b",
                    "workflow": "text_to_video",
                    "prompt": "a fox running through snow",
                    "width": 480,
                    "height": 320,
                    "length": 17,
                }
            )
            self.assertEqual(model_id, "wan21-t2v-1.3b")
            self.assertEqual(graph["37"]["class_type"], "UNETLoader")
            self.assertEqual(graph["47"]["class_type"], "SaveWEBM")
            self.assertEqual(graph["40"]["inputs"]["length"], 17)
            with self.assertRaises(ValueError):
                application_server._comfy_workflow(
                    {
                        "model_id": "wan21-t2v-1.3b",
                        "workflow": "text_to_video",
                        "prompt": "too long",
                        "width": 480,
                        "height": 320,
                        "length": 999,
                    }
                )

    def test_flux2_klein_generation_and_edit_graphs(self) -> None:
        image = self.root / "input" / "flux-source.png"
        image.write_bytes(b"test")
        with mock.patch.object(
            application_server,
            "_comfy_model_state",
            return_value={"state": "ready"},
        ), mock.patch.object(
            application_server, "_comfy_shared_files", return_value=[]
        ):
            _, generated = application_server._comfy_workflow(
                {
                    "model_id": "flux2-klein-4b",
                    "workflow": "text_to_image",
                    "prompt": "an alpine observatory at sunrise",
                    "width": 1024,
                    "height": 1024,
                    "steps": 4,
                }
            )
            self.assertEqual(generated["70"]["class_type"], "UNETLoader")
            self.assertEqual(generated["71"]["inputs"]["type"], "flux2")
            self.assertEqual(generated["62"]["inputs"]["steps"], 4)
            self.assertEqual(generated["63"]["inputs"]["cfg"], 1.0)
            _, edited = application_server._comfy_workflow(
                {
                    "model_id": "flux2-klein-4b",
                    "workflow": "image_to_image",
                    "prompt": "make the building blue",
                    "image_name": "flux-source.png",
                    "width": 1024,
                    "height": 1024,
                    "steps": 4,
                }
            )
            self.assertEqual(edited["122"]["class_type"], "VAEEncode")
            self.assertEqual(edited["123"]["class_type"], "ReferenceLatent")
            self.assertEqual(edited["63"]["inputs"]["positive"], ["123", 0])

    def test_wan22_text_and_image_to_video_graphs(self) -> None:
        image = self.root / "input" / "wan-source.png"
        image.write_bytes(b"test")
        with mock.patch.object(
            application_server,
            "_comfy_model_state",
            return_value={"state": "ready"},
        ):
            _, text_graph = application_server._comfy_workflow(
                {
                    "model_id": "wan22-ti2v-5b",
                    "workflow": "text_to_video",
                    "prompt": "a tram crossing a rainy city",
                    "width": 832,
                    "height": 480,
                    "length": 49,
                }
            )
            self.assertEqual(
                text_graph["40"]["class_type"], "Wan22ImageToVideoLatent"
            )
            self.assertEqual(text_graph["40"]["inputs"]["length"], 49)
            self.assertEqual(text_graph["47"]["inputs"]["fps"], 24)
            _, image_graph = application_server._comfy_workflow(
                {
                    "model_id": "wan22-ti2v-5b",
                    "workflow": "image_to_video",
                    "prompt": "let the camera orbit slowly",
                    "image_name": "wan-source.png",
                    "width": 832,
                    "height": 480,
                    "length": 49,
                }
            )
            self.assertEqual(image_graph["56"]["class_type"], "LoadImage")
            self.assertEqual(image_graph["40"]["inputs"]["start_image"], ["56", 0])

    def test_flux2_multi_file_shared_package_uses_read_only_links(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cache_root = Path(temporary) / "models"
            revision = cache_root / "flux2-klein-4b-fp8"
            for relative in (
                "diffusion_models/flux-2-klein-4b-fp8.safetensors",
                "text_encoders/qwen_3_4b.safetensors",
                "vae/flux2-vae.safetensors",
            ):
                path = revision / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"pinned")
            with mock.patch.object(
                application_server, "MODEL_CACHE_ROOT", cache_root
            ):
                state = application_server._comfy_model_state("flux2-klein-4b")
            self.assertEqual(state["state"], "ready")
            self.assertEqual(state["source"], "shared-cache")
            for item in application_server.COMFY_MODELS["flux2-klein-4b"][
                "shared_cache_files"
            ]:
                target = self.root / item["destination"]
                self.assertTrue(target.is_symlink())
                self.assertEqual(
                    target.resolve(),
                    (revision / item["cache_file"]).resolve(),
                )

    def test_audio_meta_requires_the_verified_shared_model(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cache_root = Path(temporary) / "models"
            cache = cache_root / "faster-whisper-large-v3"
            cache.mkdir(parents=True)
            for name in (
                "config.json",
                "model.bin",
                "preprocessor_config.json",
                "tokenizer.json",
                "vocabulary.json",
            ):
                (cache / name).write_bytes(b"pinned")
            with mock.patch.dict(
                "os.environ", {"CORESOME_APPLICATION_KIND": "audio"}, clear=False
            ), mock.patch.object(
                application_server, "MODEL_CACHE_ROOT", cache_root
            ), mock.patch.object(
                application_server,
                "AUDIO_INPUT",
                Path(temporary) / "audio" / "input",
            ), mock.patch.object(
                application_server.shutil,
                "disk_usage",
                return_value=mock.Mock(total=100, used=10, free=90),
            ):
                meta = application_server._meta()
                self.assertTrue(meta["upstream_healthy"])
                self.assertEqual(meta["kind"], "audio")
                self.assertEqual(meta["workflows"], ["transcribe"])
                self.assertEqual(meta["models"][0]["state"], "ready")
                audio_dir = Path(temporary) / "audio" / "input"
                audio_dir.mkdir(parents=True, exist_ok=True)
                audio = audio_dir / "sample.wav"
                audio.write_bytes(b"RIFF")
                self.assertEqual(
                    application_server._safe_audio_input("sample.wav"),
                    audio.resolve(),
                )
                with self.assertRaises(ValueError):
                    application_server._safe_audio_input("../sample.wav")

    def test_audio_runtime_has_no_upstream_but_starts_the_bridge(self) -> None:
        with mock.patch.object(Path, "is_file", return_value=True):
            self.assertEqual(
                runtime_supervisor._application_server_command("audio")[-3:],
                ["/usr/bin/python3", "-I", "/run/coresome/application_server.py"],
            )
        self.assertIsNone(runtime_supervisor._application_command("audio"))

    def test_output_paths_cannot_escape_output_directory(self) -> None:
        output = self.root / "output" / "ok.png"
        output.write_bytes(b"png")
        self.assertEqual(
            application_server._safe_output_path("ok.png", ""), output
        )
        outside = self.root / "secret.png"
        outside.write_bytes(b"secret")
        with self.assertRaises(ValueError):
            application_server._safe_output_path("secret.png", "..")
        with self.assertRaises(ValueError):
            application_server._safe_output_path("../secret.png", "")

    def test_comfy_profiles_limit_models_and_workflows(self) -> None:
        with mock.patch.dict(
            "os.environ", {"CORESOME_COMFY_PROFILE": "video"}, clear=False
        ):
            self.assertEqual(
                application_server._comfy_model_ids(),
                ["wan21-t2v-1.3b", "wan22-ti2v-5b"],
            )
            with self.assertRaisesRegex(ValueError, "not available"):
                application_server._comfy_workflow(
                    {
                        "model_id": "sd15",
                        "workflow": "text_to_image",
                        "prompt": "blocked",
                    }
                )
        with mock.patch.dict(
            "os.environ", {"CORESOME_COMFY_PROFILE": "image"}, clear=False
        ):
            self.assertEqual(
                application_server._comfy_model_ids(),
                ["sd15", "sdxl-base-1.0", "flux2-klein-4b"],
            )

    def test_profile_metadata_exposes_only_qualified_workflows(self) -> None:
        with mock.patch.dict(
            "os.environ",
            {
                "CORESOME_APPLICATION_KIND": "comfyui",
                "CORESOME_COMFY_PROFILE": "video",
            },
            clear=False,
        ), mock.patch.object(
            application_server, "_healthy", return_value=True
        ), mock.patch.object(
            application_server.shutil,
            "disk_usage",
            return_value=mock.Mock(total=100, used=10, free=90),
        ):
            meta = application_server._meta()
        self.assertEqual(meta["profile"], "video")
        self.assertEqual(
            [item["id"] for item in meta["models"]],
            ["wan21-t2v-1.3b", "wan22-ti2v-5b"],
        )
        self.assertEqual(meta["workflows"], ["image_to_video", "text_to_video"])

    def test_upscale_does_not_require_a_diffusion_model_download(self) -> None:
        (self.root / "input" / "source.png").write_bytes(b"png")
        with mock.patch.object(
            application_server,
            "_comfy_model_state",
            return_value={"state": "not_downloaded"},
        ):
            model_id, graph = application_server._comfy_workflow(
                {
                    "model_id": "sd15",
                    "workflow": "upscale",
                    "image_name": "source.png",
                }
            )
        self.assertEqual(model_id, "sd15")
        self.assertEqual(graph["11"]["class_type"], "ImageScaleBy")

    def test_sdxl_uses_pre_downloaded_shared_weights_without_copying(self) -> None:
        self.assertEqual(
            application_server.COMFY_MODELS["sdxl-base-1.0"]["files"][0][
                "sha256"
            ],
            "31e35c80fc4829d14f90153f4c74cd59c90b779f6afe05a74cd6120b893f7e5b",
        )
        with tempfile.TemporaryDirectory() as temporary:
            cache_root = Path(temporary) / "models"
            revision = cache_root / "sdxl-base-1.0"
            revision.mkdir(parents=True)
            shared = revision / "sd_xl_base_1.0.safetensors"
            shared.write_bytes(b"pinned shared checkpoint placeholder")
            with mock.patch.object(
                application_server, "MODEL_CACHE_ROOT", cache_root
            ):
                state = application_server._comfy_model_state("sdxl-base-1.0")
                self.assertEqual(state["state"], "ready")
                self.assertEqual(state["readiness"], "pre_downloaded")
                model_id, graph = application_server._comfy_workflow(
                    {
                        "model_id": "sdxl-base-1.0",
                        "workflow": "text_to_image",
                        "prompt": "alpine lake at sunrise",
                        "width": 1024,
                        "height": 1024,
                        "steps": 20,
                    }
                )
            self.assertEqual(model_id, "sdxl-base-1.0")
            self.assertEqual(
                graph["4"]["inputs"]["ckpt_name"],
                "sd_xl_base_1.0.safetensors",
            )
            visible = (
                self.root
                / "models"
                / "checkpoints"
                / "sd_xl_base_1.0.safetensors"
            )
            self.assertTrue(visible.is_symlink())
            self.assertEqual(visible.resolve(), shared.resolve())
            self.assertFalse(visible.is_file() and not visible.is_symlink())

    def test_ollama_guided_catalog_only_exposes_approved_models(self) -> None:
        with mock.patch.object(
            application_server,
            "_upstream_json",
            return_value=(
                200,
                {
                    "models": [
                        {"name": "qwen2.5:0.5b", "size": 397000000},
                        {"name": "unreviewed:70b", "size": 40000000000},
                    ]
                },
            ),
        ):
            models = application_server._ollama_models()
        self.assertEqual(
            [item["id"] for item in models],
            [
                "qwen2.5:0.5b",
                "qwen3:8b",
                "qwen2.5-coder:7b",
                "deepseek-r1:7b",
                "mistral:7b",
            ],
        )
        self.assertEqual(models[0]["state"], "ready")

    def test_ollama_chat_disables_hidden_thinking_by_default(self) -> None:
        payload = application_server._ollama_chat_payload(
            "qwen3:8b",
            "Give one concise answer.",
            max_tokens=999,
            context_length=4096,
        )
        self.assertFalse(payload["think"])
        self.assertEqual(payload["messages"], [{"role": "user", "content": "Give one concise answer."}])
        self.assertEqual(payload["options"]["num_predict"], 512)
        self.assertEqual(payload["options"]["num_ctx"], 4096)
        enabled = application_server._ollama_chat_payload(
            "deepseek-r1:7b",
            "Think briefly.",
            max_tokens=128,
            context_length=2048,
            allow_thinking=True,
        )
        self.assertTrue(enabled["think"])
        deepseek_full = application_server._ollama_chat_payload(
            "deepseek-r1:7b",
            "Give a concise answer.",
            max_tokens=2048,
            context_length=4096,
        )
        self.assertEqual(deepseek_full["options"]["num_predict"], 2048)
        nonthinking = application_server._ollama_chat_payload(
            "mistral:7b",
            "Hello",
            max_tokens=128,
            context_length=2048,
        )
        self.assertNotIn("think", nonthinking)

    def test_input_name_rejects_path_components_even_when_file_exists(self) -> None:
        (self.root / "input" / "owned.png").write_bytes(b"png")
        self.assertEqual(
            application_server._safe_input_name("owned.png"), "owned.png"
        )
        with self.assertRaisesRegex(ValueError, "invalid"):
            application_server._safe_input_name("../input/owned.png")


class ApplicationBridgeSecurityTests(unittest.TestCase):
    def test_entrypoint_is_valid_shell_and_creates_application_directories(self) -> None:
        result = subprocess.run(
            ["/bin/sh", "-n"], input=ENTRYPOINT, text=True, capture_output=True
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("/workspace/ComfyUI/output", ENTRYPOINT)
        self.assertIn("/workspace/ollama/models", ENTRYPOINT)
        self.assertIn("/workspace/ollama/home", ENTRYPOINT)

    def test_bridge_strips_privileged_cookies_and_forces_loopback_origin(self) -> None:
        raw = (
            b"GET /api/meta HTTP/1.1\r\n"
            b"Host: public.example\r\n"
            b"Cookie: coresome_session=secret; coresome_csrf=secret; app=ok\r\n"
            b"Origin: https://public.example\r\n"
            b"Authorization: Bearer secret\r\n"
            b"Range: bytes=0-10\r\n\r\n"
        )
        prepared = application_bridge._prepare_headers(raw)
        self.assertNotIn(b"coresome_session", prepared)
        self.assertNotIn(b"Authorization:", prepared)
        self.assertIn(b"Host: 127.0.0.1:8899", prepared)
        self.assertIn(b"Origin: http://127.0.0.1:8899", prepared)
        self.assertIn(b"Cookie: app=ok", prepared)
        self.assertIn(b"Range: bytes=0-10", prepared)

    def test_runtime_supervisor_accepts_only_known_application_kinds(self) -> None:
        with mock.patch.dict(
            "os.environ", {"CORESOME_APPLICATION_KIND": "comfyui"}, clear=False
        ):
            self.assertEqual(runtime_supervisor._application_kind(), "comfyui")
        with mock.patch.dict(
            "os.environ", {"CORESOME_APPLICATION_KIND": "untrusted"}, clear=False
        ):
            self.assertEqual(runtime_supervisor._application_kind(), "")

    def test_comfy_command_disables_unreviewed_plugins_and_external_nodes(self) -> None:
        with mock.patch.object(runtime_supervisor.Path, "is_file", return_value=True):
            command = runtime_supervisor._application_command("comfyui")
        self.assertIsNotNone(command)
        self.assertIn("--disable-all-custom-nodes", command)
        self.assertIn("--disable-partner-nodes", command)
        self.assertIn("--disable-api-nodes", command)
        self.assertIn("--disable-auto-launch", command)

    def test_workload_environment_pins_comfy_profile_separately(self) -> None:
        image = {
            "template_qualification": {"template_id": "comfyui-image"}
        }
        video = {
            "template_qualification": {"template_id": "comfyui-video"}
        }
        self.assertEqual(InstancesManager._application_kind(image), "comfyui")
        self.assertEqual(InstancesManager._application_profile(image), "image")
        self.assertEqual(InstancesManager._application_profile(video), "video")
        manager = object.__new__(InstancesManager)
        environment = manager._container_environment(
            {},
            "instance-1",
            application_kind="comfyui",
            application_profile="video",
        )
        self.assertEqual(environment["CORESOME_COMFY_PROFILE"], "video")
        self.assertEqual(environment["CORESOME_UPSTREAM_PORT"], "8188")

    def test_default_thread_limits_protect_multi_gpu_pid_budget(self) -> None:
        manager = object.__new__(InstancesManager)
        default = manager._container_environment({}, "instance-1")
        self.assertEqual(default["OMP_NUM_THREADS"], "8")
        self.assertEqual(default["MKL_NUM_THREADS"], "8")
        overridden = manager._container_environment(
            {"OMP_NUM_THREADS": "16"}, "instance-1"
        )
        self.assertEqual(overridden["OMP_NUM_THREADS"], "16")


if __name__ == "__main__":
    unittest.main()
