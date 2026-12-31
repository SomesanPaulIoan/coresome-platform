"""Private, reproducible HD conform. No substitution for missing or unverified footage."""
import argparse
import json
from pathlib import Path
import tempfile
import shutil

import av
import cv2
import numpy as np
from PIL import Image, ImageFont, ImageDraw

from coresome import creator_media as media
from scripts.phase2912.quality import digest, verified
from scripts.phase298.rhythm import measure, verify_mix

CAMPAIGNS = {
    "silk": ("S I L K", "THE COAST COLLECTION", "silk", 120),
    "road": ("S E R R A", "THE ATLANTIC DRIVE", "road", 120),
    "glass": ("N É R I", "EAU DE PARFUM", "mineral", 96),
    "villa": ("T H Y R A", "A HOUSE BY THE SEA", "limestone", 96),
    "rime": ("R I M E", "ICELAND    /    NORTH", "rime", 96),
    "ember": ("E M B E R", "GLASSWORKS", "ember", 120),
}


def resolve(root, path):
    path = root/path
    if path.parent.name in ("Panorama","PanoramaB") and path.name=="crossing.mp4":
        receipt = json.loads(path.with_suffix(".json").read_bytes())
        assert digest(path)==receipt["sha256"] and not receipt["camera_generated"]
        assert all(digest(root/s["source"])==s["sha256"] for s in receipt["sources"])
        return dict(sha256=receipt["sha256"],decoded=600,target=[832,480,600],technique=receipt["technique"])
    if path.parent.name == "Maquette" and path.name in {f"view{i}.mp4" for i in range(7)}:
        receipt = json.loads((path.parent/"geometry.json").read_bytes())
        assert digest(path)==receipt["angles"][path.name] and receipt["source"]==digest(Path(__file__).with_name("house.cpp"))
        return dict(sha256=digest(path),decoded=120,target=[1920,1080,120],technique="Original architectural scale model, ray traced")
    if path.parent.name == "Product" and path.name in {f"angle{i}.mp4" for i in range(3)}:
        return dict(sha256=digest(path), decoded=120, target=[1920,1080,120], technique="3D ray tracing")
    record = json.loads((path.parent/"trial.json").read_bytes())
    shot = verified(path, record)
    w,h,_ = shot["target"]
    technique = "native Full HD crop" if (w,h) == (1920,1088) else f"{w} × {h} generated, spatial resize"
    if shot.get("guide"):
        technique=f"Video-to-video from {shot['guide']}, denoise {shot['denoise']}, spatial resize"
    return dict(shot, technique=technique)


def director(root, production="ember", *, cutdown=False):
    if production not in ("ember","rime") or (cutdown and production!="rime"):
        raise ValueError("Check approved programme")
    folder = root/("rig2-ember" if production=="ember" else "rig1-short")
    record = json.loads((folder/"trial.json").read_bytes())
    checks = json.loads((folder/"quality.json").read_bytes())
    expected,length,cap = (15,96,2) if production=="ember" else (6,120,1)
    assert len(record["plan"]["shots"]) == expected and 1 <= len(record["batches"]) <= 2
    assert record["max_retries"]==cap and expected<=len(checks)<=expected+cap
    assert record["plan"]["frames_per_cut"]==length
    if production=="rime":
        from scripts.phase2912.shortform import arrange, PROMPT
        assert record["brief"]==PROMPT and arrange(PROMPT,record["drafts"][-1])==record["plan"]
        assert record["scores"]["rime"]["prompt"]==record["plan"]["music"]
    choices, selected = [], []
    for i,scene in enumerate(record["plan"]["shots"]):
        name = f"{production}{i:02d}"
        def penalty(stem):
            check = checks.get(stem+".mp4", {})
            if "motion" not in check or check.get("error"):
                return 100
            return (10*bool(check["black"])+len(check["warnings"])+bool(check["exact_small_repeats"])
                    + int(check["mean_change"]<.5))
        winner = min((name,name+"-retry"),key=penalty)
        if penalty(winner)>=100:
            raise ValueError(f"No take for shot {i+1}")
        path = f"{folder.name}/{winner}.mp4"
        shot = resolve(root,path)
        assert not shot["source"] and shot["prompt"] == scene["prompt"]
        choices.append(dict(shot=i+1,source=path,flags=penalty(winner),act=scene["act"]))
        selected.append((path,0,length))
    if cutdown:
        # Keep every story beat. Prefer fewer review flags and break ties in script order.
        indices=[min((i for i,c in enumerate(choices) if c["act"]==act),
                     key=lambda i:choices[i]["flags"]) for act in range(3)]
        choices=[choices[i] for i in indices]
        selected=[selected[i] for i in indices]
    return selected,dict(brief=record["brief"],story=record["plan"],choices=choices,
                         attempts=len(checks),retry_cap=cap,library_shots=0,manual_swaps=0,cutdown=cutdown)


