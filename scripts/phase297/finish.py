"""Offline edit from verified generated takes. No stills, duplicated frames or optical flow."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile

import av
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageOps

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from coresome.creator_media import encode_mp4
from coresome.creator_effects import synthesize


def mix(root,stage,theme,duration):
    folder=stage/"input"
    folder.mkdir()
    tracks=[]
    def cue(name,kind,at,gain,length,fade=(20,50),normalize=False):
        tracks.append(dict(kind=kind,file=name,offset_ms=round(at*1000),trim_ms=0,length_ms=round(length*1000),
            volume=gain,normalize=normalize,fade_in_ms=fade[0],fade_out_ms=fade[1]))
    music=theme+".wav"
    shutil.copyfile(root/"rig1-score"/music,folder/music)
    cue(music,"music",0,{"earth":.78,"honey":.68,"water":.92}[theme],duration,(700,2200))
    narration=json.loads((root/"narration"/(theme+".json")).read_bytes())
    for line in narration:
        name=line["file"]
        shutil.copyfile(root/"narration"/name,folder/name)
        cue(name,"narration",line["start"],.93,line["end"]-line["start"],normalize=True)
    sounds={"water":[("ocean surf",0,14,.32),("birds",9,7,.055),("wind",18,12,.15)],
            "honey":[("cinematic whoosh",3.9,2,.19),("cinematic impact",14.75,2,.25),
                     ("cinematic whoosh",23.85,2,.16)],
            "earth":[("wind",0,13,.16),("footsteps",28.6,3,.11),("wind",42,12,.14),("birds",54,6,.053)]}
    for i,(effect,at,length,volume) in enumerate(sounds[theme]):
        name=theme+"-fx"+str(i)+".wav"
        synthesize(dict(seconds=length,seed=297820+i,intensity=50),{effect:1.},folder/name)
        cue(name,"effect",at,volume,length,(140,440))
    return tracks,narration


def lettering(size,theme):
    w,h=size
    cover=Image.new("RGBA",size)
    draw=ImageDraw.Draw(cover)
    def line(text,face,relative,space,position,color):
        font=ImageFont.truetype(face,round(w*relative))
        adv=[font.getlength(c)+w*space for c in text]
        x=(w-sum(adv)+w*space)/2
        for c,step in zip(text,adv):
            draw.text((x,h*position),c,font=font,fill=color,anchor="lm")
            x+=step
    serif="/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"
    roman="/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf"
    sans="DejaVuSans.ttf"
    if theme=="honey":
        line("AMBRE",serif,.102,.026,.153,"#351e15")
        line("EAU DE PARFUM",sans,.020,.0085,.21,"#482817")
    if theme=="water":
        line("Casa Marea",serif,.082,.0005,.475,"#fff9ec")
        line("PRIVATE RESIDENCE",sans,.0125,.0067,.60,"#fff9ec")
    if theme=="earth":
        line("The Blue Bowl",roman,.080,.0003,.46,"#fff7e2")
        line("A SHORT FILM",sans,.012,.007,.586,"#fff7e2")
    return cover


def ordered(root,recipe):
    size=tuple(recipe["size"])
    cover=lettering(size,recipe["theme"])
    theme=recipe["theme"]
    count=recipe["fps"]*recipe["duration"]
    n=0
    black=Image.new("RGB",size,"#080806")
    grade={"honey":(1.015,1.,.98),"water":(1.01,1.,.995),"earth":(1.025,1.,.974)}[theme]
    table=[int(max(0,min(255,((i-110)*1.045+110)*k))) for k in grade for i in range(256)]
    for name,start,length in recipe["cuts"]:
        take=root/(name+".mp4")
        with av.open(str(take)) as clip:
            stream=clip.streams.video[0]
            stream.codec_context.thread_count=2
            assert stream.frames>=start+length and start>=0 and length>0
            for i,frame in enumerate(clip.decode(video=0)):
                if i<start:
                    continue
                if i>=start+length:
                    break
                im=frame.to_image()
                if im.width==size[0] and 0<im.height-size[1]<=32:
                    top=(im.height-size[1])//2
                    im=im.crop((0,top,im.width,top+size[1]))
                elif im.height==size[1] and 0<im.width-size[0]<=32:
                    left=(im.width-size[0])//2
                    im=im.crop((left,0,left+size[0],im.height))
                elif im.size!=size:
                    if size==(1920,1080):
                        raise ValueError("Full HD cut requires full resolution source frames")
                    im=ImageOps.fit(im,size,method=Image.Resampling.LANCZOS)
                im=im.point(table)
                sec=n/recipe["fps"]
                remaining=(count-1-n)/recipe["fps"]
                if (theme=="earth" and .85<=sec<=5.2) or (theme!="earth" and remaining<=4.75):
                    t=sec-.85 if theme=="earth" else 4.75-remaining
                    alpha=max(0.,min(1.,t/.75,(4.35-t)/.52 if theme=="earth" else remaining/.52))
                    if theme!="honey":
                        im=Image.blend(im,black,.36*alpha)
                    im.paste(cover,(0,0),cover.getchannel("A").point(lambda x:round(x*alpha)))
                light=min(1.,sec/.55,remaining/.95)
                if light<1:
                    im=Image.blend(black,im,light)
                n+=1
                yield av.VideoFrame.from_image(im).reformat(format="yuv420p")
    assert n==count


def finish(root,recipe,target):
    fps,duration,theme=recipe["fps"],recipe["duration"],recipe["theme"]
    assert sum(c[2] for c in recipe["cuts"])==fps*duration
    inputs={}
    for name,start,length in recipe["cuts"]:
        source=root/(name+".mp4")
        receipt=json.loads((source.parent/"trial.json").read_bytes())
        assert receipt["artifacts"][source.name]==hashlib.sha256(source.read_bytes()).hexdigest()
        inputs[name]=receipt["artifacts"][source.name]
    with tempfile.TemporaryDirectory() as work:
        stage=Path(work)
        audio,narration=mix(root,stage,theme,duration)
        edit=dict(audio=audio,crf=15,max_mbps=24,provenance=recipe["title"]+" | Wan 2.2, ACE-Step, Piper | Coresome engineering cut")
        result=encode_mp4([],target,tuple(recipe["size"]),fps,lambda:None,composition=(fps*duration,ordered(root,recipe)),
            edit=edit,audio_root=stage)
    with av.open(str(target)) as test:
        a=test.streams.audio[0]
        wave=np.concatenate([f.to_ndarray() for f in test.decode(audio=0)],axis=1)
        assert np.isfinite(wave).all() and np.max(np.abs(wave))<=1.05
        result.update(audio_seconds=float(a.duration*a.time_base),peak=float(np.max(np.abs(wave))),
                      rms=float(np.mean(wave**2)**.5),fps=fps,rate=a.rate)
    result.update(inputs=inputs,narration=narration,audio_tracks=audio,recipe=recipe,sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    target.with_suffix(".json").write_text(json.dumps(result,indent=2)+"\n")
    print(target.name,result["sha256"],result["peak"],result["audio_seconds"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("edl",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    finish(args.root,json.loads(args.edl.read_text()),args.output)
