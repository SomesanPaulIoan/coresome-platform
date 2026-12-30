"""Loopback product-header checks using the installed gateway assets and real editor stores."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from urllib.parse import urlsplit

from coresome import creator_capabilities as caps
from coresome.creator_queue import CreatorQueue
from scripts.phase25.editor_test import Fixture
from scripts.phase28.browser import Editor, app, studio


class Workspace(Editor):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path.startswith("/app/") and path[5:] in {
            "application.js", "application.html", "image-studio.js", "creator-studio.js", ""
        }:
            asset = self.server.assets / (path[5:] or "application.html")
            with asset.open("rb") as stream:
                return self._serve_stream(stream, asset.name)
        if path == "/app/proxy/api/meta" and self.server.product == "video":
            return Fixture.do_GET(self)
        return super().do_GET()


def run(product, source, output, mode):
    with tempfile.TemporaryDirectory() as work:
        app.WORKSPACE = Path(work)
        app.COMFY_BASE = app.WORKSPACE / "ComfyUI"
        app.IMAGES = None
        queue = CreatorQueue(app.COMFY_BASE, None, None)
        app._creator = lambda: queue
        app._healthy = lambda: False
        os.environ.update(CORESOME_COMFY_PROFILE="image", CORESOME_APPLICATION_KIND="comfyui",
                          CORESOME_SELECTED_MODEL_ID=caps.IMAGE_PRIMARY)
        app._application_config = lambda: dict(
            image_studio=caps.IMAGE_RELEASE, image_device="Browser QA", image_features=["enhance"],
            image_models=[studio.FLUX, studio.SDXL],
        ) if product == "image" else {}
        try:
            with app.Server(("127.0.0.1",0), Workspace) as server:
                server.inputs, server.assets, server.product = {}, Path(source), product
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    subprocess.run(["node","web/e2e/phase285-headers.mjs",str(server.server_port),
                                    output, product, mode], check=True)
                finally:
                    server.shutdown()
        finally:
            queue.close()


if __name__ == "__main__":
    for kind in ("image", "video", "standalone"):
        run(kind, *sys.argv[1:])
