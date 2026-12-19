#!/usr/bin/env python3
"""Generate reviewed, content-addressed Ollama shared-cache manifests."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from coresome.model_cache import validate_manifest  # noqa: E402


REGISTRY = "https://registry.ollama.ai"
REVIEWED = (
    {
        "library": "qwen2.5",
        "tag": "0.5b",
        "cache_id": "ollama-qwen2.5-0.5b",
        "family": "Qwen",
        "version": "2.5 0.5B",
        "workload": "conversation",
        "spdx": "Apache-2.0",
        "license_blob": "832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e",
        "license_marker": "Apache License",
    },
    {
        "library": "qwen3",
        "tag": "8b",
        "cache_id": "ollama-qwen3-8b",
        "family": "Qwen",
        "version": "3 8B",
        "workload": "multilingual-reasoning",
        "spdx": "Apache-2.0",
        "license_blob": "d18a5cc71b84bc4af394a31116bd3932b42241de70c77d2b76d69a314ec8aa12",
        "license_marker": "Apache License",
    },
    {
        "library": "qwen2.5-coder",
        "tag": "7b",
        "cache_id": "ollama-qwen2.5-coder-7b",
        "family": "Qwen Coder",
        "version": "2.5 7B",
        "workload": "coding",
        "spdx": "Apache-2.0",
        "license_blob": "832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e",
        "license_marker": "Apache License",
    },
    {
        "library": "deepseek-r1",
        "tag": "7b",
        "cache_id": "ollama-deepseek-r1-7b",
        "family": "DeepSeek R1 Distill",
        "version": "7B",
        "workload": "reasoning",
        "spdx": "MIT",
        "license_blob": "6e4c38e1172f42fdbff13edf9a7a017679fb82b0fde415a3e8b3c31c6ed4a4e4",
        "license_marker": "MIT License",
    },
    {
        "library": "mistral",
        "tag": "7b",
        "cache_id": "ollama-mistral-7b",
        "family": "Mistral",
        "version": "7B",
        "workload": "general-language",
        "spdx": "Apache-2.0",
        "license_blob": "43070e2d4e532684de521b885f385d0841030efa2b1a20bafb76133a5e1379c1",
        "license_marker": "Apache License",
    },
)


def fetch_bytes(url: str, *, maximum: int = 32 * 1024 * 1024) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.docker.distribution.manifest.v2+json",
            "User-Agent": "CoresomeModelCache/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = response.read(maximum + 1)
    if len(payload) > maximum:
        raise RuntimeError("upstream response exceeded the bounded size")
    return payload


def registry_manifest_name(review: dict[str, str]) -> str:
    return f"{review['library']}:{review['tag']}"


def build_manifest(review: dict[str, str]) -> dict[str, Any]:
    library = review["library"]
    tag = review["tag"]
    url = f"{REGISTRY}/v2/library/{library}/manifests/{tag}"
    raw_manifest = fetch_bytes(url)
    manifest_digest = hashlib.sha256(raw_manifest).hexdigest()
    registry_manifest = json.loads(raw_manifest.decode("utf-8"))
    if registry_manifest.get("schemaVersion") != 2:
        raise RuntimeError(f"unsupported registry manifest for {library}:{tag}")
    layers = registry_manifest.get("layers") or []
    if not isinstance(layers, list) or not layers:
        raise RuntimeError(f"empty registry manifest for {library}:{tag}")
    license_layers = [
        str(item.get("digest") or "")
        for item in layers
        if item.get("mediaType") == "application/vnd.ollama.image.license"
    ]
    expected_license = f"sha256:{review['license_blob']}"
    if license_layers != [expected_license]:
        raise RuntimeError(
            f"license blob changed for {library}:{tag}: {license_layers}"
        )
    license_payload = fetch_bytes(
        f"{REGISTRY}/v2/library/{library}/blobs/{expected_license}",
        maximum=2 * 1024 * 1024,
    )
    if hashlib.sha256(license_payload).hexdigest() != review["license_blob"]:
        raise RuntimeError(f"license checksum mismatch for {library}:{tag}")
    if review["license_marker"].encode("utf-8") not in license_payload:
        raise RuntimeError(f"reviewed license marker missing for {library}:{tag}")

    files: list[dict[str, Any]] = []
    seen: set[str] = set()
    blobs = [registry_manifest["config"], *layers]
    for blob in blobs:
        digest_value = str(blob.get("digest") or "")
        if not digest_value.startswith("sha256:"):
            raise RuntimeError("OCI blob digest is invalid")
        digest_hex = digest_value.removeprefix("sha256:")
        path = f"blobs/sha256-{digest_hex}"
        if path in seen:
            continue
        seen.add(path)
        files.append(
            {
                "path": path,
                "size_bytes": int(blob["size"]),
                "sha256": digest_hex,
                "source_url": (
                    f"{REGISTRY}/v2/library/{library}/blobs/{digest_value}"
                ),
            }
        )

    manifest_blob_path = f"blobs/sha256-{manifest_digest}"
    if manifest_blob_path not in seen:
        registry_text = raw_manifest.decode("utf-8")
        files.append(
            {
                "path": manifest_blob_path,
                "size_bytes": len(raw_manifest),
                "sha256": manifest_digest,
                "content": registry_text,
            }
        )
        seen.add(manifest_blob_path)

    local_manifest = dict(registry_manifest)
    local_manifest["layers"] = [
        *layers,
        {
            "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
            "digest": f"sha256:{manifest_digest}",
            "size": len(raw_manifest),
        },
    ]
    local_text = json.dumps(local_manifest, separators=(",", ":"))
    local_bytes = local_text.encode("utf-8")
    local_path = (
        f"manifests/registry.ollama.ai/library/{library}/{tag}"
    )
    files.append(
        {
            "path": local_path,
            "size_bytes": len(local_bytes),
            "sha256": hashlib.sha256(local_bytes).hexdigest(),
            "content": local_text,
        }
    )

    cache_manifest: dict[str, Any] = {
        "schema_version": 1,
        "cache_id": review["cache_id"],
        "model_id": f"library/{library}",
        "display_name": f"{library}:{tag}",
        "visibility": "public",
        "requires_token": False,
        "source_type": "ollama-oci",
        "revision": f"sha256:{manifest_digest}",
        "license": {
            "spdx": review["spdx"],
            "redistribution_allowed": True,
            "reviewed_by": "Coresome platform engineering",
            "source": f"{REGISTRY}/v2/library/{library}/manifests/{tag}",
            "license_blob": review["license_blob"],
        },
        "total_bytes": sum(int(item["size_bytes"]) for item in files),
        "files": files,
    }
    validate_manifest(cache_manifest, budget_bytes=512 * 1024**3)
    return cache_manifest


def verify_existing(manifest: dict[str, Any], review: dict[str, str]) -> None:
    current = build_manifest(review)
    if current["revision"] != manifest.get("revision"):
        raise RuntimeError(
            f"upstream tag moved for {registry_manifest_name(review)}: "
            f"{manifest.get('revision')} != {current['revision']}"
        )
    if current["files"] != manifest.get("files"):
        raise RuntimeError(
            f"upstream artifact set changed for {registry_manifest_name(review)}"
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "models" / "cache",
    )
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    for review in REVIEWED:
        path = args.output_dir / f"{review['cache_id']}.json"
        if args.verify_only:
            existing = json.loads(path.read_text(encoding="utf-8"))
            verify_existing(existing, review)
            results.append(
                {
                    "cache_id": review["cache_id"],
                    "display_name": registry_manifest_name(review),
                    "revision": existing["revision"],
                    "total_bytes": existing["total_bytes"],
                    "license_blob_verified": review["license_blob"],
                    "ok": True,
                }
            )
        else:
            manifest = build_manifest(review)
            path.write_text(
                json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            results.append(
                {
                    "cache_id": manifest["cache_id"],
                    "display_name": registry_manifest_name(review),
                    "revision": manifest["revision"],
                    "total_bytes": manifest["total_bytes"],
                    "files": len(manifest["files"]),
                    "license_blob_verified": review["license_blob"],
                    "ok": True,
                }
            )
    payload = {"ok": True, "manifests": results}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
