"""Private loopback QA with the actual Store, editor, gateway receipt builder and CPU Resolve."""

import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import uuid
import zipfile
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome.application_bridge import _prepare_headers
from gateway.server import Handler, project_receipt
from scripts.phase28.browser import Editor, app, studio

SESSION = dict(
    user_id="lab",
    application_kind="comfyui",
    authorization_id="test",
    deployment_id="fixture",
    workspace_path_id="lab",
)


def budget(seconds):
    return dict(
        instance_hourly_usd=0.2,
        estimated_cost_usd=round(seconds * 0.2 / 3600, 8),
        available_credit_usd=5,
        estimated_remaining_seconds=90000,
    )


class ExportLab(Editor):
    def do_GET(self):
        path = urlsplit(self.path)
        if path.path == "/app/creator-budget":
            return self._json(200, budget(int(parse_qs(path.query).get("seconds", [0])[0])))
        return super().do_GET()

    def do_POST(self):
        if self.path == "/app/files/uploads/init":
            return self._json(200, dict(offset=0))
        if self.path.startswith("/app/proxy/api/creator/portable/") or self.path.endswith("/exports/start"):
            payload = self._body(4096)
            self.path = self.path.removeprefix("/app/proxy")
            client = SimpleNamespace(
                authorize=lambda *a, **kw: dict(SESSION, active=True, creator_budget=budget(kw["seconds"]))
            )
            gateway = SimpleNamespace(
                command="POST",
                headers=self.headers,
                config={
                    "creator_transfer_key_file": str(self.server.key),
                    "creator_portability": {"enabled": True, "allow_account_ids": ["lab"]},
                },
                runtime=SimpleNamespace(commercial=client, authorize=lambda *a, **kw: {"active": True}),
            )
            wire = Handler._application_request_bytes(
                gateway, SESSION, urlsplit("/workspace/lab/proxy" + self.path), upgrade=False, body=payload
            )
            for line in _prepare_headers(wire.split(b"\r\n\r\n", 1)[0]).decode().split("\r\n"):
                if line.startswith(("X-Project-Receipt:", "X-Image-Export-Seconds:")):
                    name, value = line.split(": ")
                    self.headers[name] = value
            self.rfile = io.BytesIO(payload)
            return app.Handler.do_POST(self)
        return super().do_POST()

    def do_PUT(self):
        # The lab accepts one bounded signed archive under a fixed local name.
        if not self.path.startswith("/app/files/uploads/"):
            return self._json(404, {})
        query = parse_qs(urlsplit(self.path).query)
        path = app.COMFY_BASE / "input" / "recovery.csproject"
        with path.open("ab") as stream:
            assert stream.tell() == int(query["offset"][0]) and stream.tell() <= 512 * 1024**2
            stream.write(self._body(4 * 1024**2))
            return self._json(
                200,
                dict(offset=stream.tell(), finalized=query["final"] == ["true"], entry={"name": path.name}),
            )


def new_id():
    return uuid.uuid4().hex


def picture(store, path, name, **extra):
    raw = path.read_bytes()
    image = studio.decode(raw, master=True)
    src = hashlib.sha256(raw).hexdigest()
    store.store_png(src, raw, image)
    return dict(assetId=new_id(), src=src, name=name, width=image.width, height=image.height, **extra)


def project(store, title, assets, index=0, **extra):
    asset = assets[index]
    layer = dict(
        id=new_id(),
        type="image",
        name=asset["name"],
        src=asset["src"],
        x=0,
        y=0,
        w=asset["width"],
        h=asset["height"],
        angle=0,
        opacity=1,
        blend="source-over",
        adjust={},
    )
    doc = dict(
        id=new_id(),
        schema=1,
        version=0,
        title=title,
        assets=assets,
        activeAsset=asset["assetId"],
        original=asset["src"],
        width=asset["width"],
        height=asset["height"],
        layers=[layer],
        seen=[],
        settings=dict(
            model=studio.FLUX,
            prompt="",
            negative="",
            cfg=7,
            steps=25,
            strength=0.65,
            seed="",
            count=1,
            width=1024,
            height=1024,
            quality="Balanced",
            ratio="1:1",
            variations="",
        ),
    )
    doc.update(extra)
    doc.update(store.save(doc))
    return doc


