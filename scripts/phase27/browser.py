"""Loopback-only editor exercise with real CPU inference. Never grants a production profile."""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase25.editor_test import Fixture, app
from coresome import creator_inference as inference, creator_enhancement as enhancement, creator_media as media
from coresome.creator_queue import CreatorQueue


class Laboratory(CreatorQueue):
    def _enhancement_profile(self):
        return enhancement.Profile("offline", "CPU", 0, self.model, "offline",
                                   presets=("balanced","fast","high"))

    @contextmanager
    def _enhancement_worker(self, job_id, settings, check):
        enhancement.check_dispatch(settings, self.get_job, self._enhancement_profile())
        mode = settings["enhancement"]["mode"]
        self._operation(job_id, "Loading models for offline CPU review")
        pins = {"combined":(inference.SPAN,inference.RIFE), "spatial":(inference.SPAN,), "motion":(inference.RIFE,)}
        yield inference.Engine({pin:self.weights for pin in pins[mode]}, device="cpu", tile=320, check=check)


def uid():
    return str(uuid.uuid4())


def exercise(args):
    import av
    digest = json.loads((ROOT/"docs/evidence/phase25-4/mountain-provenance.json").read_text())["jobs"][0]["sha256"]
    if hashlib.sha256(args.source.read_bytes()).hexdigest() != digest:
        raise ValueError("Choose the verified Ridge opening take.")
    with tempfile.TemporaryDirectory() as work:
        queue = Laboratory(Path(work)/"ComfyUI",None,None)
        queue.weights = args.weights
        app._creator = lambda:queue
        try:
            p = queue.save_project(dict(title="Ridge · local review",request_id=uid(),scenes=[dict(id=uid())]))
            with queue.transaction():
                job = queue._enqueue("import",dict(title="Ridge excerpt",project_id=p["id"]))
                name = job["id"]+".mp4"
                # A five-frame excerpt for repeatable browser tests, never a founder delivery.
                with av.open(str(args.source)) as movie:
                    import itertools
                    result = media.encode_mp4([],queue.outputs/name,(832,468),16,lambda:None,
                                              composition=(5,itertools.islice(movie.decode(video=0),5)))
                job["output"] = dict(result,filename=name,url=f'api/creator/media/{job["id"]}/video')
                queue._finish(job,"completed")
            args.output.mkdir(mode=0o700,parents=True,exist_ok=False)
            with app.Server(("127.0.0.1",0),Fixture) as server:
                server.inputs={}
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    subprocess.run(["node","web/e2e/phase27-editor.mjs",str(server.server_port),str(args.output.resolve())],
                                   cwd=ROOT,check=True)
                finally:
                    server.shutdown()
        finally:
            queue.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("source","weights","output"):
        parser.add_argument(name,type=Path)
    exercise(parser.parse_args())
