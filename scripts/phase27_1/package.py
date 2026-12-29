"""Package an explicit allowlist of private, verified review assets. Never collect login sessions."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/evidence/phase27-1"


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def package(work, destination):
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)

    def include(src, name, expected=None):
        target = destination / name
        if not src.is_file() or src.is_symlink() or target.exists():
            raise ValueError(f"Check source or duplicate name for {name}")
        if expected and digest(src) != expected:
            raise ValueError(f"Hash mismatch for {name}")
        target.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
        shutil.copyfile(src, target)
        if digest(src) != digest(target):
            raise ValueError(f"Copy mismatch for {name}")

    films = json.loads((EVIDENCE / "ridge.json").read_bytes())
    for name in ("original", "baseline", "fullhd", "spatial", "motion", "combined", "web", "mobile"):
        include(work / "review" / (name + ".mp4"), name + ".mp4", films[name]["sha256"])
    first = json.loads((EVIDENCE / "first-light.json").read_bytes())
    include(work / "review/first-light-review.mp4", "first-light-review.mp4", first["sha256"])
    for name in (
        "Review.html",
        "Review.png",
        "Review-mobile.png",
        "viewer.json",
        "mobile-poster.webp",
        "web-poster.webp",
    ):
        include(work / "review" / name, name)
    for name in ("baseline", "spatial", "combined", "previous", "first-light-review"):
        for second in [1, 3, 5] if name == "first-light-review" else [1, 7, 13, 17]:
            filename = f"{name}-{second}.png"
            include(work / "crops" / filename, "frames/" + filename)
    for label, trial in [
        ("1x4080super", "tide-1"),
        ("1x5080", "glass-1"),
        ("1x4090", "ember-3"),
        ("4x4090", "snow-1"),
        ("5x5080", "arc-1"),
    ]:
        result = json.loads((EVIDENCE / (label + ".json")).read_bytes())
        include(work / f"gpu-{trial}" / "review.mp4", "hardware/" + label + ".mp4", result["sha256"])
    for label, src in (("timeline", "browser4"), ("upload", "ux-chrome-6"), ("ridge-clip", "ux-ridge-2")):
        folder = work / src
        if label == "timeline":
            evidence = json.loads((folder / "acceptance.json").read_bytes())
            assert evidence["production"] is False and evidence["download"] and evidence["restore"]
            screenshots = [
                "compare",
                "enhance-clip",
                "export-1440-dark",
                "export-390-dark",
                "export-390-light",
                "export-820-light",
                "progress",
                "split-mobile",
                "split",
            ]
        else:
            evidence = json.loads((folder / "verified.json").read_bytes())
            assert evidence["production"] is False and evidence["errors"] == []
            screenshots = [
                "upload",
                "imported",
                *(key + str(width) for key in ("settings", "comparison") for width in (390, 820, 1440)),
            ]
            report = json.loads((folder / "delivery.json").read_bytes())
            include(folder / "result.mp4", f"local-editor/{label}/result.mp4", report["output"]["sha256"])
            include(folder / "delivery.json", f"local-editor/{label}/delivery.json")
        for key in screenshots:
            include(folder / (key + ".png"), f"local-editor/{label}/{key}.png")
        (recording,) = folder.glob("*.webm")
        include(recording, f"local-editor/{label}.webm")
    for w in (390, 768, 1440):
        include(work / f"home/home-{w}.png", f"production-unchanged/home-{w}.png")
    for src in sorted(EVIDENCE.glob("*.json")):
        include(src, src.relative_to(ROOT))
    for src in (ROOT / "docs").glob("PHASE_27_1_*.md"):
        include(src, src.relative_to(ROOT))
    for name in (
        "PHASE_27_MODELS.md",
        "PHASE_27_HARDWARE.md",
        "PHASE_25_4_CREATOR_STUDIO_REPORT.md",
        "licenses/Practical-RIFE-MIT.txt",
        "licenses/SPAN-Apache-2.0.txt",
        "evidence/phase27/orders.json",
    ):
        include(ROOT / "docs" / name, "docs/" + name)
    include(Path(__file__).with_name("README.txt"), "README.txt")
    entries = sorted(f for f in destination.rglob("*") if f.is_file())
    checks = destination / "SHA256SUMS"
    checks.write_text("".join(f"{digest(f)}  {f.relative_to(destination)}\n" for f in entries))
    archive = destination.with_name(destination.name + "-founder.zip")
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_STORED) as z:
        for path in [*entries, checks]:
            z.write(path, path.relative_to(destination.parent))
    with zipfile.ZipFile(archive) as z:
        if len(z.infolist()) != len(entries) + 1 or z.testzip():
            raise ValueError("Invalid archive")
    print(
        json.dumps(
            dict(files=len(entries) + 1, bytes=archive.stat().st_size, sha256=digest(archive)), indent=2
        )
    )


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("destination", type=Path)
    if not __debug__:
        parser.error("Verification needs assertions")
    args = parser.parse_args()
    package(args.work, args.destination)
