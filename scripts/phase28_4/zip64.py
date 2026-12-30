"""Measure ZIP64 publication and reader integrity on an isolated local filesystem."""

import argparse
import hashlib
import json
import resource
import shutil
import sys
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import application_server, image_studio


def qualify(directory):
    if shutil.disk_usage(directory).free < 16 * 1024**3:
        raise RuntimeError("Run in a lab with at least 16 GiB free")
    base = directory / "ComfyUI"
    (base / "output").mkdir(parents=True)
    store = image_studio.Store(base, application_server, [])
    edge = 3328
    image = Image.new("RGBA", (edge, edge), (19, 40, 130, 170))
    image.putpixel((edge - 1, edge - 1), (250, 140, 80, 255))
    original = store.save_image(image)
    image.close()
    project = uuid.uuid4().hex
    assets = [dict(original, name="Blue", assetId=uuid.uuid4().hex) for _ in range(100)]
    layer = dict(
        type="image",
        name="Blue",
        id=uuid.uuid4().hex,
        src=original["src"],
        x=0,
        y=0,
        w=edge,
        h=edge,
        angle=0,
        opacity=1,
        blend="source-over",
    )
    store.save(
        dict(
            id=project,
            title="Large delivery",
            width=edge,
            height=edge,
            layers=[layer],
            assets=assets,
            activeAsset=assets[0]["assetId"],
            schema=1,
            version=0,
        )
    )
    plan = store.exports.plan(
        dict(
            project=project,
            version=1,
            items=list(range(100)),
            batch=True,
            format="tiff",
            quality=96,
            compression="raw",
            alpha=True,
            resolution="original",
        )
    )
    start = time.monotonic()
    store.exports.start(plan, None)
    while True:
        job = store.exports.status(project)["current"]
        if job["state"] not in ("processing", "packaging"):
            if job["state"] != "complete":
                raise RuntimeError(job["state"])
            break
        if time.monotonic() - start > 900:
            store.exports.status(project, job["id"])
            raise RuntimeError("Lab timed out")
        time.sleep(0.5)
    elapsed = time.monotonic() - start
    path = base / "output" / plan["filename"]
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    assert path.stat().st_size == job["bytes"] > 2**32
    with path.open("rb") as stream:
        stream.seek(-256, 2)
        assert b"PK\x06\x06" in stream.read()
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        assert len(set(m.filename.casefold() for m in members)) == len(members) == 100
        assert members[-1].header_offset > 2**32
        checksums = set()
        for member in members:
            with archive.open(member) as stream:
                checksums.add(hashlib.file_digest(stream, "sha256").hexdigest())
        assert len(checksums) == 1
        with archive.open(members[-1]) as stream, Image.open(stream) as decoded:
            assert decoded.format == "TIFF" and decoded.size == (edge, edge)
            assert decoded.getpixel((0, 0)) == (19, 40, 130, 170)
            assert decoded.getpixel((edge - 1, edge - 1)) == (250, 140, 80, 255)
    return dict(
        members=len(members),
        format="raw RGBA TIFF",
        width=edge,
        height=edge,
        distinct_sources=1,
        bytes=job["bytes"],
        final_member_offset=members[-1].header_offset,
        member_sha256=checksums.pop(),
        zip64_end_record=True,
        all_crc_verified=True,
        packaging_seconds=round(elapsed, 2),
        writer_process_peak_rss_kib=peak,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lab", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions for qualification")
    with tempfile.TemporaryDirectory(dir=args.lab) as owned:
        print(json.dumps(qualify(Path(owned)), indent=2))
