"""Frame-complete brightness and retained texture diagnostics in a common viewing aperture."""
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np
from scripts.phase2912.quality import digest


def metrics(y):
    # Near-white occupancy is distinct from hard clipping. Both can arise in well-exposed scenes.
    mids=y[(y>=24)&(y<=231)]
    laplacian=cv2.Laplacian(y,cv2.CV_32F)
    return dict(mean=float(y.mean()),white=float((y>=250).mean()),black=float((y<=5).mean()),
                range=float(np.ptp(np.percentile(y,[5,95]))),
                midtone_contrast=float(mids.std()) if mids.size else None,
                texture_p90=float(np.percentile(np.abs(laplacian),90)))


def measure(path):
    cv2.setNumThreads(1)
    rows=[]
    with av.open(str(path)) as clip:
        v,=clip.streams.video
        v.codec_context.thread_count=2
        fps=int(v.average_rate)
        assert v.average_rate==fps
        for i,pic in enumerate(clip.decode(video=0)):
            assert pic.pts*pic.time_base*fps==i
            # Map studio levels using the decoder's gray conversion. Match uncropped source FoV to 16:9.
            y=pic.reformat(width=480,height=round(480*pic.height/pic.width),format="gray").to_ndarray()
            a=(len(y)-270)//2
            assert a>=0
            rows.append(metrics(y[a:a+270]))
        assert v.frames==len(rows)
    def summary(data):
        result={}
        for name in data[0]:
            group=[r[name] for r in data if r[name] is not None]
            result[name]=round(float(np.median(group)),5) if group else None
        return result
    groups=[dict(start=i,end=min(len(rows),i+fps)-1,**summary(rows[i:i+fps])) for i in range(0,len(rows),fps)]
    return dict(file=path.parent.name+"/"+path.name,sha256=digest(path),summary=summary(rows),
                first=groups[0],last=groups[-1],seconds=groups,frames=len(rows),fps=fps,
                note="480 × 270 center crop. Median of frame measurements. White uses decoded gray >=250. A bright sky can be correct. Local contrast and Laplacian statistics do not prove recovered detail.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("paths",type=Path,nargs="+")
    a=p.parse_args()
    a.out.mkdir(exist_ok=True,parents=True)
    for path in a.paths:
        r=measure(path)
        key=path.parent.name+"-"+path.stem+".json"
        (a.out/key).write_text(json.dumps(r,allow_nan=False,indent=2)+"\n")
        print(key,r["frames"],r["first"]["white"],r["last"]["white"],flush=True)
