"""Stage pinned programmes inside signed, isolated workspaces."""
from scripts.phase2912.trials import HERE, base
from scripts.phase2912.brief import BRIEF


def plan(trial, a):
    if a.mode=="repair":
        from scripts.phase2912.repair import schedule_repair
        return schedule_repair(trial,a)
    if a.mode=="short":
        from coresome import creator_storyboard_cpu, creator_music
        from scripts.phase2912.shortform import PROMPT
        from scripts.phase2912.lanes import schedule
        assert a.count==1 and a.rig in ("rig1","rig2","rig3")
        trial.limit=1580
        trial.pins.update({"qwen3-0.6b":creator_storyboard_cpu.REVISION, creator_music.MODEL:creator_music.REVISION})
        trial.add(HERE/"shortform.py","setup_case.py")
        trial.add(base.ROOT/"scripts/phase298/score.py")
        for name in ("creator_storyboard_cpu.py","creator_music.py"):
            trial.add(base.ROOT/"coresome"/name)
        trial.params.update(brief=PROMPT)
        jobs=[take(f"rime{i:02d}", "", None, 30790+i,steps=16) for i in range(6)]
        for job in jobs:
            job["stream_weights"]=a.rig!="rig2"
        schedule(trial,[jobs])
        retakes(trial,1)
        return
    if a.mode=="full":
        from scripts.phase2912.guides import full
        return full(trial,a)
    if a.mode=="guided":
        from scripts.phase2912.guides import plan as guided
        return guided(trial,a)
    if a.mode=="decode":
        import json
        import hashlib
        assert (a.rig,a.count) in {("rig2",4),("rig4",5)}
        folder=a.data/"rig2-coverage"
        parent=json.loads((folder/"trial.json").read_bytes())
        assert parent["mining_restored"] and parent["storage_released"]
        trial.add(folder/"run.mp4","source.mp4")
        assert hashlib.sha256(trial.files["source.mp4"]).hexdigest()==parent["artifacts"]["run.mp4"]
        trial.add(HERE/"decodebench.py","setup_case.py")
        trial.add(HERE.parent/"phase299/decode.py")
        trial.probe=trial.probe.replace("            from setup_case import prepare",
            '            params["_assigned"]=expected\n            from setup_case import prepare')
        assert 'params["_assigned"]=expected' in trial.probe
        trial.limit=740
        return
    if a.mode in ("coexist","essential"):
        from scripts.phase2912.lanes import schedule
        from scripts.phase2912.trials import CAR
        assert a.count==1 and (a.mode!="coexist" or (a.rig=="rig1" and not a.base4080))
        job=take("run", "The car accelerates along the coast. Its wheels spin fast, the markings rush past. "
                 "The camera tracks backwards ahead of the car at road speed. "+CAR,add_reference(trial,a,"car0"),30300)
        tasks=[job,*walk(add_reference(trial,a,"cast0"))[:2]]
        for task in tasks:
            task["stream_weights"]=a.rig!="rig2"
        trial.limit=930
        schedule(trial,[tasks])
        return
    if a.mode == "turn":
        return turn(trial, a)
    if a.mode == "director":
        return direct(trial, a)
    if a.mode == "native":
        return native(trial, a)
    if a.mode == "coverage":
        return coverage(trial, a)
    if a.mode in ("vace", "bernini"):
        return editing(trial, a)
    if a.mode == "score":
        from coresome import creator_storyboard_cpu, creator_music
        assert a.count == 1
        trial.limit = 1080
        trial.pins["qwen3-0.6b"] = creator_storyboard_cpu.REVISION
        trial.pins[creator_music.MODEL] = creator_music.REVISION
        trial.params["brief"] = BRIEF
        trial.add(HERE/"brief.py", "setup_case.py")
        trial.add(base.ROOT/"scripts/phase298/score.py")
        for name in ("creator_storyboard_cpu.py", "creator_music.py"):
            trial.add(base.ROOT/"coresome"/name)
    else:
        raise ValueError("Unknown programme")


