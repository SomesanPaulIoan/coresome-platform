"""Feed ordered, model-selected images to Wan. This module has no shot-to-file mapping."""
import os
import time
from pathlib import Path
from PIL import Image
from weights import receive
from creator_storyboard_cpu import propose
from creator_reference import storyboard


def prepare(params,batches,report,artifact,check):
    begin=time.monotonic()
    report["phase"]="downloads"
    receive(params["model"],check)
    report["download_s"]=time.monotonic()-begin
    report["phase"]="planning"
    report["brief"]=params["brief"]
    plan=propose(params["brief"],3,False) or propose(params["brief"],3,True)
    if not plan:
        raise ValueError("Invalid local plan")
    report["plan"]=plan
    report["planning_s"]=time.monotonic()-begin-report["download_s"]
    check()
    report["phase"]="vision"
    # Rank by the generated text. No caption, original name or upload slot is passed to the encoder.
    files=sorted(Path.cwd().glob("input-*.png"))
    images=[]
    for path in files:
        with Image.open(path) as src:
            images.append(src.convert("RGB"))
    pair=storyboard(images,plan,Path.cwd())
    report["pairing"]=pair
    report["phase"]="render"
    for i,scene in enumerate(plan):
        for j in range(2):
            stem=f"take-{i+1}"
            src=files[pair["selected"][i]].name if j==0 else stem+"a.mp4.png"
            prompt=(scene["visual_prompt"]+". "+scene["camera"]+
                ". One fluid continuous shot. Keep the same subject and materials. Subtle natural motion, soft reflections. No titles.")
            batches.append([dict(source=src,output=stem+"ab"[j]+".mp4",prompt=prompt,target=[832,480,121],
                                 steps=16,seed=29760+i*2+j)])
    return dict(model="Qwen3 0.6B + SigLIP",shots=6)
