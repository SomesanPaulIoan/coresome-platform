"""Attended grade at the final continuation only. Keep the unaltered review chains side by side."""
import argparse
from pathlib import Path
import cv2
import av
import json
import numpy as np
from scripts.phase2912.quality import digest


def measure(image):
    small=cv2.resize(image,(208,120),interpolation=cv2.INTER_AREA)
    y=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY)
    return [float(y.mean()),float(y.std()),float((y>=248).mean())]


def summary(series):
    a=np.array(series)
    assert a.shape==(240,3)
    return dict(last_window_luma=float(a[120:,0].mean()),peak_step=float(abs(np.diff(a[119:,0])).max()),
                mean_step=float(abs(np.diff(a[119:,0])).mean()),median_contrast=float(np.median(a[120:,1])),
                near_white_fraction=float(a[120:,2].mean()))


def read(source,first):
    with av.open(str(source)) as clip:
        v,=clip.streams.video
        v.codec_context.thread_count=2
        assert v.average_rate==24
        for i,frame in enumerate(clip.decode(video=0)):
            assert i==frame.pts*frame.time_base*24
            if i>=first:
                yield frame.to_ndarray(format="bgr24")


def study(root,rig):
    cv2.setNumThreads(1)
    source=root/"Chains"/f"rig{rig}-full-32.mp4"
    assert digest(source)==json.loads(source.with_suffix(".json").read_bytes())["sha256"]
    out=root/"compare"/f"coast{rig}"
    before, curves, after = [], [], []
    for mode in ("original","matched"):
        file=out.with_name(out.name+"-"+mode+".mp4")
        assert not file.exists()
        with av.open(str(file),"w",options={"movflags":"+faststart"}) as result:
            stream=result.add_stream("libx264",rate=24)
            stream.width,stream.height,stream.pix_fmt=832,480,"yuv420p"
            stream.options={"crf":"12","preset":"fast","threads":"2"}
            for i,image in enumerate(read(source,480)):
                if mode=="matched":
                    if i==120:
                        # Lock the end of the camera move. Leave the preceding pan unchanged.
                        target=np.median(np.asarray(anchor),axis=0)
                    if i<120:
                        if i==0:
                            anchor=[]
                        if i>=108:
                            anchor.append(measure(image))
                    else:
                        y,sigma,_=measure(image)
                        gain=float(np.clip(target[1]/max(1,sigma),.95,1.22))
                        # Restrict the intervention to a small exposure shift with bounded contrast.
                        goal=float(np.clip(target[0],y-12,y+10))
                        lut=np.clip(np.rint(goal+(np.arange(256)-y)*gain),0,255).astype("uint8")
                        image=cv2.LUT(image,lut)
                        curves.append([i+480,y,goal,gain])
                frame=av.VideoFrame.from_ndarray(image,format="bgr24")
                frame.pts=i
                result.mux(stream.encode(frame))
            result.mux(stream.encode())
        series=[measure(frame) for frame in read(file,0)]
        if mode=="original":
            before=series
        else:
            after=series
    report=dict(source=str(source.relative_to(root)),sha256=digest(source),frames=240,first=480,
                before=summary(before),after=summary(after),curves=curves,
                scope="Editorial luma match from frame 600. Fixed prior 12-frame anchor. No reconstruction of clipped detail.")
    out.with_suffix(".json").write_text(json.dumps(report,indent=2)+"\n")
    print(rig,report["before"],report["after"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    a=p.parse_args()
    for rig in (2,4):
        study(a.root,rig)
