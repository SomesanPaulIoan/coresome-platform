"""Independently compare two QA browser downloads. Input is strictly limited to this campaign."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

from coresome import creator_asset_zip as assets


def read(path, scope):
    assert not path.is_symlink() and path.stat().st_size <= assets.LIMIT
    with zipfile.ZipFile(path) as z:
        assert len(z.comment) == assets.COMMENT and z.comment.startswith(assets.MAGIC)
        assert all(
            m.compress_type == zipfile.ZIP_STORED
            and m.file_size == m.compress_size
            and m.file_size <= 32000000
            for m in z.infolist()
        )
        raw = z.read("manifest.json")
        key = hashlib.sha256(raw).hexdigest()
        assert key == z.comment[8:72].decode()
        body = json.loads(raw)
        assert (
            body["format"] == assets.FORMAT
            and body["version"] == 1
            and body["scope"] == scope
        )
        assert z.namelist() == ["manifest.json"] + [
            "media/" + h + ".png" for h, size in body["files"]
        ]
        for h, size in body["files"]:
            png = z.read("media/" + h + ".png")
            assert (
                len(png) == size
                and hashlib.sha256(png).hexdigest() == h
                and png.startswith(b"\x89PNG\r\n\x1a\n")
            )
    return body, key


def compare(original, recovered):
    item, _ = read(original.parent / "Ari.zip", "selection")
    first, h = read(original, "project")
    second, _ = read(recovered, "project")
    assert first["files"] == second["files"] and len(first["files"]) >= 7
    a, b = first["project"], second["project"]
    assert a["id"] != b["id"] and b["imported_from"] == h
    assert a["layers"] and len(a["assets"]) >= 7
    for doc in (a, b):
        for k in ("id", "version", "saved", "imported_from"):
            doc.pop(k, None)
    assert a == b, [k for k in a.keys() | b.keys() if a.get(k) != b.get(k)]
    person, villa = a["creative"]["items"]
    assert item["project"]["creative"]["items"] == [person] and len(item["files"]) >= 2
    assert {h for h, _ in item["files"]} == {
        m["src"] for v in person["versions"] for m in v["media"]
    }
    assert person["kind"] == "Character" and villa["kind"] == "Property"
    assert villa["versions"][villa["cursor"]]["rooms"]
    assert all(
        len(entry["versions"]) >= 3
        and entry["versions"][entry["cursor"]]["media"][0]["approved"]
        for entry in (person, villa)
    )
    return {
        "archive_verified": True,
        "restored_exact": True,
        "document_sha256": hashlib.sha256(
            json.dumps(a, sort_keys=True).encode()
        ).hexdigest(),
        "verified_bytes": sum(size for _, size in first["files"]),
        "images": len(first["files"]),
        "profiles": 2,
        "versions": [len(entry["versions"]) for entry in (person, villa)],
        "layers": len(a["layers"]),
        "views": len(a["views"]),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("original", type=Path)
    p.add_argument("restored", type=Path)
    args = p.parse_args()
    if not __debug__:
        p.error("Assertions required")
    print(json.dumps(compare(args.original, args.restored), indent=2))
