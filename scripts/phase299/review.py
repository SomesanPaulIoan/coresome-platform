"""Portable private screening collection. A draft can be populated as jobs finish."""
import argparse
import av
import json
from pathlib import Path
import subprocess
import shutil

from scripts.phase299.panel import sheets
from scripts.phase298.review import collection, HERE, ROOT, digest, guide, package


CHAPTERS=(("Experimental protocol","PROTOCOL"),("Assembling Casa Lume","DIRECTOR"),("Finishing","FINISHING"),("Editor and playback","EDITOR"),
          ("Thermal investigation","THERMAL"),("Prior licence register","PRIOR_MODELS"))
FILMS=("Casa Lume","Verre","Maré","Casa Lume · Director")
LABELS={"pace-4090":"The walk","rig2-ink":"Verre","headland":"Island","terrace":"Arrival","waterline":"Waterline","linen":"Linen","atrium":"Inside",
        "blue":"Blue hour","pool":"Terrace","glass":"Glass","citrus":"Orange blossom","prism":"Light",
        "stride":"The walk","pace":"Tracking","slow":"Slow down","turn":"Turn","exit":"Exit",
        "amberlight":"Amber","breeze":"Breeze","foam":"Surf","facade":"Exterior","orbit":"Orbit"}


def chapters(item,details):
    row=json.loads(details.read_bytes())
    shots=row.get("cuts") or row.get("source_cuts")
    if not shots or len(shots)<2:
        return
    item["chapters"]=[]
    for cut in shots:
        name=cut.get("shot",cut.get("take")).split("/")[-1]
        item["chapters"].append(dict(title=LABELS.get(name,name.capitalize()),at=cut["at"]/24))


def archive(out,items,files,copy,*,compact=False):
    """Export a reviewed allowlist. Never package a workspace, raw allocation or machine log."""
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()
    if not __debug__ or git("status","--short"):
        raise ValueError("Build from a verified clean checkout with assertions enabled")
    def write(path,content):
        dest=out/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(content)
        files.add(dest)
    base=ROOT/"docs/evidence/phase299"
    for name in git("ls-files","docs/evidence/phase299").splitlines():
        p=ROOT/name
        if p.suffix==".json":
            json.loads(p.read_bytes())
            copy(p,Path("Review/Evidence")/p.relative_to(base))
    sections=[k+".md" for _,k in CHAPTERS]
    for name in ("REPORT.md","GATES.md","MODELS.md",*sections):
        path=("PHASE_29_8_"+name.removeprefix("PRIOR_") if name in ("GATES.md","PRIOR_MODELS.md") else "PHASE_29_9_"+name)
        source=(ROOT/"docs"/path).read_text()
        source=source.replace("PHASE_29_8_MODELS.md","PRIOR_MODELS.md").replace("PHASE_29_8_GATES.md","GATES.md")
        source=source.replace("PHASE_29_9_","").replace("evidence/phase299/","Evidence/")
        write("Review/"+name,guide.portable(source,sections=sections))
    write("Review/Revision.txt","Candidate "+git("rev-parse","HEAD")+"\nOrigin main at packaging "+
          git("rev-parse","origin/main")+"\nClean working tree\n\n"+git("log","--format=%h %s","cd33569..HEAD")+"\n")
    files.add(guide.write(out,items,titles=FILMS[:3],phase="29.9",extra=CHAPTERS,
        lead="Watch the films, compare both Pro configurations and inspect the original takes. Commercial release remains on hold."))
    write("START HERE.txt","Coresome Video Studio    /    29.9    /    Private review\n\n"+
          ("Highlights include viewing copies up to 720p. Use the complete review for originals, "
           "full-size comparisons, 4K and separate scores.\n\n" if compact else "")+
          "Extract the complete folder and open index.html in Chrome on your Mac. Nothing requires a sign-in. "
          "Press Space to play. Use the arrow keys to step, and drag the comparison handle to inspect a detail. "
          "Save your timecoded notes before leaving.\n\n"
          "Open a single MP4 in QuickTime for playback outside the room. "
          "Review/Guide.html includes the decision, criteria, evidence, "
          "costs and revisions. No film or feature has commercial release approval.\n")
    write("SHA256SUMS.txt","".join(digest(path)+"  "+path.relative_to(out).as_posix()+"\n" for path in sorted(files)))