def title(name):
    word,line,_,_ = CAMPAIGNS[name]
    plate = Image.new("RGBA",(1920,1080))
    draw = ImageDraw.Draw(plate)
    font = "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"
    x = 405 if name == "glass" else 960
    if name == "road":
        font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    draw.text((x,493), word, anchor="mm", fill="#fffaf0", font=ImageFont.truetype(font,110 if name=="glass" else 130))
    draw.line((x-40,595,x+40,595),fill="#fffaf0",width=2)
    draw.text((x,659),"  ".join(line),anchor="mm",fill="#fffaf0",font=ImageFont.truetype("DejaVuSans.ttf",24))
    return np.asarray(plate)


def compose(root, name, cuts, total, curves=None):
    text = title(name)
    shade = np.array((3,12,22) if name!="ember" else (20,9,6),np.uint8)
    lut = np.empty((1,256,3), np.uint8)
    u = np.linspace(0,1,256)
    for k,g in enumerate((1.012,1.,.98) if name in ("villa","ember") else (.988,1.,1.012)):
        lut[0,:,k] = np.clip(2+g*250*(u+.10*(u-.5)*u*(1-u)),0,255)
    matte = text[:,:,3]>0
    n = 0
    for cut in cuts:
        with av.open(str(root/cut["shot"])) as clip:
            v, = clip.streams.video
            v.codec_context.thread_count = 2
            assert v.average_rate == 24 and v.frames==cut["raster"][2]
            for i,frame in enumerate(clip.decode(video=0)):
                if i < cut["first"]:
                    continue
                if i >= cut["first"]+cut["length"]:
                    break
                assert frame.pts*frame.time_base*24 == i and [frame.width,frame.height]==cut["raster"][:2]
                rgb = frame.to_ndarray(format="rgb24")
                if curves and n in curves:
                    y,goal,gain = curves[n]
                    adjust = np.clip(np.rint(goal+(np.arange(256)-y)*gain),0,255).astype("uint8")
                    rgb = cv2.LUT(rgb,adjust)
                h,w = rgb.shape[:2]
                if w*9 < h*16:
                    y = (h-round(w*9/16))//2
                    rgb = rgb[y:y+round(w*9/16)]
                if rgb.shape[:2] != (1080,1920):
                    rgb = cv2.resize(rgb,(1920,1080),interpolation=cv2.INTER_CUBIC)
                rgb = cv2.LUT(rgb,lut)
                remaining = total-n
                if remaining<=88:
                    p = min(1., (88-remaining)/16)
                    rgb = cv2.addWeighted(rgb,1-.38*p,np.broadcast_to(shade,rgb.shape).copy(),.38*p,0)
                    rgb[matte] = (rgb[matte]*(1-p) + text[matte,:3]*p).astype("uint8")
                if min(n,remaining)<10:
                    a = min(n/7,remaining/10,1.)
                    rgb = cv2.convertScaleAbs(rgb,alpha=a)
                n += 1
                yield av.VideoFrame.from_ndarray(rgb,format="rgb24").reformat(format="yuv420p")
    if n != total:
        raise ValueError("Incomplete film")


