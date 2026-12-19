from __future__ import annotations

import argparse
import ast
import unittest

from tools.phase3d_model_qualification import (
    audio_script,
    finetune_script,
    ollama_script,
    vllm_script,
)


def vllm_args(**overrides: object) -> argparse.Namespace:
    values = {
        "gpu_count": 2,
        "cache_id": "qwen3-14b-awq",
        "served_model_name": "vllm-qwen3-14b-awq",
        "parallelism": "tensor_parallel",
        "parallel_size": 2,
        "data_parallel_replicas": 1,
        "cpu_offload_gb": 0.0,
        "cpu_threads": 8,
        "precision": "float16",
        "max_model_len": 4096,
        "gpu_memory_utilization": 0.86,
        "max_num_seqs": 8,
        "enforce_eager": False,
        "enable_thinking": False,
        "model_id": "vllm-qwen3-14b-awq",
        "server_ready_timeout": 900,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


class Phase3DQualificationScriptTests(unittest.TestCase):
    def test_vllm_generated_script_is_python_and_contains_pinned_manifest(self) -> None:
        source = vllm_script(vllm_args())
        ast.parse(source)
        self.assertIn("'enforce_eager': False", source)
        self.assertIn("'enable_thinking': False", source)
        self.assertIn(
            "31c69efc29464b6bb0aee1398b5a7b50a99340c3", source
        )
        self.assertIn("model_manifest_files_verified", source)
        self.assertIn("tested_context_tokens", source)
        self.assertIn("prompt_token_count", source)

    def test_vllm_script_requires_every_allocated_gpu(self) -> None:
        source = vllm_script(vllm_args())
        self.assertIn("parallel_size must equal gpu_count", source)
        self.assertIn("single-GPU serving requires exactly one device", source)

    def test_vllm_script_supports_sharded_replicas_and_cpu_offload(self) -> None:
        source = vllm_script(
            vllm_args(
                gpu_count=4,
                cache_id="qwen2.5-72b-instruct-awq",
                parallelism="tensor_data_parallel",
                parallel_size=2,
                data_parallel_replicas=2,
                cpu_offload_gb=4.0,
            )
        )
        ast.parse(source)
        self.assertIn('"--tensor-parallel-size", str(parallel_size)', source)
        self.assertIn('"--data-parallel-size-local", str(data_parallel_replicas)', source)
        self.assertIn('"--cpu-offload-gb", str(CONFIG["cpu_offload_gb"])', source)
        self.assertIn("tensor_size * replicas = gpu_count", source)

    def test_audio_script_streams_a_compressed_fixture_safely(self) -> None:
        source = audio_script()
        ast.parse(source)
        self.assertLess(len(source), 900_000)
        self.assertIn("zlib.decompress(base64.b64decode", source)
        self.assertIn('transcribe(romanian.name, "ro")', source)
        self.assertIn('transcribe(english.name, "auto")', source)
        self.assertIn(
            "edaa852ec7e145841d8ffdb056a99866b5f0a478", source
        )
        self.assertIn("model_manifest_files_verified", source)

    def test_finetune_script_uses_valid_python_boolean_literals(self) -> None:
        source = finetune_script(argparse.Namespace(precision="qlora"))
        ast.parse(source)
        self.assertIn("mode = 'qlora'", source)

    def test_jupyter_finetune_script_executes_the_pinned_notebook(self) -> None:
        source = finetune_script(
            argparse.Namespace(precision="lora", template_id="jupyterlab")
        )
        ast.parse(source)
        self.assertIn("run_notebook = True", source)
        self.assertIn('"jupyter", "nbconvert", "--to", "notebook", "--execute"', source)
        self.assertIn("executed fine-tuning notebook did not report both training runs", source)
        self.assertIn("notebook_execution", source)

    def test_ollama_script_verifies_shared_readonly_cache(self) -> None:
        source = ollama_script(
            argparse.Namespace(
                cache_id="ollama-qwen3-8b",
                model_id="qwen3:8b",
                served_model_name="qwen3:8b",
                max_model_len=4096,
            )
        )
        ast.parse(source)
        self.assertIn("/run/coresome/ollama-models", source)
        self.assertIn("shared_checkpoint_readonly", source)
        self.assertIn(
            "500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41",
            source,
        )
        self.assertIn('num_ctx=int(CONFIG["max_model_len"])', source)


if __name__ == "__main__":
    unittest.main()
