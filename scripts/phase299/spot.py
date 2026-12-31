"""Private HD editorial conform from verified raw takes, separate stems and a saved timeline."""
import json
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from coresome import creator_media as media, creator_timeline as timeline
from coresome.creator_effects import synthesize
from scripts.phase298.production import digest
from scripts.phase298.rhythm import measure,verify_mix
from scripts.phase299.master import SIZE,verified

ART={
    "casa":("CASA LUME","A PRIVATE RESIDENCE","shore",96,"#0e242d","#fbf6ec"),
    "automatic":("CASA LUME","ISLAND LIVING","casa",96,"#0d2036","#fbfaf2"),
    "verre":("VERRE","EAU DE PARFUM","zest",100,"#f5e9d8","#4c2615"),
    "mare":("MARÉ","THE RESORT COLLECTION","tides",120,"#faf0da","#103b40"),
}
SERIF="/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"


def title(name):
    word,line,_,_,_,ink=ART[name]
    plate=Image.new("RGBA",SIZE)
    draw=ImageDraw.Draw(plate)
    x=333 if name=="verre" else 960
    y=510
    def lettering(text,face,px,gap,center):
        font=ImageFont.truetype(face,px)
        widths=[font.getlength(c) for c in text]
        left=x-(sum(widths)+gap*(len(widths)-1))/2
        for c,width in zip(text,widths):
            draw.text((left,center),c,font=font,fill=ink,anchor="lm")
            left+=width+gap
    lettering(word,SERIF,97 if name=="verre" else (162 if name=="mare" else 131),15 if name=="verre" else 20,y)
    lettering(line,"DejaVuSans.ttf",21 if name=="verre" else 24,7,y+112)
    if name=="verre":
        draw.polygon([(x-9,y-117),(x,y-138),(x+9,y-117),(x,y-96)],fill=ink)
    elif name in ("casa","automatic"):
        for dx in (-17,0,17):
            draw.line([(x+dx,y-170),(x+dx,y-120)],fill=ink,width=3)
    else:
        for dy in (-178,-165):
            curve=[(x+i,y+dy+5*np.sin(i/15)) for i in range(-48,49)]
            draw.line(curve,fill=ink,width=3)
    return plate


def finish(sequence,count,name):
    text=title(name)
    shade=Image.new("RGB",SIZE,ART[name][4])
    # Soft shoulder with a small warm bias. No high-pass or detail synthesis.
    table=[]
    for offset in ((1.5,0,-1.5) if name!="mare" else (0,1.5,1.5)):
        for v in range(256):
            x=v/255.
            value=3+248*x+18*(x-.5)*x*(1-x)+offset
            table.append(round(float(np.clip(value,0,255))))
    if name=="verre":
        ramp=np.clip((900-np.arange(1920))/430,0,1)
        ramp=ramp*ramp*(3-2*ramp)
        matte=Image.fromarray(np.tile(np.rint(200*ramp).astype(np.uint8),(1080,1)))
    else:
        matte=Image.new("L",SIZE,74 if name=="mare" else 102)
    for n,frame in enumerate(sequence):
        image=frame.to_image().point(table)
        end=count-1-n
        if end<94:
            alpha=min(1.,(94-end)/20)
            alpha=alpha*alpha*(3-2*alpha)
            image.paste(shade,(0,0),matte.point(lambda p:round(p*alpha)))
            image.paste(text,(0,0),text.getchannel("A").point(lambda p:round(p*alpha)))
        if min(n,end)<12:
            image=Image.blend(shade,image,min(1,n/6,end/12))
        yield av.VideoFrame.from_image(image).reformat(format="yuv420p")
    assert n+1==count


