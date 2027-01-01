"""Stage pinned public weights in a new private QA directory, never in the agent cache."""

import argparse
import concurrent.futures
import hashlib
import json
import os
import shutil
import time
import urllib.request
from pathlib import Path

from scripts.phase3c.verify_model_cache_manifests import (
    compare_manifest,
    fetch_upstream,
)

ROOT = Path(__file__).resolve().parents[2]


def manifest(variant):
    if variant == "base":
        return json.loads(
            (ROOT / "models/candidates/flux2-klein-base-4b.json").read_bytes()
        )
    return json.loads(
        (
            ROOT / "models/candidates" / f"qwen-image-edit-2511-{variant}.json"
        ).read_bytes()
    )


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def stage(root, variant):
    data = manifest(variant)
    assert (
        root.resolve() == root
        and root.stat().st_uid == os.getuid()
        and not root.stat().st_mode & 0o077
    )
    versions = {
        (f.get("repository", data["model_id"]), f.get("revision", data["revision"]))
        for f in data["files"]
    }
    if compare_manifest(data, {k: fetch_upstream(*k) for k in versions}):
        raise ValueError("Upstream LFS identity changed")
    for f in data["files"]:
        target = root / Path(f["path"]).name
        part = target.with_suffix(".partial")
        assert not target.is_symlink() and not part.is_symlink()
        if not target.exists():
            assert shutil.disk_usage(root).free > f["size_bytes"] + 450 * 1024**3
            url = "https://huggingface.co/{}/resolve/{}/{}".format(
                f.get("repository", data["model_id"]),
                f.get("revision", data["revision"]),
                f["remote"],
            )
            size = f["size_bytes"]

            # Commit contiguous ranges in order. A lost connection leaves a resumable prefix.
            def block(start, size=size, url=url):
                end = min(start + 16 * 1024**2, size) - 1
                request = urllib.request.Request(
                    url, headers={"Range": f"bytes={start}-{end}"}
                )
                for retry in range(6):
                    try:
                        with urllib.request.urlopen(request, timeout=60) as stream:
                            if (
                                stream.status != 206
                                or stream.headers.get("Content-Range")
                                != f"bytes {start}-{end}/{size}"
                            ):
                                raise ValueError("Invalid byte range")
                            data = stream.read(end - start + 2)
                            if len(data) == end - start + 1:
                                return data
                    except (OSError, EOFError):
                        pass
                    time.sleep(2**retry)
                raise ValueError("Retry staging from the verified prefix")

            start_time = time.monotonic()
            with (
                part.open("ab") as output,
                concurrent.futures.ThreadPoolExecutor(6) as pool,
            ):
                offset = output.tell()
                starts = iter(range(offset, size, 16 * 1024**2))
                pending = [
                    pool.submit(block, pos)
                    for pos in list(range(offset, size, 16 * 1024**2))[:6]
                ]
                for _ in pending:
                    next(starts)
                while pending:
                    output.write(pending.pop(0).result())
                    pos = next(starts, None)
                    if pos is not None:
                        pending.append(pool.submit(block, pos))
                    time.sleep(
                        max(
                            0,
                            (output.tell() - offset) / (48 * 1024**2)
                            - (time.monotonic() - start_time),
                        )
                    )
            assert (
                part.stat().st_size == f["size_bytes"] and digest(part) == f["sha256"]
            )
            part.chmod(0o400)
            os.link(part, target)
            part.unlink()
        else:
            assert (
                target.stat().st_size == f["size_bytes"]
                and digest(target) == f["sha256"]
            )
        print("Verified", target.name, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("variant", choices=("fp8mixed", "bf16", "int8-convrot", "base"))
    args = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    os.umask(0o077)
    stage(args.root, args.variant)
