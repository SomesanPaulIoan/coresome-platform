#!/usr/bin/env python3
"""Generate pinned shared-cache manifests from reviewed upstream revisions.

Only public, non-gated repositories are accepted. Large LFS artifacts use the
upstream SHA-256 metadata; small configuration/tokenizer files are downloaded
and hashed. The generated manifests are revalidated with the runtime schema.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.model_cache import validate_manifest  # noqa: E402


SPECS: list[dict[str, Any]] = [
    {
        "cache_id": "qwen3-14b-awq",
        "model_id": "Qwen/Qwen3-14B-AWQ",
        "revision": "31c69efc29464b6bb0aee1398b5a7b50a99340c3",
        "spdx": "Apache-2.0",
        "files": [
            "LICENSE",
            "config.json",
            "generation_config.json",
            "merges.txt",
            "model.safetensors.index.json",
            "model-00001-of-00002.safetensors",
            "model-00002-of-00002.safetensors",
            "tokenizer.json",
            "tokenizer_config.json",
            "vocab.json",
        ],
    },
    {
        "cache_id": "qwen3-32b-awq",
        "model_id": "Qwen/Qwen3-32B-AWQ",
        "revision": "0499c3ac83fdef8810b907a23894ba91e95eddd8",
        "spdx": "Apache-2.0",
        "files": [
            "LICENSE",
            "config.json",
            "generation_config.json",
            "merges.txt",
            "model.safetensors.index.json",
            "model-00001-of-00004.safetensors",
            "model-00002-of-00004.safetensors",
            "model-00003-of-00004.safetensors",
            "model-00004-of-00004.safetensors",
            "tokenizer.json",
            "tokenizer_config.json",
            "vocab.json",
        ],
    },
    {
        "cache_id": "qwen2.5-72b-instruct-awq",
        "model_id": "Qwen/Qwen2.5-72B-Instruct-AWQ",
        "revision": "698703eae6604af048a3d2f509995dc302088217",
        "spdx": "LicenseRef-Qwen-2.5",
        "license_note": (
            "Qwen License permits use and redistribution with agreement and "
            "attribution; commercial products above 100 million monthly active "
            "users require a separate license. Coresome includes the upstream "
            "LICENSE in the cache package."
        ),
        "files": [
            "LICENSE",
            "config.json",
            "generation_config.json",
            "merges.txt",
            "model.safetensors.index.json",
            *[f"model-{index:05d}-of-00011.safetensors" for index in range(1, 12)],
            "tokenizer.json",
            "tokenizer_config.json",
            "vocab.json",
        ],
    },
    {
        "cache_id": "qwen3-coder-30b-a3b-fp8",
        "model_id": "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8",
        "revision": "dcaee4d4dfc5ee71ad501f01f530e5652438fde0",
        "spdx": "Apache-2.0",
        "files": [
            "LICENSE",
            "chat_template.jinja",
            "config.json",
            "generation_config.json",
            "merges.txt",
            "model.safetensors.index.json",
            "model-00001-of-00004.safetensors",
            "model-00002-of-00004.safetensors",
            "model-00003-of-00004.safetensors",
            "model-00004-of-00004.safetensors",
            "qwen3coder_tool_parser.py",
            "tokenizer.json",
            "tokenizer_config.json",
            "vocab.json",
        ],
    },
    {
        "cache_id": "qwen3-0.6b",
        "model_id": "Qwen/Qwen3-0.6B",
        "revision": "c1899de289a04d12100db370d81485cdf75e47ca",
        "spdx": "Apache-2.0",
        "files": [
            "LICENSE",
            "config.json",
            "generation_config.json",
            "merges.txt",
            "model.safetensors",
            "tokenizer.json",
            "tokenizer_config.json",
            "vocab.json",
        ],
    },
    {
        "cache_id": "flux2-klein-4b-fp8",
        "model_id": "black-forest-labs/FLUX.2-klein-4b-fp8",
        "revision": "5b4408e59397a4a37ccb46afe426d8ed86379441",
        "spdx": "Apache-2.0",
        "license_source": "https://huggingface.co/black-forest-labs/FLUX.2-klein-4b-fp8",
        "files": [
            {
                "path": "diffusion_models/flux-2-klein-4b-fp8.safetensors",
                "remote": "flux-2-klein-4b-fp8.safetensors",
            },
            {
                "path": "text_encoders/qwen_3_4b.safetensors",
                "remote": "split_files/text_encoders/qwen_3_4b.safetensors",
                "repository": "Comfy-Org/Flux-2-Klein-4B",
                "revision": "5b3abca5c0dc1ecd4eaf3340868d09063fc1c965",
            },
            {
                "path": "vae/flux2-vae.safetensors",
                "remote": "split_files/vae/flux2-vae.safetensors",
                "repository": "Comfy-Org/Flux-2-Klein-4B",
                "revision": "5b3abca5c0dc1ecd4eaf3340868d09063fc1c965",
            },
        ],
    },
    {
        "cache_id": "wan2.2-ti2v-5b",
        "model_id": "Comfy-Org/Wan_2.2_ComfyUI_Repackaged",
        "revision": "5df3a4a3ed0628002308022198249dbbbd045d09",
        "spdx": "Apache-2.0",
        "files": [
            {
                "path": "diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
                "remote": "split_files/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors",
            },
            {
                "path": "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
                "remote": "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
            },
            {
                "path": "vae/wan2.2_vae.safetensors",
                "remote": "split_files/vae/wan2.2_vae.safetensors",
            },
        ],
    },
    {
        "cache_id": "faster-whisper-large-v3",
        "model_id": "Systran/faster-whisper-large-v3",
        "revision": "edaa852ec7e145841d8ffdb056a99866b5f0a478",
        "spdx": "MIT",
        "license_source": "https://huggingface.co/Systran/faster-whisper-large-v3",
        "files": [
            "config.json",
            "model.bin",
            "preprocessor_config.json",
            "tokenizer.json",
            "vocabulary.json",
        ],
    },
]


def fetch_tree(repository: str, revision: str) -> dict[str, dict[str, Any]]:
    url = (
        f"https://huggingface.co/api/models/{repository}/revision/{revision}"
        "?blobs=true"
    )
    request = urllib.request.Request(
        url, headers={"User-Agent": "CoresomeModelCache/1.0"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        items = json.load(response)
    return {
        str(item["rfilename"]): {
            "size": item.get("size") or (item.get("lfs") or {}).get("size"),
            "lfs": {
                "oid": (item.get("lfs") or {}).get("sha256")
            }
            if item.get("lfs")
            else None,
        }
        for item in items.get("siblings") or []
    }


def small_file_sha(repository: str, revision: str, remote: str) -> tuple[int, str]:
    url = (
        f"https://huggingface.co/{repository}/resolve/{revision}/"
        + urllib.parse.quote(remote, safe="/")
    )
    request = urllib.request.Request(
        url, headers={"User-Agent": "CoresomeModelCache/1.0"}
    )
    digest = hashlib.sha256()
    length = 0
    with urllib.request.urlopen(request, timeout=180) as response:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            length += len(chunk)
            if length > 64 * 1024 * 1024:
                raise RuntimeError(f"refusing to download unexpected large non-LFS file: {remote}")
            digest.update(chunk)
    return length, digest.hexdigest()


def build_manifest(spec: dict[str, Any], trees: dict[tuple[str, str], dict[str, dict[str, Any]]]) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    for entry in spec["files"]:
        if isinstance(entry, str):
            item_spec = {"path": entry, "remote": entry}
        else:
            item_spec = dict(entry)
        repository = str(item_spec.get("repository") or spec["model_id"])
        revision = str(item_spec.get("revision") or spec["revision"])
        remote = str(item_spec["remote"])
        upstream = trees[(repository, revision)].get(remote)
        if upstream is None:
            raise RuntimeError(f"missing upstream file {repository}@{revision}:{remote}")
        size = int(upstream.get("size") or 0)
        lfs = upstream.get("lfs") or {}
        if lfs.get("oid"):
            sha = str(lfs["oid"])
        elif size <= 64 * 1024 * 1024:
            size, sha = small_file_sha(repository, revision, remote)
        else:
            raise RuntimeError(f"large upstream file has no LFS checksum: {remote}")
        item: dict[str, Any] = {
            "path": str(item_spec["path"]),
            "remote": remote,
            "size_bytes": size,
            "sha256": sha,
        }
        if item_spec.get("repository"):
            item["repository"] = repository
        if item_spec.get("revision"):
            item["revision"] = revision
        files.append(item)
    total = sum(int(item["size_bytes"]) for item in files)
    manifest = {
        "schema_version": 1,
        "cache_id": spec["cache_id"],
        "model_id": spec["model_id"],
        "visibility": "public",
        "requires_token": False,
        "revision": spec["revision"],
        "license": {
            "spdx": spec["spdx"],
            "redistribution_allowed": True,
            "reviewed_by": "Coresome platform engineering",
            "source": spec.get(
                "license_source", f"https://huggingface.co/{spec['model_id']}"
            ),
            **({"note": spec["license_note"]} if spec.get("license_note") else {}),
        },
        "manifest_budget_gib": 80,
        "total_bytes": total,
        "files": files,
    }
    validate_manifest(manifest, budget_bytes=80 * 1024**3)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=ROOT / "models" / "cache")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    pairs: set[tuple[str, str]] = set()
    for spec in SPECS:
        for entry in spec["files"]:
            if isinstance(entry, dict):
                pairs.add(
                    (
                        str(entry.get("repository") or spec["model_id"]),
                        str(entry.get("revision") or spec["revision"]),
                    )
                )
            else:
                pairs.add((str(spec["model_id"]), str(spec["revision"])))
    trees = {
        (repository, revision): fetch_tree(repository, revision)
        for repository, revision in sorted(pairs)
    }
    for spec in SPECS:
        manifest = build_manifest(spec, trees)
        path = args.output_dir / f"{spec['cache_id']}.json"
        path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(
            f"{spec['cache_id']} {manifest['total_bytes']} bytes "
            f"files={len(manifest['files'])} revision={spec['revision']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
