"""Loopback-only editor exercise with real CPU inference. Never grants a production profile."""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import shutil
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
                                   presets=("balanced","fast","high"), modes=("spatial","motion","combined","restore"),
                                   restoration=("motion","spatial","combined"))

    @contextmanager
    def _enhancement_worker(self, job_id, settings, check):
        enhancement.check_dispatch(settings, self.get_job, self._enhancement_profile())
        mode = settings["enhancement"]["mode"]
        self._operation(job_id, "Loading models for offline CPU review")
        pins = enhancement.weights_for(mode, settings["enhancement"]["restore"])
        yield inference.Engine({pin:self.weights for pin in pins}, device="cpu", tile=320, check=check)


def uid():
    return str(uuid.uuid4())


def roundtrip(queue, work, output):
    from coresome import creator_portability as transfer
    from gateway.server import project_receipt
    result = next(j for j in queue.snapshot()["jobs"] if j["kind"]=="timeline")
    project_id = result["settings"]["project_id"]
    project = queue.project(project_id)
    original = project["timeline"]["clips"][0]["asset"]
    assert result["output"]["enhancement"]["original"] == original
    assert hashlib.sha256((output/"excerpt.mp4").read_bytes()).hexdigest() == result["output"]["sha256"]
    request = dict(id=project_id, version=project["version"], request_id=uid(),
                   options=result["settings"]["request"], title=result["settings"]["title"])
    assert queue.export_timeline(request)["id"] == result["id"]
    project["timeline"]["clips"][0]["asset"] = result["id"]
    project = queue.save_project(dict(project, request_id=uid()))
    body = dict(id=project_id, version=project["version"])
    digest = transfer.export(queue,body,prepare=True)["digest"]
    seal = dict(digest=digest,seal=project_receipt(b"A"*32,"one",digest))
    name = transfer.export(queue,dict(body,**seal))["filename"]
    (Path(work)/"other").mkdir()
    destination = CreatorQueue(Path(work)/"other"/"ComfyUI",None,None,start=False)
    try:
        shutil.copyfile(queue.base/"output"/name,destination.base/"input"/name)
        request = dict(seal,file=name,confirm=True)
        assert not transfer.restore(destination,request,inspect=True)["existing"]
        restored = destination.project(transfer.restore(destination,request)["id"])
        new_id = restored["timeline"]["clips"][0]["asset"]
        derivative = destination.get_job(new_id)["output"]
        source = derivative["enhancement"]["original"]
        assert source != original and new_id != result["id"] and source != new_id
        for new, old in ((source,original),(new_id,result["id"])):
            assert (destination.outputs/destination.get_job(new)["output"]["filename"]).read_bytes() == (
                queue.outputs/queue.get_job(old)["output"]["filename"]).read_bytes()
        assert transfer.restore(destination,request)["existing"]
        (output/"roundtrip.json").write_text(json.dumps(dict(same_account=True,verified_bytes=True,
            reuse=True, remapped=True, duplicate_import_idempotent=True)))
    finally:
        destination.close()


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
            roundtrip(queue,work,args.output)
        finally:
            queue.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("source","weights","output"):
        parser.add_argument(name,type=Path)
    if not __debug__:
        parser.error("Verification needs assertions")
    exercise(parser.parse_args())
