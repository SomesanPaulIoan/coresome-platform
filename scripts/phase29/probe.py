"""Private in-rental probe. Input is supplied by qualify.py, never by a customer."""
import base64
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

import av
import torch


def sample():
    out = subprocess.check_output(["nvidia-smi","--query-gpu=uuid,memory.used,utilization.gpu,temperature.gpu,"
                                   "power.draw,pcie.link.gen.current,pcie.link.width.current",
                                   "--format=csv,noheader,nounits"], text=True, timeout=6)
    values = {}
    for line in out.splitlines():
        uid, *rest = line.split(", ")
        values[uid] = list(map(float, rest))
    assert set(values) == set(expected) and max(x[2] for x in values.values()) < 82
    return [values[k] for k in expected]


def safety():
    try:
        while not stop.is_set():
            samples.append(sample())
            stop.wait(1)
    except Exception:
        trip.set()


def check():
    if time.monotonic() > deadline or trip.is_set():
        raise RuntimeError("Probe stopped by telemetry or time guard")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def measure(op):
    start = time.monotonic()
    index = len(samples)
    data = op()
    values = samples[index:] or [sample()]
    data.update(wall_s=round(time.monotonic()-start, 4), samples=len(values),
                peak_cgroup_bytes=int(Path("/sys/fs/cgroup/memory.peak").read_text()),
                boards=[dict(peak_mib=max(s[i][0] for s in values),
                             mean_driver_util=round(sum(s[i][1] for s in values)/len(values), 2),
                             peak_c=max(s[i][2] for s in values), peak_w=max(s[i][3] for s in values),
                             pcie_gen_width=values[-1][i][4:]) for i in range(len(expected))])
    check()
    return data


def postprocess():
    from creator_inference import Engine, DETAIL
    devices = [torch.device("cuda", i) for i in range(len(expected))]
    with av.open("source.mp4") as src:
        frames = [f.to_image() for f in src.decode(video=0)]
    assert len(frames) == 49
    engines = [Engine({DETAIL:None}, device=d, tile=320, check=check) for d in devices]
    def lane(i):
        with torch.cuda.device(devices[i]):
            return [(j, sha(engines[i].render(frames[j]).tobytes())) for j in range(i,len(frames),len(devices))]
    # Warm all lanes before timing the same 49 frames at each physical count.
    with concurrent.futures.ThreadPoolExecutor(len(devices)) as pool:
        list(pool.map(lambda i: engines[i].render(frames[0]).size, range(len(devices))))
        start = time.monotonic()
        result = sorted(item for chunk in pool.map(lane,range(len(devices))) for item in chunk)
        elapsed = time.monotonic()-start
    assert [r[0] for r in result] == list(range(49))
    return dict(frames=len(frames), seconds=elapsed, size=[4*s for s in frames[0].size],
                pixels_digest=sha(json.dumps(result).encode()), fps=len(frames)/elapsed)


def transfer():
    # Synchronised 16 MiB copies. Cross-NUMA collectives and resets are never attempted.
    rows = []
    for i in range(len(expected)):
        with torch.cuda.device(i):
            x = torch.ones(4*1024**2, device="cuda")
            host = torch.empty_like(x, device="cpu", pin_memory=True)
            host.copy_(x)
            start = time.monotonic()
            for _ in range(8):
                host.copy_(x)
                x.copy_(host)
            torch.cuda.synchronize(i)
            rows.append(dict(roundtrip_ms=(time.monotonic()-start)*125, sm=torch.cuda.get_device_capability(i)))
    return rows


def delivery():
    from creator_inference import Engine, DETAIL
    from creator_media import encode_mp4
    engine = Engine({DETAIL:None}, device=torch.device("cuda",0), tile=320, check=check)
    def frames():
        with av.open("source.mp4") as source:
            for frame in source.decode(video=0):
                yield av.VideoFrame.from_image(engine.render(frame.to_image())).reformat(format="yuv420p")
    with av.open("source.mp4") as source:
        track=source.streams.video[0]
        assert track.average_rate.denominator == 1
        fps = track.average_rate.numerator
        duration = track.duration * track.time_base.numerator / track.time_base.denominator
        assert track.frames == duration * fps == 49
    path=Path("detail-4x.mp4")
    result=encode_mp4([],path,(3328,1920),int(fps),check,composition=(49,frames()),
                      edit={"crf":17,"max_mbps":48,"provenance":"832 x 480 source | Coresome Detail 1 neural 4x"})
    raw=path.read_bytes()
    result.update(sha256=sha(raw), elapsed_s=time.monotonic()-film_start)
    assert engine.metrics["upscaled_frames"] == 49
    assert result["fps"]==fps and result["duration_seconds"]==duration
    report["source_clock"]={"fps":int(fps),"duration_s":float(duration),"frames":49}
    report["files"][path.name]=base64.b64encode(raw).decode()
    report["films"][path.name]=result
    return {"rendered":49}


def replacement(take, name):
    from creator_media import encode_mp4
    def pictures():
        with av.open("original.mp4") as source:
            for n, frame in enumerate(source.decode(video=0)):
                if n == 72:
                    break
                yield frame
        with av.open(take) as source:
            yield from source.decode(video=0)
    path=Path(name)
    result=encode_mp4([],path,(832,480),24,check,composition=(121,pictures()),
                      edit={"crf":15,"max_mbps":16,"provenance":"Villa | Final 49 frames retaken with TI2V"})
    raw=path.read_bytes()
    result.update(sha256=sha(raw), elapsed_s=time.monotonic()-film_start)
    report["files"][name]=base64.b64encode(raw).decode()
    report["films"][name]=result


