"""Build an offline founder screening from verified local movies, without the assignment key."""
import argparse
import json
from pathlib import Path
import re
import zipfile

from scripts.phase30.safepoint import digest, write_new
from scripts.phase30.verify import verify_video
from scripts.phase30profile.blind import package
from scripts.phase30profile.receipts import require
from scripts.phase30profile.stride import REFERENCE

STUDIES = (
    ("01", "ABC", "LongCat · precizie", "2 × RTX 4090", "rig2-2-cat-pair"),
    ("02", "AB", "LongCat Dual · 4090", "2 × RTX 4090", "rig2-buffer"),
    ("03", "AB", "LongCat Dual · 5080", "2 × RTX 5080", "rig3-guided-b"),
    ("04b", "ABC", "Wan · din text", "3 × RTX 5080", "rig4-3-t2v-pair"),
    ("05", "ABC", "Wan · imagine · 5080", "3 × RTX 5080", "rig3-3-i2v-pair"),
    ("06", "ABC", "Wan · imagine · 4090", "2 × RTX 4090", "rig2-2-i2v-pair"),
)
HERE = Path(__file__).parent
RECORDS = HERE.resolve().parents[1] / "docs/evidence/phase30"
# Preserve the first four extracted archives. Rebuild navigation only in the new room.
EARLY_PAGES = {
    "01": "5b146dd47ad1b860c65968725a9b71ffd5d63f1aa974a7bc7d02fe20baef699a",
    "02": "b4df314e6590370e92412df79ef9f270e6af9787891400e2a7065a81e47b2a40",
    "03": "562407a64351ac5096c1043d936e36f2b237210893bd9c354a8f5109c8413376",
    "04b": "26cbb3e5188dd4322f94f55bd6c00743a9872d6feac3d03acbac1f3a40f3fff4",
}


def read(path):
    require(path.is_file() and not path.is_symlink() and not path.parent.is_symlink(), "Invalid source path")
    return path.read_bytes()


def manifest(folder, expected):
    result = {}
    for line in read(folder / "SHA256SUMS").decode().splitlines():
        sha, name = line.split("  ", 1)
        require(name in expected and name not in result and re.fullmatch("[0-9a-f]{64}", sha),
                "Unexpected manifest entry")
        result[name] = sha
    require(set(result) == expected, "Missing file")
    return result


def study_manifest(folder, expected):
    """Also check the full source archive when publishing only the small preview."""
    entries = manifest(folder, expected)
    source = folder.with_suffix(".zip")
    require(source.is_file() and not source.is_symlink(), "Missing study archive")
    with zipfile.ZipFile(source) as archive:
        require(sorted(archive.namelist()) == sorted(expected | {"SHA256SUMS"}), "Unexpected archive member")
        for name in sorted(expected | {"SHA256SUMS"}):
            item = archive.getinfo(name)
            require(item.file_size <= 100 * 1024 * 1024, "Unexpected study member size")
            sha = digest(archive.read(item))
            require(sha == digest(read(folder / name)) and (name == "SHA256SUMS" or sha == entries[name]),
                    "Study changed since original review")
    return entries


def subpage(codes, fingerprint):
    text = read(HERE / "blind.html").decode()
    source = text.replace("__CODES__", codes).replace("__GROUPS__", json.dumps(["01", "02"]))
    source = source.replace("__ROOM__", fingerprint[:12])
    start = 'if(location.hash==="#02")group.value="02";\ngroup.onchange();'
    require(source.count("group.onchange();") == 1, "Review navigation changed")
    return source.encode(), source.replace("group.onchange();", start).encode()