def highlights(out,items,encoder):
    """Keep the original edits and clocks, with a much smaller decoder and download budget."""
    keep={out/"Studio/Navigation/chrome-1440/inspector.png"}
    for record in items:
        keep.add(out/record["poster"])
        record.update(music=None,details=None,badge="Viewing copy · up to 720p")
        for key in ("file","second"):
            if not record[key]:
                continue
            path=out/record[key]
            if path not in keep:
                # No mutation of the films. This folder contains a private copy
                # created exclusively for this invocation of the compact builder.
                dest=path.parent/("View-"+path.name)
                if dest.exists() and dest.stat().st_mtime<path.stat().st_mtime:
                    raise ValueError("Rebuild updated highlights in a fresh directory")
                if not dest.exists():
                    subprocess.run([str(encoder),"-nostdin","-n","-v","error","-threads","2","-i",str(path),
                         "-map_metadata","-1","-map","0:v:0","-map","0:a:0?","-vf",
                         "scale=w='min(iw,1280)':h='min(ih,720)':force_original_aspect_ratio=decrease:force_divisible_by=2",
                         "-c:v","libx264","-threads","3","-pix_fmt","yuv420p","-crf","20","-preset","fast",
                         "-c:a","copy","-movie_timescale","48000","-movflags","+faststart",str(dest)],check=True)
                with av.open(str(path)) as a, av.open(str(dest)) as b:
                    left,right=a.streams.video[0],b.streams.video[0]
                    if ((left.frames,left.average_rate)!=(right.frames,right.average_rate) or
                            bool(a.streams.audio)!=bool(b.streams.audio) or max(right.width,right.height)>1280):
                        raise ValueError("Check highlights")
                    if key=="file":
                        record["size"]=f"{right.width} × {right.height}"
                record[key]=dest.relative_to(out).as_posix()
                keep.add(dest)
    return keep


