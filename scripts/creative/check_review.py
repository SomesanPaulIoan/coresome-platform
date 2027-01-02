"""Compare a founder review ZIP against this checkout's independent trial and project records."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

from scripts.creative.review import RATES, ROOT

EVIDENCE = ROOT / "docs/evidence/coresome-assets"


def trials():
    known = {}
    for path in sorted(EVIDENCE.glob("rig*.json")):
        rows = json.loads(path.read_bytes())
        if "rig" in rows:
            # A separately reconciled termination stays separate from successful handbacks.
            rows = {path.stem.split("-", 1)[1]: rows}
        assert not known.keys() & rows.keys()
        known.update(rows)
    return known


def reconcile(expected, measured):
    assert measured.keys() == expected.keys(), "Different rental inventory"
    images, sources = {}, set()
    for label, saved in expected.items():
        receipt = measured[label]
        for field in (
            "rig",
            "mode",
            "models",
            "ready_seconds",
            "closed_intervals",
            "storage_released",
            "mining_restored",
            "completed",
        ):
            assert receipt[field] == saved[field], (label, field)
        assert receipt["closed_intervals"] == 1 and receipt["storage_released"] is True
        assert receipt["mining_restored"] is True or (
            receipt["mining_restored"] is False
            and receipt["reconciliation"] == saved["reconciliation"]
        )
        count = saved.get("count", 1)
        assert receipt.get("count", 1) == count
        rate = count * RATES[saved["models"][0]]
        assert receipt["rate"] == rate
        assert (
            abs(receipt["ready_equivalent_usd"] - saved["ready_seconds"] * rate / 3600)
            < 1e-9
        )
        done = 0
        for row, job in zip(saved["outcomes"], receipt.get("renders", []), strict=True):
            for key in ("name", "seed", "model", "edge", "cold", "seconds", "state"):
                assert job[key] == row[key], (label, row["name"], key)
            assert job.get("refs", []) == row.get("views", row.get("refs", []))
            if job["state"] != "complete":
                continue
            filename = row["name"] + ".png"
            target = f"images/{label}/{filename}"
            assert target not in images
            digest = row.get("sha256") or saved["artifacts"][filename]
            assert receipt["artifacts"][filename] == digest, target
            images[target] = digest
            sources.update(job.get("refs", []))
            done += 1
        assert done == saved["completed"]
    assert sources <= set(images.values()), "Missing original reference"
    return images


def verify(path):
    known = trials()
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        assert len(names) == len(set(names))
        assert all(m.compress_type == zipfile.ZIP_STORED for m in archive.infolist())
        assert archive.getinfo("receipts.json").file_size < 8 * 1024**2
        assert archive.getinfo("SHA256SUMS").file_size < 1024**2
        index = {}
        for line in archive.read("SHA256SUMS").decode().splitlines():
            sha, member = line.split("  ", 1)
            assert member not in index and not member.startswith("/")
            assert "\\" not in member and ".." not in member.split("/")
            index[member] = sha
        assert index.keys() == set(names) - {"SHA256SUMS"}
        media = reconcile(known, json.loads(archive.read("receipts.json")))
        assert {k: v for k, v in index.items() if k.startswith("images/")} == media
        projects = json.loads((EVIDENCE / "restore.json").read_bytes())
        for name, result in projects.items():
            assert result["exact_document"] and result["exact_media"]
            assert index["projects/" + name] == result["sha256"]
        for filename, sha in index.items():
            with archive.open(filename) as stream:
                assert hashlib.file_digest(stream, "sha256").hexdigest() == sha, (
                    filename
                )
    print(
        len(known),
        "leases,",
        len(media),
        "original files,",
        len(projects),
        "portable samples verified",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    if not __debug__:
        parser.error("Verification requires assertions")
    verify(parser.parse_args().archive)
