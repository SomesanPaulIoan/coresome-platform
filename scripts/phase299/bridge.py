"""Private alternate conform. Keep the witnessed hard join as an untouched A side."""
from collections import deque
from fractions import Fraction
import json
from pathlib import Path
import sys
import av
import numpy as np
import torch

from coresome import creator_inference as inference, creator_timeline as timeline, creator_media as media
from scripts.phase298.production import digest


def measure(frames):
    steps=np.asarray([np.mean(np.abs(a-b)) for a,b in zip(frames,frames[1:])])
    if len(steps)!=24:
        raise ValueError("Check boundary support")
    # Index 11 is the change between last parent and first child.
    typical=float(np.median(np.r_[steps[:11],steps[15:]]))
    return dict(local=round(typical,5), changes=steps.round(5).tolist(),
        peak_ratio=round(float(max(steps[11:15]))/max(.01,typical),4),
        first_ratio=round(float(steps[11])/max(.01,typical),4),frozen=int((steps<.01).sum()))


def read(path):
    with av.open(str(path)) as clip:
        v=clip.streams.video[0]
        if v.average_rate!=24 or (v.width,v.height)!=(1920,1080):
            raise ValueError("Check input raster")
        v.codec_context.thread_count=2
        for i,pic in enumerate(clip.decode(video=0)):
            if pic.pts*pic.time_base*24!=i:
                raise ValueError("Unexpected timestamp")
            yield pic
        if i+1!=v.frames:
            raise ValueError("Truncated input")


def thumbnail(frame):
    return frame.reformat(width=480,height=270,format="gray").to_ndarray().astype(np.float32)


def analyse(path,joins):
    windows={i:[] for i in joins}
    ends={}
    for i,frame in enumerate(read(path)):
        if not i or i in joins or i+1 in joins:
            ends[i]=thumbnail(frame)
        for k,window in windows.items():
            if k-12<=i<=k+12:
                window.append(thumbnail(frame))
    ends[i]=thumbnail(frame)
    return {k:measure(v) for k,v in windows.items()},ends


def candidate(before,after):
    return assessment(before,after)["passed"]


def assessment(before,after):
    """Include the return to untouched motion and use the same baseline on both sides."""
    local=max(.01,before["local"])
    a,b=[np.asarray(row["changes"][11:21])/local for row in (before,after)]
    if len(a)!=10 or len(b)!=10 or not np.isfinite([a,b]).all():
        raise ValueError("Check motion measurements")
    return dict(direct=round(float(a.max()),4),revised=round(float(b.max()),4),
                peak_at=int(b.argmax()),minimum=round(float(b.min()),4),
                passed=bool(b.max()<a.max() and b[0]>=.5 and b.min()>=.35 and not after["frozen"]))


def cadence(distances):
    """Distribute a short excess of travel, using only existing adjacent intervals."""
    steps=np.asarray(distances,dtype=float)
    if not np.isfinite(steps).all() or len(steps)<3 or min(steps)<=0:
        raise ValueError("Check consecutive moving frames")
    # Keep part of the authored acceleration. This arc length is only a
    # proxy and can include local texture, exposure and compression changes.
    arc=np.r_[0,np.cumsum(.8*steps+.2*steps.mean())]
    return np.interp(np.linspace(0,arc[-1],len(arc)),arc,np.arange(len(arc)))


