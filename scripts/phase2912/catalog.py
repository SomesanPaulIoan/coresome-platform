"""Private screening programme. Explicit sources and intervention labels."""
PREMIERES=[
    ("glass","Néri","18 s · Fragrance","Watch the sliding studio reflections, label and thick base through the arc. The liquid interior is static.",
     "An original generated water study opens the piece. Three ray-traced shots share one bottle and editable lettering. Human lighting, camera paths and edit."),
    ("road","Serra","30 s · Automotive","A coastal drive at first light. Follow the road markers and overtaking move. Wheels, trim and paint vary across shots.",
     "Newly generated footage. Human shot selection, musical trims and titles. HD delivery from smaller video grids."),
    ("silk-coast","Silk · The coast collection","30 s · Fashion","Three walkers, a gradual turn and the open shore. This cut smooths the exposure change as the guide ends.",
     "A full 4090 video-to-video resample guided by an editorial camera move, followed by five seconds of free extension. Human grade, timing and selection. Check the gait and the white outfit."),
    ("villa","Thyra","30 s · Architecture","Follow the headland, entrance, interior and pool into blue hour. The roof and number of floors change. A concept film only.",
     "Human edit from new architectural studies. The model inferred unseen elevations. No measured reconstruction."),
    ("ember","Ember","60 s · AI Director","A journey from furnace heat to a finished globe. Check the changing shape, scale and tools. One automated retake was attempted.",
     "Unseen glassworks brief. Local planner, new shots, automatic selection, score, grade and title template. No library footage or manual shot swaps."),
    ("editing-plus","The edit bench","13 tests · Editing reel","Full instruction edits, tracked masks and protected variants. Normal and half-speed passes show the failed removal, the retry and the scale corrections.",
     "Earlier studio footage supplied the inputs. The split-screen assembly and review captions are editorial. Silent for inspection."),
    ("villa-model","Thyra in miniature","35 s · Geometry study","One floor plan across the front, stair, rear, aerial, pool, interior and dusk. Compare the staircase and pool position.",
     "A separate hand-built 3D model with physical camera paths and a stylized finish. It does not reconstruct the generated villa."),
    ("silk-final","Silk","25 s · Fashion","Three women walk toward the camera. The move eases to a rightward pan and ends on the sea. Check footfalls, hems and the horizon.",
     "Editorial solution. Two newly generated moving plates, optical-flow slowdown and a virtual turn. The model alone failed the exit."),
    ("silk-4090-guided","Silk · Open coast","30 s · Guided 4090","The complete right turn and an extra five seconds at the shore. Review the centre outfit, right edge of the waves and bright ending.",
     "Four 4090s shared the trial. One worker regenerated all five guided windows at 32% denoise, then extended without a guide. Human choice of strength, trims, grade and score."),
    ("silk-5080-guided","Silk · Open coast","30 s · Guided 5080","The same departure on a five-card host. Compare with the 4090 take and inspect every exit in Continuity in the full collection.",
     "One 5080 worker per chain. A separate 32% resample and free extension from that worker’s own history. Shares the editorial motion guide, seeds and score."),
    ("rime","Rime","30 s · AI Director","An independent travel brief, planned and scored on a single Essential worker. The first act specifies a lone figure despite the request for no people. The separate repair attempt yielded no valid plan.",
     "Automatic planning, generation, selection and conform. No shots from the other campaigns."),
    ("rime-15","Rime · Short cut","15 s · AI Director","Three moments from the travel production, one per act. Compare the pace and ending with the longer version.",
     "Automatic cutdown from the same six-shot commission. Shares its score and footage.")
]


