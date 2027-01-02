"""Prove a 100-image, ten-collection gallery survives a real browser transfer between two blank workspaces."""

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import threading
import zipfile
from pathlib import Path

from scripts.creative_release.replay import ROOT, Replay, app, configure
from scripts.phase28_4.browser import picture, project
from tests.test_coresome_assets import profile


def run(out, src):
    out.mkdir(mode=0o700)
    configure()
    key = os.urandom(32)
    for mode in ("original", "fresh"):
        with tempfile.TemporaryDirectory() as work:
            app.WORKSPACE = Path(work)
            app.COMFY_BASE = Path(work) / "ComfyUI"
            for folder in ("input", "output"):
                (app.COMFY_BASE / folder).mkdir(parents=True)
            app.IMAGES = None
            store = app._images()
            if mode == "original":
                items = []
                known = set()
                paths = [src / "anchors/mira0.png"] + [
                    p
                    for group in (
                        "campaign",
                        "qwen-portraits",
                        "anchors",
                        "matrix",
                        "base",
                        "base5080",
                        "matrix5080",
                        "base4090",
                    )
                    for p in sorted((src / group).glob("*.png"))
                ]
                for p in paths:
                    h = hashlib.sha256(p.read_bytes()).hexdigest()
                    if h in known:
                        continue
                    known.add(h)
                    items.append(
                        picture(
                            store,
                            p,
                            f"Frame {len(items) + 1:03d}",
                            collection=f"Set {len(items) // 10 + 1:02d}",
                        )
                    )
                    if len(items) == 100:
                        break
                assert len(items) == 100
                project(
                    store,
                    "Gallery QA",
                    items,
                    creative={"schema": 1, "items": [profile("Mira", items[0]["src"])]},
                )
            with app.Server(("127.0.0.1", 0), Replay) as server:
                server.key = app.WORKSPACE / "test.key"
                server.key.write_bytes(key)
                server.key.chmod(0o600)
                server.inputs = {}
                server.uploads = {}
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    subprocess.run(
                        [
                            "node",
                            "web/e2e/creative-series.mjs",
                            str(server.server_port),
                            mode,
                            str(out),
                        ],
                        check=True,
                        cwd=ROOT,
                    )
                finally:
                    server.shutdown()

    def read(mode):
        with zipfile.ZipFile(out / (mode + ".zip")) as z:
            assert z.testzip() is None
            raw = z.read("manifest.json")
            data = json.loads(raw)
            assert (
                len(data["files"]) == 100
                and len(data["project"]["assets"]) == 100
                and len(z.namelist()) == 101
            )
            for h, size in data["files"]:
                png = z.read("media/" + h + ".png")
                assert len(png) == size and hashlib.sha256(png).hexdigest() == h
            assert z.comment[8:72].decode() == hashlib.sha256(raw).hexdigest()
            for k in ("id", "saved", "imported_from", "version"):
                data["project"].pop(k, None)
            return data

    a, b = read("original"), read("fresh")
    assert a == b
    receipt = {
        "browser": "Chrome",
        "mode": "loopback editor, synthetic campaign files from different subjects",
        "files": 100,
        "collections": 10,
        "images_bytes": sum(size for _, size in a["files"]),
        "exact": True,
    }
    print(receipt, flush=True)
    (out / "result.json").write_text(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("campaign", type=Path)
    args = p.parse_args()
    if not __debug__:
        p.error("Assertions required")
    os.umask(0o077)
    run(args.out.resolve(), args.campaign.resolve())
