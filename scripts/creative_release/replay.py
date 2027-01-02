"""Rehearse the editor against the real project store with recorded, synthetic QA media. No GPU."""

import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from scripts.creative.browser import ROOT, Browser, app, studio


class Replay(Browser):
    def do_POST(self):
        if self.path == "/app/proxy/api/creator/image/jobs":
            self.path = self.path.removeprefix("/app/proxy")
            return app.Handler.do_POST(self)
        return super().do_POST()


def configure():
    os.environ.update(
        CORESOME_COMFY_PROFILE="image",
        CORESOME_APPLICATION_KIND="comfyui",
        CORESOME_SELECTED_MODEL_ID=app.creator_capabilities.IMAGE_PRIMARY,
    )
    app._healthy = lambda: False
    app._application_config = lambda: {
        "image_studio": app.creator_capabilities.IMAGE_RELEASE,
        "image_device": "CPU editor fixture",
        "image_features": [
            "large",
            "creative",
            "portable",
            "qwen-edit",
            "creative-base",
            "zimage",
            "base",
        ],
        "image_models": [
            studio.FLUX,
            studio.SDXL,
            "flux2-klein-base-4b",
            "z-image-turbo-bf16",
            studio.qwen_edit.MODEL,
        ],
    }


def run(output, source):
    output.mkdir(mode=0o700)
    configure()
    key = os.urandom(32)
    for mode in ("create", "isolate", "restore"):
        with tempfile.TemporaryDirectory() as work:
            app.WORKSPACE = Path(work)
            app.COMFY_BASE = Path(work) / "ComfyUI"
            for folder in ("input", "output"):
                (app.COMFY_BASE / folder).mkdir(parents=True)
            app.IMAGES = None
            store = app._images()
            frames = iter(
                [
                    "mira0",
                    "mira1",
                    "mira2",
                    "mira3",
                    "leo0",
                    "leo1",
                    "nara0",
                    "nara1",
                    "nara2",
                    "sol0",
                    "sol1",
                    "sol2",
                    "casa0",
                ]
            )
            store.run = lambda job, store=store, frames=frames: store.save_image(
                studio.decode((source / (next(frames) + ".png")).read_bytes())
            )
            with app.Server(("127.0.0.1", 0), Replay) as server:
                server.key = app.WORKSPACE / "test.key"
                server.key.write_bytes(os.urandom(32) if mode == "isolate" else key)
                server.key.chmod(0o600)
                server.inputs = {}
                server.uploads = {}
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    subprocess.run(
                        [
                            "node",
                            "web/e2e/creative-replay.mjs",
                            str(server.server_port),
                            mode,
                            str(output.resolve()),
                            str(output.resolve() / "create/Campaign.zip"),
                            str(
                                source.resolve()
                                / ("mira3.png" if mode == "restore" else "casa1.png")
                            ),
                        ],
                        check=True,
                        cwd=ROOT,
                    )
                finally:
                    server.shutdown()


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