def render(root, name, programme, *, output=None, automatic=None, coast=None):
    cv2.setNumThreads(1)
    target = root/((output or name)+".mp4")
    if target.exists() or target.with_suffix(".json").exists():
        raise ValueError("Keep the previous cut")
    word,sub,cue,bpm = CAMPAIGNS[name]
    score = root/("rig1-short" if name=="rime" else "rig3-score")/(cue+".wav")
    audio = json.loads((score.parent/"trial.json").read_bytes())
    assert audio["storage_released"] and audio["mining_restored"] and digest(score)==audio["artifacts"][score.name]
    curves = {}
    if coast is not None:
        from scripts.phase2912.chains import cuts as chain_cuts
        assert name=="silk" and coast in (2,4) and automatic is None
        assert programme==chain_cuts(root/f"rig{coast}-full",32)
        grade = root/"compare"/f"coast{coast}.json"
        proof = json.loads(grade.read_bytes())
        assert digest(root/"Chains"/f"rig{coast}-full-32.mp4")==proof["sha256"]
        curves = {n:(y,goal,gain) for n,y,goal,gain in proof["curves"]}
        assert sorted(curves)==list(range(600,720))
    total, cuts = 0, []
    for path,start,length in programme:
        shot = resolve(root,path)
        if not (start >= shot.get("overlap",0) and length>0 and start+length <= shot["decoded"]):
            raise ValueError(f"Bad trim in {path}")
        cuts.append(dict(shot=path,sha256=shot["sha256"],first=start,length=length,at=total,dissolve=0,
                         raster=shot["target"],technique=shot["technique"]))
        total += length
    assert total%24 == 0
    duration = total//24
    beats = (measure(score,duration,bpm,[c["at"]/24 for c in cuts[1:]]) if len(cuts)>1 else
             dict(stem=score.name,sha256=digest(score),requested_bpm=bpm,cuts_seconds=[]))
    edit = dict(quality="high",crf=15,max_mbps=35,provenance="Coresome Video Studio | HD edit | private review",
                audio=[dict(kind="background",file=score.name,offset_ms=0,trim_ms=0,length_ms=duration*1000,
                            volume=.87,fade_in_ms=180,fade_out_ms=1200,loop=False,normalize=True)])
    with tempfile.TemporaryDirectory(dir=root) as work:
        stage = Path(work)
        (stage/"input").mkdir()
        shutil.copyfile(score,stage/"input"/score.name)
        stats = media.encode_mp4([],stage/"film.mp4",(1920,1080),24,lambda:None,edit=edit,audio_root=stage,
                                 composition=(total,compose(root,name,cuts,total,curves)),rgb_composition=True)
        with av.open(str(stage/"film.mp4")) as film:
            stream, = film.streams.audio
            assert stream.start_time==0 and stream.duration*stream.time_base==duration
            pcm = np.concatenate([f.to_ndarray() for f in film.decode(audio=0)],axis=1)
            assert np.isfinite(pcm).all()
        sync = verify_mix(stage/"film.mp4",score,0,duration)
        sync["file"] = target.name
        stats.update(sha256=digest(stage/"film.mp4"),cuts=cuts,score=cue,beat_analysis=beats,
                     audio_peak=float(abs(pcm).max()),audio_rms=float(np.sqrt((pcm**2).mean())),sync=sync,
                     director=automatic,human_selection=automatic is None,title=[word,sub],native_master=False)
        if curves:
            stats["editorial_grade"]=dict(source=str(grade.relative_to(root)),sha256=digest(grade),
                first=600,frames=120,method="Reference exposure and contrast match before HD grade")
        (stage/"film.mp4").rename(target)
        target.with_suffix(".json").write_text(json.dumps(stats,indent=2,allow_nan=False)+"\n")
        print(target.name,total,round(stats["audio_peak"],4),flush=True)


def campaign(root,name):
    # Manual trims of freshly generated coverage only. Keep enough handle on each
    # cut to move by up to three frames towards a measured musical attack.
    A,B,C,D="rig2-coverage","rig4-second","rig2-turn","rig4-turn"
    line = {
        "road":[(C,"hairpin",9,72), (A,"chrome",62,54), (B,"bend",8,96),
                (B,"road",5,40), (A,"run",10,96), (A,"chrome",6,54),
                (C,"headlamp",35,28), (B,"run",27,84), (C,"overtake",7,108),
                (B,"park",17,88)],
        "villa":[(C,"overhead",78,36), (A,"villa3",11,96), (C,"front",5,48),
                 (A,"villa1",11,96), (C,"hall",10,106), (C,"water",9,104),
                 (A,"villa2",12,96), (D,"overhead",85,30), (B,"villa6",7,108)]
    }[name]
    assert sum(c[3] for c in line)==720
    cue,bpm=CAMPAIGNS[name][2:]
    original=np.cumsum([c[3] for c in line])[:-1]
    measured=measure(root/"rig3-score"/(cue+".wav"),30,bpm,(original/24).tolist())
    adjusted=[0,*measured["nearby_frames"],720]
    cuts=[]
    for i,(folder,shot,first,_) in enumerate(line):
        n=adjusted[i+1]-adjusted[i]
        cuts.append((f"{folder}/{shot}.mp4",min(first,121-n),n))
    return cuts


def chain(folder):
    return [(f"{folder}/silk{i}.mp4",17 if i else 1,120) for i in range(5)]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("name")
    p.add_argument("--version")
    a = p.parse_args()
    if a.name == "rime":
        for cutdown in (False,True):
            selections, decision = director(a.root,"rime",cutdown=cutdown)
            render(a.root,a.name,selections,automatic=decision,output="rime-15" if cutdown else "rime")
    elif a.name == "ember":
        selections, decision = director(a.root)
        render(a.root,a.name,selections,automatic=decision,output=a.version)
    elif a.name == "silk":
        render(a.root,a.name,chain("rig2-coverage"),output=a.version)
    elif a.name in ("road","villa"):
        render(a.root,a.name,campaign(a.root,a.name),output=a.version)
    elif a.name == "model":
        render(a.root,"villa",[(f"Maquette/view{i}.mp4",0,120) for i in range(7)],output="villa-model")
    elif a.name == "glass":
        render(a.root,a.name,[("rig2-coverage/light.mp4",3,72),("Product/angle0.mp4",0,120),
                              ("Product/angle1.mp4",0,120),("Product/angle2.mp4",0,120)],output=a.version)
    else:
        raise ValueError("Check film name")