def build(data, out, *, complete=False, compact=False, encoder="ffmpeg"):
    items, files, copy, add=collection(data,out,edition="299")
    root=data/"phase299"
    prior=data/"phase298"
    old=data/"phase297"
    def ready(path):
        return path.is_file() and path.with_suffix(".json").is_file()
    def clip(group,title,badge,file,note,other=None,**kwargs):
        path=root/file
        second=root/other if other else None
        if group in ("Films","First cuts") or title.endswith(" · 4K master"):
            path=root/"Films"/path.name
            if second:
                second=root/"Films"/second.name
                if kwargs.get("details"):
                    kwargs["details"]=second.with_suffix(".json")
        if not ready(path) or (second and not ready(second)):
            if complete:
                raise ValueError(f"Missing master {title}")
            return
        add(group,title,badge,path,note,second,**kwargs)
        if group=="Films":
            chapters(items[-1],path.with_suffix(".json"))
    g="Films"
    for name,title,stem,note in (
        ("casa","Casa Lume","shore","Thirty seconds assembled from direct-grid shots. Look at the roofline, light through the curtain and continuity between the exterior and interior. The project is an editorial cut."),
        ("verre","Verre","zest","A fragrance study in glass and amber. Original local score. The moving reflections and the cap are the most useful places to inspect."),
        ("mare","Maré","tides","Three fictional adults. The fitted group crop follows the walkers. Eight pictures at the continuation were interpolated. The final cut is a view of the shore. No continuous exit.")):
        clip(g,title,"Private cut · HD",("casa-r2" if name=="casa" else name)+".mp4",note,music=root/"rig1-seam"/(stem+".wav"))
    clip(g,"Casa Lume · Director","Revised assembly · HD","automatic-r2.mp4",
         "Same brief, shots and score. After reviewing the first cut we changed the selection rules to honour the brief order, shorten the opening before the boat fades, and apply digital moves to static scenes. No manual take replacement.",
         music=root/"rig1-coverage/casa.wav")
    clip(g,"Casa Lume · First assembly","Automatic first pass","automatic.mp4",
         "One brief in a prepared project. A local storyboard, new pool shot and score, automatic take selection, timing and assembly. The tags, six-shot format and graphics were prepared in advance. The pool appears too early and a boat fades.",
         music=root/"rig1-coverage/casa.wav")
    add(g,"Azure","29.8 · Automatic draft",prior/"azure.mp4",
        "The original thirty-second autonomous run, preserved with its warnings. One constrained brief, three cached reference choices and two bounded retakes. The final assembly used the predetermined end title. No human shot replacement.",music=prior/"rig1-studio/film.wav")
    g="Enhancement"
    for base,title in (("casa-r2","Casa Lume"),("mare","Maré"),("verre","Verre"),("automatic-r2","Director")):
        path=root/"finish"/(base+"-4k.mp4")
        if ready(root/"Films"/path.name):
            clip(g,title+" · 4K master","Enhanced from HD",base+".mp4",
                 "Compare the complete edited film with its local temporal reconstruction. The original AAC packets and timestamps are preserved. For 4K playback alone open B.",
                 "finish/"+path.name,left="Edited HD",right="Enhanced 4K",details=path.with_suffix(".json"))
            chapters(items[-1],root/(base+".json"))
    for name,title,right,note,speed in (
        ("stride-4k","Walking · UHD","Detail 1 · 4K","Compare the hair, outlines and footprints. Enlargement can soften or invent fine texture.",1),
        ("motion-60","Walking · 60 fps","RIFE · 60 fps","Follow the ankles as they cross. The two sides use the same five seconds of source footage.",1),
        ("motion-half-30","Half speed · 30 fps","RIFE · 30 fps","The left side plays the original at half speed. The right side is an interpolated ten-second delivery. Check the final stride.",.5),
        ("motion-4k60","Walking · 4K 60 fps","4K · 60 fps","Detail 1 and motion interpolation. Open B for direct playback if two full-resolution videos exceed the decoder budget.",1)):
        clip(g,title,"Local inference","HD/stride.mp4",note,"finish/"+name+".mp4",
             left="HD · 24 fps",right=right,speed=speed,details=root/"finish"/(name+".json"))
    for name,title,note in (("60","Tail at 60 fps","The previous render repeated the final picture. Step backwards through the last five samples to compare."),
                            ("half-30","Tail at half speed","The ordinary timing of the cut is unchanged. Check the last pair on both sides.")):
        clip(g,title,"Earlier and revised","finish/stride-"+name+".mp4",note,"finish/motion-"+name+".mp4",
             left="Previous",right="Revised")
    for name in ("stride","terrace","glass"):
        folder=root/"holdouts"/name
        if (folder/"scores.json").exists():
            for side,label in (("actual","Original"),("blend","Blend")):
                add("Missing frames",name.title()+" · "+label,"60 withheld pictures",folder/(side+".mp4"),
                    "Every odd picture was withheld. Compare the reconstruction with the original or the simple blend. Inspect moving edges.",
                    folder/"motion.mp4",left=label,right="RIFE",details=folder/"scores.json")
            copy(folder/"hold.mp4")
        folder=root/"compare"/name
        if (folder/"scores.json").exists():
            for side,label in (("detail","Spatial"),("temporal","Aligned")):
                add("Restoration",name.title()+" · "+label,"540p to HD",folder/"lanczos.mp4",
                    "Same compressed input. Watch the alignment near hair, reflections and the edge of moving leaves. Inspect the error against the known reference.",
                    folder/(side+".mp4"),left="Lanczos",right=label,details=folder/"scores.json")
            for path in ("compressed.mp4","reference.mp4"):
                copy(folder/path)
        if (folder/"patch.json").exists():
            add("Restoration",name.title()+" · Patch","540p to HD",folder/"lanczos.mp4",
                "The learned reconstruction uses two adjacent pictures when flow agrees. Look at borders under movement and fine contrast on glass.",
                folder/"patch.mp4",left="Lanczos",right="Patch",details=folder/"patch.json")
            add("Restoration",name.title()+" · Reference","Original and reconstruction",folder/"reference.mp4",
                "The left side is the clean target withheld from the algorithm. The right side started from a compressed half-size copy.",
                folder/"patch.mp4",left="Target",right="Restored")
        clip("Enhancement",name.title()+" · Temporal UHD","2× from HD","HD/"+name+".mp4",
             "Learned two-sided reconstruction on a high-quality HD master. There is no native UHD reference for this view.",
             "finish/aligned-"+name+".mp4",left="HD",right="UHD",details=root/"finish"/("aligned-"+name+".json"))
    for folder in sorted((root/"confidence").glob("*/scores.json")):
        path=folder.parent
        add("Motion confidence",path.name.title()+" · Adaptive","Withheld midpoints",path/"motion.mp4",
            "Compare the original interpolator with a local motion confidence mask. Look for bent edges, doubling and shimmer.",
            path/"adaptive.mp4",left="RIFE",right="Adaptive",details=folder)
        for key in ("actual","blend","hold"):
            copy(path/(key+".mp4"))
    g="Editing"
    for rig,label,master in (("rig2","4090","glass"),("rig4","5080","glass-5080")):
        clip(g,"Verre · "+label,"Tracked print","HD/"+master+".mp4",
             "A designed mark follows the changing width and position of the moving bottle. Compare the fine lettering and the glass stem. This is a guided transfer on a known product.",
             "Tracked/"+rig+"-ink.mp4",left="Untouched",right="With print",details=root/"Tracked"/(rig+"-ink.json"))
    if (root/"Yacht/selection.json").exists():
        add(g,"Remove the yacht","Guided water repair",root/"Yacht/original.mp4",
            "Three-second selection only. An outlined hull, mast and mooring follow the tracked hull. Water colour is filled from the boundary and texture from adjacent moving water. The track is stopped before the source loses its hull.",
            root/"Yacht/clean.mp4",details=root/"Yacht/selection.json")
        add(g,"Yacht · Selection","Feathered region",root/"Yacht/original.mp4",
            "Check the rigging and the two other boats.",root/"Yacht/matte.mp4",right="Selection")
    clip(g,"Violet","Tracked fabric","HD/stride.mp4","One selection on the right. Follow the suit, the hair across the shoulder and the inside of the forearm. Colour tracking uses optical flow and luminance-preserving compositing.","Tracked/violet.mp4",details=root/"Tracked/violet.json")
    if ready(root/"Tracked/violet.mp4"):
        add(g,"Violet · first pass","Track correction",root/"Edit/violet.mp4",
            "The first version sometimes coloured an arm reflection. Compare the fabric and the inner elbow against the refined selection.",
            root/"Tracked/violet.mp4",left="First track",right="Refined")
        add(g,"Inside the matte","Mask revision",root/"Edit/violet-mask.mp4",
            "The original selection briefly followed a coloured reflection on the arm. Pause near one second and inspect the revised edge.",
            root/"Tracked/violet-mask.mp4",left="First track",right="Refined")
    add(g,"Remove one boat","29.8 · tracked",old/"rig4-bernini/empty-input.mp4","One click and a tracked selection, with a generated clean plate. Check the other boat.",
        prior/"edits/one-boat.mp4",details=prior/"edits/selection.json")
    for folder,name,title,note in (
        ("rig4-bernini","empty","Remove both boats","Review the surface of the water where the hulls were."),
        ("rig4-bernini","garden","Background","Watch for a changing silhouette and altered lighting."),
        ("rig4-bernini","emerald","Recolour perfume","The liquid becomes green. Check the copper cap and the moving shadow."),
        ("rig4-bernini","nightfall","Day into night","Compare windows and lighting against the source."),
        ("rig4-objects2","air","Insert a seaplane","Rejected for displacement. The plane travels too far."),
        ("rig4-objects2","cap","Replace the stopper","Compare the grip with the new cut-glass stopper."),
        ("rig4-objects2","roses","Replace the product","A vase of roses replaces the bottle. Finger contact needs work.")):
        add(g,title,"29.7 · Bernini-R",old/folder/(name+"-input.mp4"),note,old/folder/(name+".mp4"))
    for move,label in (("left","Pan left"),("right","Pan right"),("up","Tilt up"),
                       ("down","Tilt down"),("in","Zoom in"),("out","Zoom out")):
        clip("Camera",label,"Controlled digital move","Camera/fixed.mp4",
             "The same dusk exterior. The right view uses a smooth ten percent digital crop. The motion check measures screen direction and scale only.",
             "Camera/"+move+".mp4",left="Fixed",right=label,details=root/"Camera"/(move+".json"))
    for name in ("stride","terrace","glass"):
        folder=root/"Steady"/name
        if not (folder/"results.json").exists():
            continue
        if (folder/"steady.mp4").exists():
            add("Stabilization",name.title()+" · Shake","Injected vibration",folder/"shake.mp4",
                "Both views have the same crop. The right view estimates the movement without the injected offsets. Check residual shake and the edges of the frame.",
                folder/"steady.mp4",left="With shake",right="Stabilized",details=folder/"results.json")
            add("Stabilization",name.title()+" · Steady target","Untouched motion",folder/"reference.mp4",
                "The left side is the original motion with the same crop. Look for altered trajectories and shadows on the right.",
                folder/"steady.mp4",left="Target",right="Stabilized",details=folder/"results.json")
    g="Decoder study"
    for folder in ("rig1-seam","rig2-extend","rig4-extend"):
        for control in sorted((root/folder).glob("*-original.mp4")):
            name=control.stem.removesuffix("-original")
            add(g,folder.split("-")[0].title()+" · "+name,"Identical latent",control,
                "Same sample, different reconstruction. Watch for flashes near 1.88, 3.38 and 4.88 seconds. Judge the intended movement separately.",
                control.with_name(name+".mp4"),left="Prior decoder",right="Overlap")
    g="Direct grid"
    for path in sorted((root/"HD").glob("*.mp4")):
        if not ready(path):
            continue
        row=json.loads(path.with_suffix(".json").read_bytes())
        note=" • ".join(c["take"] for c in row["cuts"])+". Four rows removed at each edge. No enlargement."
        if row["continuous_parent_chain"]:
            note+=" Each child omits its entire conditioning interval. Watch the joins at five-second boundaries."
        add(g,path.stem.replace("-"," ").title(),"1920 × 1080",path,note)
        chapters(items[-1],path.with_suffix(".json"))
    for path in sorted((root/"Group").glob("*.mp4")):
        if ready(path):
            add("Camera",path.stem.title()+" · Group","Measured digital follow",root/"HD"/path.name,
                "The source moves away from the three walkers. The crop follows their positions and changing spacing with a maximum 1.25× zoom. Look at the soles and headroom throughout the shot.",
                path,left="As generated",right="Framed",details=path.with_suffix(".json"))
    clip("Continuation","Maré · Working shot","Timing and framing","HD/pace-4090.mp4",
         "Ten seconds of the same two shots. Compare the join at five seconds, the changing distance between the walkers and the details at the waterline.",
         "Motion/pace-4090.mp4",left="Untouched",right="With corrections",details=root/"Motion/pace-4090.json")
    for folder,label in (("bridges","Two replacements"),("cadence","Balanced motion"),("supported","Local motion")):
        for path in sorted((root/folder).glob("*.mp4")):
            if not ready(path):
                continue
            add("Continuation",path.stem.title()+" · "+label,"Edited comparison",root/"HD"/path.name,
                "Open at five seconds. The left side retains the hard join. B reconstructs a short interval. Check for a second jump just after the first.",
                path,left="Direct",right=label,details=path.with_suffix(".json"))
            chapters(items[-1],path.with_suffix(".json"))
    for mode in ("first","long","extend","session"):
        g="Originals · "+mode
        a,b=[root/(rig+"-"+mode) for rig in ("rig2","rig4")]
        def originals(path):
            return {p.name for p in path.glob("*.mp4") if not p.stem.endswith("-original")}
        for name in sorted(originals(a)|originals(b)):
            left=a/name if (a/name).exists() else b/name
            right=b/name if left!=b/name and (b/name).exists() else None
            note="Original 1920 × 1088 sample, including the conditioning interval where present. These takes have not received release approval."
            add(g,mode.title()+" · "+left.stem,"Matched inputs" if right else left.parent.name,left,note,
                right,left="4 × 4090",right="5 × 5080")
    if (root/"rig1-coverage/waterline.mp4").is_file():
        add("Originals · Director","Waterline · Original","1920 × 1088",root/"rig1-coverage/waterline.mp4",
            "The complete shot generated for the Director. Includes the source boundary picture.")
        copy(root/"rig1-coverage/waterline.png")
    g="Retiming"
    add(g,"Source and retimed export","0.5×",prior/"retiming/clock.mp4","Both finish on source frame 239. The test cue is at output second ten.",
        prior/"retiming/speed-0.5.mp4",speed=.5,left="Source at 0.5×",right="20 seconds")
    for speed in (.25,.5,.75,1,1.5,2):
        add(g,f"10 seconds at {speed}×","29.8 · decoded",prior/"retiming"/f"speed-{speed}.mp4",
            "Numbered ten-second source. Check the final green frame and the cue at the midpoint.",details=prior/"retiming/results.json")
    add(g,"Mixed speeds","29.8 · cuts",prior/"retiming/cuts.mp4","Three consecutive selections with different speeds.")
    add(g,"Retimed replacement","Saved and reopened",root/"Studio/Navigation/chrome-1440/replacement.mp4",
        "Nine selected seconds at half speed. The 1.5-second take occupies output frames 48 through 83, with the original sound uninterrupted.")
    for sub in sorted((root/"Studio/Navigation").glob("*-*")):
        engine,width=sub.name.split("-")
        add("Studio",("WebKit" if engine=="webkit" else engine.capitalize())+" · "+width+" px","Complete recording",sub/"session.mp4",
            "An isolated project in a desktop browser at the stated viewport. Trim, slow down, review, replace, undo and redo, reopen and export.")
        for path in sub.iterdir():
            if path.name in ("retake.png","range.png","split.png","inspector.png","replacement.mp4","readback.json","browser.json"):
                copy(path)
    for w in (1440,390):
        base=root/"Studio/Music"/str(w)
        if (base/"session.mp4").exists():
            add("Studio",f"Fit music · {w} px","Chrome · recording",base/"session.mp4",
                "Fit a local score, undo, redo, reopen and export the complete timeline. The browser recording is silent.",
                details=base/"alignment.json")
            for path in ("review.png","music.png","aligned.mp4"):
                copy(base/path)
    workspace=root/"Studio/Colour"
    if not (workspace/"export.json").exists():
        workspace=root/"Studio/Mixdown"
    if not (workspace/"export.json").exists():
        workspace=root/"Studio/Workspace"
    mix=workspace/"soundtrack.wav"
    if (workspace/"export.json").exists():
        add("Studio","Casa Lume · Timeline","Editor export",workspace/"assembly.mp4",
            "The original six-shot automatic decision reopened through Studio imports. Two separate sound tracks. The editorial finishing and graphic overlays are outside this export.",
            details=workspace/"export.json",music=mix if mix.exists() else None)
        for width in ("1440","390"):
            base=workspace/width
            add("Studio","Casa Lume · "+width+" px","Studio recording",base/"session.mp4",
                "The full six-shot project in Chrome. Step across dissolves, inspect the pool and review the export settings. The browser recording is silent.",
                details=base/"inspect.json")
            for path in base.glob("*.png"):
                copy(path)
    if mix.exists():
        for width in ("1440","390"):
            prior_session=root/"Studio/Workspace"/width
            for path in prior_session.glob("*"):
                if path.suffix==".png" or path.name in ("session.mp4","inspect.json"):
                    copy(path)
    if ready(root/"Films/casa.mp4"):
        clip("First cuts","Casa Lume · Aerial fault","Rejected edit","casa.mp4",
             "The hull disintegrates just before the first cut. The revised edit leaves earlier.")
    for path in sorted(root.glob("*-surf.wav")):
        copy(path)
    for path in sorted((root/"rig1-seam").glob("*.wav")):
        copy(path)
    for path in sorted((root/"Edit").glob("violet.*")):
        copy(path)
    if len({f["title"] for f in items})!=len(items):
        raise ValueError("Nonunique selection label")
    if complete:
        titles={item["title"] for item in items}
        required=set(FILMS)|{"Casa Lume · 4K master","Maré · 4K master","Verre · 4K master",
            "Exit 4090","Exit 5080","Follow 5080","Passage 4090","Passage 5080",
            "Casa Lume · Timeline","Maré · Working shot"}
        if not required<=titles:
            raise ValueError(f"Unverified or missing delivery {required-titles}")
    if compact:
        items=[x for x in items if x["title"] in (*FILMS,"Casa Lume · First assembly","Remove the yacht","Violet","Verre · 4090","Half speed · 30 fps","Session · exit","Maré · Working shot","Casa Lume · Timeline","Retimed replacement","Casa Lume · 1440 px")]
        keep=highlights(out,items,encoder)
        files.clear()
        files.update(keep)
    page=(HERE/"room.html").read_text().replace("29.8","29.9")
    if compact:
        page=page.replace("Private screening room","Highlights · viewing copies")
        page=page.replace("Full-resolution media","Viewing copies").replace('href="Studio/">Studio recordings &amp; screenshots',
            'href="Studio/Navigation/chrome-1440/inspector.png">Studio screenshot')
    bench=ROOT/"docs/evidence/phase299/benchmarks.json"
    if not compact and (complete or bench.is_file()):
        sheets(json.loads(bench.read_bytes()),root,out,page,items,files,add,digest)
        page=page.replace('<aside><label', '<aside><div class="row"><small>Independent review</small>'
                          '<a href="Review-A.html" target="_blank" rel="noopener">A</a>'
                          '<a href="Review-B.html" target="_blank" rel="noopener">B</a></div><label')
    page=page.replace("__FILMS__",json.dumps(items,ensure_ascii=False).replace("<","\\u003c"))
    (out/"index.html").write_text(page)
    files.add(out/"index.html")
    if complete:
        archive(out,items,files,copy,compact=compact)
    print(len(items),"entries",len(files),"files",sum(f.stat().st_size for f in files),"bytes",flush=True)
    return files


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("data",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--complete",action="store_true")
    p.add_argument("--compact",action="store_true")
    p.add_argument("--zip",type=Path)
    p.add_argument("--guide",type=Path)
    p.add_argument("--encoder",default="ffmpeg")
    a=p.parse_args()
    if (a.zip or a.guide) and not a.complete:
        p.error("Only complete rooms can be published")
    paths=build(a.data,a.out,complete=a.complete,compact=a.compact,encoder=a.encoder)
    if a.zip:
        package(a.out,paths,a.zip,phase="29.9")
    if a.guide:
        shutil.copyfile(a.out/"Review/Guide.html",a.guide)
