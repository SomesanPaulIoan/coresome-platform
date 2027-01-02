"""Loopback only. Exercise the editor and gateway receipt code on original qualification media."""

import argparse
import os
import subprocess
import tempfile
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from scripts.phase28_4.browser import ROOT, ExportLab, app, picture, project, studio


class Browser(ExportLab):
    def do_POST(self):
        if self.path == "/app/files/uploads/init":
            payload = studio.parse(self._body(4096))
            upload_id = studio.key(payload["upload_id"])
            name, size = payload["name"], payload["size"]
            import re

            assert re.fullmatch(r"Assets-[a-f0-9]{64}\.zip", name)
            assert payload["directory"] == "input" and 0 < size < 513 * 1024**2
            uploads = self.server.uploads
            entry = uploads.setdefault(upload_id, [name, size, 0])
            assert entry[:2] == [name, size]
            return self._json(200, {"offset": entry[2], "max_chunk_bytes": 1024**2})
        if self.path == "/app/proxy/api/creator/image/jobs":
            # Validate the browser request against the live Store without starting a GPU worker.
            settings = app._images().validate_request(
                studio.parse(self._body(studio.MAX_PROJECT))
            )
            self.server.checked.append(
                (settings["model"], len(settings.get("references", [])))
            )
            return self._json(200, {"validated": True})
        return super().do_POST()

    def do_GET(self):
        if urlsplit(self.path).path == "/app/coresome-assets.js":
            file = ROOT / "gateway/static/coresome-assets.js"
            with file.open("rb") as f:
                return self._serve_stream(f, file.name)
        return super().do_GET()

    def do_PUT(self):
        if not self.path.startswith("/app/files/uploads/"):
            return self._json(404, {})
        query = parse_qs(urlsplit(self.path).query)
        upload_id = studio.key(urlsplit(self.path).path.rsplit("/", 1)[1])
        entry = self.server.uploads[upload_id]
        assert query["name"] == [entry[0]]
        path = app.COMFY_BASE / "input" / (upload_id + ".zip")
        with path.open("wb" if query["offset"] == ["0"] else "ab") as stream:
            assert (
                stream.tell() == int(query["offset"][0]) == entry[2]
                and stream.tell() < 513 * 1024**2
            )
            stream.write(self._body(4 * 1024**2))
            entry[2] = stream.tell()
            assert entry[2] <= entry[1]
            assert (query["final"] == ["true"]) == (entry[2] == entry[1])
            return self._json(
                200,
                {
                    "offset": stream.tell(),
                    "finalized": query["final"] == ["true"],
                    "entry": {"name": path.name},
                },
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("engine", choices=["chrome", "firefox", "webkit"])
    parser.add_argument("--templates", type=Path)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True)
    os.environ.update(
        CORESOME_COMFY_PROFILE="image",
        CORESOME_APPLICATION_KIND="comfyui",
        CORESOME_SELECTED_MODEL_ID=app.creator_capabilities.IMAGE_PRIMARY,
    )
    app._healthy = lambda: False
    features = ["enhance", "large", "portable", "creative"]
    app._application_config = lambda: {
        "image_studio": app.creator_capabilities.IMAGE_RELEASE,
        "image_device": "Editor lab",
        "image_features": features,
        "image_models": [studio.FLUX, studio.SDXL],
    }
    with tempfile.TemporaryDirectory() as work:
        app.WORKSPACE = Path(work)
        app.COMFY_BASE = Path(work) / "ComfyUI"
        for folder in ("input", "output"):
            (app.COMFY_BASE / folder).mkdir(parents=True)
        app.IMAGES = None
        store = app._images()
        project(
            store,
            "Costa de la Luz",
            [
                picture(store, args.source / (n + ".png"), n)
                for n in ("mira0", "casa1", "nara0", "sol1")
            ],
        )
        with app.Server(("127.0.0.1", 0), Browser) as server:
            server.key = app.WORKSPACE / "test.key"
            server.key.write_bytes(os.urandom(32))
            server.key.chmod(0o600)
            server.inputs = {}
            server.checked = []
            server.uploads = {}
            store.models += (studio.qwen_edit.MODEL,)
            store.features |= {"qwen-edit"}
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                subprocess.run(
                    [
                        "node",
                        "web/e2e/coresome-assets.mjs",
                        str(server.server_port),
                        str(args.out.resolve()),
                        str(args.source.resolve()),
                        args.engine,
                        str(args.templates.resolve()) if args.templates else "",
                    ],
                    check=True,
                    cwd=ROOT,
                )
                assert len(store.list_projects()) == (4 if args.templates else 2)
                assert (
                    server.checked
                    == [(studio.qwen_edit.MODEL, 1)] * 4
                    + [
                        (studio.qwen_edit.MODEL, 2),
                        (studio.FLUX, 1),
                        (studio.FLUX, 2),
                    ]
                    + [(studio.FLUX, 0)] * 4
                    + [(studio.qwen_edit.MODEL, 1)] * 2
                )
            finally:
                server.shutdown()


if __name__ == "__main__":
    main()