def take(name, prompt, source, seed, *, seconds=5, size=(832,480), steps=18, overlap=0, carry=False):
    from scripts.phase299.trials import shot
    job = shot(name, prompt, source, seed, steps=steps, frames=seconds*24+max(1,overlap),
               overlap=overlap, carry=carry, worker="chain.py")
    job["target"][:2] = size
    return job


def add_reference(trial, a, name):
    import json
    import hashlib
    folder = a.data/"rig2-stills"
    file = name+".png"
    doc = json.loads((folder/"trial.json").read_bytes())
    assert doc["exact_devices"] and doc["mining_restored"] and doc["storage_released"]
    trial.add(folder/file)
    assert hashlib.sha256(trial.files[file]).hexdigest() == doc["artifacts"][file]
    return file


def walk(ref, *, carry=True):
    movement = (
        "The camera tracks backwards at walking pace. Three different rhythms of footfall, swinging arms, "
        "natural smiles and hair in the wind. The woman in green is half a step ahead.",
        "A wave reaches their ankles as the women walk. The blonde looks at her friend to her left and smiles. "
        "The tracking camera keeps backing away.",
        "Their strides grow shorter. The tracking camera decelerates smoothly. They keep walking straight ahead.",
        "The camera begins a deliberate smooth pan to the right towards the sea. The women continue walking "
        "straight ahead. All three move together toward the left edge of the picture, with space opening on the right.",
        "The camera pans right across the water. As the women pass the left edge one by one, the lens continues "
        "to turn away to sea. The shot ends facing the empty ocean and breaking waves.")
    identity = ("One continuous real time shot at the edge of a tropical beach. Only three adult women. "
                "From left to right a brunette in an emerald green dress, a blonde in a white dress, a redhead "
                "in a burgundy dress. Each keeps her own outfit, gait and direction, walking towards the camera. ")
    return [take(f"silk{i}", action+" "+identity, f"silk{i-1}.mp4" if i else ref, 30150+i,
                 overlap=17 if i else 0, carry=bool(i and carry)) for i,action in enumerate(movement)]


