"""Single-purpose private engineering probe. Execute only inside a dedicated signed QA rental."""
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from zipfile import ZipFile

ROOT = Path("/workspace/ComfyUI")
HARDWARE = {"tide":("RTX 4080 SUPER",1), "glass":("RTX 5080",1), "ember":("RTX 4090",1),
            "snow":("RTX 4090",4), "arc":("RTX 5080",5)}


def publish(work, name, data):
    path = work/name
    with path.open("x") as stream:
        json.dump(data, stream)
    os.link(path, ROOT/"output"/name)


def monitor(event, samples, count):
    while not event.is_set():
        try:
            rows = subprocess.run(["nvidia-smi","--query-gpu=temperature.gpu,utilization.gpu,memory.used,power.draw",
                                   "--format=csv,noheader,nounits"], capture_output=True, timeout=4,
                                  text=True, check=True).stdout.splitlines()
            if len(rows) == count:
                samples.append([[float(x) for x in line.split(",")] for line in rows])
        except (OSError,ValueError,subprocess.SubprocessError):
            return
        event.wait(2)


def experiment(work, report, stop):
    import torch
    import creator_inference as inference
    import creator_media as media
    import creator_timeline as timeline
    import av
    import PIL
    import numpy as np
    from fractions import Fraction
    from concurrent.futures import ThreadPoolExecutor
    model,count = HARDWARE[sys.argv[1]]
    report.update(torch=torch.__version__, av=av.__version__, pillow=PIL.__version__,
                  cuda=torch.version.cuda, count=torch.cuda.device_count())
    assert report["count"] == count
    names = [torch.cuda.get_device_name(i) for i in range(count)]
    assert names == ["NVIDIA GeForce "+model]*count
    report.update(gpu=model, state="models")
    samples = []
    threading.Thread(target=monitor,args=(stop,samples,count),daemon=True).start()
    with ZipFile(sys.argv[0]) as z:
        settings = json.loads(z.read("settings.json"))
        (work/"input").mkdir()
        for name in [inference.SPAN[2],inference.RIFE[2],"input/score.wav","input/surf.wav",
                     *(f"scene-{i:02d}.mp4" for i in range(1,7))]:
            (work/name).write_bytes(z.read(name))
    torch.set_num_threads(2)
    roots = {pin:work for pin in (inference.SPAN, inference.RIFE)}
    engines = []
    for i in range(count):
        assert torch.cuda.mem_get_info(i)[0] >= 8192*2**20
        torch.cuda.reset_peak_memory_stats(i)
        engines.append(inference.Engine(roots, device=f"cuda:{i}", tile=320, check=lambda:None))
        torch.cuda.synchronize(i)
    report["loading_seconds"] = [engine.metrics["load_seconds"] for engine in engines]
    report["state"] = "tiles"
    with av.open(str(work/"scene-01.mp4")) as source:
        frames = source.decode(video=0)
        a,b = (next(frames).to_image() for _ in range(2))
    engine = engines[0]
    def guard():
        if torch.cuda.max_memory_reserved(0) > 10240*2**20:
            raise RuntimeError("VRAM budget")
    engine.check = guard
    first = engine.render(a)
    engine.tile = 1024
    reference = engine.render(a)
    engine.tile = 320
    diff = np.abs(np.asarray(first,dtype=np.int16)-np.asarray(reference,dtype=np.int16))
    report.update(tile_delta_mean=float(diff.mean()),tile_delta_max=int(diff.max()))
    assert diff.mean() < .05 and diff.max() <= 3
    report["state"] = "parallel"
    def bench(i):
        with torch.cuda.device(i):
            for j in range(8):
                engines[i].render(a,b,Fraction(j+1,9))
    bench(0)
    started = time.monotonic()
    for _ in range(count):
        bench(0)
    report["serial_seconds"] = time.monotonic()-started
    if count > 1:
        with ThreadPoolExecutor(max_workers=count) as pool:
            list(pool.map(bench,range(count)))
            started = time.monotonic()
            list(pool.map(bench,range(count)))
            report["parallel_seconds"] = time.monotonic()-started
    report.update(state="encode",timings={})
    publish(work,"loaded.json",report)
    stress = sys.argv[2:] == ["--parallel-30"]
    assert not sys.argv[2:] or (stress and count in (4,5))
    workers = engines if stress else [engine]
    for device,worker in enumerate(workers):
        worker.metrics.update(intermediate_frames=0, upscaled_frames=0, cut_holds=0)
        def check(i=device):
            if torch.cuda.max_memory_reserved(i) > 10240*2**20:
                raise RuntimeError("Device memory budget")
        worker.check = check
    if stress:
        # Video-only tail for a bounded endurance run. Never use as a founder delivery.
        import uuid
        extra = []
        for clip in settings["layers"]:
            if clip["at"] < 188:
                extra.append(dict(clip,id=str(uuid.uuid4()),at=clip["at"]+292,
                                  duration=min(188-clip["at"],clip["duration"])))
        settings["layers"].extend(extra)
        settings["length"] = 1800
    report["lanes"] = len(workers)
    started = time.monotonic()
    def progress(n,total):
        if n in (300,900,1095,total):
            report["timings"][str(n)] = time.monotonic()-started
            publish(work,f"at-{n}.json",report)
    # This is the verified edit. Retain the last transition, timing and both original stems.
    settings["edit"].update(max_mbps=32, provenance=json.dumps(dict(research=True, tier=sys.argv[1], endurance=stress,
        models=[inference.RIFE[1],inference.SPAN[1]], source="832x468@16", crf=19)))
    frames = timeline.ordered_frames(settings,work,work,guard,workers)
    result = media.encode_mp4([],work/"review.mp4",(3840,2160),60,guard,edit=settings["edit"],
        audio_root=work,composition=(settings["length"],frames),progress=progress)
    for name in ("intermediate_frames","upscaled_frames","cut_holds"):
        engine.metrics[name] = sum(worker.metrics[name] for worker in workers)
    report.update(output=result,metrics=engine.metrics,seconds=time.monotonic()-started,
                  peak_reserved_mib=[torch.cuda.max_memory_reserved(i)/2**20 for i in range(count)],
                  peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
                  sha256=hashlib.sha256((work/"review.mp4").read_bytes()).hexdigest())
    if samples:
        raw = np.array(samples)
        report.update(samples=len(samples),peak_c=raw[:,:,0].max(axis=0).tolist(),
                      mean_util=raw[:,:,1].mean(axis=0).tolist(),peak_used_mib=raw[:,:,2].max(axis=0).tolist(),
                      peak_power_w=raw[:,:,3].max(axis=0).tolist())
    os.link(work/"review.mp4",ROOT/"output"/"review.mp4")
    report.update(state="verified")


if __name__ == "__main__":
    if not __debug__ or not sys.flags.isolated or Path(sys.argv[0]) != ROOT/"input"/"phase27.zip":
        raise SystemExit(2)
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir="/workspace") as scratch:
        folder = Path(scratch)
        event = threading.Event()
        data = {"state":"prepare"}
        publish(folder,"started.json",data)
        try:
            experiment(folder,data,event)
        except Exception as error:
            data.update(failure=type(error).__name__,locations=[(Path(x.filename).name,x.lineno)
                        for x in traceback.extract_tb(error.__traceback__)[-6:]])
        finally:
            event.set()
            publish(folder,"result.json",data)