def programme(add,exists,small=False):
    for stem,title,tag,note,credit in PREMIERES:
        file=("Small/" if small else "")+stem+".mp4"
        add("Premieres",title,tag,file,note,credit,receipt=stem+".json")
    if small:
        return
    for stem,title,*_ in PREMIERES:
        if exists(f"finish/{stem}-4k.mp4"):
            add("Finishing",title+" · 2×","HD / enhanced UHD",stem+".mp4",
                "Move the divider across texture and motion. The audio packets and presentation times match the HD edit.",
                "Motion-aligned reconstruction using neighbouring frames within each shot. UHD is enhanced.",
                f"finish/{stem}-4k.mp4",("Edited HD","Enhanced 4K"),f"finish/{stem}-4k.json")
    for key,title in (("rig4-cast","Fabric and faces"),("rig2-speed","Metal and asphalt")):
        base="compare/"+key
        for a,b,tag,labels,comment in [
            ("hd","uhd","Native / enhanced",("Direct HD","Enhanced UHD"),"A true 1920 × 1088 sample, trimmed by four rows on each edge. The right view uses temporal reconstruction."),
            ("spatial","hd","Matched seed",("Cubic resize","Direct HD"),"Independent samples with the same prompt, reference and seed. Their motion can diverge. The lower grid was resized with cubic interpolation."),
            ("hd-crop","uhd-crop","Actual-size crops",("HD pixels","UHD pixels"),"Each view contains the central 768 × 432 original pixels. The UHD crop covers half the field width. Open the files at 100% for pixel inspection.")]:
            add("Finishing",title+" · "+tag,tag,base+"-"+a+".mp4",comment,
                "Five seconds, 24 fps. No ordinary frame interpolation in this comparison.",
                base+"-"+b+".mp4",labels,base+".json")
    for rig,label in ((2,"4090"),(4,"5080")):
        add("Finishing","Coast · "+label,"Exposure match",f"compare/coast{rig}-original.mp4",
            "The guide ends five seconds into this extract. Watch the sudden change in the sea and sky.",
            "A per-frame tonal correction uses the last twelve guided frames. Lost detail cannot be recovered.",
            f"compare/coast{rig}-matched.mp4",("Before grade","Matched"),f"compare/coast{rig}.json")
    add("Finishing","Road motion","24 / 60 fps","compare/flow-24.mp4","Inspect the grille, spinning rims and painted lines. Look for doubles at occlusions.",
        "Five seconds of 832 × 480 footage. CPU bidirectional interpolation.","compare/flow-60.mp4",("24 fps","60 fps"),"compare/flow.json")
    for stem,title,comment in [("speed","Coastal tracking","Road markers move relative to the body. The visible driver and wheel rotation need review."),
        ("cast","Three walkers","Follow the arm near the brunette’s face in the final second."),
        ("refraction","Moving highlights","The bottle barely changes. A distracting blue patch appears on the left."),
        ("entrance","Crane request","The camera remains almost still. Inspect the leaves around the roof.")]:
        add("Direct HD",title,"Pro pair",f"compare/rig2-{stem}-hd.mp4",comment,
            "Same seed, prompt, source and grid. Five-second 1080p crops of independent 1088-line samples.",
            f"compare/rig4-{stem}-hd.mp4",("4 × 4090","5 × 5080"),f"compare/rig2-{stem}.json")
    add("Direct HD","The cliff","5 × 5080","compare/rig4-cliff-hd.mp4","The prompt asked for lateral movement. The result is nearly stationary.",
        "Fifth independent worker. Direct generation without a still reference.",receipt="compare/rig4-cliff.json")
    add("Direct HD","Essential memory recovery","Single 5080","compare/rig3-speed-hd.mp4",
        "The first attempt exited during a run that reached the 16 GiB system memory limit. The reduced-memory retry returned a complete shot.",
        "A direct HD generation on one GPU. Compare with the corresponding Pro sample.","compare/rig4-speed-hd.mp4",("1 × 5080","5 × 5080"),"compare/rig3-speed.json")
    add("Continuity","Three on the shore","25 s · Failed exit","silk.mp4","The same reference, five contiguous windows. Watch the redhead drift out of view on the right, then return in the five-card run.",
        "New generated footage. Seventeen frames of overlap, with four latent history cells on subsequent windows. Scored and conformed.",
        "silk-5080.mp4",("4 × 4090","5 × 5080"),"silk.json")
    add("Continuity","Open coast · Scored","30 s · Full HD","silk-4090-guided.mp4",
        "Use the shot selector to inspect the rightward turn and the unguided final window.",
        "Same music and editorial guide, separate resamples at 32% denoise. Both are enlarged from 832 × 480.",
        "silk-5080-guided.mp4",("4 × 4090","5 × 5080"),"Evidence/creative.json")
    for level in (0,32,52,72):
        note=("Failed exits. The 4090 creates a rectangular opening in the sea. The 5080 shrinks the centre figure and leaves fragments at the edges."
              if not level else "Five guided windows and one independent extension. Check garment detail, faces and the transition to open water.")
        add("Continuity","Open coast · "+(str(level)+"% guide" if level else "No motion guide"),"30 s · Matched pair",
            f"Chains/rig2-full-{level}.mp4",note,
            "Same seeds and prompts. Each 5 s window uses 120 new frames. No overlap is replayed. "+
            ("The motion guide comes from the corrected editorial composite." if level else "No editorial pan."),
            f"Chains/rig4-full-{level}.mp4",("4 × 4090","5 × 5080"),"Evidence/creative.json")
    add("Continuity","Another cast","30 s · Reference change","Chains/rig4-full-1.mp4",
        "A different person abruptly replaces the group. Compare with the other unguided attempt.",
        "Same prompts and seeds, no future guide.","Chains/rig4-full-0.mp4",("Reference 3","Reference 1"),"Evidence/creative.json")
    add("Continuity","Horizon correction","Before / after","Panorama/crossing.mp4","Inspect the right side from 16 to 22 seconds. The second version aligns the horizons.",
        "Same moving plates. Both use a synthesized editorial pan.","PanoramaB/crossing.mp4",("First composite","Aligned composite"),"PanoramaB/detections.json")
    for stem,tag in (("prompt","Verbal exit"),("target","Destination anchor"),("wash","Wash continuation"),("away","Open water continuation")):
        add("Continuity",tag,"Diagnostic pair","rig2-turn/"+stem+".mp4",
            "The goal is continuous motion out of the picture. Reject any substitution, abrupt loss of people or extra body, even if the last frame is empty.",
            "Untrimmed windows include their conditioning history.","rig4-turn/"+stem+".mp4",("4 × 4090","5 × 5080"),"rig4-turn/cast.json")
    for i,desc in enumerate(("Two matching red jackets instead of red and yellow.","The requested runner is missing.","The rower count fails.","Check the direction of the cyclist.","The train barely moves.")):
        add("Controls",["City rain","Forest runner","Four rowers","Salt flat","Station"][i],"Independent prompt",f"rig4-second/control{i}.mp4",
            desc,"Unrelated cast and location. Raw five-card sample.",receipt="rig4-second/quality.json")
    for stem,title,note in (("left","Stage","The musician appears at the end instead of exiting."),("sitting","Stone bench","One woman waves while the other sits."),
                            ("rear","Ridge walk","Check the requested count of three hikers and their direction.")):
        add("Controls",title,"Independent prompt","rig4-turn/"+stem+".mp4",note,"Raw five-card sample.",receipt="rig4-turn/quality.json")
    for folder,gpu in (("rig2-guided","4090"),("rig4-guided","5080")):
        for amount in (22,42,62):
            key=f"{folder}/g{amount}"
            if exists(key+"pan.mp4"):
                add("Guidance",f"Exit · {gpu} · {amount}%","Guide / resample","Guides/departure.mp4",
                    "Compare the left edge, number of people, horizon and alignment while the camera turns.",
                    "Motion supplied by the editorial guide. This is a generative video-to-video pass.",key+"pan.mp4",("Guide","Resample"),folder+"/quality.json")
        for amount in (55,78):
            for view,label in ((3,"Flight"),(5,"Interior"),(6,"Dusk")):
                output=f"{folder}/m{amount}v{view}.mp4"
                if exists(output):
                    add("Guidance",f"{label} · {gpu} · {amount}%","3D guide / resample",f"Guides/geometry{view}.mp4",
                        "Check geometry, material changes and how closely the model follows the camera.",
                        "A rendered 3D guide conditions the resample.",output,("3D guide","Resample"),folder+"/quality.json")
    for stem,title,note in (("orbit","Bottle orbit","Opposing directions. The original bottle stays nearly still."),("park","Car orbit","Inspect the orientation of the car against the cliffs."),
        ("villa2","Poolside track","The requests specified opposite directions along the pool."),("villa3","Aerial bank","Look for coherent depth along the roof and background."),
        ("villa5","Walkthrough and tilt","Independent prompts. One asks for a walkthrough, the other a tilt up the stairs."),
        ("facet","Macro approach","Inspect the geometry of the base and highlights."),("flacon","Light sweep","Watch the cap, the edges and the distant background.")):
        add("Camera",title,"Prompt studies","rig2-coverage/"+stem+".mp4",note,
            "Two raw model outputs. Apparent motion alone does not establish a physical camera path.","rig4-second/"+stem+".mp4",("4 × 4090","5 × 5080"),"rig2-coverage/quality.json")
    for stem,title in (("overtake","Moving car"),("headlamp","Chrome"),("hairpin","Coastal flight"),("front","Entry"),("water","Pool reveal"),("hall","Through the room"),("overhead","Over the roof")):
        add("Camera",title,"Stronger motion request","rig2-turn/"+stem+".mp4","Inspect occlusions, perspective changes and unwanted objects.",
            "Independent raw model takes from the second trial.","rig4-turn/"+stem+".mp4",("4 × 4090","5 × 5080"),"rig2-turn/quality.json")
    from scripts.phase2912.reel import CASES
    for name,title,comment in CASES:
        base=name.partition("-")[0]
        other=("Edits/" if "-" in name else "rig3-edit-2/")+name+".mp4"
        add("Editing",title,"Local matte" if "-" in name else "Instruction edit",f"rig3-edit-2/{base}-input.mp4",comment,
            "Earlier internal input. All 49 source and output frames are included.",other,("Source","Edited"),"Edits/bernini.json")
    for folder in ("rig3-vace-4","rig2-vace-5"):
        for stem,title in (("insert","Add a sail"),("remove","Erase a boat"),("replace","Replace the hull")):
            if exists(folder+"/"+stem+".mp4"):
                add("Editing",title,"Tracked inpainting","History/island.mp4",
                    "Inspect the hull on the right, the new object and the surrounding water for visible boundaries.",
                    "Existing aerial input. Generation is constrained by a wider support mask and composited through the inner matte.",
                    folder+"/"+stem+".mp4",("Source","Tracked edit"),"Edits/vace.json")
    for key,label in (("insert","Sail"),("replace","Motorboat")):
        add("Editing",label+" · Scale repair","Raw / composite","rig3-vace-4/"+key+".mp4",
            "Compare the generated vessel at its original scale with the smaller moving patch.",
            "The right side uses manual scale and positioning. The motorboat also uses the generated clean plate.",
            "Edits/"+key+"-scaled.mp4",("Raw generation","Scale correction"),"Edits/placement.json")
    add("Editing","Refine the outline","Local instruction","Browser/first-three.mp4",
        "Three seconds of moving fabric. Inspect the remaining coral at the edges.",
        "Actual local queue result from the browser exercise. The outline was marked by hand.",
        "Browser/chrome-1440/changed.mp4",("Earlier source","New local take"),"Browser/chrome-1440/tracking.json")
    add("Failures","Skin spill","First / revised mask","Browser/ux2/changed.mp4",
        "The initial rectangle changed skin. A refined outline reduces the spill. Neither mask is pixel-perfect.",
        "Two browser attempts on the same input.","Browser/chrome-1440/changed.mp4",("Rectangle","Outline"),"Browser/ux2/tracking.json")
    add("Failures","Interrupted submission","Early interface","Browser/ux1/session.mp4",
        "An early browser attempt timed out before it received a response. Compare the subsequent completed workflows.",
        "Loopback test only. The failure is included in full.")
    add("Failures","The earlier exits","Phase 29.9","History/exit-4090.mp4",
        "Historical reference only. The requested continuous exit failed on both configurations.",
        "Retained from the preceding campaign.","History/exit-5080.mp4",("4090","5080"))
    add("Failures","Earlier continuation","Phase 29.9","History/follow-5080.mp4",
        "Inspect subject count and continuity. This earlier material did not enter the new fashion edit.",
        "Retained from the preceding campaign.")
    add("Director","A bounded retake","Ember · Shot 02","rig2-ember/ember01.mp4",
        "The controller flagged a take. Compare the first attempt and new seed. Automatic timing checks do not prove a good shot.",
        "Both versions were generated for this brief.","rig2-ember/ember01-retry.mp4",("First attempt","Retake"),"ember.json")
    for i in range(15):
        add("Director",f"Ember · Shot {i+1:02d}",f"Act {i//5+1}",f"rig2-ember/ember{i:02d}.mp4",
            "Review this shot against its neighbours in the 60-second cut.","Raw generated take from a new brief. See the receipt for the text and shot decision.",receipt="ember.json")
    for key,label in (("rig2-decode","4 × 4090"),("rig4-decode","5 × 5080")):
        if exists(key+"/serial.mp4"):
            add("Hardware",label+" · Reconstruction","Serial / parallel",key+"/serial.mp4",
                "The same five overlapping latent windows decoded sequentially, then distributed across workers. Inspect the raw-pixel comparison in the ledger.",
                "An enlarged latent test. It is not a native HD generation result.",key+"/parallel.mp4",("Serial","Parallel"),"Evidence/accounting.json")
    for key,label in (("rig1-base","4080"),("rig1-super","4080 SUPER"),("rig2-essential","4090"),("rig3-essential","5080")):
        if exists(key+"/run.mp4"):
            add("Hardware",label+" · Essential","Single worker",key+"/run.mp4",
                "The same source and seed were used for the matched automotive test.",
                "Fresh single-GPU generation. The receipt includes preparation, peak memory and shot timings.",receipt="Evidence/accounting.json")
    for name in ("chrome","firefox","webkit"):
        for w in (1440,390):
            path=f"Browser/{name}-{w}/"
            add("Studio",dict(chrome="Chrome",firefox="Firefox",webkit="WebKit")[name]+" · "+str(w),
                "Light · phone" if w==390 else "Dark · desktop",path+"session.mp4",
                "Follow selection, a moving outline, version comparison, replacement, undo and redo, reload, beat guide and export.",
                "Recorded against a loopback fixture with a real local project queue. No customer deployment.",receipt=path+"browser.json")
    for name,title in (("retime","Source and export"),("legacy","Older project recovery")):
        add("Studio",title,"Chrome · Retiming",f"Browser/{name}/session.mp4",
            "Ten seconds played at half speed reach the final source frame in twenty seconds. Check linked audio, replacement and the camera prompt.",
            "A controlled marker clip and a previous studio reference. Browser capture is silent.",receipt=f"Browser/{name}/readback.json")
    add("Studio","Half speed","Export verification","Retiming/speed-0.5.mp4",
        "The marker ends at frame 239. The test tone is 440 Hz. Lower the playback volume before playing.",
        "Synthetic input. Full 20-second export with linked audio.",receipt="Retiming/results.json")
