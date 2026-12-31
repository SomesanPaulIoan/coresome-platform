"""Full-clip editing review and a masked hybrid. Keep decoded source outside the generated region."""
import argparse
import json
from pathlib import Path
import time
import av
import cv2
import numpy as np
from scripts.phase2912.quality import digest


def read(path):
    with av.open(str(path)) as clip:
        v, = clip.streams.video
        v.codec_context.thread_count = 2
        assert v.average_rate==24
        frames = []
        for i,frame in enumerate(clip.decode(video=0)):
            assert i==frame.pts*frame.time_base*24
            frames.append(frame.to_ndarray(format="bgr24"))
        assert len(frames)==v.frames and len(frames)>1
    return np.stack(frames)


def write(path,frames):
    assert not path.exists()
    with av.open(str(path),"w",options={"movflags":"+faststart"}) as out:
        s=out.add_stream("libx264",rate=24)
        s.width,s.height,s.pix_fmt=frames.shape[2],frames.shape[1],"yuv420p"
        s.options={"crf":"12","threads":"2","preset":"fast"}
        for n,bgr in enumerate(frames):
            f=av.VideoFrame.from_ndarray(np.ascontiguousarray(bgr),format="bgr24")
            f.pts=n
            out.mux(s.encode(f))
        out.mux(s.encode())


def grey(frame):
    return cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)


def motion(a,b):
    return cv2.calcOpticalFlowFarneback(grey(a),grey(b),None,.5,3,15,3,5,1.15,0)


def masks(frames, kind):
    """Fixed specimen-specific colour keys on the *generated* result. Freeze if no valid island."""
    previous=None
    for frame in frames:
        h,s,v=cv2.split(cv2.cvtColor(frame,cv2.COLOR_BGR2HSV))
        if kind=="colour":
            candidate=(h>119)&(h<166)&(s>70)&(v>45)
            candidate[:, :199]=candidate[:,338:]=False
            candidate[:75,:]=candidate[215:,:]=False
        else:
            assert kind=="vessel"
            candidate=(h>83)&(h<125)&(s>58)&(v>28)
            candidate[:, :155]=candidate[:,385:]=False
        count,labels,stats,_=cv2.connectedComponentsWithStats(candidate.astype("uint8"))
        if count<2 or stats[1:,4].max()<580:
            raise ValueError(f"{kind} lost its subject")
        matte=(labels==1+stats[1:,4].argmax()).astype("float32")
        matte=cv2.morphologyEx(matte,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
        if previous is not None:
            prior,old=previous
            flow=motion(frame,prior)
            y,x=np.indices(h.shape,dtype=np.float32)
            tracked=cv2.remap(old,x+flow[:,:,0],y+flow[:,:,1],cv2.INTER_LINEAR)
            # Refine only where the current picture still supports the object.
            matte*=.8+.2*tracked
        previous=frame,matte
        yield cv2.GaussianBlur(cv2.dilate(matte,np.ones((3,3),np.uint8)),(5,5),.85)


def statistics(src,out,matte=None):
    if out.shape!=src.shape:
        raise ValueError("Unmatched editing clocks")
    rows=[]
    for i,(a,b) in enumerate(zip(src,out,strict=True)):
        err=cv2.absdiff(a,b).mean(axis=-1)
        row=dict(frame=i,mae=round(float(err.mean()),4),changed=round(float((err>10).mean()),6))
        if matte is not None:
            area=matte[i]>.5
            edge=(matte[i]>0)&(matte[i]<.995)
            row.update(mask_coverage=round(float(area.mean()),5),outside_mae=round(float(err[matte[i]==0].mean()),5),
                       edge_mae=round(float(err[edge].mean()),5))
        if i:
            fa,fb=motion(src[i-1],a),motion(out[i-1],b)
            row["flow_delta_px"]=round(float(np.linalg.norm(fa-fb,axis=-1).mean()),5)
            row["brightness_step"]=round(float(grey(b).mean()-grey(out[i-1]).mean()),5)
            if matte is not None:
                y,x=np.indices(err.shape,dtype=np.float32)
                back=motion(b,out[i-1])
                projected=cv2.remap(matte[i-1],x+back[:,:,0],y+back[:,:,1],cv2.INTER_LINEAR)>.5
                row["warped_iou"]=round(float((projected&area).sum()/(projected|area).sum()),5)
        rows.append(row)
    summary={k:round(float(np.median([r[k] for r in rows if k in r])),5) for k in rows[-1] if k!="frame"}
    return dict(frames=len(rows),median=summary,worst_step=max(abs(r.get("brightness_step",0)) for r in rows),series=rows)


def verified_edits(root, folder):
    proof=json.loads((root/folder/"trial.json").read_bytes())
    assert proof["storage_released"] and proof["mining_restored"] and proof["exact_devices"]
    assert not proof["guard"] and not proof.get("fault") and proof["closed_intervals"]==1
    for name,value in proof["artifacts"].items():
        assert digest(root/folder/name)==value
    return proof


def refine(root):
    cv2.setNumThreads(1)
    directory=root/"Edits"
    directory.mkdir()
    folder="rig3-edit-2"
    doc=verified_edits(root,folder)
    checks={}
    for name,recipe in doc["edits"].items():
        path=root/folder/(name+".mp4")
        a=read(path.with_name(name+"-input.mp4"))
        b=read(path)
        assert len(a)==49
        start=time.monotonic()
        mask=None
        if name in ("colour","vessel"):
            mask=np.stack(list(masks(b,name)))
            out=np.rint(a*(1-mask[:,:,:,None])+b*mask[:,:,:,None]).clip(0,255).astype("uint8")
            assert np.array_equal(a[mask==0],out[mask==0])
            file=directory/(name+"-protected.mp4")
            write(file,out)
            wall=time.monotonic()-start
            write(directory/(name+"-mask.mp4"),np.repeat(np.rint(mask*255)[:,:,:,None].astype("uint8"),3,axis=-1))
            checks[name+"-protected"]=dict(seconds=round(wall,4),exterior_changed_before_encode=0,
                sha256=digest(file),**statistics(a,read(file),mask))
        checks[name]=dict(recipe=recipe,sha256=digest(path),**statistics(a,b,mask))
        print(name,checks[name]["median"],flush=True)
    (directory/"bernini.json").write_text(json.dumps(checks,indent=2)+"\n")


def vace(root, folder):
    cv2.setNumThreads(1)
    doc=verified_edits(root, folder)
    directory=root/"Edits"
    source=root.parent/"phase29/rig2-4/caribbean.mp4"
    assert doc["input_sha256"]["island.mp4"]==digest(source)
    raw=read(source)
    # Reconstruct the inner matte from the attested trajectory independently of the encoded mask.
    y,x=np.ogrid[:480,:832]
    results={}
    for name,recipe in doc["edits"].items():
        mask=[]
        for u,v in doc["boat_track"]:
            if name=="insert":
                u,v=335,396
            w,h=(38,49) if name=="remove" else (64,72)
            mask.append(np.clip((1-np.hypot((x-u)/w,(y-v+14)/h))*10,0,1).astype("float32"))
        out=read(root/folder/(name+".mp4"))
        results[name]=dict(recipe=recipe,**statistics(raw,out,np.stack(mask)))
        print(name,results[name]["median"],flush=True)
    (directory/"vace.json").write_text(json.dumps(results,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--vace")
    a=p.parse_args()
    if a.vace:
        vace(a.root,a.vace)
    else:
        refine(a.root)