def seed(store, sources, large):
    batch = []
    for i in range(100):
        im = Image.new("RGBA", (1024 + i, 1280) if large else (384 + i, 352), (i, 42, 255 - i, 255))
        im.putpixel((0, 0), (0, 0, 0, 0))
        batch.append(
            dict(store.save_image(im), assetId=new_id(), name=["Sun", "sun.png", "../Sun", "Sun (2)"][i % 4])
        )
    series = project(store, "Color studies", batch)
    native = picture(store, sources / "Resolve/Villa-native.png", "Villa")
    assets = [native]
    receipt = json.loads((ROOT / "docs/evidence/phase28-2/browser/masters2.json").read_bytes())
    assert native["src"] == receipt["original"]
    for edge in (4096, 8192):
        name = f"master-{edge}.png"
        a = picture(
            store,
            sources / "Resolve" / name,
            f"Villa {edge}",
            source=native["src"],
            settings=dict(
                source=native["src"],
                operation="enhance",
                edge=edge,
                intensity=90,
                profile="preserve",
                restore=False,
            ),
        )
        assert a["src"] == next(r["sha256"] for r in receipt["files"] if r["name"] == name)
        assets.append(a)
    masters = project(store, "Villa masters", assets)
    shore = picture(store, sources / "Retouch/beach.png", "Coast")
    bottle = picture(store, sources / "Retouch/perfume.png", "Eau de parfum")
    cutout = picture(
        store,
        sources / "Retouch/cutout.png",
        "Glass cutout",
        source=bottle["src"],
        settings=dict(operation="segment"),
    )
    panorama = picture(
        store,
        sources / "Retouch/expanded.png",
        "Panorama",
        source=shore["src"],
        settings=dict(operation="expand"),
    )
    mask = store.save_image(Image.new("RGBA", (1024, 1024), (0, 0, 0, 0)))
    campaign = project(store, "Summer collection", [bottle, cutout, panorama, shore], 3, mask=mask["src"])
    return series, masters, campaign