def coverage(trial, a):
    from scripts.phase2912.lanes import schedule
    from scripts.phase2912.trials import CAR, HOUSE, GLASS
    assert (a.rig, a.count) in {("rig2",4), ("rig4",5)}
    def ref(name):
        return add_reference(trial, a, name)
    car, bottle = ref("car0"), ref("glass0")
    left = a.rig == "rig2"
    direction = "left" if left else "right"
    lanes = [walk(ref("cast0")), [
        take("run", "The car accelerates along the coast. Its wheels spin fast, the markings rush past. "
             "The camera tracks backwards ahead of the car at road speed. "+CAR, car, 30300),
        take("bend", "The camera truck pulls alongside, overtaking the fast moving car as the coast races by. "
             "Side tracking shot at wheel level. "+CAR, car, 30301 if left else 30311),
        take("chrome", "The lens dollies into an extreme close-up of the round headlight, landscape reflected in chrome. "+CAR,
             car, 30302 if left else 30312),
        take("road", ("A sweeping helicopter flight over an empty winding cliff road at sunrise in Madeira. "
             "Strong parallax past jagged basalt cliffs. The road snakes along the Atlantic coastline."
             if left else "Extreme close up of spinning silver five spoke alloy wheel on a dark green vintage "
             "sports coupe speeding around a coastal road. Asphalt races past."), None, 30303 if left else 30313),
        take("park", "The camera orbits to the "+direction+" around the stationary car. "
             "Background cliffs move behind it. The chrome shines in the sunset. "+CAR, car, 30304)],
        [take("villa"+str(i), action+" "+HOUSE, ref("house"+str(i)) if i != 5 else None, 30320+i)
         for i,action in ([
             (1,"Crane down through the leaves of the overhanging tree to the open doors, water rippling."),
             (2,"Track left parallel to the pool. Rocks in the foreground slide past the camera."),
             (3,"The drone descends in a broad bank to the right above the roof."),
             (5,"Inside the living room glide forward between two sofas through open sliding doors onto the pool terrace."),
             (6,"Dolly in towards the warm light in the window, water glistens in the foreground.")] if left else [
             (1,"Crane down through the leaves of the overhanging tree to the open doors, water rippling."),
             (2,"Track right parallel to the pool. Rocks in the foreground slide past the camera."),
             (3,"The drone descends in a broad bank to the left above the roof."),
             (5,"Close shot looking up a curving outdoor copper staircase, camera rising and tilting up to sky."),
             (6,"The camera slides right revealing the warm living room. Breeze moving the tree.")])],
        [take("flacon", "A thin band of white reflected light sweeps from left to right across "
              "the closed silver cap and blue glass, revealing internal refraction. Fixed camera. "+GLASS, bottle, 30340),
         take("orbit", "Move the camera steadily to the "+direction+" around the stationary bottle. "
              "The rim of the plinth passes across the frame. The square base is revealed in perspective. "+GLASS, bottle, 30341),
         take("facet", "A rapid dolly in towards the lower corner reveals deep blue liquid and caustics "
              "in the base of the bottle. "+GLASS, bottle, 30342 if left else 30352),
         take("light", "Extreme macro of "+("cobalt blue ripples spreading over a black liquid surface. "
              "Light travels across every crest." if left else "a single droplet running down brushed silver metal. "
              "Blue and white studio reflections."), None, 30343 if left else 30353),
         take("hold", "Premium pack shot. The light gradually brightens behind the bottle, "
              "rain drops on the stone glisten. "+GLASS, bottle, 30344 if left else 30354)]]
    if not left:
        lanes.append([take("control"+str(i), p, None, 30360+i) for i,p in enumerate([
            "Two adult friends in red and yellow rain jackets walk at different speeds from right to left along a grey city street. Tripod.",
            "A single runner in a blue tracksuit passes behind a tree and exits to the right, foggy forest. Fixed lens.",
            "Four adult rowers in black jerseys in one boat moving away from camera on a river. Morning mist.",
            "A cyclist with a white helmet rides alone across an empty salt flat. Tracking to the left.",
            "Two adults wearing grey overcoats standing still on a station platform, a red train slides past behind them."])])
    if a.rig == "rig4":
        for lane in lanes:
            for task in lane:
                task["stream_weights"] = True
    trial.limit = 1800
    schedule(trial, lanes)


def editing(trial, a):
    import json
    from scripts.phase297.cases import VACE
    assert a.count == 1
    trial.limit = 1100
    trial.add(base.HERE/"weights.py", "upstream.py")
    trial.add(HERE/"weights.py")
    trial.probe = trial.probe.replace("        import traceback", """        import traceback
        if Path("network-class.txt").is_file():
            category=Path("network-class.txt").read_text()
            if category.isidentifier() and len(category)<60:
                report["transfer_failure"]=category""")
    old = a.data.parent/"phase29/rig2-4"
    if a.mode == "vace":
        trial.params["model"] = VACE
        trial.add(old/"caribbean.mp4", "island.mp4")
        # Give the sampler room to generate texture. Composite only the inner tracked footprint.
        code = (base.HERE/"vace.py").read_text().replace("seed=29740+i", "seed=30440+i")
        code = code.replace("control=torch.from_numpy(frames)", """from PIL import Image, ImageFilter
        support=np.stack([np.asarray(Image.fromarray((m*255).astype('uint8')).filter(
            ImageFilter.MaxFilter(17)),dtype='float32')/255 for m in mask])
        control=torch.from_numpy(frames)""").replace("torch.from_numpy(mask)", "torch.from_numpy(support)")
        code = code.replace("seed,22,5.", "seed,28,5.").replace("steps=22", "steps=28")
        trial.files["setup_case.py"] = code.encode()
    else:
        trial.params["models"] = [json.loads((base.HERE/"bernini.json").read_bytes()),
                                   (*VACE[:2], {"vae.safetensors": VACE[2]["vae.safetensors"]})]
        trial.params["edits"] = [
            ("dusk", "villa.mp4", "Transform daylight into dark blue twilight. Illuminate the existing windows with warm light. Preserve walls, landscaping and motion."),
            ("vessel", "ambre.mp4", "Replace the entire fragrance bottle with a cobalt blue ceramic vase. Preserve the hand, background and camera motion."),
            ("studio", "portrait.mp4", "Replace the room behind the woman with a lush sunlit forest. Preserve her face, hair, clothing and movement."),
            ("sail", "caribbean.mp4", "Add one large triangular red sail on a white sailing yacht to the blue water in the lower left. Keep the shoreline unchanged."),
            ("beach", "caribbean.mp4", "Erase the boats from the sea, filling the area with rippling ocean water. Preserve camera motion."),
            ("colour", "stride.mp4", "Recolour only the centre woman's coral swimsuit to purple. Keep the two other women, all faces, motion and beach unchanged.")]
        trial.add(base.HERE/"vace.py")
        for _, name, _ in trial.params["edits"]:
            trial.add((a.data.parent/"phase299/rig2-first" if name == "stride.mp4" else old)/name)
        code = (base.HERE/"bernini.py").read_text().replace("29790+i", "30470+i")
        code = code.replace("n<33", "n<49").replace("==33", "==49").replace("reshape(33,", "reshape(49,").replace("frames=33", "frames=49")
        trial.files["setup_case.py"] = code.encode()