def material(root, source):
    """Trace any baked digital treatment back to every closed, direct-grid source."""
    if source not in {f"Group/{name}-{device}" for name in ("pace","slow","exit","follow")
                      for device in ("4090","5080")} | {"Tracked/rig2-ink","Tracked/rig4-ink","Motion/pace-4090"}:
        src, shot, (begin, _) = verified(root,source)
        return src, shot, begin, 1088, None
    src = root/(source+".mp4")
    record = json.loads(src.with_suffix(".json").read_bytes())
    if (src.is_symlink() or digest(src)!=record["sha256"]
            or (record["width"],record["height"],record["fps"])!=(1920,1080,24)):
        raise ValueError("Check derived source")
    if source.startswith(("Group/","Motion/")):
        base = root/"HD"/src.name
        master = json.loads(base.with_suffix(".json").read_bytes())
        if source.startswith("Motion/"):
            join=root/"cadence"/src.name
            timed=json.loads(join.with_suffix(".json").read_bytes())
            if (record["timing"]!="cadence" or timed["input_sha256"]!=master["sha256"]
                    or digest(join)!=timed["sha256"] or record["source"]!=timed["sha256"]
                    or record["interpolated_pictures"]!=timed["interpolated_pictures"]):
                raise ValueError("Check interpolated interval")
        if (master["sha256"]!=record.get("original",record["source"]) or digest(base)!=master["sha256"] or
                master["frames"]!=record["frames"] or not record["geometry_pass"]):
            raise ValueError("Check camera treatment")
        for cut in master["cuts"]:
            if verified(root,cut["take"])[1]["sha256"]!=cut["sha256"]:
                raise ValueError("Parent hash changed")
        parents = master["cuts"]
    else:
        take=src.name.split("-")[0]+"-first/glass"
        _,parent,(first,last)=verified(root,take)
        if record["source"]!=parent["sha256"] or record["frames"]!=last-first:
            raise ValueError("Check print source")
        parents=[dict(take=take,start=first,stop=last,sha256=parent["sha256"],at=0)]
    return src, dict(decoded=record["frames"],sha256=record["sha256"]), 0, 1080, dict(
        operation=record.get("method") or record["operation"], parents=parents)