def verify(out, store, docs, runs, engine):
    series, masters, campaign = docs
    receipt = json.loads((out / "browser.json").read_bytes())
    assert not receipt["errors"] and not any(x["violations"] for x in receipt["axe"])
    decoded = {}
    for name in receipt["downloads"]:
        path = out / name
        with path.open("rb") as f:
            decoded[name] = dict(
                bytes=path.stat().st_size, sha256=hashlib.file_digest(f, "sha256").hexdigest()
            )
        if path.suffix == ".zip":
            with zipfile.ZipFile(path) as archive:
                files = archive.namelist()
                assert len(files) == len(set(n.casefold() for n in files))
                assert not any("/" in n or "\\" in n for n in files)
                decoded[name]["members"] = len(files)
                assert archive.testzip() is None
                if name.startswith("batch-"):
                    count = int(path.stem.split("-")[1])
                    assert len(files) == count
                    for a, member in zip(series["assets"][:count], files, strict=True):
                        raw = archive.read(member)
                        assert hashlib.sha256(raw).hexdigest() == a["src"]
                        with Image.open(io.BytesIO(raw)) as im:
                            im.load()
                            assert im.size == (a["width"], a["height"])
                if name == "retry.zip":
                    assert len(files) == 100
                    for a, member in zip(series["assets"], files, strict=True):
                        with Image.open(io.BytesIO(archive.read(member))) as im:
                            assert im.format == "TIFF" and im.size == (a["width"], a["height"])
                            assert im.convert("RGBA").tobytes() == store.image(a["src"]).tobytes()
                if name == "collection.zip":
                    assert len(files) == 5
                    assert [hashlib.sha256(archive.read(p)).hexdigest() for p in files[:4]] == [
                        a["src"] for a in campaign["assets"]
                    ]
                    assert (
                        hashlib.sha256(archive.read(files[-1])).hexdigest()
                        == decoded["layered.png"]["sha256"]
                    )
                if name == "selected.zip":
                    assert [hashlib.sha256(archive.read(p)).hexdigest() for p in files] == [
                        campaign["assets"][i]["src"] for i in (0, 3)
                    ]
                if name == "neural.zip":
                    assert len(files) == 1
                    with Image.open(io.BytesIO(archive.read(files[0]))) as im:
                        im.load()
                        assert im.size == (3840, 2880)
        elif path.suffix != ".csproject":
            with Image.open(path) as im:
                im.load()
                assert im.format.lower() == path.suffix[1:]
                decoded[name].update(size=im.size, format=im.format)
                if name.startswith("cutout."):
                    ref = store.image(campaign["assets"][1]["src"])
                    assert im.size == ref.size
                    if im.format == "JPEG":
                        white = Image.new("RGB", im.size, "white")
                        white.paste(ref, mask=ref.getchannel("A"))
                        error = ImageStat.Stat(ImageChops.difference(white, im.convert("RGB"))).mean
                        assert max(error) < 4
                        decoded[name]["channel_mae"] = error
                    else:
                        assert im.convert("RGBA").tobytes() == ref.tobytes()
                        assert im.getchannel("A").getextrema() == (0, 255)
                if name == "layered.png":
                    assert hashlib.sha256(im.convert("RGBA").tobytes()).hexdigest() == receipt["canvas"]
                if name.startswith("resolve-"):
                    assert decoded[name]["sha256"] == masters["assets"][1 if im.width == 4096 else 2]["src"]
    assert decoded["redownload.png"] == decoded["layered.png"]
    assert decoded["inspected.png"] == decoded["resolve-8192.png"]
    original = store.project(campaign["id"])
    restored = next(
        store.project(p["id"]) for p in store.list_projects() if p["id"] not in [d["id"] for d in docs]
    )
    with (out / "summer.csproject").open("rb") as stream:
        digest = stream.read(72)[8:].decode()
        stream.seek(0)
        saved = store._inspect(
            stream,
            dict(
                digest=digest, seal=project_receipt((app.WORKSPACE / "test.key").read_bytes(), "lab", digest)
            ),
            False,
        )
    for key in ("assets", "layers", "views", "activeAsset", "settings", "mask"):
        assert original.get(key) == saved.get(key), key
    assert len(saved["views"]) == 1 and not restored["missing"]
    sheet = (
        restored
        if restored["activeAsset"] == campaign["activeAsset"]
        else restored["views"][campaign["activeAsset"]]
    )
    assert sheet["layers"] == saved["views"][campaign["activeAsset"]]["layers"]
    assert sheet["mask"] == campaign["mask"] and restored["assets"] == original["assets"]
    try:
        store.archive(
            dict(
                digest=digest,
                file="recovery.csproject",
                seal=project_receipt((app.WORKSPACE / "test.key").read_bytes(), "another-owner", digest),
            ),
            "inspect",
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Wrong account accepted")
    assert len(runs) == (1 if engine == "chrome" else 0)
    assert store.project(series["id"])["assets"] == series["assets"]
    assert store.project(masters["id"])["assets"] == masters["assets"]
    assert not store.jobs
    report = dict(
        backend="isolated workspace",
        hardware="CPU Resolve plus recorded GPU masters",
        runs=runs,
        signed_recovery=True,
        wrong_owner_rejected=True,
        decoded=decoded,
        **receipt,
    )
    (out / "verified.json").write_text(json.dumps(report, indent=2) + "\n")
    print(engine, "verified", len(decoded), "downloads,", len(runs), "new neural jobs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("sources", type=Path)
    parser.add_argument("engine", choices=["chrome", "firefox", "webkit"])
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True)
    os.environ.update(
        CORESOME_COMFY_PROFILE="image",
        CORESOME_APPLICATION_KIND="comfyui",
        CORESOME_SELECTED_MODEL_ID=app.creator_capabilities.IMAGE_PRIMARY,
    )
    app._application_config = lambda: dict(
        image_studio=app.creator_capabilities.IMAGE_RELEASE,
        image_device="Export lab",
        image_features=["enhance", "photo", "ultra", "large", "segment", "resolve", "portable"],
        image_models=[studio.FLUX, studio.SDXL],
    )
    app._healthy = lambda: False
    with tempfile.TemporaryDirectory() as work:
        app.WORKSPACE = Path(work)
        app.COMFY_BASE = Path(work) / "ComfyUI"
        for folder in ("input", "output"):
            (app.COMFY_BASE / folder).mkdir(parents=True)
        app.IMAGES = None
        store = app._images()
        docs = seed(store, args.sources, args.engine == "chrome")
        runs = []

        def run(job):
            import torch

            from coresome import creator_resolve

            torch.set_num_threads(2)
            s = job["settings"]
            assert s["profile"] == "preserve" and s["operation"] == "enhance"

            def check():
                if job.get("cancel"):
                    raise InterruptedError

            def progress(done, total):
                job["inference_percent"] = 100 * done // total

            result, stats = creator_resolve.resolve(
                store.image(s["source"]),
                s["edge"],
                s["profile"],
                s["intensity"],
                device="cpu",
                tile=256,
                check=check,
                progress=progress,
            )
            runs.append(dict(edge=s["edge"], source=s["source"], **stats))
            return store.save_image(result, master=True)

        store.run = run
        with app.Server(("127.0.0.1", 0), ExportLab) as server:
            server.key = app.WORKSPACE / "test.key"
            server.key.write_bytes(os.urandom(32))
            server.key.chmod(0o600)
            server.inputs = {}
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                subprocess.run(
                    [
                        "node",
                        "web/e2e/phase284-export.mjs",
                        str(server.server_port),
                        str(args.out.resolve()),
                        args.engine,
                    ],
                    check=True,
                    cwd=ROOT,
                )
                verify(args.out, store, docs, runs, args.engine)
            finally:
                server.shutdown()


if __name__ == "__main__":
    main()