def direct(trial, a):
    """Expand a fresh three-act brief without accepting a file name or any user-selected inventory."""
    import json
    from scripts.phase2912.brief import storyboard
    from scripts.phase2912.lanes import schedule
    assert a.count in (4,5)
    record = json.loads((a.data/"rig3-score/trial.json").read_bytes())
    assert record["storage_released"] and record["mining_restored"] and record["brief"] == BRIEF
    plan = storyboard(record["brief"], record["drafts"][-1])
    assert record["plan"] == plan and "ember.wav" in record["artifacts"]
    trial.limit = 1610
    shots = [take(f"ember{i:02d}", row["prompt"], None, 30500+i, seconds=4) for i,row in enumerate(plan["shots"])]
    schedule(trial, [shots[i::a.count] for i in range(a.count)])
    trial.params.update(brief=BRIEF, plan=plan)
    retakes(trial,2)


def retakes(trial,cap):
    # Keep every original and spend at most one final wave on failed or frozen takes.
    assert cap in (1,2)
    trial.params["max_retries"]=cap
    anchor = '            report["batches"].append(measure(lambda:batch(jobs)))'
    assert trial.probe.count(anchor) == 1
    trial.probe = trial.probe.replace(anchor, anchor+'''
        if "plan" in params:
            report.update(plan=params["plan"], brief=params["brief"])
        report.update(max_retries=params["max_retries"])
        flagged = []
        for shot in report["batches"][0]["shots"]:
            if (shot.get("error") or shot["mean_luma_change"]<.5 or shot["max_luma_change"]>=30
                    or shot["frozen_pairs"]>=24):
                flagged.append(shot["output"])
        report["flagged"]=flagged
        originals=[t for lane in batches[0] for t in [lane,*lane["sequence"]]]
        retries=[dict(t, output=t["output"].replace(".mp4","-retry.mp4"), seed=t["seed"]+100,
                      sequence=[]) for t in originals if t["output"] in flagged[:params["max_retries"]]]
        if retries and deadline-time.monotonic()>300:
            report["batches"].append(measure(lambda:batch(retries)))''')


def native(trial, a):
    from scripts.phase2912.lanes import schedule
    from scripts.phase2912.trials import CAR, GLASS, HOUSE
    assert a.count in (1,4,5)
    tasks = [
        ("speed", "The car accelerates along the coast. Its wheels spin fast, the markings rush past. "
         "The camera tracks backwards ahead of the car at road speed. "+CAR, "car0", 30300),
        ("cast", walk("cast0.png")[0]["prompt"], "cast0", 30150),
        ("refraction", "A thin band of white reflected light sweeps from left to right across "
          "the closed silver cap and blue glass, revealing internal refraction. Fixed camera. "+GLASS, "glass0", 30340),
        ("entrance", "Crane down through the leaves of the overhanging tree to the open doors, water rippling. "
         + HOUSE, "house1", 30321),
        ("cliff", "An empty road following a rocky Atlantic coastline, tracking to the left past "
         "a foreground rock at sunrise. Waves breaking in the distance.", None, 30590)]
    trial.limit = 1780
    lanes = []
    for name,prompt,image,seed in tasks[:a.count]:
        ref = add_reference(trial,a,image) if image else None
        job = take(name,prompt,ref,seed,size=(1920,1088))
        job["stream_weights"] = True
        job.update(release_denoiser=True,short_decode=a.count==1)
        lanes.append([job])
    schedule(trial,lanes)


