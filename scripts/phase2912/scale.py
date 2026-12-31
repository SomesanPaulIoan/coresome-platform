"""Private, explicitly editorial scale repair after tracked generation. Preserve raw edits."""
import argparse
import json
from pathlib import Path
import cv2
import numpy as np
from scripts.phase2912.edits import verified_edits,read,write,digest,statistics


def repair(root):
    cv2.setNumThreads(1)
    folder="rig3-vace-4"
    report=verified_edits(root,folder)
    src=root.parent/"phase29/rig2-4/caribbean.mp4"
    assert digest(src)==report["input_sha256"]["island.mp4"]
    raw=read(src)
    cleared=read(root/folder/"remove.mp4")
    track=report["boat_track"]
    assert len(track)==len(raw)==49
    y,x=np.ogrid[:480,:832]
    checks={}
    def hull_count(f,u,v):
        # This specific high-contrast white hull is bright on every channel.
        return int((f[v-32:v+21,u-26:u+28].min(2)>138).sum())
    checks["white_hull"]={name:[hull_count(f,*pos) for f,pos in zip(seq,track,strict=True)]
                          for name,seq in (("source",raw),("removal",cleared))}
    # Composite the full moving patch at scene scale, preserving its on-water shadow.
    # This is manual supervision. The model failed to infer the right object size.
    for name in ("insert","replace"):
        frames=read(root/folder/(name+".mp4"))
        outputs=[]
        masks=[]
        for i,(u,v) in enumerate(track):
            frame=raw[i].copy()
            mask=np.zeros(frame.shape[:2],dtype=np.float32)
            if name=="replace":
                # Keep the more distant hull untouched. Restrict decoded clean water to the local matte.
                matte=np.clip((1-np.hypot((x-u)/45,(y-v+14)/56))*7,0,1).astype("float32")
                frame=np.rint(cleared[i]*matte[...,None]+frame*(1-matte[...,None])).astype("uint8")
                mask=matte
                cx,cy=u,v-14
                to_x,to_y=u,v
                size=46
            else:
                cx,cy=335,382
                to_x,to_y=335+u-track[0][0],379+v-track[0][1]
                size=52
            y0,x0=to_y-size//2,to_x-size//2
            y1,x1=y0+size,x0+size
            crop=frames[i,cy-78:cy+78,cx-78:cx+78]
            assert crop.shape==(156,156,3)
            patch=cv2.resize(crop,(size,size),interpolation=cv2.INTER_AREA)
            grid=np.arange(size,dtype="float32")-(size-1)/2
            alpha=np.clip((1-np.hypot(grid[:,None]/(.47*size),grid/(.47*size)))*6,0,1)
            alpha=cv2.GaussianBlur(alpha,(5,5),.85)
            area=frame[y0:y1,x0:x1]
            area[:]=np.rint(patch*alpha[...,None]+area*(1-alpha[...,None])).astype("uint8")
            mask[y0:y1,x0:x1]=np.maximum(mask[y0:y1,x0:x1],alpha)
            assert np.array_equal(frame[mask==0],raw[i][mask==0])
            outputs.append(frame)
            masks.append(mask)
        target=root/"Edits"/(name+"-scaled.mp4")
        write(target,np.stack(outputs))
        checks[name]=dict(source=digest(src),generated=digest(root/folder/(name+".mp4")),
            treatment="Manual scale and tracked patch placement",patch_input=156,patch_output=size,
            clean_plate=digest(root/folder/"remove.mp4") if name=="replace" else None,
            sha256=digest(target),changed_exterior_before_encoding=0,**statistics(raw,read(target),np.stack(masks)))
    (root/"Edits/placement.json").write_text(json.dumps(checks,indent=2,allow_nan=False)+"\n")
    print("Maximum residual bright pixels",max(checks["white_hull"]["removal"]))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    repair(p.parse_args().root)
