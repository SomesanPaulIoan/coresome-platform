"""Known-reference video benchmark on a verified direct render, not an unrelated AI take."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import math
import time

import av
import cv2
import numpy as np
from PIL import Image
import torch

from coresome import creator_inference as inference
from scripts.phase298.production import digest


def luma(x):
    return cv2.cvtColor(x, cv2.COLOR_RGB2GRAY)


def clean(frame, neighbors):
    """Align the two adjacent pictures, limit support by residual and inverse-flow confidence."""
    h, w = frame.shape[:2]
    base = luma(frame)
    grid = np.indices((h, w), np.float32)[::-1].transpose(1,2,0)
    rgb = frame.astype(np.float32)
    mass = np.ones((h, w, 1), np.float32)
    value = rgb.copy()
    for neighbor in neighbors:
        other = luma(neighbor)
        flow = cv2.calcOpticalFlowFarneback(base, other, None, .5, 4, 17, 3, 5, 1.1, 0)
        reverse = cv2.calcOpticalFlowFarneback(other, base, None, .5, 4, 17, 3, 5, 1.1, 0)
        warp = grid + flow
        residual = flow+cv2.remap(reverse, warp, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        sample = cv2.remap(neighbor, warp, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        error = np.mean((sample-rgb)**2, axis=2)
        valid = ((residual**2).sum(axis=2)<.8)&(error<196)&(warp[...,0]>=0)&(warp[...,1]>=0)&(warp[...,0]<w-1)&(warp[...,1]<h-1)
        if valid.mean() < .42:
            continue
        weight = (.65*valid*np.exp(-error/82)).astype(np.float32)[...,None]
        value += sample*weight
        mass += weight
    return np.rint(value/mass).astype(np.uint8)


def writing(stack, path, size, crf):
    output = stack.enter_context(av.open(str(path), "w", options={"movflags":"+faststart"}))
    v = output.add_stream("libx264", rate=24)
    v.width, v.height = size
    v.pix_fmt = "yuv420p"
    v.codec_context.thread_count = 2
    v.options = dict(crf=str(crf), preset="veryfast")
    def write(arr, i):
        f = av.VideoFrame.from_ndarray(arr, format="rgb24")
        f.pts = i
        output.mux(v.encode(f))
    stack.callback(lambda: output.mux(v.encode()))
    return write


def frames(path):
    with av.open(str(path)) as clip:
        v = clip.streams.video[0]
        v.codec_context.thread_count = 2
        for i, f in enumerate(clip.decode(video=0)):
            assert i == f.time*24 or abs(i-f.time*24)<1e-5
            yield f.to_ndarray(format="rgb24")


def metrics(ref, test):
    rows = []
    prev = None
    for a,b in zip(frames(ref),frames(test),strict=True):
        x,y = luma(a).astype(np.float32),luma(b).astype(np.float32)
        d = x-y
        def pool(p):
            return cv2.resize(p, (240,135),interpolation=cv2.INTER_AREA)
        mx,my = pool(x), pool(y)
        vx,vy,cov = pool(x*x)-mx*mx, pool(y*y)-my*my, pool(x*y)-mx*my
        ssim = ((2*mx*my+6.5025)*(2*cov+58.5225)/((mx**2+my**2+6.5025)*(vx+vy+58.5225))).mean()
        rows.append((float((d*d).mean()),float(ssim),float(abs(d-prev).mean()) if prev is not None else 0))
        prev = d
    assert len(rows)==120
    mse, score, temporal = np.array(rows).T
    return dict(frames=len(rows), psnr_y_db=round(10*math.log10(65025/mse.mean()),4),
                block_ssim_y=round(float(score.mean()),6),
                temporal_error_y=round(float(temporal[1:].mean()),5),
                temporal_p95_y=round(float(np.percentile(temporal[1:],95)),5), sha256=digest(test))


def adaptive(current, tracked):
    """Keep the original resize in smooth regions. Feather detail in textured regions."""
    guide = luma(current).astype(np.float32)
    high = np.abs(guide-cv2.GaussianBlur(guide,(5,5),1))
    # Soft support in a neighborhood avoids a hard on/off edge around fine texture.
    strength = np.clip((cv2.GaussianBlur(high,(23,23),4)-1.5)/6, 0, 1)
    weight = cv2.resize(strength, (1920,1080))[:,:,None]
    base = np.asarray(Image.fromarray(current).resize((1920,1080),Image.Resampling.LANCZOS))
    return np.rint(base+(tracked.astype(np.float32)-base)*weight).astype(np.uint8)


def refine(out):
    """Second experiment on the same input without adding a generation of compression."""
    torch.set_num_threads(2)
    cv2.setNumThreads(1)
    report = out/"scores.json"
    small = out/"compressed.mp4"
    data = json.loads(report.read_bytes())
    assert digest(small)==data["compressed_sha256"] and digest(out/"reference.mp4")==data["reference_sha256"]
    engine = inference.Engine({inference.DETAIL:None},device="cpu",tile=320,check=lambda:None)
    start = time.monotonic()
    with ExitStack() as stack:
        write = writing(stack,out/"adaptive.mp4",(1920,1080),16)
        seq = frames(small)
        prev, current = None, next(seq)
        for i in range(120):
            nxt = next(seq,None)
            aligned = clean(current,[x for x in (prev,nxt) if x is not None])
            tracked = engine.render(Image.fromarray(aligned)).resize((1920,1080),Image.Resampling.LANCZOS)
            write(adaptive(current,np.asarray(tracked)),i)
            prev, current = current, nxt
    data["adaptive"] = metrics(out/"reference.mp4",out/"adaptive.mp4")
    data["adaptive"]["seconds"] = round(time.monotonic()-start,3)
    report.write_text(json.dumps(data,indent=2)+"\n")
    print("adaptive",out.name,data["adaptive"],flush=True)


def run(source, out):
    torch.set_num_threads(2)
    cv2.setNumThreads(1)
    out.mkdir(exist_ok=True, parents=True)
    ref = out/"reference.mp4"
    small = out/"compressed.mp4"
    raw = json.loads((source.parent/"trial.json").read_bytes())
    assert digest(source)==raw["artifacts"][source.name]
    with ExitStack() as stack:
        master = writing(stack,ref,(1920,1080),10)
        damage = writing(stack,small,(960,540),31)
        for i, rgb in enumerate(frames(source)):
            if i>=120:
                break
            assert rgb.shape == (1088,1920,3)
            x = np.ascontiguousarray(rgb[4:-4])
            master(x,i)
            damage(cv2.resize(x,(960,540),interpolation=cv2.INTER_AREA),i)
    start = time.monotonic()
    engine = inference.Engine({inference.DETAIL:None},device="cpu",tile=320,check=lambda:None)
    def up(rgb):
        return np.asarray(engine.render(Image.fromarray(rgb)).resize((1920,1080),Image.Resampling.LANCZOS))
    compare = ("lanczos", "detail", "temporal")
    with ExitStack() as stack:
        baseline, direct, tracked = [writing(stack,out/(k+".mp4"),(1920,1080),16) for k in compare]
        seq = frames(small)
        prev, current = None, next(seq)
        for i in range(120):
            nxt = next(seq,None)
            baseline(np.asarray(Image.fromarray(current).resize((1920,1080),Image.Resampling.LANCZOS)),i)
            direct(up(current),i)
            tracked(up(clean(current,[x for x in (prev,nxt) if x is not None])),i)
            prev, current = current, nxt
            if i%20==0:
                print(i,round(time.monotonic()-start,1),flush=True)
    stats = {k:metrics(ref,out/(k+".mp4")) for k in compare}
    stats.update(source_sha256=digest(source), reference_sha256=digest(ref), compressed_sha256=digest(small),
                 seconds=round(time.monotonic()-start,3), model=engine.metrics)
    (out/"scores.json").write_text(json.dumps(stats,indent=2)+"\n")
    for k in compare:
        print(k,stats[k])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--refine",action="store_true")
    args=p.parse_args()
    if args.refine:
        assert digest(args.source)==json.loads((args.out/"scores.json").read_bytes())["source_sha256"]
        refine(args.out)
    else:
        run(args.source,args.out)
