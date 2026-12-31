"""Build a self-contained Mac-friendly screening room. Only explicit internal evidence is copied."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

import av
from PIL import Image, ImageOps

from scripts.phase298.production import digest
from scripts.phase298 import guide

HERE = Path(__file__).parent
ROOT = HERE.parents[1]


def collection(data, out, *, edition="298"):
    out.mkdir(exist_ok=True, parents=True)
    records, copied = [], set()
    now = data/("phase"+edition)

    def copy(path, rel=None):
        path = Path(path)
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing evidence {path.name}")
        if rel is None and path.is_relative_to(now/"Studio"):
            rel = path.relative_to(now)
        if rel is None:
            prefix=next(k for k in ("297","298",edition) if path.is_relative_to(data/("phase"+k)))
            rel = Path("Media")/prefix/path.relative_to(data/("phase"+prefix))
        dest = out/rel
        if not dest.resolve().is_relative_to(out.resolve()):
            raise ValueError("Invalid asset path")
        if dest not in copied:
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists() or dest.stat().st_mtime_ns != path.stat().st_mtime_ns:
                shutil.copy2(path, dest)
            copied.add(dest)
        return dest.relative_to(out).as_posix()

    def add(group, title, badge, path, note, other=None, *, left="Original", right="Result",
            speed=1, end=None, music=None, take=.27, details=None):
        def read(p):
            with av.open(str(p)) as f:
                v = f.streams.video[0]
                return float(v.average_rate), float(v.duration*v.time_base), v.width, v.height, bool(f.streams.audio)
        fps, seconds, w, h, audio = read(path)
        duration = min(seconds/speed, end if end is not None else seconds/speed)
        size = f"{w} × {h}"
        if other:
            fps, t, w2, h2, _ = read(other)
            duration = min(duration, t)
            if (w, h) != (w2, h2):
                size += f"  →  {w2} × {h2}"
        poster = out/"Frames"/(hashlib.sha256(f"{title}@{take}".encode()).hexdigest()[:16]+".jpg")
        poster.parent.mkdir(exist_ok=True)
        if not poster.exists() or poster.stat().st_mtime < path.stat().st_mtime:
            with av.open(str(path)) as f:
                v = f.streams.video[0]
                v.codec_context.thread_count = 2
                n = round(take*seconds*v.average_rate)
                f.seek(int(n/v.average_rate/v.time_base), stream=v)
                for frame in f.decode(video=0):
                    if float(frame.pts*frame.time_base*v.average_rate)+.5 >= n:
                        break
                thumb = ImageOps.contain(frame.to_image(), (960, 600), Image.Resampling.LANCZOS)
                thumb.save(poster, quality=89, optimize=True)
        copied.add(poster)
        if details is None and path.with_suffix(".json").exists():
            details = path.with_suffix(".json")
        records.append(dict(group=group, title=title, badge=badge, file=copy(path), note=note,
                            poster=poster.relative_to(out).as_posix(), size=size, fps=round(fps, 3),
                            duration=duration, audio=audio, second=copy(other) if other else None,
                            a=left, b=right, speed=speed, music=copy(music) if music else None,
                            details=copy(details) if details else None))

    return records, copied, copy, add


def build(data, out):
    now, old = data/"phase298", data/"phase297"
    records,copied,copy,add=collection(data,out)
    g = "Films"
    add(g, "Soleil", "New · enhanced 1080p", now/"soleil-15.mp4",
        "Three generated shots, each five seconds. I chose the starting photograph from four new Image Studio candidates. The next two takes use nine frames of history each. Watch the feet, faces and the change in framing. The rejected exit is in the failure reel.",
        music=now/"rig1-campaign/tide.wav", take=.15)
    for name, title, desc in (("azul", "Azul", "A thirty-second villa spot. A direct aerial, architecture, a generated interior and a pool at dusk. The cut mixes native and resized sources, with digital moves and a new local score. The first 400 ms of the stem are trimmed for timing."),
                              ("neroli", "Néroli", "Glass, citrus, blossom and resin. A brief part of the 4090 orbit leads into a stable closing take. The rest of the orbit is held due to changing geometry. Three cuts moved to match accents in the new local score.")):
        if (now/(name+".mp4")).exists():
            add(g,title,"New · assembled",now/(name+".mp4"),desc,music=now/"rig1-coverage"/(name+".wav"),
                take=.81 if name=="neroli" else .27)
    if (now/"soleil-final.json").exists():
        add(g, "Soleil · alternate ending", "New · review cut", now/"soleil-final.mp4",
            "The DPM++ 2M continuation clears the frame. Watch the woman in teal as the group crosses, the accelerated turn and the shift in sky color. Held for review. Compare with the failed first cut.", take=.8)
    if (now/"soleil-island.json").exists():
        add(g, "Soleil · island cut", "New · editorial ending", now/"soleil-island.mp4",
            "The same three beach windows finish with a separate generated aerial under the resort title. This 20-second version cuts away at 15 seconds. The failed continuous exits remain in the collection.",music=now/"rig1-campaign/tide.wav",take=.84)
    if (now/"azure.mp4").exists():
        add(g, "Azure", "New · automatic draft", now/"azure.mp4",
            "One brief and six preselected references. A new local plan matched a cached visual ranking exactly. Two retakes, new music, surf, color and assembly were automatic. The three views last ten seconds each. Movement is too restrained, with three warnings still present.",
            music=now/"rig1-studio/film.wav")
    add(g, "Casa Marea", "29.7 · direct source", old/"casa-marea.mp4",
        "The original thirty-second villa spot. All source frames were generated at 1920 × 1088 and cropped by four rows on each side vertically. The interior curtain, pool and dusk shots are separate takes.", take=.34)
    add(g, "Ambre", "29.7 · portrait", old/"ambre.mp4",
        "The original fragrance film, including the bottle, citrus, flowers, resin and a hand. Compare the pack shot with the later orbit experiments.",take=.042)
    add(g,"The Blue Bowl","29.7 · 60 seconds",old/"the-blue-bowl.mp4",
        "A prior longer assembled short film for continuity review. Check hands, apron and object geometry.")
    add(g,"Editing reel","29.7 · comparisons",old/"editing.mp4",
        "Prior edits at review scale. Use the individual pairs below to reveal the entire source or the edited take.")
    g = "Enhancement"
    source = old/"rig4-refine/lagoon.mp4"
    for suffix,label,rate in (("1080","1080p",24),("4k","4K",24),("4k60","4K at 60 fps",60),
                             ("half-30","Half speed · 30 fps",30),("half-60","Half speed · 60 fps",60)):
        slow = suffix.startswith("half")
        result = now/"finish"/("coast-"+suffix+".mp4")
        add(g, label, "New · motion" if slow else "New · enhanced",source,
            ("A plays the original at 0.5×. B uses RIFE between neighboring frames and conventional spatial resizing." if slow else
             "A is the 832 × 480 original. B uses the Coresome Detail 1 model."+
             (" RIFE estimates the intermediate frames." if rate==60 else ""))+
            " Both cover the same 120-frame interval. B uses a small center crop to 16∶9. Watch boats, palm edges and surf. Open B for the full file.",
            result, left="Source · 0.5×" if slow else "832 × 480", right=label, speed=.5 if slow else 1, details=result.with_suffix(".json"))
    for folder,label in (("benchmark","Lagoon"),("holdout","Curtain"),("nighttest","Facade")):
        base = now/folder
        scores = base/"scores.json"
        if not scores.exists():
            continue
        measured = json.loads(scores.read_bytes())
        note = ("One 120-frame sequence. The 1080p reference comes from a direct 1920 × 1088 take. "
                "A 540p compressed copy is the input for every reconstruction. Lower temporal error is better. ")
        for a,b,first,second,title in (
                ("compressed","reference","540p","Reference","Source and reference"),
                ("lanczos","detail","Lanczos","Detail 1","Spatial model"),
                ("lanczos","temporal","Lanczos","Aligned Detail 1","Temporal model"),
                ("lanczos","adaptive","Lanczos","Texture blend","Texture blend"),
                ("reference","temporal","Reference","Aligned Detail 1","Reconstruction")):
            if b not in measured and b != "reference":
                continue
            numbers = " · ".join(f"{n} {measured[k]['temporal_error_y']:.3f}" for k,n in ((a,first),(b,second)) if k in measured)
            add("Restoration tests",label+" · "+title,"New · known reference",base/(a+".mp4"),
                note+numbers,base/(b+".mp4"),left=first,right=second,details=scores)
    if (now/"interpolation.json").exists():
        for key,label in (("walk","Walking"),("pan","Crossing"),("water","Surf")):
            samples=now/"interpolation"/key
            row=json.loads((samples/"scores.json").read_bytes())
            score=row["scores"]["motion"]
            for other,title,tag in (("actual","Hidden frames","Actual"),("hold","Slow motion","Hold"),
                                    ("blend","Dissolve","Blend")):
                add("Frame interpolation",label+" · "+title,"New · known reference",samples/(other+".mp4"),
                    "Every other real picture was hidden. The right side estimates those 60 missing pictures using the two neighbors. "
                    f"Lower squared error than repeating the prior frame in {score['wins_over_hold']} of 60 cases. "
                    f"Step around frame {score['worst_odd_frame']} to inspect the largest mean absolute error.",
                    samples/"motion.mp4",left=tag,right="RIFE",details=samples/"scores.json")
    g = "Selective edits"
    base = old/"rig4-bernini"
    add(g,"Just the right boat","New · tracked",base/"empty-input.mp4",
        "A new one-click track limits a real Bernini-R clean plate to the right boat. The left boat stays. The narrow tracker relies on hull contrast and covers 33 frames.",
        now/"edits/one-boat.mp4", details=now/"edits/selection.json")
    add(g,"Inside the selection","New · matte",base/"empty-input.mp4",
        "Drag across the water to inspect the moving mask. Pixels outside the feather are unchanged before H.264 encoding.",now/"edits/selection.mp4",right="Selection")
    for folder,name,title,note in (
        ("rig4-bernini","empty","Remove both boats","The prior clean plate removes both boats. Check the texture left in the water."),
        ("rig4-bernini","garden","Background replacement","An instruction changes the setting. Watch the boundary as the hand approaches."),
        ("rig4-bernini","emerald","Recolor the liquid","Check the glass and reflections, especially the shadow cast by the hand."),
        ("rig4-bernini","nightfall","Day into night","Compare windows and lighting against the source. Unrequested changes remain."),
        ("rig4-objects2","air","Insert a seaplane","Rejected for excessive displacement. The plane appears, then travels too far."),
        ("rig4-objects2","cap","Replace the stopper","Compare the grip with the new cut-glass stopper."),
        ("rig4-objects2","roses","Replace the product","A vase of roses replaces the bottle. Finger contact needs work.")):
        add(g,title,"29.7 · Bernini-R",old/folder/(name+"-input.mp4"),note,old/folder/(name+".mp4"))
    add(g,"Portrait background","29.7 · tracked",old/"rig4-plates/studio.mp4","Inspect the hairline and shoulder against the alternate background.",old/"rig4-plates/terrace.mp4")
    g = "Resolution and motion"
    if (now/"azure-framed.mp4").exists():
        add(g, "Azure · digital framing", "New · editor", now/"azure.mp4",
            "The same generated shots and sound. On the right I added three digital moves with the editor. Look for an opening push, a rightward pan across the facade and a final pullback. Cropping sacrifices field of view and adds no new parallax.",
            now/"azure-framed.mp4",left="Automatic cut",right="Editor framing",details=now/"azure-framed.json",take=.47)
    add(g,"Direct Full HD · 5 seconds","29.7 · paired",old/"rig2-cinema4/lagoon.mp4",
        "The same island sampled at the full grid on each configuration. These are the original 121-frame 1920 × 1088 decodes before cropping. Hardware feasibility remains separate from release qualification.",
        old/"rig3-cinema/lagoon.mp4",left="4 × 4090",right="5 × 5080")
    add(g,"Direct Full HD · 10 seconds","29.7 · staged",old/"rig2-stage10/approach10.mp4",
        "A direct 241-frame 1920 × 1088 take on one 4090 with staging and overlapping VAE decode. The previous memory failure counts against reliability.")
    add(g,"One frame or nine","29.7 · continuation",old/"rig3-history/tail-1.mp4",
        "Same continuation request, different history. Watch the implausible wave and compare the camera path.",old/"rig3-history/tail-9.mp4",left="One input frame",right="Nine input frames")
    add(g,"From text to reference","New · two methods",now/"rig2-repeat/shore.mp4",
        "The text-only request gave four subjects moving away. The Image Studio reference kept three moving toward camera. Hardware, conditioning and seed changed, so this is a creative comparison.",now/"rig1-campaign/walk.mp4",left="Text alone",right="Reference")
    add(g,"Island interior","New · 5080",now/"rig4-paired/salon.mp4","The interior fits the palette but shows very little dolly movement.")
    if (now/"azure.mp4").exists():
        for part,part_name in (("1a","First shot"),("1b","First continuation")):
            base=now/"rig1-studio"
            add(g,"Azure · "+part_name,"New · automatic retry",base/("take-"+part+".mp4"),
                "The local review flagged low motion. A fresh seed cleared the warning, but the camera barely moves. Watch the palms and boats.",
                base/("take-"+part+"-retake.mp4"),left="First attempt",right="Automatic choice",details=now/"azure.json")
    g="Failures and holds"
    add(g,"Soleil · rejected first cut","New · failed exit",now/"soleil-first-cut.mp4",
        "The last take distorts the model in coral. The uncut ending and warnings are retained. The shorter film omits that take.",take=.71)
    add(g,"Exit breakdown","New · rejected",now/"rig1-campaign/exit.mp4",
        "The center figure stretches as she passes the lens. The flicker detector marks a sustained problem near 1.88 seconds.",take=.57)
    for new,prior,shape in (("rig2-repeat","rig2-matched","4090"),("rig4-paired","rig3-repeat","5080")):
        for name,label,note in (("approach","Facade","Structural collapse persists despite reduced flow shift."),
                                 ("evening","Blue hour","Check the building perimeter and perceived pan direction.")):
            add(g,label+" · "+shape,"Shift 8 vs 5",old/prior/(name+".mp4"),note+" Identical reference, seed, guidance, sampler and step count."+(" The 5080 tests used different hosts." if shape=="5080" else ""),
                now/new/(name+".mp4"),left="29.7 · shift 8",right="29.8 · shift 5")
    add(g,"Changing bottle geometry","New · paired",now/"rig2-repeat/bottle.mp4",
        "The orbit adds visible movement but the bottle and cap change shape. The two configurations produce nearly the same failure.",
        now/"rig4-paired/bottle.mp4",left="4 × 4090",right="5 × 5080")
    follow=now/"rig1-coverage"
    if (now/"coverage.json").exists():
        for key,title,note in (
                ("pass","A missing subject","The woman in coral disappears before she can pass the camera. The automated stability review missed this."),
                ("pan","Exit to the left","The pan adds a figure and leaves a pink patch above the water. Inspect the first two seconds and the horizon."),
                ("arc","Turning toward the water","A more natural slowing of the group, with limited change of angle. The right figure turns. A side-on shot was requested."),
                ("day","Unexpected photographer","The camera instruction brings a photographer into the shot. Compare the right edge with the opening."),
                ("blue","Blue hour on a tripod","Much steadier architecture under a static instruction. Very little movement."),
                ("amber","The restrained orbit","The bottle stays closer to the design, but the camera barely moves. Used for the closing product view.")):
            add(g,title,"New · coverage",follow/(key+".mp4"),note,details=now/"coverage.json")
    study = now/"rig1-study"
    if (now/"study.json").exists():
        for n,title in (("uni_pc","UniPC"),("dpmpp_2m","DPM++ 2M"),("euler","Euler")):
            if (study/(n+".mp4")).exists():
                add(g,"Exit study · "+title,"New · matched",follow/"pan.mp4",
                    "Same prompt, seed, nine-frame history, grid and step count. The left take uses guidance 5. The right uses 3.5. Check anatomy, people count and whether all three leave the frame.",
                    study/(n+".mp4"),left="UniPC · 5",right=title+" · 3.5",details=now/"study.json")
    g = "Retiming lab"
    add(g,"Check the last frame","Original vs export",now/"retiming/clock.mp4",
        "A plays the ten-second source at half speed in your browser. B plays the twenty-second export at 1×. "
        "Both should show the amber cue at ten seconds and finish on green 239. Open B to check the file and its own audio.",
        now/"retiming/speed-0.5.mp4",left="10 s · 0.5×",right="20 s · 1×",speed=.5,details=now/"retiming/results.json")
    for n in (0.5,0.25,0.75,1,1.5,2,4):
        add(g,str(n)+"× speed","Decoded MP4",now/"retiming"/f"speed-{n}.mp4",
            "Ten seconds of numbered source video. The flash and tone change occur at source second five. The green final frame is 239. Read the actual measured durations in the attached result.",details=now/"retiming/results.json")
    add(g,"Three consecutive trims","Mixed speeds",now/"retiming/cuts.mp4","Three ranges at 0.5×, 1.5× and 2×, delivered at 30 fps. The mid-source cue is deliberately excluded.")
    for sub in sorted((now/"Studio").glob("*-*")):
        if sub.is_dir():
            engine,width=sub.name.split("-")
            add("Studio walkthroughs",("WebKit" if engine=="webkit" else engine.capitalize())+" · "+width+" px","Browser recording",sub/"session.mp4",
                "Complete, silent recording in a test workspace. Includes speed edits, save and reload, real-time playback, split and join, MP4 exports, shot replacement, digital framing and camera prompt inspection.",take=.8)
            for p in sub.iterdir():
                if p.suffix in (".png",".json",".webm",".mp4") and p.name!="session.mp4":
                    copy(p, Path("Studio")/sub.name/p.name)
    if (now/"Handoff/session.mp4").exists():
        add("Studio walkthroughs","Image Studio to animation","New · signed project",now/"Handoff/session.mp4",
            "One of two Soleil images is selected from a signed project. The isolated test uses a completed upload and a local account receipt. No new generation starts.",take=.82)
        for path in (now/"Handoff").iterdir():
            if path.suffix in (".png",".webm"):
                copy(path,Path("Studio/Handoff")/path.name)
    copy(now/"Studio/runs.json")
    for sub in sorted((now/"Recovery").glob("*-*")):
        if sub.is_dir():
            engine,width=sub.name.split("-")
            add("Studio walkthroughs","Recover a saved cut · "+("WebKit" if engine=="webkit" else engine.title()),"Previous project · "+width+" px",
                sub/"session.mp4","Starts from a saved 0.5× rate with independent audio. The old picture stops at 119. Recover through 239, relink, undo, redo, reopen and export.",take=.08)
            for path in sub.iterdir():
                if path.suffix in (".png",".json",".webm",".mp4") and path.name!="session.mp4":
                    copy(path,Path("Studio/Recovery")/sub.name/path.name)
    for path in now.glob("rig*/*"):
        if path.suffix in (".mp4",".wav",".png"):
            copy(path)
    for name in ("rig2-cinema4","rig3-cinema","rig3-duet","rig3-scent","rig1-planned","rig4-vace","rig4-plates"):
        for path in (old/name).glob("*.mp4"):
            copy(path)
    for path in now.glob("*.wav"):
        copy(path)
    for path in now.glob("*.json"):
        if path.stem not in ("motion1","motion"):
            copy(path)
    for path in (now/"retiming").glob("*.mp4"):
        copy(path)
    for path in (ROOT/"docs/evidence/phase298").glob("*.json"):
        copy(path,Path("Review/Evidence")/path.name)
    for k in ("GATES","MODELS","REPORT"):
        path = ROOT/"docs"/("PHASE_29_8_"+k+".md")
        if path.exists():
            dest=out/"Review"/(k+".md")
            dest.parent.mkdir(exist_ok=True,parents=True)
            dest.write_text(guide.portable(path.read_text().replace("evidence/phase298/","Evidence/").replace("PHASE_29_8_","")))
            copied.add(dest)
    if (ROOT/".git").exists():
        version=out/"Review/Revision.txt"
        def revision(*args):
            return subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()
        version.write_text("Candidate "+revision("rev-parse","HEAD")+"\nOrigin main at packaging "+
            revision("rev-parse","origin/main")+"\nTracked working tree "+
            ("modified" if revision("status","--short","-uno") else "clean")+"\n\n"+
            revision("log","--format=%h %s","1dff185..HEAD")+"\n")
        copied.add(version)
        copied.add(guide.write(out, records))
    else:
        raise ValueError("Build from the checkout to include revision provenance.")
    page=(HERE/"room.html").read_text().replace("__FILMS__",json.dumps(records,ensure_ascii=False).replace("<","\\u003c"))
    (out/"index.html").write_text(page)
    (out/"START HERE.txt").write_text("Coresome Video Studio  /  Phase 29.8\n\nExtract the complete folder, then open index.html in Chrome or Safari. No installation or login is required.\n\nChoose a film from the list. Drag across a comparison or use A, Wipe and B. Use Space to play and the arrow keys to step when the page has focus. Save your notes before closing this tab. The browser recordings are silent.\n\nMedia contains the full-resolution files. Studio contains the screenshots and recordings. Review contains the decision and evidence. This package is private. All experimental material is held for review.\n")
    copied.update((out/"index.html",out/"START HERE.txt"))
    hashes = [digest(f)+"  "+f.relative_to(out).as_posix() for f in sorted(copied)]
    (out/"SHA256SUMS.txt").write_text("\n".join(hashes)+"\n")
    copied.add(out/"SHA256SUMS.txt")
    print(len(records), "entries", len(copied), "files", sum(p.stat().st_size for p in copied),"bytes")
    return copied


def highlights(room, out, encoder, *, speed=False):
    """Make compact viewing copies or a short collection of original retiming files."""
    out.mkdir(exist_ok=True,parents=True)
    entries = json.loads((room/"index.html").read_text().split("const films=",1)[1].split(";\nconst el=",1)[0])
    output, copied = [], set()
    def include(rel):
        source = room/rel
        dest = out/rel
        assert source.resolve().is_relative_to(room.resolve()) and dest.resolve().is_relative_to(out.resolve())
        if dest not in copied:
            dest.parent.mkdir(exist_ok=True,parents=True)
            if rel.endswith(".mp4") and not speed:
                if not dest.exists() or dest.stat().st_mtime < source.stat().st_mtime:
                    subprocess.run([encoder,"-nostdin","-y","-v","error","-i",str(source),"-vf",
                        "scale=w='min(iw,1280)':h='min(ih,720)':force_original_aspect_ratio=decrease:force_divisible_by=2",
                        "-c:v","libx264","-threads","3","-pix_fmt","yuv420p","-crf","20","-preset","fast",
                        "-c:a","aac","-b:a","160k","-movflags","+faststart",str(dest)],check=True)
                with av.open(str(source)) as a, av.open(str(dest)) as b:
                    assert a.streams.video[0].frames == b.streams.video[0].frames
                    assert bool(a.streams.audio) == bool(b.streams.audio)
            else:
                shutil.copyfile(source,dest)
            copied.add(dest)
        return rel
    names = {"Soleil","Azul","Néroli","Azure","Soleil · alternate ending","Soleil · island cut","Azure · digital framing",
             "Just the right boat","Exit breakdown","Check the last frame","0.5× speed","4K at 60 fps",
             "Walking · Hidden frames","Image Studio to animation"}
    for row in entries:
        if speed:
            if row["group"]!="Retiming lab" and not row["title"].startswith("Recover a saved cut"):
                continue
        elif row["title"] not in names:
            continue
        for field in ("file","second","poster","details"):
            if row[field]:
                include(row[field])
        row["music"]=None
        if speed:
            output.append(row)
            continue
        row["size"]="Viewing copy · up to 720p"
        row["note"]=row["note"].replace("Open B for the full file.","The full review ZIP contains the 4K master.")
        if row["title"]=="4K at 60 fps":
            row.update(title="Enhanced motion · 60 fps",b="Enhanced proxy")
        output.append(row)
    for path in (room/"Review").rglob("*"):
        if path.is_file():
            include(path.relative_to(room).as_posix())
    include("Studio/chrome-1440/coast.png")
    page=(HERE/"room.html").read_text().replace("__FILMS__",json.dumps(output,ensure_ascii=False).replace("<","\\u003c"))
    if speed:
        page=page.replace("Private screening room","Retiming · original exports")
    else:
        page=page.replace("Full-resolution media","Viewing copies").replace("Private screening room","Highlights · viewing copies")
    page=page.replace('href="Studio/">Studio recordings &amp; screenshots','href="Studio/chrome-1440/coast.png">Studio screenshot')
    (out/"index.html").write_text(page)
    intro=("The numbered files are original test exports. Compare the source and the 20-second export, then inspect the three recovery recordings." if speed else
           "These are viewing copies up to 720p. Use the full review archive for the original masters, sources, stems, comparisons and browser recordings.")
    (out/"START HERE.txt").write_text("Extract the entire folder and open index.html in Chrome. "+intro+"\n")
    copied.update((out/"index.html",out/"START HERE.txt"))
    (out/"SHA256SUMS.txt").write_text("".join(digest(f)+"  "+f.relative_to(out).as_posix()+"\n" for f in sorted(copied)))
    copied.add(out/"SHA256SUMS.txt")
    return copied


def verify(target, *, phase="29.8"):
    """Resolve the room like a fresh extraction. Validate each member against its digest."""
    with zipfile.ZipFile(target) as z:
        prefix=f"Coresome {phase}/"
        def read(name):
            return z.read(prefix+name).decode("utf-8")
        lines=read("SHA256SUMS.txt").splitlines()
        hashes={line[66:]:line[:64] for line in lines}
        assert len(hashes)==len(lines)==len(z.infolist())-1
        assert len(set(z.namelist()))==len(z.infolist())
        for path, digest in hashes.items():
            assert ".." not in Path(path).parts and not Path(path).is_absolute()
            with z.open(prefix+path) as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest()!=digest:
                    raise ValueError(f"Incorrect content in {path}")
        for view in (*sorted(k for k in hashes if re.fullmatch(r"Review-[AB]\.html",k)), "index.html"):
            page=read(view)
            records=json.JSONDecoder().raw_decode(page.split("const films=",1)[1])[0]
            assert records and len({row["title"] for row in records})==len(records)
            for row in records:
                if "contentHash" in row and hashes[row["file"]]!=row["contentHash"]:
                    raise ValueError("Voting page source changed")
                for key in ("file","second","poster","details","music"):
                    if row[key] and row[key] not in hashes:
                        raise ValueError(f"Missing media for {row['title']}")
            for href in re.findall(r'href="([^"]+)"',page):
                href=href.split("#",1)[0]
                assert prefix+href in z.namelist() or href.endswith("/") and any(p.startswith(href) for p in hashes), href
        print(target.name,len(records),"entries",len(hashes),"verified hashes")


def package(out, paths, target, *, phase="29.8"):
    with zipfile.ZipFile(target,"w",allowZip64=True) as z:
        for path in sorted(paths):
            method = zipfile.ZIP_STORED if path.suffix in (".mp4",".webm",".jpg",".png") else zipfile.ZIP_DEFLATED
            z.write(path, f"Coresome {phase}/"+path.relative_to(out).as_posix(), compress_type=method)
    verify(target, phase=phase)


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("data",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--zip",type=Path)
    p.add_argument("--highlights",type=Path)
    p.add_argument("--speed",type=Path)
    p.add_argument("--ffmpeg",default="ffmpeg")
    opts=p.parse_args()
    if not __debug__:
        p.error("Assertions required")
    files=build(opts.data,opts.output)
    if opts.zip:
        package(opts.output,files,opts.zip)
    if opts.highlights:
        dest=opts.output.parent/"Highlights"
        package(dest,highlights(opts.output,dest,opts.ffmpeg),opts.highlights)
    if opts.speed:
        dest=opts.output.parent/"Speed"
        package(dest,highlights(opts.output,dest,opts.ffmpeg,speed=True),opts.speed)
