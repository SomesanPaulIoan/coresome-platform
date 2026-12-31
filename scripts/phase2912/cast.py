"""Private on-device review pointers. Counts visible faces, never identifies a person."""
import argparse
from collections import Counter
import json
from pathlib import Path
import cv2
import av
import numpy as np
from scripts.phase2912.quality import digest, verified

MODEL = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"


def garment(image, box):
    x,y,w,h = box[:4]
    # A small central torso patch. Blank is unknown, not evidence of a match.
    l, r = max(0,round(x+.18*w)),min(image.shape[1],round(x+.82*w))
    t, b = max(0,round(y+1.93*h)),min(image.shape[0],round(y+2.55*h))
    if r-l < 6 or b-t < 8:
        return None
    h,s,v = cv2.split(cv2.cvtColor(image[t:b,l:r],cv2.COLOR_BGR2HSV))
    areas = {"green":(h>34)&(h<99)&(s>60), "white":(s<54)&(v>140),
             "red":((h>157)|(h<7))&(s>70)&(v<207)}
    scores = {k:float(a.mean()) for k,a in areas.items()}
    name = max(scores,key=scores.get)
    return name if scores[name]>.50 else None


def analyze(folder, names, model):
    if digest(model)!=MODEL:
        raise ValueError("Check detector pin")
    detector = cv2.FaceDetectorYN.create(str(model),"",(832,480),.62,.3,80)
    doc = json.loads((folder/"trial.json").read_bytes())
    checks = {}
    for name in names:
        path = folder/(name+".mp4")
        row = verified(path,doc)
        frames = []
        previous = None
        with av.open(str(path)) as clip:
            v, = clip.streams.video
            v.codec_context.thread_count = 2
            for i,frame in enumerate(clip.decode(video=0)):
                assert i==frame.pts*frame.time_base*24
                if i < max(row["overlap"],1):
                    continue
                image = frame.reformat(width=832,height=480,format="bgr24").to_ndarray()
                _, boxes = detector.detect(image)
                boxes = sorted(boxes if boxes is not None else [],key=lambda r:r[0])
                faces = [[round(float(x+w/2),1),round(float(y+h/2),1),round(float(h),1),
                          round(float(b[-1]),3),garment(image,b)] for b in boxes for x,y,w,h in [b[:4]]]
                delta = None if previous is None else round(float(cv2.absdiff(image,previous).mean()),3)
                previous = image
                frames.append(dict(i=i,faces=faces,change=delta))
        assert len(frames)==120
        count = [len(f["faces"]) for f in frames]
        wrong = [f["i"] for f in frames if len(f["faces"])==3 and
                 any(face[-1] and face[-1]!=tag for face,tag in zip(f["faces"],("green","white","red")))]
        checks[name] = dict(sha256=digest(path),counts=dict(Counter(count)),four_or_more=[f["i"] for f in frames if len(f["faces"])>=4],
            garment_flags=wrong, last_second_visible=sum(c>0 for c in count[-24:]),
            max_rgb_step=max(f["change"] or 0 for f in frames),observations=frames)
        print(folder.name,name,dict(Counter(count)),len(wrong),checks[name]["last_second_visible"],flush=True)
    (folder/"cast.json").write_text(json.dumps(dict(model=MODEL,threshold=.62,review_only=True,checks=checks))+"\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("model",type=Path)
    p.add_argument("folder",type=Path)
    p.add_argument("names",nargs="+")
    cv2.setNumThreads(1)
    analyze(**vars(p.parse_args()))


def crossing(folder, model):
    """Report consecutive count runs, including the final seconds of the editorial move."""
    if digest(model)!=MODEL:
        raise ValueError("Check detector pin")
    cv2.setNumThreads(1)
    detector=cv2.FaceDetectorYN.create(str(model),"",(832,480),.62,.3,80)
    src=folder/"crossing.mp4"
    source=digest(src)
    assert source==json.loads(src.with_suffix(".json").read_bytes())["sha256"]
    runs=[]
    frames=[]
    with av.open(str(src)) as clip:
        clip.streams.video[0].codec_context.thread_count=2
        previous=None
        for i,frame in enumerate(clip.decode(video=0)):
            assert i==frame.pts*frame.time_base*24
            image=frame.to_ndarray(format="bgr24")
            _,faces=detector.detect(image)
            centers=sorted([round(float(b[0]+b[2]/2),1) for b in faces] if faces is not None else [])
            if not runs or runs[-1]["count"]!=len(centers):
                runs.append(dict(start=i,count=len(centers)))
            runs[-1]["end"]=i
            change=round(float(cv2.absdiff(image,previous).mean()),3) if i else None
            previous=image
            frames.append(dict(i=i,x=centers,change=change))
    assert len(frames)==600
    report=dict(review_only=True,model=MODEL,source=source,threshold=.62,runs=runs,frames=frames)
    (folder/"detections.json").write_text(json.dumps(report,indent=2)+"\n")
    print(folder.name,len(runs),runs[-10:])