def render(root,name,cuts,*,target=None,trim=0,ambience=.085,intro=0,decision=None,moves=None,crops=None):
    word,line,sound,bpm,_,_=ART[name]
    target=target or root/(name+".mp4")
    if target.exists():
        raise ValueError("Choose a fresh review copy")
    keys={}
    def key(k):
        return keys.setdefault(k,str(uuid4()))
    clips,jobs,paths,shots=[],{},{},[]
    total=0
    for i,cut in enumerate(cuts):
        source,start,length,*options=cut
        transition=options[0] if options else 0
        src,shot,begin,height,treatment=material(root,source)
        if start<begin or length<1 or start+length>shot["decoded"] or transition>length//2:
            raise ValueError(f"Check range in {source}")
        filename=source.replace("/","_")+".mp4"
        paths[filename]=src
        jobs[key(filename)]=dict(id=key(filename),kind="video",state="completed",output=dict(
            width=1920,height=height,fps=24,frames=shot["decoded"],filename=filename))
        total-=transition
        clips.append(dict(id=key(i),track="video",asset=key(filename),at=total,offset=start,
                          duration=length,sourceEnd=start+length,speed=1,dissolve=transition))
        shots.append(dict(shot=source,at=total,first=start,length=length,dissolve=transition,sha256=shot["sha256"]))
        if treatment:
            shots[-1]["treatment"]=treatment
        if crops and i in crops:
            scale,x,y=crops[i]
            margin=(scale-100)/2
            if scale<100 or abs(x-50)>margin or abs(y-50)>margin:
                raise ValueError("Crop would uncover the frame")
            clips[-1].update(scale=scale,x=x,y=y)
            shots[-1]["detail_crop"]=dict(scale=scale,x=x,y=y)
        if moves and i in moves:
            direction,amount,ease=moves[i]
            clips[-1]["reframe"]=shots[-1]["reframe"]=timeline.reframe(
                dict(move=direction,amount=amount,ease=ease))
        total+=length
    if total%24 or total<120:
        raise ValueError(f"Check cut duration {total}")
    duration=total//24
    score=root/("rig1-coverage" if name=="automatic" else "rig1-seam")/(sound+".wav")
    report=json.loads((score.parent/"trial.json").read_bytes())
    if not (report["storage_released"] and report["mining_restored"] and score.is_file()
            and not score.is_symlink() and digest(score)==report["artifacts"][score.name]):
        raise ValueError("Unverified audio")
    times=[(r["at"]-intro+trim+r["dissolve"]/2)/24 for r in shots[1:] if r["at"]>intro]
    beats=measure(score,duration,bpm,times)
    clips.append(dict(id=key("music"),track="music",file=score.name,at=intro,duration=total-intro,
                      gain=.91,fadeIn=5,fadeOut=28,normalize=True,offset=trim))
    if ambience:
        clips.append(dict(id=key("surf"),track="ambience",file=name+"-surf.wav",at=0,duration=total,
                          gain=ambience,fadeIn=12,fadeOut=25))
    project=dict(id=key("project"),version=1,title=word,canvas=dict(output_width=1920,output_height=1080),
                 timeline=dict(schema=1,fps=24,clips=clips,tracks={}))
    settings=timeline.render_settings(project,jobs.get,word,
              dict(preset="project",resolution=0,fps=24,quality="high",burn=True))
    assert settings["length"]==total and (settings["output_width"],settings["output_height"])==SIZE
    stems={score.name:digest(score)}
    with tempfile.TemporaryDirectory() as work:
        stage=Path(work)
        (stage/"input").mkdir()
        for filename,src in paths.items():
            shutil.copyfile(src,stage/filename)
        shutil.copyfile(score,stage/"input"/score.name)
        if ambience:
            surf=stage/"input"/(name+"-surf.wav")
            synthesize(dict(seconds=duration,seed=29991,intensity=42),{"ocean surf":1.},surf)
            stems[surf.name]=digest(surf)
            shutil.copyfile(surf,target.parent/surf.name)
        frames=timeline.composite(settings,stage,stage,lambda:None)
        kind="automatic assembly" if decision is not None else "editorial cut"
        framing="digital crops" if moves or crops else "centre crop"
        if any(c.get("treatment") for c in shots):
            framing="digital treatment and "+framing
        edit=dict(settings["edit"],crf=15,max_mbps=35,
                  provenance=f"Coresome | {kind} | 1920x1088 sources | {framing} | local score | private")
        stats=media.encode_mp4([],target,SIZE,24,lambda:None,edit=edit,audio_root=stage,
                              composition=(total,finish(frames,total,name)))
    with av.open(str(target)) as delivery:
        sound=delivery.streams.audio[0]
        assert sound.duration*sound.time_base==duration
        pcm=np.concatenate([f.to_ndarray() for f in delivery.decode(audio=0)],axis=1)
        rms=float(np.sqrt((pcm**2).mean()))
        assert np.isfinite(pcm).all() and .001<rms<.8
        peak=float(abs(pcm).max())
    with av.open(str(target)) as delivery:
        video=delivery.streams.video[0]
        assert video.frames==total and video.duration*video.time_base==duration
        video.codec_context.thread_count=2
        for i,f in enumerate(delivery.decode(video=0)):
            assert f.pts*f.time_base*24==i and (f.width,f.height)==SIZE
        assert i+1==total
    stats.update(sha256=digest(target),cuts=shots,stems=stems,project=project,jobs=jobs,
                 beat_analysis=beats,audio_rms=rms,audio_peak=peak,review_only=True,editorial=decision is None)
    if decision:
        stats.update(director=decision)
    target.with_suffix(".json").write_text(json.dumps(stats,indent=2)+"\n")
    stats["sync"]=verify_mix(target,score,trim/24,duration,at=intro/24)
    target.with_suffix(".json").write_text(json.dumps(stats,indent=2)+"\n")
    print(target.name,total,round(peak,3),round(rms,3),stats["sync"]["checks"],flush=True)
