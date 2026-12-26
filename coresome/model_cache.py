"""Owner-managed, read-only host cache for approved public model weights.

The cache is deliberately independent from customer quotas. Manifests pin an
immutable source revision, exact sizes and SHA-256 hashes. Downloads never use
credentials, never enter a customer workspace and are published read-only only
after complete verification.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath
from typing import Any, Callable

from .included_resources import filesystem_reserve


REVISION_RE = re.compile(r"^[0-9a-f]{40}$")
OCI_REVISION_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
CACHE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
GIB = 1024**3


class ModelCacheError(RuntimeError):
    pass


def _required_text(value: object, field: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ModelCacheError(f"{field} is required")
    return text


def manifest_identity(manifest: dict[str, Any]) -> str:
    content = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(content.encode("ascii")).hexdigest()


def validate_manifest(
    manifest: dict[str, Any],
    *,
    budget_bytes: int,
    cache_root: Path | None = None,
    verify_full: bool = False,
) -> dict[str, Any]:
    if budget_bytes <= 0:
        raise ModelCacheError("a positive cache budget is required")
    if manifest.get("schema_version") != 1:
        raise ModelCacheError("unsupported model cache schema version")
    cache_id = _required_text(manifest.get("cache_id"), "cache_id")
    if not CACHE_ID_RE.fullmatch(cache_id):
        raise ModelCacheError("cache_id is invalid")
    model_id = _required_text(manifest.get("model_id"), "model_id")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", model_id):
        raise ModelCacheError("model_id must use public owner/name form")
    if manifest.get("visibility") != "public":
        raise ModelCacheError("shared cache accepts only public models")
    if manifest.get("requires_token") is not False:
        raise ModelCacheError("token-gated models are forbidden in shared cache")
    source_type = str(manifest.get("source_type") or "huggingface")
    if source_type not in {"huggingface", "ollama-oci"}:
        raise ModelCacheError("unsupported cache source_type")
    revision = _required_text(manifest.get("revision"), "revision")
    if source_type == "ollama-oci":
        if not OCI_REVISION_RE.fullmatch(revision):
            raise ModelCacheError(
                "OCI cache revision must be a sha256 manifest digest"
            )
    elif not REVISION_RE.fullmatch(revision):
        raise ModelCacheError("revision must be an immutable 40-character hash")
    license_record = manifest.get("license") or {}
    if not isinstance(license_record, dict):
        raise ModelCacheError("license must be an object")
    _required_text(license_record.get("spdx"), "license.spdx")
    if license_record.get("redistribution_allowed") is not True:
        raise ModelCacheError("model license does not allow redistribution")
    _required_text(license_record.get("reviewed_by"), "license.reviewed_by")
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise ModelCacheError("files must contain approved artifacts")
    seen: set[str] = set()
    total = 0
    verified = 0
    for index, item in enumerate(files):
        if not isinstance(item, dict):
            raise ModelCacheError(f"files[{index}] must be an object")
        relative = PurePosixPath(_required_text(item.get("path"), f"files[{index}].path"))
        if relative.is_absolute() or ".." in relative.parts or str(relative) != item["path"]:
            raise ModelCacheError("cache artifact paths must be normalized and relative")
        if relative.parts[0] in {".cache", ".staging"}:
            raise ModelCacheError("reserved metadata path in cache manifest")
        key = str(relative)
        if key in seen:
            raise ModelCacheError(f"duplicate cache file: {key}")
        seen.add(key)
        size = item.get("size_bytes")
        if not isinstance(size, int) or size < 0:
            raise ModelCacheError("artifact size_bytes is invalid")
        digest = _required_text(item.get("sha256"), f"files[{index}].sha256")
        if not SHA256_RE.fullmatch(digest):
            raise ModelCacheError("artifact sha256 is invalid")
        inline_content = item.get("content")
        source_url = item.get("source_url")
        if inline_content is not None:
            if not isinstance(inline_content, str) or size > 2 * 1024 * 1024:
                raise ModelCacheError("inline cache artifact is invalid or too large")
            payload = inline_content.encode("utf-8")
            if len(payload) != size:
                raise ModelCacheError("inline cache artifact size mismatch")
            if hashlib.sha256(payload).hexdigest() != digest:
                raise ModelCacheError("inline cache artifact checksum mismatch")
            if source_url is not None or "remote" in item:
                raise ModelCacheError("inline cache artifact cannot also have a remote source")
        elif source_url is not None:
            if source_type != "ollama-oci":
                raise ModelCacheError("source_url is only allowed for Ollama OCI artifacts")
            parsed = urllib.parse.urlsplit(str(source_url))
            expected_path = re.compile(
                r"^/v2/library/[a-z0-9][a-z0-9._-]{0,63}/blobs/sha256:([0-9a-f]{64})$"
            )
            match = expected_path.fullmatch(parsed.path)
            if (
                parsed.scheme != "https"
                or parsed.netloc != "registry.ollama.ai"
                or parsed.query
                or parsed.fragment
                or match is None
                or match.group(1) != digest
            ):
                raise ModelCacheError("Ollama OCI artifact URL is not pinned and approved")
            if "remote" in item or "repository" in item:
                raise ModelCacheError("OCI artifact cannot also use a Hugging Face source")
        else:
            repository = str(item.get("repository") or model_id).strip()
            if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
                raise ModelCacheError("artifact repository must use public owner/name form")
            item_revision = str(item.get("revision") or revision).strip()
            if not REVISION_RE.fullmatch(item_revision):
                raise ModelCacheError("artifact revision must be an immutable commit hash")
        if "remote" in item:
            remote = PurePosixPath(_required_text(item.get("remote"), f"files[{index}].remote"))
            if remote.is_absolute() or ".." in remote.parts or str(remote) != item["remote"]:
                raise ModelCacheError("artifact remote path must be normalized and relative")
        total += size
        if total > budget_bytes:
            raise ModelCacheError("model manifest exceeds configured cache budget")
        if cache_root is not None:
            root = cache_root.resolve()
            candidate = root / relative
            if candidate.is_symlink() or any(parent.is_symlink() for parent in candidate.parents if parent != root and root in parent.parents):
                raise ModelCacheError(f"cache artifacts cannot be symlinks: {key}")
            try:
                path = candidate.resolve(strict=True)
            except FileNotFoundError as error:
                raise ModelCacheError(f"cache artifact is missing: {key}") from error
            if root not in path.parents or not path.is_file():
                raise ModelCacheError(f"cache artifact escapes root: {key}")
            if path.stat().st_size != size:
                raise ModelCacheError(f"cache artifact size mismatch: {key}")
            if verify_full:
                builder = hashlib.sha256()
                with path.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                        builder.update(chunk)
                if builder.hexdigest() != digest:
                    raise ModelCacheError(f"cache artifact checksum mismatch: {key}")
            verified += 1
    declared = manifest.get("total_bytes")
    if declared is not None and int(declared) != total:
        raise ModelCacheError("total_bytes does not match artifact manifest")
    return {
        "cache_id": cache_id,
        "model_id": model_id,
        "revision": revision,
        "source_type": source_type,
        "license": license_record["spdx"],
        "files": len(files),
        "total_bytes": total,
        "verified_files": verified,
        "budget_bytes": budget_bytes,
    }


class HostModelCache:
    def __init__(self, config: dict[str, Any], *, capacity_lock=None) -> None:
        self.root = Path(
            config.get("model_cache_dir", "/var/lib/coresome-model-cache")
        )
        self.manifest_root = Path(
            config.get(
                "model_cache_manifest_dir",
                "/etc/coresome-agent/model-cache",
            )
        )
        self.budget_bytes = max(
            0, int(float(config.get("model_cache_budget_gib", 200)) * GIB)
        )
        self.min_free_bytes = max(
            0, int(float(config.get("model_cache_min_free_gib", 250)) * GIB)
        )
        self.rate_bytes_per_second = max(
            1,
            int(float(config.get("model_cache_rate_mbps", 20)) * 1024 * 1024),
        )
        self._lock = threading.RLock()
        self._download_lock = threading.Lock()
        self._capacity_lock = capacity_lock or threading.RLock()
        self._states: dict[str, dict[str, Any]] = {}
        try:
            self.root.mkdir(parents=True, exist_ok=True, mode=0o711)
            os.chmod(self.root, 0o711)
        except OSError:
            # Read-only inspection and unit tests can load the cache manager
            # without ownership of the production state directory. Writes
            # still fail closed in ensure().
            pass

    def manifests(self) -> dict[str, tuple[Path, dict[str, Any]]]:
        result: dict[str, tuple[Path, dict[str, Any]]] = {}
        directories = [Path(__file__).with_name("model_cache_manifests")]
        if self.manifest_root.is_dir():
            directories.append(self.manifest_root)
        for path in [
            candidate
            for directory in directories
            if directory.is_dir()
            for candidate in sorted(directory.glob("*.json"))
        ]:
            if path.is_symlink() or not path.is_file():
                continue
            try:
                manifest = json.loads(path.read_text(encoding="utf-8"))
                validate_manifest(
                    manifest, budget_bytes=self.budget_bytes
                )
            except (OSError, json.JSONDecodeError, ModelCacheError) as error:
                self._states[path.stem] = {
                    "state": "manifest_error",
                    "error": str(error),
                }
                continue
            result[str(manifest["cache_id"])] = (path, manifest)
        return result

    def revision_dir(self, manifest: dict[str, Any]) -> Path:
        cache_id = _required_text(manifest.get("cache_id"), "cache_id")
        revision = _required_text(manifest.get("revision"), "revision")
        revision_pattern = (
            OCI_REVISION_RE
            if manifest.get("source_type") == "ollama-oci"
            else REVISION_RE
        )
        if not CACHE_ID_RE.fullmatch(cache_id) or not revision_pattern.fullmatch(
            revision
        ):
            raise ModelCacheError("invalid cache path identity")
        candidate = self.root / cache_id / revision
        if self.root.resolve() not in candidate.resolve().parents:
            raise ModelCacheError("cache path escapes root")
        return candidate

    @staticmethod
    def _set_readonly_tree(directory: Path) -> None:
        for path in sorted(directory.rglob("*"), reverse=True):
            if path.is_symlink():
                raise ModelCacheError("symlinks are forbidden in published cache")
            os.chmod(path, 0o444 if path.is_file() else 0o555)

    def _cache_bytes(self) -> int:
        # Include abandoned staging, previous revisions and quarantined files.
        # Those files still occupy space even when a manifest is no longer active.
        def fail(error: OSError) -> None:
            raise error

        total = 0
        for directory, _, files in os.walk(self.root, onerror=fail, followlinks=False):
            for name in files:
                total += self._regular_file_bytes(Path(directory) / name)
        return total

    @staticmethod
    def _regular_file_bytes(path: Path) -> int:
        try:
            details = path.lstat()
        except FileNotFoundError:
            return 0
        return details.st_size if stat.S_ISREG(details.st_mode) else 0

    def _download_file(
        self,
        manifest: dict[str, Any],
        item: dict[str, Any],
        destination: Path,
        progress: Callable[[dict[str, Any]], None] | None,
    ) -> None:
        expected = int(item["size_bytes"])
        expected_sha = str(item["sha256"])
        part = destination.with_suffix(destination.suffix + ".part")
        if destination.is_symlink() or part.is_symlink():
            raise ModelCacheError("cache staging artifact cannot be a symlink")
        inline_content = item.get("content")
        if inline_content is not None:
            payload = str(inline_content).encode("utf-8")
            if (
                len(payload) != expected
                or hashlib.sha256(payload).hexdigest() != expected_sha
            ):
                raise ModelCacheError("inline cache artifact integrity mismatch")
            destination.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
            with self._capacity_lock:
                self._require_disk_headroom(len(payload))
                part.write_bytes(payload)
            part.replace(destination)
            if progress:
                progress({"file": item["path"], "bytes": expected})
            return
        if item.get("source_url"):
            url = str(item["source_url"])
        else:
            repository = str(item.get("repository") or manifest["model_id"])
            revision = str(item.get("revision") or manifest["revision"])
            remote = str(item.get("remote") or item["path"])
            url = "https://huggingface.co/{}/resolve/{}/{}".format(
                repository,
                revision,
                urllib.parse.quote(remote, safe="/"),
            )
        if destination.is_file() and destination.stat().st_size == expected:
            builder = hashlib.sha256()
            with destination.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    builder.update(chunk)
            if builder.hexdigest() == expected_sha:
                part.unlink(missing_ok=True)
                return
            destination.unlink()
        existing = part.stat().st_size if part.is_file() else 0
        if existing > expected:
            part.unlink()
            existing = 0
        headers = {"User-Agent": "CoresomeModelCache/1.0"}
        if existing:
            headers["Range"] = f"bytes={existing}-"
        request = urllib.request.Request(url, headers=headers)
        try:
            response = urllib.request.urlopen(request, timeout=60)
        except urllib.error.HTTPError as error:
            if error.code == 416 and existing == expected:
                response = None
            else:
                raise ModelCacheError(
                    f"model artifact download failed with HTTP {error.code}"
                ) from error
        if response is not None:
            with response:
                mode = "ab" if existing and response.status == 206 else "wb"
                if mode == "wb":
                    existing = 0
                if response.status == 206:
                    content_range = str(response.headers.get("Content-Range") or "")
                    if not content_range.startswith(f"bytes {existing}-"):
                        raise ModelCacheError("model server returned an invalid resume range")
                destination.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                with part.open(mode) as handle:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        if existing + len(chunk) > expected:
                            raise ModelCacheError("model artifact exceeded pinned size")
                        with self._capacity_lock:
                            self._require_disk_headroom(len(chunk))
                            handle.write(chunk)
                            handle.flush()
                        existing += len(chunk)
                        if progress:
                            progress({"file": item["path"], "bytes": existing})
                        time.sleep(len(chunk) / self.rate_bytes_per_second)
        if not part.is_file() or part.stat().st_size != expected:
            raise ModelCacheError("model artifact download is incomplete")
        builder = hashlib.sha256()
        with part.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                builder.update(chunk)
        if builder.hexdigest() != expected_sha:
            part.unlink(missing_ok=True)
            raise ModelCacheError("model artifact checksum mismatch")
        part.replace(destination)

    def _require_disk_headroom(self, additional_bytes: int) -> None:
        disk = shutil.disk_usage(self.root)
        floor = max(self.min_free_bytes, filesystem_reserve(disk.total))
        if disk.free - additional_bytes < floor:
            raise ModelCacheError("model cache download would consume reserved SSD headroom")

    def ensure(
        self,
        cache_ids: list[str],
        *,
        progress: Callable[[dict[str, Any]], None] | None = None,
        expected_manifest_sha256: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._download_lock:
            self.root.mkdir(parents=True, exist_ok=True, mode=0o711)
            manifests = self.manifests()
            requested = sorted(set(cache_ids))
            unknown = [item for item in requested if item not in manifests]
            if unknown:
                raise ModelCacheError(
                    "unapproved cache model(s): " + ", ".join(unknown)
                )
            mounts: list[dict[str, Any]] = []
            for cache_id in requested:
                _, manifest = manifests[cache_id]
                if expected_manifest_sha256 and manifest_identity(manifest) != expected_manifest_sha256:
                    raise ModelCacheError("local model manifest differs from the accepted reservation")
                revision_dir = self.revision_dir(manifest)
                if revision_dir.is_dir():
                    try:
                        validate_manifest(
                            manifest,
                            budget_bytes=self.budget_bytes,
                            cache_root=revision_dir,
                            verify_full=False,
                        )
                        mounts.append(self._mount_record(manifest, revision_dir))
                        continue
                    except ModelCacheError as error:
                        quarantine = revision_dir.with_name(
                            f".corrupt-{revision_dir.name}-{int(time.time())}"
                        )
                        revision_dir.rename(quarantine)
                        self._states[cache_id] = {
                            "state": "integrity_error",
                            "error": str(error),
                            "quarantined": str(quarantine),
                        }
                staging_root = self.root / ".staging"
                if staging_root.is_symlink():
                    raise ModelCacheError("cache staging root is invalid")
                staging_root.mkdir(mode=0o700, exist_ok=True)
                staging = staging_root / f"{cache_id}-{manifest['revision']}"
                if staging.is_symlink():
                    raise ModelCacheError("cache staging path is invalid")
                staged = self._staging_progress(cache_id, manifest) or {}
                remaining = int(manifest["total_bytes"]) - int(staged.get("bytes_downloaded") or 0)
                projected = self._cache_bytes() + remaining
                if projected > self.budget_bytes:
                    raise ModelCacheError(
                        f"model cache budget would be exceeded ({projected} > {self.budget_bytes})"
                    )
                self._require_disk_headroom(remaining)
                if staging.exists():
                    if staging.is_symlink() or not staging.is_dir():
                        raise ModelCacheError("cache staging path is invalid")
                    os.chmod(staging, 0o700)
                    for parent, directories, files in os.walk(staging):
                        for name in directories + files:
                            path = Path(parent) / name
                            if path.is_symlink():
                                raise ModelCacheError("cache staging artifact cannot be a symlink")
                            os.chmod(path, 0o700 if path.is_dir() else 0o600)
                else:
                    staging.mkdir(mode=0o700)
                completed = 0
                total = int(manifest["total_bytes"])
                try:
                    self._states[cache_id] = {
                        "state": "downloading",
                        "bytes_downloaded": 0,
                        "total_bytes": total,
                    }
                    for item in manifest["files"]:
                        destination = staging / str(item["path"])
                        base = completed
                        self._download_file(
                            manifest,
                            item,
                            destination,
                            lambda event, base=base: (
                                self._set_progress(
                                    cache_id,
                                    base + min(int(event["bytes"]), int(item["size_bytes"])),
                                    total,
                                    event["file"],
                                    progress,
                                )
                            ),
                        )
                        completed += int(item["size_bytes"])
                    validate_manifest(
                        manifest,
                        budget_bytes=self.budget_bytes,
                        cache_root=staging,
                        verify_full=False,
                    )
                    revision_dir.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                    self._set_readonly_tree(staging)
                    if progress:
                        progress({
                            "cache_id": cache_id,
                            "state": "verified",
                            "bytes_downloaded": total,
                            "total_bytes": total,
                        })
                    staging.rename(revision_dir)
                    os.chmod(revision_dir, 0o555)
                    os.chmod(revision_dir.parent, 0o555)
                    self._states[cache_id] = {
                        "state": "ready",
                        "bytes_downloaded": total,
                        "total_bytes": total,
                        "verified_at": time.time(),
                    }
                    mounts.append(self._mount_record(manifest, revision_dir))
                except BaseException:
                    self._states[cache_id] = {
                        **self._states.get(cache_id, {}),
                        "state": "failed",
                        "error": "download interrupted or integrity verification failed",
                    }
                    if staging.exists():
                        staging.chmod(0o700)
                    raise
            return mounts

    def _set_progress(
        self,
        cache_id: str,
        downloaded: int,
        total: int,
        file_name: str,
        callback: Callable[[dict[str, Any]], None] | None,
    ) -> None:
        state = {
            "state": "downloading",
            "bytes_downloaded": downloaded,
            "total_bytes": total,
            "file": file_name,
        }
        with self._lock:
            self._states[cache_id] = state
        if callback:
            callback({"cache_id": cache_id, **state})

    def _mount_record(
        self, manifest: dict[str, Any], revision_dir: Path
    ) -> dict[str, Any]:
        cache_id = str(manifest["cache_id"])
        return {
            "cache_id": cache_id,
            "model_id": str(manifest["model_id"]),
            "revision": str(manifest["revision"]),
            "source": str(revision_dir),
            "destination": f"/opt/coresome/models/{cache_id}",
            "total_bytes": int(manifest["total_bytes"]),
            "license": str((manifest.get("license") or {}).get("spdx") or ""),
        }

    def _staging_progress(
        self, cache_id: str, manifest: dict[str, Any]
    ) -> dict[str, Any] | None:
        staging = (
            self.root
            / ".staging"
            / f"{cache_id}-{manifest['revision']}"
        )
        if staging.is_symlink() or staging.parent.is_symlink() or not staging.is_dir():
            return None
        downloaded = 0
        active_file: str | None = None
        for item in manifest.get("files") or []:
            expected = int(item["size_bytes"])
            destination = staging / str(item["path"])
            part = destination.with_suffix(destination.suffix + ".part")
            if self._regular_file_bytes(destination) == expected:
                downloaded += expected
            else:
                size = self._regular_file_bytes(part)
                if size:
                    downloaded += min(size, expected)
                    active_file = str(item["path"])
        if downloaded <= 0:
            return None
        return {
            "state": "paused",
            "bytes_downloaded": downloaded,
            "total_bytes": int(manifest["total_bytes"]),
            "file": active_file,
        }

    def verify(self, *, full: bool = False) -> dict[str, Any]:
        with self._lock:
            entries: list[dict[str, Any]] = []
            for cache_id, (_, manifest) in self.manifests().items():
                revision_dir = self.revision_dir(manifest)
                status = "missing"
                detail = ""
                verified_files = 0
                if revision_dir.is_dir():
                    try:
                        checked = validate_manifest(
                            manifest,
                            budget_bytes=self.budget_bytes,
                            cache_root=revision_dir,
                            verify_full=full,
                        )
                        status = "ready"
                        verified_files = int(checked["verified_files"])
                    except ModelCacheError as error:
                        status = "integrity_error"
                        detail = str(error)
                entries.append(
                    {
                        "cache_id": cache_id,
                        "model_id": manifest["model_id"],
                        "revision": manifest["revision"],
                        "license": (manifest.get("license") or {}).get("spdx"),
                        "total_bytes": int(manifest["total_bytes"]),
                        "pinned": True,
                        "state": status,
                        "verified_files": verified_files,
                        "full_checksum_verified": full and status == "ready",
                        "error": detail or None,
                        "progress": self._states.get(cache_id)
                        or self._staging_progress(cache_id, manifest),
                    }
                )
            ready = sum(
                entry["total_bytes"]
                for entry in entries
                if entry["state"] == "ready"
            )
            try:
                used = self._cache_bytes()
                disk = shutil.disk_usage(self.root)
            except FileNotFoundError:
                used = ready
                disk = None
            return {
                "root": str(self.root),
                "budget_bytes": self.budget_bytes,
                "used_bytes": used,
                "ready_bytes": ready,
                "free_bytes": max(0, self.budget_bytes - used),
                "min_disk_headroom_bytes": max(self.min_free_bytes, filesystem_reserve(disk.total)) if disk else self.min_free_bytes,
                "filesystem_device": self.root.stat().st_dev if disk else None,
                "filesystem_total_bytes": disk.total if disk else None,
                "filesystem_available_bytes": disk.free if disk else None,
                "entries": entries,
                "integrity_checked": "full" if full else "metadata",
            }

    def discard_incomplete(self, cache_id: str, revision: str) -> None:
        with self._download_lock:
            entry = self.manifests().get(cache_id)
            if entry is None or entry[1]["revision"] != revision:
                raise ModelCacheError("staging cleanup needs the exact approved revision")
            staging = self.root / ".staging"
            target = staging / f"{cache_id}-{revision}"
            if staging.is_symlink() or target.is_symlink():
                raise ModelCacheError("invalid cache staging path")
            if target.is_dir():
                shutil.rmtree(target)

    def evict(
        self,
        cache_ids: list[str],
        *,
        active_cache_ids: set[str],
    ) -> dict[str, Any]:
        with self._lock:
            manifests = self.manifests()
            removed: list[str] = []
            refused: list[dict[str, str]] = []
            for cache_id in sorted(set(cache_ids)):
                if (self._states.get(cache_id) or {}).get("state") in {
                    "downloading",
                    "verifying",
                }:
                    refused.append(
                        {"cache_id": cache_id, "reason": "download_active"}
                    )
                    continue
                if cache_id in active_cache_ids:
                    refused.append(
                        {"cache_id": cache_id, "reason": "in_use"}
                    )
                    continue
                if cache_id not in manifests:
                    refused.append(
                        {"cache_id": cache_id, "reason": "unapproved"}
                    )
                    continue
                revision_dir = self.revision_dir(manifests[cache_id][1])
                if revision_dir.is_dir():
                    try:
                        validate_manifest(
                            manifests[cache_id][1],
                            budget_bytes=self.budget_bytes,
                            cache_root=revision_dir,
                            verify_full=False,
                        )
                    except ModelCacheError:
                        pass
                    parent = revision_dir.parent
                    os.chmod(parent, 0o755)
                    os.chmod(revision_dir, 0o755)
                    for path in sorted(revision_dir.rglob("*"), reverse=True):
                        if path.is_dir():
                            os.chmod(path, 0o755)
                    shutil.rmtree(revision_dir)
                    if parent.is_dir() and not any(parent.iterdir()):
                        parent.rmdir()
                    removed.append(cache_id)
            return {"removed": removed, "refused": refused}

    def cached_mounts(self, cache_ids: list[str]) -> list[dict[str, Any]]:
        manifests = self.manifests()
        mounts: list[dict[str, Any]] = []
        for cache_id in cache_ids:
            entry = manifests.get(cache_id)
            if entry is None:
                raise ModelCacheError(f"unapproved cache model: {cache_id}")
            revision_dir = self.revision_dir(entry[1])
            if not revision_dir.is_dir():
                raise ModelCacheError(f"model is not cached on this host: {cache_id}")
            validate_manifest(
                entry[1],
                budget_bytes=self.budget_bytes,
                cache_root=revision_dir,
            )
            mounts.append(self._mount_record(entry[1], revision_dir))
        return mounts
