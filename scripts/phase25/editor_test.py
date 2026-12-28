"""Loopback-only test harness for the real queue, media decoder and exporter. No GPU or login emulation."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import application_server as app, creator_capabilities as caps
from coresome.creator_queue import CreatorQueue


class Fixture(app.Handler):
    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path.startswith("/app/proxy/api/creator/"):
            self.path = self.path.removeprefix("/app/proxy")
            return super().do_GET()
        if path == "/app/proxy/api/meta":
            controls = caps.studio_controls(caps.WAN, storyboard=False, voices=[])
            controls.update(timeline_schema=1, models=caps.model_registry(caps.WAN, [caps.WAN], lambda _: True))
            return self._json(200, dict(kind="comfyui", name="Creator Studio", profile="video", creator_studio=controls,
                selected_model_id=caps.WAN, upstream_healthy=True, workflows=["text_to_video","image_to_video"],
                models=[dict(id=caps.WAN, state="ready", name=controls["name"], workflows=["text_to_video","image_to_video"])]))
        if path == "/app/files/list":
            return self._json(200, {"entries": [dict(type="file",path=key,name=path.name)
                                                for key,path in self.server.inputs.items()]})
        if path == "/app/files/download":
            key = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("path", [""])[0]
            if key in self.server.inputs:
                with self.server.inputs[key].open("rb") as stream:
                    return self._serve_stream(stream,self.server.inputs[key].name)
            return self._json(404, {})
        if path == "/app/creator-planners":
            return self._json(200, {"providers":[]})
        if path == "/app/creator-budget":
            return self._json(200, {})
        name = path.removeprefix("/app/") or "application.html"
        if name in ("application.html","application.js","application-theme-init.js","creator-studio.js","creator-editor.js"):
            target = ROOT / "gateway/static" / name
        elif name.startswith("brand/") and Path(name).parent == Path("brand") and name.endswith(".svg"):
            target = ROOT / "gateway/static" / name
        else:
            return self._json(404, {})
        with target.open("rb") as stream:
            self._serve_stream(stream,target.name)

    def do_POST(self):
        if self.path not in ("/app/proxy/api/creator/projects/save","/app/proxy/api/creator/projects/export-timeline"):
            return self._json(403, {"error":"This harness only edits and exports local test media."})
        self.path = self.path.removeprefix("/app/proxy")
        super().do_POST()


def main():
    with tempfile.TemporaryDirectory() as work:
        queue = CreatorQueue(Path(work) / "ComfyUI", None, None)
        app._creator = lambda: queue
        try:
            music = queue.base / "input" / "Dawn.wav"
            ada = "--ada" in sys.argv[3:]
            logo = music.with_name("Coresome.png")
            sources = [ROOT / "docs/evidence/phase21-2/wan-a14b-managed.mp4"]
            if len(sys.argv)>2:
                evidence=Path(sys.argv[2])
                folder = evidence / ("ada2" if ada else "switch2")
                sources=[folder/name for name in ("sample.mp4","extension-5.mp4","master.mp4")]
                shutil.copyfile((folder if ada else evidence/"music")/"music.wav", music)
                if ada:
                    shutil.copyfile(ROOT/"web/public/brand/coresome-horizontal-dark.png", logo)
            project = queue.save_project(dict(title="Studio import test",request_id=str(uuid.uuid4()),
                scenes=[{"id":str(uuid.uuid4())}],canvas={"aspect":"16:9"}))
            for index, source in enumerate(sources):
                path = queue.base / "input" / ("Coast " + str(index+1) + ".mp4")
                shutil.copyfile(source, path)
                job = queue.import_video(dict(id=project["id"],version=project["version"],file=path.name,request_id=str(uuid.uuid4())))
                for _ in range(300):
                    job = queue.get_job(job["id"])
                    if job["state"] in ("failed","completed"):
                        break
                    time.sleep(.1)
                assert job["state"] == "completed", job.get("error")
            with app.Server(("127.0.0.1",0),Fixture) as server:
                server.inputs = {"/ComfyUI/input/" + path.name: path for path in (music, logo) if path.is_file()}
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    subprocess.run(["node","web/e2e/phase25-editor.mjs",str(server.server_port),sys.argv[1],
                                    str(len(sources)), "ada" if ada else "standard"],cwd=ROOT,check=True)
                    if len(sources) == 3:
                        import av
                        import numpy as np
                        exported = next(j for j in queue.snapshot()["jobs"] if j["kind"]=="timeline")
                        output=Path(sys.argv[1])/"browser-test.mp4"
                        # Record the saved edit decisions separately from the account-sealed portable format.
                        settings = exported["settings"]
                        edit = queue.project(settings["project_id"])["timeline"]
                        exported_clips = settings["layers"]
                        (output.parent/"edit.json").write_text(json.dumps({
                            "source": "isolated browser QA", "fps": settings["clock"], "layers": exported_clips,
                            "audio": settings["edit"]["audio"], "sources": settings["sources"],
                            "subtitles":settings["edit"]["captions"], "subsequent_stress_test_clips":len(edit["clips"])
                        },indent=2)+"\n")
                        with queue.open_media(exported["id"], "video")[0] as src, output.open("wb") as target:
                            shutil.copyfileobj(src,target)
                        with av.open(str(output)) as movie:
                            video, audio = movie.streams.video[0], movie.streams.audio[0]
                            assert (video.codec_context.name,audio.codec_context.name)==("h264","aac")
                            assert (video.width,video.height,video.average_rate)==(1920,1080,24)
                            ticks=[f.pts*f.time_base for f in movie.decode(video=0)]
                            assert len(ticks)==exported["settings"]["length"]
                            assert all(t*24==n for n,t in enumerate(ticks))
                        with av.open(str(output)) as movie:
                            blocks=list(movie.decode(audio=0))
                            assert blocks[0].pts==0
                            seconds=sum(b.samples/b.sample_rate for b in blocks)
                            assert abs(seconds-len(ticks)/24)<.03
                            peak=max(float(np.abs(b.to_ndarray()).max()) for b in blocks)
                            assert .001<peak<1
                        print(json.dumps(dict(audio_seconds=seconds,video_seconds=len(ticks)/24,peak=peak)))
                finally:
                    server.shutdown()
        finally:
            queue.close()


if __name__ == "__main__":
    main()
