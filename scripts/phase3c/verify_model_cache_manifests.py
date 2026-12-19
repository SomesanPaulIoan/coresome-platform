#!/usr/bin/env python3
"""Verify checked-in cache manifests against pinned Hugging Face metadata."""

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


def compare_manifest(
    manifest: dict[str, Any],
    upstreams: dict[tuple[str, str], dict[str, Any]],
) -> list[str]:
    validate_manifest(
        manifest,
        budget_bytes=1024**4,
    )
    errors: list[str] = []
    for item in manifest["files"]:
        repository = str(item.get("repository") or manifest["model_id"])
        revision = str(item.get("revision") or manifest["revision"])
        keyed_upstreams = not upstreams or all(
            isinstance(key, tuple) for key in upstreams
        )
        upstream = (
            upstreams.get((repository, revision))
            if keyed_upstreams
            else upstreams
        )
        if not isinstance(upstream, dict):
            errors.append(f"missing upstream metadata for {repository}@{revision}")
            continue
        siblings = {
            str(candidate.get("rfilename")): candidate
            for candidate in upstream.get("siblings", [])
        }
        path = str(item.get("remote") or item["path"])
        remote = siblings.get(path)
        if remote is None:
            errors.append(f"missing upstream artifact: {path}")
            continue
        size = remote.get("size")
        if size is not None and int(size) != int(item["size_bytes"]):
            errors.append(
                f"size mismatch for {path}: manifest={item['size_bytes']} upstream={size}"
            )
        lfs_sha = (remote.get("lfs") or {}).get("sha256")
        if lfs_sha and str(lfs_sha) != str(item["sha256"]):
            errors.append(
                f"LFS SHA-256 mismatch for {path}: manifest={item['sha256']} upstream={lfs_sha}"
            )
    return errors


def fetch_upstream(repository: str, revision: str) -> dict[str, Any]:
    url = (
        f"https://huggingface.co/api/models/{repository}"
        f"/revision/{revision}?blobs=true"
    )
    request = urllib.request.Request(
        url, headers={"User-Agent": "CoresomeModelCache/1.0"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def verify_small_file(
    manifest: dict[str, Any], item: dict[str, Any]
) -> bool:
    repository = str(item.get("repository") or manifest["model_id"])
    revision = str(item.get("revision") or manifest["revision"])
    remote = str(item.get("remote") or item["path"])
    url = (
        f"https://huggingface.co/{repository}/resolve/"
        f"{revision}/{remote}"
    )
    request = urllib.request.Request(
        url, headers={"User-Agent": "CoresomeModelCache/1.0"}
    )
    builder = hashlib.sha256()
    length = 0
    with urllib.request.urlopen(request, timeout=120) as response:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            builder.update(chunk)
            length += len(chunk)
            if length > int(item["size_bytes"]):
                return False
    return (
        length == int(item["size_bytes"])
        and builder.hexdigest() == str(item["sha256"])
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifests",
        type=Path,
        default=ROOT / "models" / "cache",
    )
    parser.add_argument(
        "--skip-small-files",
        action="store_true",
        help="Use upstream metadata only; LFS files are never downloaded",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    results: list[dict[str, Any]] = []
    failed = False
    for path in sorted(args.manifests.glob("*.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest.get("source_type") == "ollama-oci":
            from tools.phase3d.generate_ollama_cache_manifests import (
                REVIEWED,
                verify_existing,
            )

            review = next(
                (
                    item
                    for item in REVIEWED
                    if item["cache_id"] == manifest.get("cache_id")
                ),
                None,
            )
            errors: list[str] = []
            if review is None:
                errors.append("Ollama cache manifest has no reviewed source")
            else:
                try:
                    verify_existing(manifest, review)
                except Exception as error:
                    errors.append(str(error))
            failed = failed or bool(errors)
            results.append(
                {
                    "manifest": path.name,
                    "cache_id": manifest["cache_id"],
                    "model_id": manifest["model_id"],
                    "source_type": "ollama-oci",
                    "revision": manifest["revision"],
                    "large_files_checked_against_upstream": sum(
                        1
                        for item in manifest["files"]
                        if item["path"].startswith("blobs/")
                        and int(item["size_bytes"]) > 64 * 1024 * 1024
                    ),
                    "small_files_downloaded_and_hashed": 0,
                    "license_blob_verified": True if not errors else False,
                    "errors": errors,
                    "ok": not errors,
                }
            )
            continue
        upstreams = {
            (repository, revision): fetch_upstream(repository, revision)
            for repository, revision in sorted(
                {
                    (
                        str(item.get("repository") or manifest["model_id"]),
                        str(item.get("revision") or manifest["revision"]),
                    )
                    for item in manifest["files"]
                }
            )
        }
        errors = compare_manifest(manifest, upstreams)
        small_files_checked = 0
        if not args.skip_small_files and not errors:
            for item in manifest["files"]:
                if (
                    item["path"].endswith((".safetensors", ".bin", ".gguf"))
                    or int(item["size_bytes"]) > 64 * 1024 * 1024
                ):
                    continue
                small_files_checked += 1
                if not verify_small_file(manifest, item):
                    errors.append(
                        f"download checksum mismatch for {item['path']}"
                    )
        failed = failed or bool(errors)
        results.append(
            {
                "manifest": path.name,
                "cache_id": manifest["cache_id"],
                "model_id": manifest["model_id"],
                "source_type": "huggingface",
                "revision": manifest["revision"],
                "large_files_checked_against_upstream": sum(
                    1
                    for item in manifest["files"]
                    if item["path"].endswith((".safetensors", ".bin", ".gguf"))
                    or int(item["size_bytes"]) > 64 * 1024 * 1024
                ),
                "small_files_downloaded_and_hashed": small_files_checked,
                "errors": errors,
                "ok": not errors,
            }
        )
    payload = {"ok": not failed, "manifests": results}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
