"""Loopback-only test of editor retiming with a real, isolated queue, imported PCM and saved edits."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

from scripts.phase25.editor_test import Fixture, CreatorQueue, app, ROOT
from scripts.phase298.retiming import readback, fixture


def run(folder, engine, width, reference, legacy=False):
    folder.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as work:
        base = Path(work)
        queue = CreatorQueue(base/"ComfyUI", None, None)
        app._creator = lambda: queue
        try:
            project = queue.save_project(dict(title="Coastal light", request_id=str(uuid.uuid4()),
                scenes=[dict(id=str(uuid.uuid4()))], canvas={"aspect": "16:9"},
                timeline=dict(schema=1, fps=24, clips=[], tracks={})))
            fixture(base/"markers")
            for src in [base/"markers/clock.mp4", reference]:
                path = queue.base/"input"/src.name
                shutil.copyfile(src, path)
                job = queue.import_video(dict(id=project["id"], version=project["version"],
                    file=path.name, request_id=str(uuid.uuid4())))
                for _ in range(600):
                    job = queue.get_job(job["id"])
                    if job["state"] in ("failed", "completed"):
                        break
                    time.sleep(.1)
                assert job["state"] == "completed", job.get("error")
                if src.name == "clock.mp4":
                    clock = job
            if legacy:
                # The pre-fix project stored a rate without a source out point
                # and a separate, normal-speed WAV at the same position.
                project["timeline"]["clips"] = [
                    dict(id=str(uuid.uuid4()), asset=clock["id"], track="video", at=0, duration=240,
                         framing="contain", speed=.5),
                    dict(id=str(uuid.uuid4()), file=clock["output"]["audio_file"], track="audio",
                         at=0, duration=240, offset=0)]
                project = queue.save_project(dict(project, request_id=str(uuid.uuid4())))
            with app.Server(("127.0.0.1", 0), Fixture) as server:
                server.inputs = {"/ComfyUI/input/"+p.name: p for p in (queue.base/"input").iterdir()}
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    subprocess.run(["node", "web/e2e/phase298.mjs", str(server.server_port), str(folder.resolve()),
                                    engine, str(width), project["id"], "legacy" if legacy else "new"], cwd=ROOT, check=True)
                    for _ in range(600):
                        exports = [j for j in queue.snapshot()["jobs"] if j["kind"] == "timeline"]
                        if len(exports)==3 and all(j["state"] in ("completed", "failed") for j in exports):
                            break
                        time.sleep(.1)
                    assert len(exports) == 3 and all(j["state"] == "completed" for j in exports), [j.get("error") for j in exports]
                    selected, move, export = sorted(exports, key=lambda x:x["output"]["frames"])
                    import av
                    clip = folder/"selection.mp4"
                    shutil.copyfile(queue.outputs/selected["output"]["filename"], clip)
                    with av.open(str(clip)) as file:
                        v = file.streams.video[0]
                        assert not file.streams.audio and v.frames == 120 and v.duration*v.time_base == 5
                        frames = []
                        for f in file.decode(video=0):
                            pix = f.reformat(width=320, height=180, format="gray").to_ndarray()
                            frames.append(sum(1<<n for n in range(8) if pix[148, 36+34*n]>128))
                        assert frames == list(range(0, 238, 2)) + [239]
                    target = folder/"timeline.mp4"
                    shutil.copyfile(queue.outputs/export["output"]["filename"], target)
                    ids, row = readback(target)
                    assert ids == [n//2 for n in range(480)] and abs(row["cue_s"]-10) < .05, row
                    row["selection"] = dict(seconds=5, frames=len(frames), last=frames[-1], audio=False)
                    from PIL import Image
                    import numpy as np
                    path = folder/"framing.mp4"
                    shutil.copyfile(queue.outputs/move["output"]["filename"], path)
                    errors = []
                    def pixels(im):
                        return np.asarray(im.convert("RGB").resize((192,108)), dtype=np.float32)
                    with av.open(str(path)) as clip:
                        assert clip.streams.video[0].frames == 161
                        for i, frame in enumerate(clip.decode(video=0)):
                            if i in (0, 80, 160):
                                with Image.open(folder/f"canvas-{i}.png") as canvas:
                                    errors.append(round(float(abs(pixels(canvas)-pixels(frame.to_image())).mean()),3))
                    assert len(errors)==3 and max(errors)<6, errors
                    row["framing"] = dict(frames=161, inspected=[0,80,160], canvas_mae_rgb=errors)
                    (folder/"readback.json").write_text(json.dumps(row, indent=2)+"\n")
                    print("Verified queue MP4", row, flush=True)
                finally:
                    server.shutdown()
        finally:
            queue.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("engine", choices=["chrome", "firefox", "webkit"])
    parser.add_argument("width", type=int)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--legacy", action="store_true")
    args = parser.parse_args()
    run(args.folder, args.engine, args.width, args.reference, args.legacy)
