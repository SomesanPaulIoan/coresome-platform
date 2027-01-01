"""Build only from the original scheduler receipts and immutable render files.

The review installation creates a fresh lab owner by default. A separate template
build uses only byte-pinned synthetic examples with no owner or transfer secrets.
"""

import argparse
import copy
import hashlib
import json
import os
import shutil
import tempfile
import uuid
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

from coresome import application_server as app
from coresome import image_studio as studio
from gateway.server import project_receipt
from scripts.creative.briefs import PICKS, ROOM_PICKS, ROOMS
from scripts.phase28_4.browser import picture, project


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def workspace(path):
    base = path / "ComfyUI"
    for folder in ("input", "output"):
        (base / folder).mkdir(parents=True, mode=0o700, exist_ok=True)
    return studio.Store(
        base,
        app,
        [studio.FLUX, studio.SDXL],
        features=["creative", "large", "portable"],
    )


def uid():
    return uuid.uuid4().hex


def seed(source, store, scene):
    renders = {}
    for folder in ["anchors", "campaign", "interiors", "rooms", "studies"]:
        trial = json.loads((source / folder / "trial.json").read_bytes())
        assert (
            trial["storage_released"]
            and trial["mining_restored"]
            and not trial["guard"]
        )
        for row in trial["renders"]:
            assert row["state"] == "complete"
            name = row["name"]
            f = source / folder / (name + ".png")
            assert digest(f) == trial["artifacts"][f.name]
            settings = {k: row[k] for k in ("prompt", "seed", "model")}
            settings.update(
                width=row["edge"],
                height=row["edge"],
                steps=4,
                references=row.get("refs", []),
                operation="generate",
            )
            renders[name] = picture(
                store,
                f,
                name,
                settings=settings,
                seconds=row["seconds"],
                collection=folder,
            )
    for _, file, sha in [*PICKS.values(), *ROOM_PICKS.values()]:
        assert renders[file]["src"] == sha

    def media(names, room="", accepted=()):
        return [
            {
                "src": renders[n]["src"],
                "room": room,
                "role": "proposal",
                "view": label,
                "approved": n in accepted,
            }
            for n, label in names.items()
        ]

    def profile(kind, name, brief, fields, refs, rooms=None):
        version = {
            "id": uid(),
            "label": "First selection",
            "brief": brief,
            "fields": fields,
            "rooms": rooms or [],
            "media": refs,
        }
        return {
            "id": uid(),
            "cursor": 0,
            "name": name,
            "kind": kind,
            "versions": [version],
        }

    def revise(item, label, refs):
        v = copy.deepcopy(item["versions"][-1])
        v.update(id=uid(), label=label)
        v["media"].extend(refs)
        item["versions"].append(v)
        item["cursor"] += 1
        return v

    mira = profile(
        "Character",
        "Mira",
        "Fictional adult model with freckles across the nose.",
        {
            "Adult age": "32",
            "Eyes": "Amber",
            "Hair": "Short black bob with cropped fringe",
            "Accessories": "Sculptural gold hoops",
        },
        media({"mira0": "Frontal portrait"}, accepted=["mira0"]),
    )
    revise(
        mira,
        "Profile studies",
        media(
            {
                "A03": "Left profile",
                "A04": "Right profile",
                "A05": "Three quarters",
                "A11": "Neutral full length",
                "A10": "Back view",
                "A12": "Laughter",
                "A07": "Wardrobe",
            },
            accepted=["A03", "A04", "A11"],
        ),
    )
    copper = copy.deepcopy(mira)
    copper.update(id=uid(), name="MiraCopper")
    version = revise(
        copper, "Copper waves", media({"A06": "Copper hair"}, accepted=["A06"])
    )
    version["fields"]["Hair"] = "Long copper waves"
    version["media"] = version["media"][-1:]
    leo = profile(
        "Character",
        "Leo",
        "Fictional adult man with a square jaw and short beard.",
        {"Hair": "Dark short curls", "Wardrobe": "Navy linen"},
        media({"leo1": "Portrait"}, accepted=["leo1"]),
    )
    sol = profile(
        "Vehicle",
        "Sol",
        "Original compact sports coupe.",
        {
            "Colour": "Persimmon orange",
            "Wheels": "Silver multi-spoke",
            "Body": "Sweeping black glass canopy",
        },
        media({"sol1": "Three quarters"}, accepted=["sol1"]),
    )
    revise(
        sol,
        "Coast road",
        media(
            {
                "D00": "Front",
                "D01": "Side",
                "D02": "Rear",
                "D04": "Wheel detail",
                "D05": "Blue study",
            },
            accepted=["D01"],
        ),
    )
    nara = profile(
        "Product",
        "Nara",
        "Wide emerald glass bottle with chamfered shoulders.",
        {
            "Materials": "Emerald glass, brass",
            "Brand and lettering": "NARA",
            "Shape": "Spherical stopper",
        },
        media({"nara0": "Product master"}, accepted=["nara0"]),
    )
    revise(
        nara,
        "Summer campaign",
        media(
            {"E01": "Silk", "E06": "Shallow water", "E07": "Brass", "E08": "Lacquer"}
        ),
    )
    place = profile(
        "Environment",
        "Costa",
        "Mediterranean location study.",
        {"Location": "Marbella"},
        media({scene: "Location master"}, accepted=[scene]),
    )
    villa = profile(
        "Property",
        "CasaMarea",
        "Mediterranean villa in Marbella overlooking the sea.",
        {
            "Floors": "2",
            "Style": "Contemporary Mediterranean",
            "Materials": "Limestone, walnut and travertine",
            "Palette": "Ivory and bronze",
            "Geometry": "Deep circular opening in the upper volume",
            "Landscaping": "Olive tree and infinity pool",
        },
        media({"casa1": "Pool elevation"}, accepted=["casa1"]),
    )
    v = revise(
        villa,
        "Evening and interiors",
        media(
            {
                "C01": "Night",
                "C04": "Aerial concept",
                "C05": "Sunset",
                "C00": "Street study",
            },
            accepted=["C01"],
        ),
    )
    links = [
        ("Salon", "Dining"),
        ("Dining", "Kitchen"),
        ("Salon", "Office"),
        ("Suite", "Spa"),
        ("Gym", "Spa"),
    ]
    ids = {name: uid() for name in ROOM_PICKS}
    spaces = []
    for name, room in ids.items():
        fields = {
            "Palette": "Warm ivory and walnut",
            "Materials": "Travertine and oak",
            "Camera": "Eye level",
        }
        neighbors = [ids[b if a == name else a] for a, b in links if name in (a, b)]
        v["rooms"].append(
            {
                "name": name,
                "id": room,
                "floor": "Upper" if name in ("Gym", "Suite", "Spa") else "Ground",
                "brief": ROOMS[name],
                "fields": fields,
                "connects": neighbors,
            }
        )
        label = "Room" + name
        views = {label: name + " master"}
        if "View" + name + "0" in renders:
            views.update(
                {
                    "View" + name + "0": "Second angle attempt",
                    "View" + name + "1": "Warm evening study",
                }
            )
        v["media"].extend(media(views, room, [label]))
        spaces.append(
            profile(
                "Interior",
                name,
                ROOMS[name],
                {"Materials": fields["Materials"], "Palette": fields["Palette"]},
                media(views, accepted=[label]),
            )
        )
    profiles = [mira, copper, leo, villa, sol, nara, place, *spaces]
    doc = project(
        store,
        "Costa de la Luz",
        list(renders.values()),
        index=list(renders).index("F00"),
        creative={"schema": 1, "items": profiles},
    )
    # Editable overlay and independently hashed selection mask, not a flattened montage.
    mask = Image.new("RGBA", (1024, 1024))
    ImageDraw.Draw(mask).rectangle((48, 70, 710, 196), fill="white")
    doc["mask"] = store.save_image(mask)["src"]
    doc["layers"].append(
        {
            "id": uid(),
            "name": "Campaign title",
            "type": "text",
            "x": 50,
            "y": 72,
            "w": 760,
            "h": 120,
            "text": "COSTA DE LA LUZ",
            "align": "left",
            "size": 52,
            "font": "serif",
            "color": "#ffffff",
            "opacity": 1,
            "angle": 0,
            "blend": "source-over",
            "adjust": {},
        }
    )
    doc["settings"]["prompt"] = (
        "@Mira and @Leo on the terrace of @CasaMarea at golden hour"
    )
    doc["views"] = {
        "composition": {
            k: copy.deepcopy(doc[k])
            for k in ("width", "height", "layers", "mask", "original")
        }
    }
    doc.update(store.save(doc))
    essential = copy.deepcopy(doc)
    del essential["creative"]
    essential["settings"]["prompt"] = "A golden hour campaign on the Costa del Sol"
    essential.update(id=uid(), version=0, title="Costa de la Luz · Gallery")
    essential.update(store.save(essential))
    compact = copy.deepcopy(doc)
    compact.update(id=uid(), version=0, title="Mira · Editorial")
    compact["creative"]["items"] = [mira]
    compact["assets"] = [
        renders[x] for x in ("mira0", "A03", "A04", "A05", "A11", "A10", "A12", "A07")
    ]
    compact["activeAsset"] = renders["A07"]["assetId"]
    compact["layers"][0].update(src=renders["A07"]["src"], name="Wardrobe")
    compact["original"] = renders["A07"]["src"]
    compact["layers"][1]["text"] = "MIRA"
    compact["settings"]["prompt"] = (
        "@Mira photographed in soft window light in Barcelona."
    )
    compact["views"]["composition"]["layers"] = copy.deepcopy(compact["layers"])
    compact["views"]["composition"]["original"] = compact["original"]
    compact.update(store.save(compact))

    def request(d, **extra):
        return dict(id=d["id"], version=d["version"], format="coresome-assets", **extra)

    return {
        "Mira.zip": request(compact),
        "CasaMarea.zip": request(doc, selection=[villa["id"]]),
        "Cast.zip": request(doc, selection=[mira["id"], leo["id"], copper["id"]]),
        "Costa.zip": request(doc),
        "Gallery.csproject": {"id": essential["id"], "version": essential["version"]},
    }


