"""Prepare local frame pointers for review without burning detector boxes into the picture."""
from pathlib import Path
import json

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase29audit.performance import MODEL, POSE, visible_boxes


CASES = {
    "rig2-horizon":"LongCat · 4 × 4090",
    "rig4-horizon":"LongCat · 5 × 5080",
    "rig2-retake":"LongCat · 4 × 4090 · revised turn",
    "rig2-memory-shore":"Wan 5B · 4090 · original and history",
    "rig4-memory-shore":"Wan 5B · 5080 · original and history",
    "rig2-memory-coast":"Wan 5B · 4090 · history alone",
}


def compact(root, key):
    scene="memory" not in key
    expected=key+"/scene.mp4" if scene else "Sequences/"+key+".mp4"
    stem=expected.removesuffix(".mp4").replace("/","-")
    exits=read(root/"Exits"/(key+".json"))
    motion=root/"Motion"/(stem+".json")
    poses=read(motion)
    exposure=read(root/"Exposure"/(stem+".json"))
    fps=15 if scene else 24
    if (exits["source"]!=expected or poses["source"]!=expected or exposure["file"]!=expected
            or poses["body"]!=POSE or poses["face"]!=MODEL or exits["pose_digest"]!=digest(motion)
            or any(t["sha256"]!=exits["sha256"] or t["fps"]!=fps or t["frames"]!=fps*30 for t in (poses,exposure))):
        raise ValueError("Inconsistent scene, observations or exposure")
    boxes=[]
    for i,obs in enumerate(poses["observations"]):
        if obs["frame"]!=i:
            raise ValueError("Missing picture")
        people=[]
        for b in visible_boxes(obs,1280,720 if scene else 736)["bodies"]:
            points=[[round(x,1),round(y,1)] if c>=.4 else None for x,y,c in b["joints"]]
            people.append(dict(rect=[round(x,1) for x in b["box"][:4]],points=points))
        boxes.append(people)
    counts=[v for lo,hi,v in exits["body_runs"] for _ in range(lo,hi+1)]
    if (len(boxes)!=fps*30 or list(map(len,boxes))!=counts or
            [i for i,n in enumerate(counts) if n>3]!=exits["extras"]):
        raise ValueError("Invalid detection timeline")
    return dict(name=CASES[key],src="phase29audit/"+expected,sha=exits["sha256"],fps=fps,
                height=360 if scene else 368,boxes=boxes,alerts=exits["extras"],
                events=[(i,reason) for i,reason in exits["count_events"]],
                joins=[i*(76 if scene else 120) for i in range(1,6)],
                white=[round(row["white"]*100,2) for row in exposure["seconds"]])


def build(room):
    inputs=[]
    for key in CASES:
        if not (room.root/"Exits"/(key+".json")).is_file():
            continue
        data=compact(room.root,key)
        if room.hashes.get(data["src"])!=data["sha"]:
            raise ValueError("Unverified video for review")
        inputs.append(data)
    if not inputs:
        return
    text=Path(__file__).with_name("inspector.html").read_text()
    payload=json.dumps(inputs,ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<","\\u003c")
    dest=room.folder/"motion.html"
    with dest.open("x",encoding="utf-8") as file:
        file.write(text.replace("__INSPECT__",payload))
    room.hashes[dest.name]=digest(dest)
    room.links.insert(0,["Inspect movement",dest.name])