def direct():
    from creator_storyboard_cpu import propose, available
    assert available()
    story = ("A 30-second ad for one tropical luxury villa. Shot one is a slow aerial approach, "
             "shot two moves gently towards the entrance and shot three shows the facade by the pool at dusk. "
             "Keep the architecture stable and the garden empty.")
    shots = propose(story,3,False) or propose(story,3,True)
    report["brief"] = story
    report["storyboard"] = shots
    # Keep authored references and compatible shot lengths fixed. A failed plan never silently renders.
    if not shots:
        batches.clear()
        return
    for i, group in enumerate(batches):
        scene=shots[i//2]
        lead="Continue from the same frame and direction. " if i%2 else ""
        group[0]["prompt"]=(lead+group[0]["prompt"]+" "+scene["visual_prompt"][:420]+" "+scene["camera"][:140]+
                            " Preserve the same villa and silhouette, subtle movement, no cuts, no people, no text.")


def master(seconds, villa=False):
    from creator_media import encode_mp4
    def pictures():
        for number in range(1,4 if villa else 7):
            for part in ("ab" if seconds==60 or villa else "a"):
                with av.open(f"{number:02}-{part}.mp4") as source:
                    for idx, frame in enumerate(source.decode(video=0)):
                        check()
                        # Cut the shared boundary once. Every picture is a native inference frame.
                        if (part=="a" and idx==120) or (part=="b" and idx==0):
                            continue
                        yield frame
    path = Path("arrival-30.mp4" if villa else f"daylight-{seconds}.mp4")
    result = encode_mp4([],path,(832,480),24,check,composition=(seconds*24,pictures()),
                        edit={"crf":16,"max_mbps":12,"provenance":"Arrival | Qwen3 and Wan 2.2 TI2V" if villa else "Daylight, Bottled | Wan 2.2 TI2V | private guided cut"})
    raw = path.read_bytes()
    result.update(sha256=sha(raw), elapsed_s=time.monotonic()-film_start)
    report["files"][path.name] = base64.b64encode(raw).decode()
    report["films"][path.name] = result


def batch(jobs):
    children = []
    try:
        for i, job in enumerate(jobs):
            proc = subprocess.Popen([sys.executable,"-B","wan.py"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=open(job["output"]+".log","wb"), env=dict(os.environ, CUDA_VISIBLE_DEVICES=expected[i],
                                                                 OMP_NUM_THREADS="2", OPENBLAS_NUM_THREADS="1"))
            children.append(proc)
            with proc.stdin:
                proc.stdin.write(json.dumps(job).encode())
        while any(p.poll() is None for p in children):
            check()
            if any(p.poll() not in (0,None) for p in children):
                break
            time.sleep(.35)
        result = []
        for proc, job in zip(children,jobs):
            path = Path(job["output"])
            if proc.poll() != 0:
                log = Path(str(path)+".log").read_text(errors="replace")
                # Emit exception types and line numbers only. Never copy a worker log.
                lines = [line.strip().split(":")[0][:55] for line in log.splitlines()
                         if "Error:" in line and line.split(":")[0].isidentifier()]
                result.append(dict(job, error=lines[-1:] or ["interrupted"],
                                   oom="out of memory" in log.lower()))
                continue
            raw = path.read_bytes()
            assert len(raw) < 16*1024**2
            report["files"][path.name] = base64.b64encode(raw).decode()
            result.append(dict(job, sha256=sha(raw), **json.loads(Path(str(path)+".json").read_bytes())))
        return dict(shots=result)
    finally:
        for proc in children:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=10)


assert __debug__ and torch.cuda.device_count() == len(expected)
deadline = time.monotonic()+limit
stop, trip = threading.Event(), threading.Event()
samples = [sample()]
threading.Thread(target=safety,daemon=True).start()
report = dict(exact_devices=True, files={}, torch=torch.__version__, cuda=torch.version.cuda, batches=[])
torch.set_num_threads(2)
with tempfile.TemporaryDirectory(dir="/workspace") as work:
    os.chdir(work)
    sys.path.insert(0, work)
    for name, value in payload.items():
        Path(name).write_bytes(base64.b64decode(value,validate=True))
    report["transfer"] = transfer()
    report["detail"] = measure(postprocess)
    torch.cuda.empty_cache()
    film_start = time.monotonic()
    report["films"] = {}
    if not batches:
        report["delivery"]=measure(delivery)
    if "original.mp4" in payload:
        with av.open("original.mp4") as source:
            for n,frame in enumerate(source.decode(video=0)):
                if n==72:
                    frame.to_image().save("frame.png")
                    break
    if "creator_storyboard_cpu.py" in payload:
        direct()
        report["planning_s"] = time.monotonic()-film_start
    for jobs in batches:
        check()
        result = measure(lambda: batch(jobs))
        report["batches"].append(result)
        if any("error" in shot for shot in result["shots"]):
            break
        if "storyboard" in report and jobs[-1]["output"]=="03-b.mp4":
            master(30, True)
        if jobs[-1]["output"] in ("06-a.mp4","06-b.mp4"):
            master(30 if jobs[-1]["output"]=="06-a.mp4" else 60)
    if "original.mp4" in payload and "dusk.mp4" in report["files"] and "retake.mp4" in report["files"]:
        replacement("retake.mp4","retaken.mp4")
        replacement("dusk.mp4","dusk-cut.mp4")
    os.chdir("/workspace")
stop.set()
check()
print("CORESOME_QUALIFICATION_JSON="+json.dumps(report))
