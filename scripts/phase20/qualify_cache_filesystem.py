#!/usr/bin/env python3
"""Exercise real ext4 pressure with a synthetic transport on a bounded loop image."""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coresome.included_resources import filesystem_reserve
from coresome.model_cache import HostModelCache, ModelCacheError

MIB = 1024**2
ARTIFACT = b"fixture-data" * MIB
CACHE_ID = "phase20-fixture"
REVISION = "1" * 40


def qualify(mount: Path) -> dict:
    cache_root = mount / "cache"
    manifest_root = mount / "manifests"
    manifest_root.mkdir()
    manifest = {
        "schema_version": 1, "cache_id": CACHE_ID, "model_id": "fixture/phase20",
        "visibility": "public", "requires_token": False, "revision": REVISION,
        "license": {"spdx": "CC0-1.0", "reviewed_by": "synthetic fixture", "redistribution_allowed": True},
        "total_bytes": len(ARTIFACT),
        "files": [{"path": "weights.bin", "size_bytes": len(ARTIFACT), "sha256": hashlib.sha256(ARTIFACT).hexdigest()}],
    }
    (manifest_root / "fixture.json").write_text(json.dumps(manifest))
    cache = HostModelCache({
        "model_cache_dir": str(cache_root), "model_cache_manifest_dir": str(manifest_root),
        "model_cache_budget_gib": 64 * MIB / 1024**3, "model_cache_min_free_gib": 0,
    })
    floor = filesystem_reserve(shutil.disk_usage(mount).total)
    pressure_file = mount / "pressure"
    free_samples = []
    requests = []

    class Response(io.BytesIO):
        def __init__(self, offset):
            super().__init__(ARTIFACT[offset:])
            self.status = 206 if offset else 200
            self.headers = {"Content-Range": f"bytes {offset}-{len(ARTIFACT)-1}/{len(ARTIFACT)}"}

    def fetch(request, **_):
        value = request.get_header("Range")
        offset = int(value.removeprefix("bytes=").removesuffix("-")) if value else 0
        requests.append(offset)
        return Response(offset)

    def apply_pressure(_):
        if not pressure_file.exists():
            with pressure_file.open("xb") as fixture:
                available = shutil.disk_usage(mount).free
                os.posix_fallocate(fixture.fileno(), 0, available - floor - 2 * MIB)
        free_samples.append(shutil.disk_usage(mount).free)

    with patch("coresome.model_cache.urllib.request.urlopen", side_effect=fetch):
        try:
            cache.ensure([CACHE_ID], progress=apply_pressure)
        except ModelCacheError as error:
            assert "reserved SSD headroom" in str(error), error
        else:
            raise AssertionError("cache download crossed the pressure guard")
        assert not cache.revision_dir(manifest).exists()
        partial = cache_root / ".staging" / f"{CACHE_ID}-{REVISION}" / "weights.bin.part"
        resumed_at = partial.stat().st_size
        assert 0 < resumed_at < len(ARTIFACT)
        minimum_free = min(*free_samples, shutil.disk_usage(mount).free)
        assert minimum_free >= floor
        pressure_file.unlink()
        started = time.monotonic()
        result = cache.ensure([CACHE_ID])
        resumed_seconds = time.monotonic() - started
        started = time.monotonic()
        assert cache.ensure([CACHE_ID]) == result
        reused_seconds = time.monotonic() - started

    assert requests == [0, resumed_at], requests
    entry = next(item for item in cache.verify(full=True)["entries"] if item["cache_id"] == CACHE_ID)
    assert entry["full_checksum_verified"] and entry["state"] == "ready"
    assert (cache.revision_dir(manifest) / "weights.bin").stat().st_mode & 0o777 == 0o444
    assert cache.evict([CACHE_ID], active_cache_ids={CACHE_ID})["refused"][0]["reason"] == "in_use"
    assert cache.evict([CACHE_ID], active_cache_ids=set())["removed"] == [CACHE_ID]
    # Files retained under the cache root still consume its logical budget.
    retained = cache_root / "retained.bin"
    with retained.open("xb") as fixture:
        os.posix_fallocate(fixture.fileno(), 0, 60 * MIB)
    try:
        cache.ensure([CACHE_ID])
    except ModelCacheError as error:
        assert "cache budget would be exceeded" in str(error)
    else:
        raise AssertionError("unaccounted retained data bypassed the cache budget")
    return {
        "filesystem": "ext4 in a private mount namespace", "image_bytes": 112 * MIB,
        "measured_filesystem_bytes": shutil.disk_usage(mount).total,
        "reserve_bytes": floor, "lowest_available_bytes": minimum_free,
        "interrupted_partial_bytes": resumed_at, "range_requests": requests,
        "resumed_seconds": resumed_seconds, "warm_lookup_seconds": reused_seconds,
        "sha256_verified": True, "readonly_artifact": True, "eviction_in_use_refused": True,
        "logical_budget_counts_retained_files": True, "transport": "deterministic fixture",
    }


if __name__ == "__main__":
    if os.geteuid() != 0:
        raise SystemExit("Run through sudo unshare --mount --propagation private")
    if os.stat("/proc/self/ns/mnt").st_ino == os.stat("/proc/1/ns/mnt").st_ino:
        raise SystemExit("A private mount namespace is required")
    with tempfile.TemporaryDirectory(prefix="coresome-cache-pressure-", dir="/var/tmp") as directory:
        root = Path(directory)
        image = root / "capacity.img"
        with image.open("xb") as fixture:
            fixture.truncate(112 * MIB)
        mount = root / "mount"
        mount.mkdir()
        subprocess.run(["mkfs.ext4", "-q", "-F", "-m", "0", str(image)], check=True)
        subprocess.run(["mount", "-o", "loop,nodev,nosuid,noexec", str(image), str(mount)], check=True)
        try:
            result = qualify(mount)
        finally:
            subprocess.run(["umount", str(mount)], check=True)
    print(json.dumps(result, indent=2))
