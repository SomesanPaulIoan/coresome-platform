"""Seal only the named, reviewed founder assets. Keep credentials and worktrees out of the zip."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
from zipfile import ZipFile, ZIP_DEFLATED


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file for {path.name}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def include(root):
    for file in ("README.txt", "Review.html", "Ridge-4K60-RTX4080SUPER.mp4"):
        yield root / file
    for name in ("original", "baseline", "spatial", "motion", "combined"):
        yield root / (name + ".mp4")
        for ext in (".json", ".mp4"):
            yield root / "coastal-cuts" / (name + ext)
        if name != "original":
            yield root / "evidence" / (name + ".json")
    for n in range(5):
        yield root / "coastal-cuts" / f"{n}.png"
    for name in ("original", "baseline", "spatial", "motion", "combined", "Ridge-4K60-RTX4080SUPER"):
        for moment in ("1", "1-detail", "7-detail", "13", "17-detail"):
            yield root / "frames" / f"{name}-{moment}.png"
    for name in ("compare", "enhance-clip", "export-1440-dark", "export-390-dark", "export-390-light",
                 "export-820-light", "progress", "split", "split-mobile", "Review-viewer"):
        yield root / "browser" / (name + ".png")
    for name in ("Local-Studio-review.webm", "excerpt.mp4"):
        yield root / "browser" / name
    for name in ("acceptance", "cadence", "coast", "held-motion", "orders", "physical-playback",
                 "playback", "processing", "qualification", "regression", "roundtrip", "texture", "verified-review"):
        yield root / "evidence" / (name + ".json")
    for name in ("HARDWARE", "REVIEW", "MODELS", "STUDIO", "HANDOFF"):
        yield root / "docs" / f"PHASE_27_{name}.md"
    for name in ("Practical-RIFE-MIT.txt", "SPAN-Apache-2.0.txt"):
        yield root / "docs" / "licenses" / name


def package(root, destination):
    if root.is_symlink() or stat.S_IMODE(root.stat().st_mode) & 0o077:
        raise ValueError("Use a private review directory.")
    paths = sorted(include(root))
    for directory in {parent for path in paths for parent in path.parents if root in parent.parents}:
        if directory.is_symlink():
            raise ValueError("Symlinks are not supported in review packages.")
    checks = {p.relative_to(root).as_posix():digest(p) for p in paths}
    verified = json.loads((root / "evidence/verified-review.json").read_bytes())
    for name in ("original", "baseline", "spatial", "motion", "combined"):
        assert checks[name+".mp4"] == verified[name]["sha256"]
    physical = json.loads((root / "evidence/qualification.json").read_bytes())["trials"][0]
    assert physical["gpu"] == "RTX 4080 SUPER" and physical["decoded_frames"] == 1095
    assert checks["Ridge-4K60-RTX4080SUPER.mp4"] == physical["sha256"]
    excerpt = json.loads((root / "evidence/acceptance.json").read_bytes())
    assert not excerpt["production"] and checks["browser/excerpt.mp4"] == excerpt["output"]["sha256"]
    manifest = "".join(f"{sha}  {name}\n" for name,sha in checks.items())
    # No overwrite of an existing package or unrelated path.
    with destination.open("xb") as stream, ZipFile(stream,"w",compression=ZIP_DEFLATED,compresslevel=2) as z:
        for path in paths:
            z.write(path, path.relative_to(root).as_posix())
        z.writestr("SHA256SUMS", manifest)
    with ZipFile(destination) as z:
        assert set(z.namelist()) == set(checks) | {"SHA256SUMS"} and z.testzip() is None
        for name,sha in checks.items():
            with z.open(name) as stream:
                assert hashlib.file_digest(stream, "sha256").hexdigest() == sha
    print(json.dumps(dict(files=len(paths),bytes=destination.stat().st_size,sha256=digest(destination))))


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("destination",type=Path)
    if not __debug__:
        parser.error("Verification requires assertions")
    args = parser.parse_args()
    package(args.root.absolute(),args.destination)