def turn(trial, a):
    """Match departure conditions on both hosts. Test wording alone against a destination latent."""
    import json
    from scripts.phase2912.lanes import schedule
    from scripts.phase2912.trials import CAR
    assert (a.rig, a.count) in {("rig2",4),("rig4",5)}
    source = a.data/("rig2-coverage" if a.rig == "rig2" else "rig4-second")/"silk2.mp4"
    report = json.loads((source.parent/"trial.json").read_bytes())
    trial.add(source)
    import hashlib
    assert report["mining_restored"] and report["storage_released"] and report["exact_devices"]
    assert hashlib.sha256(trial.files[source.name]).hexdigest() == report["artifacts"][source.name]
    trial.limit = 1270
    turn = ("Pan right continuously, swinging away from the walkers. Their bodies fully pass the left "
            "frame edge as the view rotates across an empty turquoise ocean. Rolling waves fill the frame. "
            "Continuous live action, sunlight from left, level horizon.")
    sea = ("A view straight out to an empty turquoise tropical sea from the shore at eye level. "
           "Gentle waves break on pale wet sand. Level horizon in the upper third, warm sunlight "
           "from left and a pale peach sky. Live action, handheld, continuous.")
    def ref(n):
        return add_reference(trial,a,n)
    lanes = [[take("coast",sea,None,30600),
              dict(take("target",turn,source.name,30601,overlap=17),destination="coast.mp4"),
              take("wash",sea,"target.mp4",30602,overlap=17,carry=True)],
             [take("prompt",turn,source.name,30601,overlap=17),
              take("away",sea,"prompt.mp4",30602,overlap=17,carry=True),
              take("hall","First person camera moving briskly through a sunlit interior living room. "
                   "Pass between two cream linen sofas, pass an oak table. Floor to ceiling windows "
                   "straight ahead look out to a Mediterranean sea. Brass pendants overhead. "
                   "Limestone floor, rippling shadows, close foreground furniture.",None,30603)],
             [take("front","Rush forward between sunlit rocks towards the front entrance and fly "
                   "in through the open doorway. Rapid steady glide at waist height.",ref("house0"),30604),
              take("water","Skim swiftly forwards across the rippling pool at water level, tilting up "
                   "to reveal glass doors. Diving drone point of view.",ref("house4"),30605),
              take("overhead","A fast drone pushes past the roof, right over the edge of the cliff and "
                   "out over the blue sea. Foreground roof passes out of frame below.",ref("house3"),30606)],
             [take("overtake","The driver accelerates, rapidly overtaking the camera on a left bend. "
                   "The tracking camera turns to follow the receding rear bumper. "+CAR,ref("car0"),30607),
              take("headlamp","Fast extreme macro moving along chrome trim. Track across a round "
                   "glass headlamp of a vintage forest green sports car. Sunset reflections.",None,30608),
              take("hairpin","A fast aerial flight over an empty winding asphalt road high above the "
                   "ocean, dark cliffs and golden sunrise. No aircraft in frame.",None,30609)]]
    if a.count == 5:
        lanes.append([take("sitting","Two adult women in blue trousers sit down at different times "
                           "on a stone bench. One raises her hand to wave. Static camera.",None,30610),
                      take("left","One musician in red exits to the left of the frame on a wood stage. "
                           "Camera pans right to reveal an empty grand piano.",None,30611),
                      take("rear","A group of three adult hikers in bright rain gear walking away from the "
                           "camera in the mountains, independent speed, camera cranes up.",None,30612)])
        for lane in lanes:
            for task in lane:
                task["stream_weights"] = True
    schedule(trial,lanes)
