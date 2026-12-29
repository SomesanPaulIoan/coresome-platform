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
        for name in [inference.RIFE[2],"input/score.wav","input/surf.wav",
                     *(f"scene-{i:02d}.mp4" for i in range(1,7))]:
            (work/name).write_bytes(z.read(name))
    torch.set_num_threads(2)
    roots = {pin:work for pin in (inference.DETAIL,inference.NOISE,inference.RIFE)}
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
    report.update(state="measure", trials=[])
    publish(work,"loaded.json",report)
    for i,worker in enumerate(engines):
        def check(device=i):
            if torch.cuda.max_memory_reserved(device)>10240*2**20:
                raise RuntimeError("Device memory budget")
        worker.check=check
    def trial(name,edge,fps,length,models):
        for i,worker in enumerate(engines):
            torch.cuda.reset_peak_memory_stats(i)
            worker.motion = inference.RIFE in models
            worker.spatial = inference.DETAIL in models or inference.NOISE in models
            worker.models={k:v for k,v in full[i].items() if k in models}
            for key in worker.metrics:
                worker.metrics[key]=0
        width,height=(832,468) if not edge else (edge*16//9,edge)
        cfg=dict(settings,output_width=width,output_height=height,fps=fps,length=length)
        cfg["edit"]=dict(settings["edit"],crf=19,max_mbps=26,provenance=json.dumps(dict(
            research=True,tier=sys.argv[1],models=[pin[1] for pin in models],source="832x468@16")))
        dest=work/(name+".mp4")
        started=time.monotonic()
        cpu=time.process_time()
        times={}
        def sample(n,total):
            if n in (5*fps,15*fps,length):
                times[n]=round(time.monotonic()-started,4)
        frames=timeline.ordered_frames(cfg,work,work,guard,engines)
        try:
            # Source tracks start at time zero. Do not mix clips outside a short test.
            cfg["edit"]["audio"]=[a for a in cfg["edit"]["audio"] if a["offset_ms"]*fps < 1000*length]
            result=media.encode_mp4([],dest,(width,height),fps,guard,edit=cfg["edit"],audio_root=work,
                composition=(length,frames),progress=sample)
        finally:
            frames.close()
        elapsed=time.monotonic()-started
        metrics={k:round(sum(e.metrics[k] for e in engines),5) for k in engine.metrics}
        if engine.motion:
            assert metrics["intermediate_frames"]>0
        if engine.spatial:
            assert metrics["upscaled_frames"] or metrics["restored_frames"]
        report["trials"].append(dict(name=name,seconds=round(elapsed,4),cpu_seconds=round(time.process_time()-cpu,4),
            throughput=round(length/elapsed,3),metrics=metrics,output=result,timings=times,
            peak_reserved_mib=[torch.cuda.max_memory_reserved(i)/2**20 for i in range(count)],
            sha256=hashlib.sha256(dest.read_bytes()).hexdigest()))
        if name!="review":
            dest.unlink()
        publish(work,"trial-"+name+".json",report)
    full=[dict(e.models) for e in engines]
    d,r,n=inference.DETAIL,inference.RIFE,inference.NOISE
    for attempt in (1,2):
        for fps in (30,60):
            trial("motion-%s-%s"%(fps,attempt),0,fps,5*fps,[r])
        for height in (1080,1440,2160):
            trial("detail-%s-%s"%(height,attempt),height,16,80,[d])
        trial("restore-"+str(attempt),0,16,80,[n])
        trial("combined-hd-"+str(attempt),1080,60,300,[r,d])
        trial("combined-uhd-"+str(attempt),2160,60,120,[r,d])
    trial("review",2160,60,1095,[r,d])
    result=report["trials"][-1]
    report.update(lanes=count,output=result["output"],metrics=result["metrics"],seconds=result["seconds"],
        peak_reserved_mib=result["peak_reserved_mib"],peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
        sha256=result["sha256"])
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
