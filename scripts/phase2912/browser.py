"""Loopback-only local-take browser walkthrough. No GPU or account emulation."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import secrets
import zipfile
import hashlib

from scripts.phase25.editor_test import Fixture, CreatorQueue, app, ROOT


class LocalFixture(Fixture):
    def _json(self, status, payload):
        if self.path == "/app/proxy/api/meta" and status == 200:
            payload["creator_studio"].update(project_portability=True, asset_packages=True,
                music=dict(name="Original score",seconds=[15,30,60]))
        return super()._json(status, payload)

    def do_POST(self):
        if self.path in ("/app/proxy/api/creator/portable/prepare","/app/proxy/api/creator/portable/export"):
            self.path = self.path.removeprefix("/app/proxy")
            # Loopback fixture only. Gateway owner binding has separate integration tests.
            self.headers["X-Project-Receipt"] = self.server.test_seal
            return app.Handler.do_POST(self)
        if self.path == "/app/proxy/api/creator/projects/local-edit":
            self.path = self.path.removeprefix("/app/proxy")
            return app.Handler.do_POST(self)
        return super().do_POST()


def run(folder, engine, width, reference):
    folder.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as work:
        queue = CreatorQueue(Path(work)/"ComfyUI", None, None, local_edits=True)
        app._creator = lambda: queue
        app._application_config = lambda: dict(creator_portability=True,creator_asset_packages=True)
        try:
            project = queue.save_project(dict(title="Shoreline", request_id=str(uuid.uuid4()),
                scenes=[dict(id=str(uuid.uuid4()))], canvas={"aspect": "16:9"},
                timeline=dict(schema=1, fps=24, clips=[], tracks={})))
            path = queue.base/"input"/"Coast.mp4"
            shutil.copyfile(reference, path)
            job = queue.import_video(dict(id=project["id"], version=project["version"],
                file=path.name, request_id=str(uuid.uuid4())))
            for _ in range(600):
                job = queue.get_job(job["id"])
                if job["state"] in ("failed", "completed"):
                    break
                time.sleep(.1)
            assert job["state"] == "completed", job.get("error")
            with app.Server(("127.0.0.1", 0), LocalFixture) as server:
                server.test_seal = secrets.token_hex(32)
                server.inputs = {"/ComfyUI/input/"+path.name: path}
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    subprocess.run(["node", "web/e2e/phase2912.mjs", str(server.server_port), str(folder.resolve()),
                                    engine, str(width), project["id"]], cwd=ROOT, check=True, timeout=100)
                finally:
                    server.shutdown()
                    for row in queue.snapshot()["jobs"]:
                        print(row["kind"], row["state"], row.get("error"))
            archive, = queue.outputs.parent.glob("media-*.zip")
            project_copy, = queue.outputs.parent.glob("project-*.csproject")
            assert project_copy.stat().st_size>1000
            with zipfile.ZipFile(archive) as package:
                entries = json.loads(package.read("index.json"))
                assert len([e for e in entries if e["file"].endswith(".mp4")])==2
                for entry in entries:
                    with package.open(entry["file"]) as f:
                        assert hashlib.file_digest(f,"sha256").hexdigest()==entry["sha256"]
            edit, = [j for j in queue.snapshot()["jobs"] if j["settings"].get("local_edit")]
            assert edit["state"] == "completed" and edit["output"]["frames"] == 72
            shutil.copyfile(queue.outputs/edit["output"]["filename"], folder/"changed.mp4")
            (folder/"tracking.json").write_text(json.dumps(edit["output"]["tracking"], indent=2))
        finally:
            queue.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("engine", choices=["chrome", "firefox", "webkit"])
    p.add_argument("width", type=int)
    p.add_argument("reference", type=Path)
    run(**vars(p.parse_args()))
