"""Private translation-only motion smoothing against a blinded known-shake control."""
import json
from pathlib import Path
import sys
import av
import cv2
import numpy as np

from coresome import creator_media as media
from scripts.phase298.motion import track
from scripts.phase298.production import digest
from scripts.phase299.master import SIZE

LENGTH=120
MARGIN=14


def pictures(source):
    with av.open(str(source)) as clip:
        v=clip.streams.video[0]
        v.codec_context.thread_count=2
        if v.frames!=LENGTH or v.average_rate!=24 or (v.width,v.height)!=SIZE:
            raise ValueError("Check input format")
        for i,pic in enumerate(clip.decode(video=0)):
            if pic.pts*pic.time_base*24!=i:
                raise ValueError("Check frame clock")
            yield pic
        if i+1!=LENGTH:
            raise ValueError("Incomplete source")


def perturb(phase):
    ticks=np.arange(LENGTH)/24.
    # Known jitter is generated independently of image content. Use
    # whole-pixel shifts so no extra interpolation helps the treatment.
    x=6*np.sin(2*np.pi*3*ticks+phase)+3*np.sin(2*np.pi*5*ticks-.6)
    y=4*np.sin(2*np.pi*4*ticks+phase)+2*np.sin(2*np.pi*2*ticks)
    return np.rint(np.column_stack([x,y])).astype(int)


def jitter(picture,d):
    x,y=d
    if max(abs(x),abs(y))>=MARGIN:
        raise ValueError("Invalid fixture")
    # No wrapped pixels reach evaluation after the same guard crop on
    # all three outputs. Inference and evaluation see only valid centres.
    return np.roll(picture,(y,x),axis=(0,1))


def smooth(increments):
    """High-pass the measured path with a symmetric window and linear end extrapolation."""
    steps=np.asarray(increments,dtype=float)
    if len(steps)<16 or steps.shape!=(len(steps),2) or not np.isfinite(steps).all():
        raise ValueError("Invalid path")
    path=np.vstack([np.zeros((1,2)),steps.cumsum(axis=0)])
    radius=8
    t=np.arange(-radius,radius+1)
    kernel=np.exp(-.5*(t/3)**2)
    kernel/=kernel.sum()
    # Reflect around the endpoint value, preserving a constant move.
    extended=np.pad(path,((radius,radius),(0,0)),mode="reflect",reflect_type="odd")
    base=np.stack([np.convolve(series,kernel,mode="valid") for series in extended.T],axis=1)
    return base-path


def estimate(stream):
    last=None
    steps=[]
    for y in stream:
        if last is not None:
            if cv2.absdiff(y,last).mean()>32:
                raise ValueError("Cut or major exposure change")
            movement=track(last,y)
            if movement is None or movement[-1]<.28:
                raise ValueError("Insufficient background agreement")
            if max(abs(movement[0]),abs(movement[1]))>4 or abs(movement[3])>3:
                raise ValueError("Strong motion needs manual review")
            steps.append(np.asarray(movement[:2])*[18.56,10.16])
        last=y
    correction=smooth(steps)
    if abs(correction).max()>MARGIN:
        raise ValueError("Would expose a border")
    return correction


def motion(path,offsets=None):
    for i,pic in enumerate(pictures(path)):
        y=pic.to_ndarray(format="yuv420p")[:1080]
        if offsets is not None:
            y=jitter(y,offsets[i])
        yield cv2.resize(y[32:-32,32:-32],(928,508),interpolation=cv2.INTER_AREA)


def crop(rgb,shift):
    # The same 96.667% field of view applies to every treatment. Never
    # synthesize exposed edges. Account for the interpolation kernel.
    if max(abs(shift))>MARGIN:
        raise ValueError("Exposed border")
    w,h=SIZE
    s=29/30
    matrix=np.array([[s,0,(1-s)*w/2-shift[0]],[0,s,(1-s)*h/2-shift[1]]])
    return cv2.warpAffine(rgb,matrix,SIZE,flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP)


def evaluate(dest,version):
    def luma(p):
        return p.to_ndarray(format="yuv420p")[:1080].astype(np.int16)
    last=None
    diffs=[]
    changes=[]
    for reference,trial in zip(pictures(dest/"reference.mp4"),pictures(dest/(version+".mp4")),strict=True):
        err=luma(trial)-luma(reference)
        diffs.append(float(abs(err).mean()))
        if last is not None:
            changes.append(float(abs(err-last).mean()))
        last=err
    return dict(mae=round(float(np.mean(diffs)),5),temporal=round(float(np.mean(changes)),5),
                p95=round(float(np.percentile(changes,95)),5))


def study(root,name,phase):
    source=root/"HD"/(name+".mp4")
    if json.loads(source.with_suffix(".json").read_bytes())["sha256"]!=digest(source):
        raise ValueError("Check verified copy")
    dest=root/"Steady"/name
    dest.mkdir(mode=0o700,parents=True,exist_ok=False)
    offsets=perturb(phase)
    rms=lambda d:round(float(np.sqrt(np.mean(np.sum(d*d,axis=1)))),4)
    report=dict(source=digest(source),phase=phase,frames=LENGTH,shake_rms_px=rms(offsets))
    out=dest/"results.json"
    try:
        baseline=estimate(motion(source))
        report.update(unperturbed_correction_rms_px=rms(baseline))
        correction=estimate(motion(source,offsets))
        if abs(offsets+correction).max()>MARGIN:
            raise ValueError("Synthetic border would be visible")
    except ValueError as exc:
        report.update(passed=False,hold=str(exc))
        out.write_text(json.dumps(report,indent=2)+"\n")
        print(name,report,flush=True)
        return
    report.update(residual_rms_px=rms(offsets+correction),peak_correction_px=round(float(abs(correction).max()),4))
    report["improvement"]=round(1-report["residual_rms_px"]/report["shake_rms_px"],5)
    def frames(version):
        for i,pic in enumerate(pictures(source)):
            rgb=pic.to_ndarray(format="rgb24")
            if version!="reference":
                rgb=jitter(rgb,offsets[i])
            image=crop(rgb,correction[i] if version=="steady" else np.zeros(2))
            yield av.VideoFrame.from_ndarray(image,format="rgb24").reformat(format="yuv420p")
    for mode in ("reference","shake","steady"):
        target=dest/(mode+".mp4")
        item=media.encode_mp4([],target,SIZE,24,lambda:None,
            edit=dict(crf=15,max_mbps=35,provenance="Coresome | synthetic vibration trial | "+mode),
            composition=(LENGTH,frames(mode)))
        report[mode]=dict(item,sha256=digest(target))
        if mode!="reference":
            report[mode].update(evaluate(dest,mode))
    report.update(passed=report["improvement"]>=.7 and report["steady"]["temporal"]<report["shake"]["temporal"])
    out.write_text(json.dumps(report,indent=2)+"\n")
    print(name,report["improvement"],report["unperturbed_correction_rms_px"],
          report["shake"]["temporal"],report["steady"]["temporal"],report["passed"],flush=True)


if __name__=="__main__":
    cv2.setNumThreads(1)
    for i,key in enumerate(("stride","terrace","glass")):
        study(Path(sys.argv[1]),key,i*.72)
