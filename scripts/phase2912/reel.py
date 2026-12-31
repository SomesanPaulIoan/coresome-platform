"""Private, silent split-screen editorial review. Each pass plays every frame in order."""
import argparse
import json
from pathlib import Path
import tempfile

import av
import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from coresome import creator_media as media
from scripts.phase2912.edits import read, verified_edits, digest

CASES=[
    ("dusk","After dark","Windows light up. Watch the exposure settle across the first second."),
    ("studio","A new setting","The room becomes a forest. Inspect fine hair and the changes in skin tone."),
    ("sail","Insert a sailboat","The boat is far too large for the coastline. Its sail sits above the terrain."),
    ("beach","Remove the boats","Failed. The white hulls are still visible on the right."),
    ("vessel","Replace the bottle","A blue vase appears. Follow the moving fingers and the contour of the neck."),
    ("vessel-protected","Preserve the hand","A colour key limits the change. The contour still needs manual cleanup."),
    ("colour","Recolour a moving subject","The centre swimsuit turns purple. The full-frame edit also repaints skin and sand."),
    ("colour-protected","Protect the surroundings","The same generated take with a soft matte. Check the straps, hair and adjacent arms.")
]


TRACKED=[
    ("remove","Erase one boat","The large hull at right disappears. Watch for a small residual mark in the water."),
    ("insert","Tracked insertion","The red sail holds its shape. The boat towers over the other vessels."),
    ("insert-scaled","Set a plausible scale","Manual correction. A smaller moving patch follows the estimated camera drift."),
    ("replace","Change the vessel","The white hull becomes a motorboat. The replacement is oversized."),
    ("replace-scaled","Rebuild at scene scale","Manual composite. A smaller motorboat sits over the generated clean water.")
]


def plate(n,title,caption,protected,repeat,total):
    card=Image.new("RGB",(1920,1080),"#0d141a")
    pen=ImageDraw.Draw(card)
    def line(x,y,size,text,colour="#fff9ee",serif=False):
        font="/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf" if serif else "DejaVuSans.ttf"
        pen.text((x,y),text,fill=colour,font=ImageFont.truetype(font,size),anchor="lm")
    gold="#e9bd89"
    line(70,70,21,"C O R E S O M E     /     V I D E O   S T U D I O                                        E D I T   W I T H   A I",gold)
    line(1650,70,23,f"STUDY  {n:02d}   /   {total:02d}",gold)
    line(65,164,76,title,serif=True)
    line(71,259,23,"01     SOURCE",gold)
    line(976,259,23,"02     GENERATED   +   COMPOSITE" if protected else "02     GENERATED",gold)
    line(71,888,31,caption)
    line(71,994,24,"HALF SPEED     /     49 FRAMES" if repeat else "REAL TIME     /     24 FPS",gold)
    line(1492,994,21,"INTERNAL REVIEW     •     29.11","#abc3ca")
    return np.asarray(card)


def sequence(root,cuts,cases):
    for n,(name,title,description) in enumerate(cases,1):
        parent=name.split("-")[0]
        protected=name!=parent
        if n>len(CASES):
            a=root.parent/"phase29/rig2-4/caribbean.mp4"
            b=root/("Edits" if protected else "rig3-vace-4")/(name+".mp4")
            if protected:
                assert digest(b)==json.loads((root/"Edits/placement.json").read_bytes())[parent]["sha256"]
        else:
            a=root/"rig3-edit-2"/(parent+"-input.mp4")
            b=root/("Edits" if protected else "rig3-edit-2")/(name+".mp4")
            assert digest(b)==json.loads((root/"Edits/bernini.json").read_bytes())[name]["sha256"]
        left,right=read(a),read(b)
        assert left.shape==right.shape and left.shape in ((49,320,544,3),(49,480,832,3))
        cuts.append(dict(case=name,source=digest(a),generated=digest(b),at=(n-1)*147,frames=147,review=description))
        for repeat in (False,True):
            base=plate(n,title,description,protected,repeat,len(cases))
            for i,(before,after) in enumerate(zip(left,right,strict=True)):
                canvas=base.copy()
                for x,frame in ((70,before),(976,after)):
                    height=round(874*frame.shape[0]/frame.shape[1])
                    pic=cv2.resize(frame,(874,height),interpolation=cv2.INTER_CUBIC)
                    canvas[297:297+height,x:x+874]=pic[:,:,::-1]
                canvas[948:951,70:1850]=[53,69,77]
                canvas[948:951,70:70+round(1780*(i+1)/49)]=[233,189,137]
                for _ in range(1+repeat):
                    yield av.VideoFrame.from_ndarray(canvas,format="rgb24").reformat(format="yuv420p")


def run(root,tracked=False):
    cv2.setNumThreads(1)
    verified_edits(root,"rig3-edit-2")
    cases=CASES
    if tracked:
        proof=verified_edits(root,"rig3-vace-4")
        assert proof["input_sha256"]["island.mp4"]==digest(root.parent/"phase29/rig2-4/caribbean.mp4")
        cases=CASES+TRACKED
    total=len(cases)*147
    target=root/("editing-plus.mp4" if tracked else "editing.mp4")
    assert not target.exists() and not target.with_suffix(".json").exists()
    cuts=[]
    with tempfile.TemporaryDirectory(dir=root) as work:
        stage=Path(work)/"reel.mp4"
        stats=media.encode_mp4([],stage,(1920,1080),24,lambda:None,
            edit=dict(crf=15,max_mbps=35,provenance="Coresome Video Studio | editing review"),
            composition=(total,sequence(root,cuts,cases)))
        with av.open(str(stage)) as movie:
            track,=movie.streams.video
            track.codec_context.thread_count=2
            assert track.frames==total and track.duration*track.time_base*24==total
            for i,f in enumerate(movie.decode(video=0)):
                assert i==f.pts*f.time_base*24
            assert i==total-1
        stats.update(sha256=digest(stage),cuts=cuts,passes=["1x","0.5x"],silent=True)
        stage.rename(target)
        target.with_suffix(".json").write_text(json.dumps(stats,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--tracked",action="store_true")
    run(**vars(p.parse_args()))
