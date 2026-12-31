"""Decode every picture, compare each endpoint and measure motion through the last second."""
from collections import deque
import json
from pathlib import Path
import sys
import av
import numpy as np
from scripts.phase298.production import digest


def read(path):
    with av.open(str(path)) as clip:
        v=clip.streams.video[0]
        fps=int(v.average_rate)
        assert v.average_rate==fps
        v.codec_context.thread_count=2
        tail=deque(maxlen=fps)
        for i,frame in enumerate(clip.decode(video=0)):
            if (frame.pts*frame.time_base*fps,frame.width,frame.height)!=(i,v.width,v.height):
                raise ValueError("Invalid output timestamp")
            y=frame.reformat(width=480,height=270,format="gray").to_ndarray().astype(np.float32)
            if i==0:
                first=y
            tail.append(y)
        if i+1!=v.frames:
            raise ValueError("Incomplete clip")
        return first,tail[-1],dict(frames=i+1,fps=fps,seconds=(i+1)/fps,sha256=digest(path),
                                tail_mae=np.abs(np.diff(tail,axis=0)).mean(axis=(1,2)).round(5).tolist())


def inspect(root, name):
    first,last,source=read(root/"HD/stride.mp4")
    out={}
    for method in ("stride","motion"):
        path=root/"finish"/(method+"-"+name+".mp4")
        a,b,info=read(path)
        row=json.loads(path.with_suffix(".json").read_bytes())
        assert row["trim"]==[0,120] and row["delivery_fps"]==info["fps"]
        assert row["original_sha256"]==digest(root/"rig2-first/stride.mp4")
        assert info["seconds"]*row["speed"]==source["seconds"] and info["frames"]==300
        info["first_mae"]=round(float(abs(first-a).mean()),4)
        info["final_mae"]=round(float(abs(last-b).mean()),4)
        info["endpoint_holds"]=sum(x["endpoint_holds"] for x in row["counters"])
        info["inferred"]=sum(x["intermediate_frames"] for x in row["counters"])
        info["seconds_processing"]=round(row["processing_seconds"],3)
        info["lanes"]=row["lanes"]
        assert max(info["first_mae"],info["final_mae"])<2
        print(name,method,info["first_mae"],info["final_mae"],np.round(info["tail_mae"][-5:],4).tolist(),flush=True)
        out[method]=info
    assert out["motion"]["endpoint_holds"]==0 and out["motion"]["tail_mae"][-1]>.05
    assert out["motion"]["tail_mae"][-1]>out["stride"]["tail_mae"][-1]
    return out


if __name__=="__main__":
    root=Path(sys.argv[1])
    for name in sys.argv[2:]:
        data=inspect(root,name)
        (root/"finish"/("compare-"+name+".json")).write_text(json.dumps(data,indent=2)+"\n")