def prepare(source, work, scene):
    work.mkdir(mode=0o700)
    store = workspace(work)
    outputs = seed(source, store, scene)
    prepared = {
        name: dict(req, **store.archive(req, "prepare"))
        for name, req in outputs.items()
    }
    (work / "inventory.json").write_text(json.dumps(prepared, indent=2))


def export(work, out, *, samples=False):
    out.mkdir(mode=0o700)
    store = workspace(work)
    payload = json.loads((work / "inventory.json").read_text())
    key = os.urandom(32)
    checks = {}
    for name, info in payload.items():
        sha = info["digest"]
        if samples:
            if not name.endswith(".zip"):
                continue
            assert studio.creator_asset_zip.SAMPLES[name] == sha
        seal = project_receipt(key, "offline-review", sha)
        req = dict(info, seal=seal)
        result = store.archive(req, "export")
        path = out / name
        shutil.copyfile(store.base / "output" / result["filename"], path)
        if samples:
            with path.open("r+b") as f:
                f.seek(-136, 2)
                f.write(studio.creator_asset_zip.SAMPLE_MAGIC + sha.encode() * 2)
            seal = project_receipt(key, "new-owner", sha)
        with tempfile.TemporaryDirectory() as temp:
            dest = workspace(Path(temp))
            shutil.copyfile(path, dest.base / "input" / path.name)
            body = {"file": name, "digest": sha, "seal": seal}
            preview = dest.archive(body, "inspect")
            assert dest.list_projects() == []
            recovered = dest.archive(dict(body, confirm=True), "import")
            restored = dest.project(recovered["id"])
            original = store.project(info["id"])
            original.pop("missing")
            if name.endswith(".zip"):
                with zipfile.ZipFile(path) as archive:
                    assert archive.testzip() is None
                original = studio.creator_asset_zip.subset(
                    studio, original, req.get("selection")
                )
            assert not restored.pop("missing") and restored.pop("imported_from") == sha
            for doc in (original, restored):
                for k in ("id", "saved", "version"):
                    doc.pop(k, None)
            assert original == restored
            for src in studio.validate_project(dest.project(recovered["id"])):
                assert (
                    digest(dest.root / (src + ".png"))
                    == src
                    == digest(store.root / (src + ".png"))
                )
            checks[name] = {
                "sha256": digest(path),
                "bytes": path.stat().st_size,
                "files": info["files"],
                "preview": preview,
                "exact_media": True,
                "exact_document": True,
                "owner": "sample" if samples else "laboratory",
            }
            print(name, info["files"], "verified", flush=True)
    (out / "restore.json").write_text(json.dumps(checks, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--scene", choices=["Set0", "Set1", "Set2"], required=True)
    args = parser.parse_args()
    os.umask(0o077)
    prepare(args.source, args.work, args.scene)
    export(args.work, args.out)
