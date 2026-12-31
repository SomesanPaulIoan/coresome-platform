"""Frozen recipes for private qualification only."""
from pathlib import Path
from coresome import creator_subject as subject, creator_music as music
from scripts.phase29.qualify import HERE as OLD

HERE=Path(__file__).parent

VACE=("Comfy-Org/Wan-2.1","ddc3310a3aea914622253a6ef0f14b114ef62f3d",{
    "vace.safetensors":("split_files/diffusion_models/wan2.1_vace_1.3B_fp16.safetensors",4309519800,
        "640ccc0577e6a5d4bb15cd91b11b699ef914fc55f126c5a1c544e152130784f2"),
    "vae.safetensors":("split_files/vae/wan_2.1_vae.safetensors",253815318,
        "2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b")})


def prepare(t,a):
    if a.mode in ("clay","scent","ten","stage10","duet","glaze","notes","memory","history","controls","detail","cinema","reference","refine"):
        from scripts.phase297.creative import sequence
        return sequence(t,a)
    if a.mode=="distributed":
        from coresome import creator_capabilities as caps
        assert (a.rig,a.count) in (("rig2",4),("rig3",5))
        t.limit=610
        t.scope=caps.A14B_SCOPE
        t.pins.update([caps.A14B_WEIGHTS,caps.I2V_WEIGHTS])
        t.ref(a,"Perfume-native.png")
        t.add(HERE/"ada.py","setup_case.py")
        t.add(HERE.parents[1]/"coresome/creator_wan_i2v.py")
        t.params=dict(seed=29702,negative_prompt="hands, text, letters, watermark, jitter, distortions, motion blur",
            prompt="A single square glass perfume bottle of amber liquid on pale stone. Slow elegant camera push in. Sunlight refracts through the glass. Smooth moving caustic light across stone. Copper cap remains closed, silent studio, premium commercial cinematography.")
        return
    if a.mode=="repeat":
        from scripts.phase29.qualify import jobs,PROMPTS
        assert a.count in (4,5)
        t.limit=410
        for source,_ in PROMPTS:
            t.add(HERE.parents[1]/"web/public/studio282"/(source+"-680.webp"),source+".webp")
        for rep in range(3):
            sets=jobs(a.count,"comparison")
            for group in sets:
                for job in group:
                    job.update(output=f"r{rep}-"+job["output"])
            t.batches.extend(sets)
        return
    assert a.count==1
    if a.mode=="vace":
        t.limit=900
        t.params["model"]=VACE
        t.add(HERE/"weights.py")
        t.add(HERE/"vace.py","setup_case.py")
        t.add(a.data/"phase29/rig2-4/caribbean.mp4","island.mp4")
        return
    if a.mode=="score":
        t.limit=520
        t.pins[music.MODEL]=music.REVISION
        t.add(HERE/"score.py","setup_case.py")
        t.add(HERE.parents[1]/"coresome/creator_music.py")
        t.params["cues"]=[
            ("water","restrained Mediterranean modern classical, felt piano, soft legato string quartet, distant nylon guitar, spacious, light, lilting swells, gentle ending",29750,32),
            ("honey","minimal luxury perfume commercial, deep rounded analog bass pulse, sparse intimate pizzicato strings, bright glass chimes over crisp muted electronic percussion, elegant stylish, instrumental",29751,32),
            ("earth","intimate acoustic chamber score, quietly repeating warm thumb piano, solo cello on a deep bass pedal, felt piano, a gradual hopeful string crescendo, spacious reflective ending",29752,60)]
        return
    if a.mode=="director":
        import json
        from coresome import creator_storyboard_cpu
        t.limit=1210
        t.pins["qwen3-0.6b"]=creator_storyboard_cpu.REVISION
        t.params["brief"]=("A thirty second cinematic ad for one tropical villa. Start with a wide aerial view of "
            "the green island surrounded by turquoise sea. Move to a white modern villa with a swimming pool in "
            "daylight. Finish on the illuminated villa by the pool at dusk. No people.")
        t.params["model"]=json.loads((HERE/"siglip.json").read_bytes())
        t.add(HERE/"weights.py")
        t.add(HERE/"direct.py","setup_case.py")
        for module in ("creator_storyboard_cpu","creator_reference"):
            t.add(HERE.parents[1]/"coresome"/(module+".py"))
        for i,k in enumerate(("night.png","Portrait-native.png","drone.png","Perfume-native.png","Caribbean-native.png","entrance.png")):
            t.ref(a,k)
            t.files[f"input-{i}.png"]=t.files.pop(k)
        return
    if a.mode in ("bernini","objects"):
        import json
        t.limit=810
        t.params["models"]=[json.loads((HERE/"bernini.json").read_bytes()),(*VACE[:2],{"vae.safetensors":VACE[2]["vae.safetensors"]})]
        t.params["edits"]=[
            ("nightfall","villa.mp4","Change the daytime scene to night. The sky is dark blue and the villa windows glow with warm yellow light. Keep the same architecture and camera motion."),
            ("emerald","ambre.mp4","Change the liquid in the perfume bottle from golden orange to bright emerald green. Keep the cap and surroundings unchanged."),
            ("garden","portrait.mp4","Replace the interior background with a sunny garden of softly blurred flowering cherry trees. Keep the same woman's face, clothes and motion unchanged."),
            ("empty","caribbean.mp4","Remove the white sailing boats from the ocean. Only the rippling turquoise water remains in their place.")]
        if a.mode=="objects":
            t.limit=500
            t.params["edits"]=[
                ("air","caribbean.mp4","Add one bright yellow seaplane floating on the blue water in the lower right of the video, near the boats. Preserve the island, the shore and camera movement."),
                ("balloon","villa.mp4","Add a round shiny red balloon floating slowly upwards in front of the glass wall of the villa. Keep the scene unchanged otherwise."),
                ("roses","ambre.mp4","Replace the orange perfume bottle with a small white porcelain vase full of red roses. Preserve the background and hand motion."),
                ("cap","ambre.mp4","Replace the metallic brown cap of the perfume bottle with a large faceted transparent diamond stopper. Keep the hand and the bottle intact."),
                ("palm","villa.mp4","Replace the olive tree in front of the glass window with a tall tropical palm tree. Leave the stone villa and camera motion the same.")]
        t.add(HERE/"weights.py")
        t.add(HERE/"vace.py")
        t.add(HERE/"bernini.py","setup_case.py")
        for _,name,_ in t.params["edits"]:
            t.add(a.data/"phase29/rig2-4"/name)
        return
    if a.mode=="plates":
        t.limit=650
        t.params["model"]=VACE
        t.pins[subject.CACHE]=subject.REVISION
        t.add(HERE/"weights.py")
        t.add(HERE/"vace.py")
        t.add(HERE/"plates.py","setup_case.py")
        t.add(HERE.parents[1]/"coresome/creator_matte.py")
        t.add(HERE.parents[1]/"coresome/creator_subject.py")
        t.add(a.data/"phase297/rig2-matched/bottle.mp4")
        t.add(a.data/"phase29/rig2-4/portrait.mp4","head.mp4")
        t.add(a.data/"phase29/rig2-4/villa.mp4","pool.mp4")
        return
    raise ValueError("Unknown canary")