def build(root, dest, *, include_i2v, compact, include_pair=False):
    parent = root / "Profile"
    require(not include_pair or include_i2v, "Review both I2V trials together")
    require(not root.is_symlink() and not parent.is_symlink() and not dest.is_symlink() and
            not dest.exists() and not dest.with_suffix(".zip").exists(), "Require a fresh destination")
    dest.mkdir(mode=0o700)
    hashes, items = {}, []

    def store(name, data):
        require(name not in hashes and not Path(name).is_absolute() and ".." not in Path(name).parts,
                "Invalid output file")
        path = dest / name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        write_new(path, data)
        hashes[name] = digest(data)

    def film(path, name, sha, count, rate, size):
        data = read(path)
        require(digest(data) == sha, "Changed movie")
        info = verify_video(path, count, rate, list(size))
        require(info["sha256"] == sha and not info["repeats"], "Changed clock or repeated picture")
        store(name, data)

    for fps in ((30,) if compact else (30, 15)):
        filename, sha = REFERENCE[fps]
        count = 150 if fps == 30 else 76
        file = f"Masterpiece/{fps}.mp4"
        film(root / "rig2-opening" / filename, file, sha, count, fps, (1920, 1080))
        desc = ("Deschiderea aprobată. 4 × RTX 4090. Durata redării este de cinci secunde."
                if fps == 30 else "Sursa nativă păstrează și cadrul de sprijin pentru ultima interpolare.")
        items.append(dict(title=f"Masterpiece · {fps} FPS", desc=desc, fps=fps, count=count, file=file))

    for number, codes, label, cards, folder in STUDIES:
        if (number == "05" and not include_i2v) or (number == "06" and not include_pair):
            continue
        source = parent / ("Study-" + number)
        trial = (parent if len(codes) == 3 else root.parent / "LongCatDual") / folder
        evidence = json.loads(read(trial / "Review/verified.json"))
        checksum = digest(read(trial / "trial.json"))
        require(evidence["receipt_sha256"] == checksum, "Review does not match trial")
        receipt_pairs = {}
        variants = ("bf16", "mixed", "fp8") if len(codes) == 3 else ("dual", "step16")
        pending = {f"{arm}-{seed}" for arm in variants for seed in (31100, 72103)}
        for row in evidence["runs"]:
            if row["diagnostic"]:
                continue
            require(row["name"] in pending, "Unexpected or repeated trial")
            pending.remove(row["name"])
            receipt = json.loads(read(trial / "Review" / (row["name"] + ".json")))
            require(receipt["native"]["source_sha256"] == row["video"]["sha256"] and
                    receipt["method"] == "RIFE 4.26 symmetric FP32 CPU" and receipt["spatial_scale"] == 1,
                    "Unexpected presentation method")
            key = (receipt["native"]["sha256"], receipt["playback"]["video"]["sha256"])
            require(key not in receipt_pairs, "Indistinguishable trial files")
            receipt_pairs[key] = row["name"].split("-")[1]
        require(not pending, "Missing trial")
        groups = ("01", "02")
        names = {f"{g}/{a}-{k}.mp4" for g in groups for a in codes for k in ("native", "play")}
        lookup = study_manifest(source, names | {f"{g}/{codes}.mp4" for g in groups} | {"index.html"})
        prior, page = subpage(codes, checksum)
        require(lookup["index.html"] in {digest(prior), EARLY_PAGES.get(number)} and
                checksum[:12].encode() in read(source / "index.html"), "Unexpected study page")
        if not compact:
            store(number + "/index.html", page)
        for group in groups:
            key = f"{group}/{codes}.mp4"
            target = f"{number}/{key}"
            film(source / key, target, lookup[key], 30, 30, (960 * len(codes), 540))
            seeds = set()
            for arm in codes:
                pair = [f"{group}/{arm}-{kind}.mp4" for kind in ("native", "play")]
                hashes_pair = tuple(lookup[k] for k in pair)
                require(hashes_pair in receipt_pairs, "Duplicate or unverified candidate")
                seeds.add(receipt_pairs.pop(hashes_pair))
                if not compact:
                    native_count = 17 if number in ("04b", "05", "06") else 16
                    for k, count, fps in zip(pair, (native_count, 30), (15, 30), strict=True):
                        film(source / k, number + "/" + k, lookup[k], count, fps, (1920, 1080))
            require(seeds == {"31100" if group == "01" else "72103"}, "Mismatched seeds")
            grid = " · ".join(codes)
            desc = f"{cards}  /  Proba {group}. De la stânga la dreapta, {grid}. "
            desc += ("Fără imagine de referință." if number == "04b" else "Cu imaginea de referință.")
            items.append(dict(title=f"{label} · {group}", file=target, count=30, fps=30, desc=desc,
                              room=None if compact else f"{number}/index.html#{group}"))
        require(not receipt_pairs, "Incomplete screen")

    sample = parent / "rig2-2-cat-prefix"
    grid = sample / "comparison.mp4"
    report = json.loads(read(sample / "audit.json"))
    prefix = json.loads(read(RECORDS / "rig2-prefix.json"))
    require(prefix["receipt_sha256"] == report["receipt_sha256"] == digest(read(sample / "trial.json")),
            "Wrong prefix control")
    film(grid, "Continuity.mp4", prefix["comparison_sha256"], 30, 30, (2880, 540))
    items.append(dict(title="Mersul · context temporal", file="Continuity.mp4", fps=30, count=30,
                      desc="Stânga — deschiderea aprobată. Centru — proba scurtă cu același seed. "
                           "Dreapta — proba scurtă cu zgomotul inițial extras din grila lungă."))
    if not compact:
        c = parent / "Control-48GiB"
        expected = {f"{seed}/{base}-{fps}.mp4" for seed in (31100, 72103) for fps in (15, 30)
                    for base in ("2x4090", "3x5080", "compare")}
        control = manifest(c, expected | {"Citeste.txt"})
        for j, seed in enumerate((31100, 72103), 1):
            key = f"{seed}/compare-30.mp4"
            target = f"Hardware/{j}.mp4"
            film(c / key, target, control[key], 30, 30, (3840, 1080))
            items.append(dict(title=f"48 GB · proba 0{j}", file=target, fps=30, count=30,
                              desc="Stânga — 2 × RTX 4090. Dreapta — 3 × RTX 5080. Același decodor pe CPU. "
                                   "Imaginea inițială a fost codificată separat pe fiecare rig."))
    page = read(HERE / "collection.html").decode()
    if compact:
        page = page.replace("Salvează evaluarea înainte de a închide fila.",
                            "Arhiva integrală include fișierele individuale și votul anonim.")
    store("index.html", page.replace("__ITEMS__", json.dumps(items, ensure_ascii=False)).encode())
    write_new(dest / "SHA256SUMS", "".join(f"{h}  {n}\n" for n, h in sorted(hashes.items())).encode())
    package(dest, dest.with_suffix(".zip"))
    print(dest.name, len(items), len(hashes), digest(read(dest.with_suffix(".zip"))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--i2v", action="store_true")
    parser.add_argument("--pair", action="store_true", help="Include the matched I2V pair and trio")
    parser.add_argument("--compact", action="store_true")
    options = parser.parse_args()
    build(options.root, options.dest, include_i2v=options.i2v or options.pair,
          include_pair=options.pair, compact=options.compact)
