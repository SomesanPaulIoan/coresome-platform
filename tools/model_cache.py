#!/usr/bin/env python3
"""Validate an optional host-local public model cache manifest.

This tool never downloads models and never handles private credentials. It
enforces the budget, immutable revision, redistribution and file-hash rules
before a cache directory may be exposed read-only to workloads.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.parse
from pathlib import Path, PurePosixPath
from typing import Any


REVISION_RE = re.compile(r"^[0-9a-f]{40}$")
OCI_REVISION_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
REPOSITORY_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class CacheManifestError(ValueError):
    pass


def _required_text(value: object, field: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise CacheManifestError(f"{field} is required")
    return text


def validate_manifest(
    manifest: dict[str, Any],
    *,
    budget_bytes: int,
    cache_root: Path | None = None,
) -> dict[str, Any]:
    if budget_bytes <= 0:
        raise CacheManifestError(
            "an explicit positive byte budget is required"
        )
    if manifest.get("schema_version") != 1:
        raise CacheManifestError("unsupported model cache schema version")
    model_id = _required_text(manifest.get("model_id"), "model_id")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", model_id):
        raise CacheManifestError("model_id must use owner/name form")
    if manifest.get("visibility") != "public":
        raise CacheManifestError(
            "shared model cache accepts only explicitly public models"
        )
    if manifest.get("requires_token") is not False:
        raise CacheManifestError(
            "shared model cache must not contain token-gated models"
        )
    source_type = str(manifest.get("source_type") or "huggingface")
    if source_type not in {"huggingface", "ollama-oci"}:
        raise CacheManifestError("unsupported cache source_type")
    revision = _required_text(manifest.get("revision"), "revision")
    if source_type == "ollama-oci":
        if not OCI_REVISION_RE.fullmatch(revision):
            raise CacheManifestError("OCI revision must be a sha256 manifest digest")
    elif not REVISION_RE.fullmatch(revision):
        raise CacheManifestError(
            "revision must be an immutable 40-character commit hash"
        )

    license_record = manifest.get("license") or {}
    if not isinstance(license_record, dict):
        raise CacheManifestError("license must be an object")
    _required_text(license_record.get("spdx"), "license.spdx")
    if license_record.get("redistribution_allowed") is not True:
        raise CacheManifestError(
            "model license must explicitly allow cache redistribution"
        )
    reviewer = _required_text(
        license_record.get("reviewed_by"), "license.reviewed_by"
    )

    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise CacheManifestError("files must contain validated model artifacts")
    seen: set[str] = set()
    total = 0
    verified = 0
    for index, item in enumerate(files):
        if not isinstance(item, dict):
            raise CacheManifestError(f"files[{index}] must be an object")
        relative = PurePosixPath(
            _required_text(item.get("path"), f"files[{index}].path")
        )
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or str(relative) != item["path"]
        ):
            raise CacheManifestError(
                f"files[{index}].path must be a normalized relative path"
            )
        if relative.parts[0] == ".cache":
            raise CacheManifestError(
                "model artifacts must not include cache metadata"
            )
        key = str(relative)
        if key in seen:
            raise CacheManifestError(f"duplicate cache file: {key}")
        seen.add(key)
        size = item.get("size_bytes")
        if not isinstance(size, int) or size < 0:
            raise CacheManifestError(
                f"files[{index}].size_bytes must be nonnegative"
            )
        digest = _required_text(
            item.get("sha256"), f"files[{index}].sha256"
        )
        if not SHA256_RE.fullmatch(digest):
            raise CacheManifestError(
                f"files[{index}].sha256 must be lowercase hexadecimal"
            )
        inline_content = item.get("content")
        source_url = item.get("source_url")
        if inline_content is not None:
            if not isinstance(inline_content, str) or size > 2 * 1024 * 1024:
                raise CacheManifestError("inline artifact is invalid or too large")
            payload = inline_content.encode("utf-8")
            if len(payload) != size or hashlib.sha256(payload).hexdigest() != digest:
                raise CacheManifestError("inline artifact integrity mismatch")
            if source_url is not None or "remote" in item:
                raise CacheManifestError("inline artifact has a conflicting source")
        elif source_url is not None:
            if source_type != "ollama-oci":
                raise CacheManifestError("source_url is only allowed for Ollama OCI")
            parsed = urllib.parse.urlsplit(str(source_url))
            match = re.fullmatch(
                r"/v2/library/[a-z0-9][a-z0-9._-]{0,63}/blobs/sha256:([0-9a-f]{64})",
                parsed.path,
            )
            if (
                parsed.scheme != "https"
                or parsed.netloc != "registry.ollama.ai"
                or parsed.query
                or parsed.fragment
                or match is None
                or match.group(1) != digest
            ):
                raise CacheManifestError("OCI artifact URL is not pinned and approved")
            if "remote" in item or "repository" in item:
                raise CacheManifestError("OCI artifact has a conflicting source")
        else:
            repository = str(item.get("repository") or model_id).strip()
            if not REPOSITORY_RE.fullmatch(repository):
                raise CacheManifestError(
                    f"files[{index}].repository must use public owner/name form"
                )
            item_revision = str(item.get("revision") or revision).strip()
            if not REVISION_RE.fullmatch(item_revision):
                raise CacheManifestError(
                    f"files[{index}].revision must be an immutable commit hash"
                )
        if "remote" in item:
            remote = PurePosixPath(
                _required_text(item.get("remote"), f"files[{index}].remote")
            )
            if (
                remote.is_absolute()
                or ".." in remote.parts
                or str(remote) != item["remote"]
            ):
                raise CacheManifestError(
                    f"files[{index}].remote must be a normalized relative path"
                )
        total += size
        if total > budget_bytes:
            raise CacheManifestError(
                f"cache manifest exceeds its {budget_bytes}-byte budget"
            )
        if cache_root is not None:
            root = cache_root.resolve()
            candidate = root / relative
            if candidate.is_symlink():
                raise CacheManifestError(
                    f"cache files must not be symlinks: {key}"
                )
            path = candidate.resolve()
            if root not in path.parents:
                raise CacheManifestError(
                    f"cache path escapes the configured root: {key}"
                )
            if not path.is_file():
                raise CacheManifestError(
                    f"expected regular cache file is missing: {key}"
                )
            if path.stat().st_size != size:
                raise CacheManifestError(
                    f"cache file size mismatch: {key}"
                )
            digest_builder = hashlib.sha256()
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest_builder.update(chunk)
            if digest_builder.hexdigest() != digest:
                raise CacheManifestError(
                    f"cache file checksum mismatch: {key}"
                )
            verified += 1

    declared = manifest.get("total_bytes")
    if declared is not None and declared != total:
        raise CacheManifestError(
            "total_bytes does not match the file manifest"
        )
    return {
        "model_id": model_id,
        "revision": revision,
        "license": license_record["spdx"],
        "license_reviewed_by": reviewer,
        "files": len(files),
        "total_bytes": total,
        "verified_files": verified,
        "budget_bytes": budget_bytes,
        "within_budget": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--budget-gib", type=int, required=True)
    parser.add_argument("--cache-root", type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    result = validate_manifest(
        manifest,
        budget_bytes=args.budget_gib * 1024**3,
        cache_root=args.cache_root,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