def local_mix(a,b,guess,t):
    """Keep the original YUV domain on stationary texture and use inference on moving edges."""
    import cv2
    from scripts.phase299.midpoint import support
    if not 0<t<1 or a.width!=b.width or a.height!=b.height or guess.size!=(a.width,a.height):
        raise ValueError("Check interpolation inputs")
    weights=support(a.to_ndarray(format="rgb24"),b.to_ndarray(format="rgb24"))
    chroma=cv2.resize(weights,(a.width//2,a.height//2),interpolation=cv2.INTER_AREA)
    weights=np.vstack([weights,chroma.reshape(-1,a.width),chroma.reshape(-1,a.width)])
    left,right=[p.to_ndarray(format="yuv420p") for p in (a,b)]
    prediction=av.VideoFrame.from_image(guess).to_ndarray(format="yuv420p")
    blend=cv2.addWeighted(left,1-t,right,t,0)
    pixels=np.rint(blend+weights*(prediction.astype(np.float32)-blend)).clip(0,255).astype(np.uint8)
    return av.VideoFrame.from_ndarray(pixels,format="yuv420p")


def render(hd,engine,*,balance=False,adaptive=False):
    info=json.loads(hd.with_suffix(".json").read_bytes())
    if not info["continuous_parent_chain"] or digest(hd)!=info["sha256"]:
        raise ValueError("Check the verified cut")
    if adaptive and not balance:
        raise ValueError("Local support requires a timed sequence")
    target=hd.parent.parent/("supported" if adaptive else "cadence" if balance else "bridges")/hd.name
    target.parent.mkdir(exist_ok=True)
    if target.exists():
        raise ValueError("Choose a new treatment")
    cuts=[c["at"] for c in info["cuts"][1:]]
    before,original=analyse(hd,cuts)
    replaced=[]
    positions={}
    def pictures():
        pending=deque()
        prior=None
        for n,pic in enumerate(read(hd)):
            if n in cuts:
                pending.append(prior)
            if pending:
                pending.append(pic)
                span=9 if balance else 3
                if len(pending)<span+1:
                    continue
                cut=n-span+1
                a,b=pending[0].to_image(),pending[-1].to_image()
                distances=before[cut]["changes"][11:11+span]
                if (timeline.scene_cut(a,b) or not 1.6<=before[cut]["first_ratio"]<=5 or min(distances)<.02
                        or any(timeline.scene_cut(pending[i].to_image(),pending[i+1].to_image()) for i in range(span))):
                    yield from list(pending)[1:-1]
                elif balance:
                    places=cadence(distances)
                    positions[cut]=places.round(5).tolist()
                    for j,t in enumerate(places[1:-1],1):
                        if abs(t-j)<.005:
                            yield pending[j]
                            continue
                        i=int(t)
                        image=engine.render(pending[i].to_image(),pending[i+1].to_image(),t-i)
                        replaced.append(cut-1+j)
                        if adaptive:
                            yield local_mix(pending[i],pending[i+1],image,t-i)
                        else:
                            yield av.VideoFrame.from_image(image).reformat(format="yuv420p")
                else:
                    for tick in (1,2):
                        image=engine.render(a,b,Fraction(tick,3))
                        replaced.append(n-3+tick)
                        yield av.VideoFrame.from_image(image).reformat(format="yuv420p")
                pending.clear()
            prior=pic
            yield pic
        if pending:
            raise ValueError("Incomplete junction")
    row=media.encode_mp4([],target,(1920,1080),24,lambda:None,
        edit=dict(crf=15,max_mbps=35,provenance="Coresome | experimental reconstructed join | 24 fps"),
        composition=(info["frames"],pictures()))
    after,delivery=analyse(target,cuts)
    assert delivery.keys()==original.keys()
    endpoint_error={str(i):round(float(abs(original[i]-p).mean()),4) for i,p in delivery.items() if i not in replaced}
    assert max(endpoint_error.values())<3
    row.update(input_sha256=info["sha256"],sha256=digest(target),native=False,
        source_cuts=info["cuts"],interpolated_pictures=replaced,model=inference.RIFE[4],
        before=before,after=after,endpoint_error=endpoint_error,source_positions=positions,
        adaptive=adaptive,assessment={i:assessment(before[i],after[i]) for i in cuts},
        advisory_pass={i:(i in replaced and candidate(before[i],after[i])) for i in cuts})
    target.with_suffix(".json").write_text(json.dumps(row,indent=2)+"\n")
    print(hd.name,replaced,[(k,before[k]["peak_ratio"],after[k]["peak_ratio"],row["advisory_pass"][k]) for k in cuts],flush=True)


if __name__=="__main__":
    import cv2
    cv2.setNumThreads(1)
    torch.set_num_threads(2)
    engine=inference.Engine({inference.RIFE:Path(sys.argv[1])},device="cpu",tile=320,check=lambda:None)
    for file in sys.argv[2:]:
        if file not in ("--balance","--adaptive"):
            render(Path(file),engine,balance="--balance" in sys.argv,adaptive="--adaptive" in sys.argv)
