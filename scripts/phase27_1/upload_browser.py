"""Loopback test only. Real bridge writes, queue, inference and downloads, no login emulation."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
from urllib.parse import urlsplit, parse_qs

from coresome import workspace_bridge as bridge, creator_timeline as timeline
from scripts.phase27.browser import ROOT, Laboratory, Fixture, app, uid


class Upload(Fixture):
    def do_POST(self):
        if self.path == "/app/proxy/api/creator/projects/import-video":
            self.path = self.path.removeprefix("/app/proxy")
            return app.Handler.do_POST(self)
        if self.path != "/app/files/uploads/init":
            return super().do_POST()
        size = int(self.headers["Content-Length"])
        if not 0 < size <= 2048:
            return self._json(400, {})
        body = json.loads(self.rfile.read(size))
        key = bridge._upload_id(body["upload_id"])
        row = bridge._upload_status(self.server.fd, key)
        return self._json(201, dict(row, max_chunk_bytes=65536))

    def do_PUT(self):
        parsed = urlsplit(self.path)
        match = re.fullmatch(r"/app/files/uploads/([0-9a-f]{32})", parsed.path)
        if not match:
            return self._json(404, {})
        data = parse_qs(parsed.query)
        name = timeline.filename(data["name"][0], timeline.IMPORT_FORMATS)
        path = "/ComfyUI/input/" + name
        result = bridge._upload(
            self.server.fd,
            dict(
                upload_id=match[1],
                path=path,
                offset=data["offset"][0],
                length=int(self.headers["Content-Length"]),
                expected_size=data["size"][0],
                final=data["final"][0] == "true",
            ),
            self.rfile,
        )
        if result.get("finalized"):
            self.server.inputs[path] = self.server.root / path.lstrip("/")
        return self._json(200, result)


def run(args):
    with tempfile.TemporaryDirectory() as work:
        queue = Laboratory(Path(work) / "ComfyUI", None, None)
        queue.weights = args.weights
        app._creator = lambda: queue
        try:
            queue.save_project(dict(title="Review an upload", request_id=uid(), scenes=[dict(id=uid())]))
            args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
            with app.Server(("127.0.0.1", 0), Upload) as server:
                server.inputs = {}
                server.root = Path(work)
                server.fd = os.open(work, os.O_DIRECTORY | os.O_RDONLY)
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    subprocess.run(
                        [
                            "node",
                            "web/e2e/phase271-upload.mjs",
                            str(server.server_port),
                            str(args.output.resolve()),
                            str(args.source.resolve()),
                            args.browser,
                        ],
                        cwd=ROOT,
                        check=True,
                    )
                finally:
                    server.shutdown()
                    os.close(server.fd)
        finally:
            queue.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "weights", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("browser", choices=("chrome", "firefox", "webkit"))
    run(p.parse_args())
