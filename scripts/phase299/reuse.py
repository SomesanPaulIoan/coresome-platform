"""One private two-take process per physical device. No shared or persistent disk cache."""
from scripts.phase299.build import instrument

TRIO_SHA256="88d4df3def1d2ac863eba47d3facdfa3d483b9ec9c7ad9ce3c0a56819b387cc8"


def reuse(raw, *, blend):
    source = instrument(raw).decode()
    def replace(start, end, new):
        nonlocal source
        if source.count(start)!=1:
            raise ValueError("Check pinned worker")
        a=source.index(start)
        b=source.index(end,a+len(start)) if end else len(source)
        source=source[:a]+new+source[b:]

    # Pre-encode both prompts, then drop the text encoder. Keeping it resident
    # together with the diffusion model would exceed the smaller host quota.
    replace('    counters = install()', '    peak = {}', '''    counters = cache["counters"]
    counters.update(ffn=0, rotary=0)
    torch.cuda.reset_peak_memory_stats()
    preparation = {}
    t0 = time.monotonic()
''')
    replace('    clip = comfy.sd.load_clip', '    reference = None', '''    if "conditions" not in cache:
        clip = comfy.sd.load_clip([str(root/"text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors")],
                                  clip_type=comfy.sd.CLIPType.WAN, disable_dynamic=True)
        encoder = nodes.CLIPTextEncode()
        cache["conditions"] = [encoder.encode(clip, task["prompt"])[0] for task in pair]
        cache["negative"] = encoder.encode(clip, "jitter, sudden cut, distorted architecture, text, watermark, flicker")[0]
        del clip, encoder
        comfy.model_management.unload_all_models()
    positive = cache["conditions"][number]
    negative = cache["negative"]
    preparation["text_s"] = time.monotonic()-t0
    t0 = time.monotonic()
    if "vae" not in cache:
        state, metadata = comfy.utils.load_torch_file(str(root/"vae/wan2.2_vae.safetensors"), return_metadata=True)
        cache["vae"] = comfy.sd.VAE(sd=state, metadata=metadata)
        del state, metadata
    vae = cache["vae"]
    preparation["vae_load_s"] = time.monotonic()-t0
''')
    replace('    model = comfy.sd.load_diffusion_model', '    model = ModelSamplingSD3()', '''    t0 = time.monotonic()
    if "base" not in cache:
        cache["base"] = comfy.sd.load_diffusion_model(str(root/"diffusion_models/wan2.2_ti2v_5B_fp16.safetensors"),
                                                      disable_dynamic=True)
    model = cache["base"]
    preparation["diffusion_load_s"] = time.monotonic()-t0
''')
    if blend:
        replace('        # Only VAE decoding', '    with av.open(settings["output"], "w",', '''        from decode import coherent
        def section(chunk):
            return vae.decode_tiled(chunk, **tiling).reshape(-1, height, width, 3)
        yield from coherent(samples,section)
''')
    replace('    return dict(latent=', 'decoded_shape=', '''    return dict(warm=bool(number), preparation=preparation, latent=list(samples.shape), ''')
    replace('Path(settings["output"]+".json")', None, '''from window import install
import gc
import hashlib
cache = {"counters":install()}
first = settings.copy()
second = first.pop("following")
pair = (first,second)
assert first["output"]!=second["output"]
receipt = Path(first["output"]+".json")
rows = []
for number,settings in enumerate(pair):
    if number:
        started = time.monotonic()
    try:
        if number:
            gc.collect()
            torch.cuda.empty_cache()
            assert "base" in cache and "vae" in cache and "conditions" in cache
        row = render()
        row["token_blocks"] = dict(row["token_blocks"])
        if settings.get("overlap"):
            with Path(settings["source"]).open("rb") as f:
                row["history_sha256"]=hashlib.file_digest(f,"sha256").hexdigest()
    except Exception as exc:
        row = dict(error=[type(exc).__name__],oom="out of memory" in str(exc).lower())
    rows.append(row)
    receipt.write_text(json.dumps(dict(results=rows)))
    if "error" in row:
        break
''')
    compile(source,"repeat.py","exec")
    return source.encode()


def probe(code):
    """Report each shot individually, retain first take on a second-shot exception."""
    start=code.index('    results=group(jobs,expected,check)')
    end=code.index('    return dict(shots=results)',start)
    return code[:start]+'''    results=[]
    for lane, (job, response) in enumerate(zip(jobs,group(jobs,expected,check),strict=True)):
        first=job.copy()
        following=first.pop("following")
        rows=response.get("results") or [dict(error=response.get("error",["NoResult"]),oom=response.get("oom"))]
        assert len(rows) in (1,2)
        for index,task in enumerate((first,following)):
            row=rows[index] if index<len(rows) else dict(error=["PriorLaneFailure"],skipped=True)
            take=dict(task,**row,lane=lane)
            if "error" not in take:
                artifact(take["output"])
                take["sha256"]=report["artifacts"][take["output"]]
                if take.get("overlap"):
                    assert report["artifacts"].get(take["source"],sha(Path(take["source"]).read_bytes()))==take["history_sha256"]
            results.append(take)
''' +code[end:]


def setup(campaign, args, shot, walk):
    """Plan a cold five-second take and a warm ten-second take in each lane."""
    import hashlib
    import json
    from pathlib import Path
    directory = args.data/"phase299"
    folder = directory/(args.rig+"-extend")
    prior = json.loads((folder/"trial.json").read_bytes())
    # Carry exactly the selected lane's own history. Never use another host's
    # result as a substitute for a failed continuation.
    for stage in ("first","long","extend"):
        r = json.loads((directory/(args.rig+"-"+stage)/"trial.json").read_bytes())
        assert r["rig"]==args.rig and r["closed_intervals"]==1 and r["storage_released"] and r["mining_restored"]
        assert r["exact_devices"] and not r["guard"] and not r.get("fault")
    for name in ("pace.mp4","pool.mp4"):
        campaign.add(folder/name)
        assert hashlib.sha256(campaign.files[name]).hexdigest()==prior["artifacts"][name]
    for name in ("Perfume-native.png","Portrait-native.png","entrance.png"):
        campaign.ref(args,name)
    # The worker does not fuse temporal windows of denoising. Both jobs run
    # independently, with text encoded once and two separately sampled latents.
    campaign.limit = 4680 if args.count==4 else 5500
    campaign.add(Path(__file__).with_name("window.py"))
    campaign.add(Path(__file__).with_name("decode.py"))
    campaign.files["repeat.py"]=reuse(campaign.files["wan.py"],blend=True)
    campaign.probe=probe(campaign.probe)
    campaign.digest=hashlib.sha256(campaign.probe.encode()).hexdigest()

    def take(name, prompt, source, seed, *, long=False, context=0, alternate=False):
        n = (240 if long else 120)+max(1,context)
        item = shot(name,prompt,source,seed,steps=16 if long else 20,frames=n,
                    worker="repeat.py",overlap=context,stream_weights=long)
        if alternate:
            item["sampling"][0]="dpmpp_2m"
        return item

    pairs=[
        (take("turn", "A continuous tracking shot from the preceding beach walk. The camera moves sideways in a smooth arc to the right while keeping the three adult women in frame. Palm trunks slide left against the distant horizon. White, coral and teal one-piece suits, same people in the same order. Natural footsteps in shallow water.", "pace.mp4",29940,context=9,alternate=True),
         take("exit", "Locked off, eye level. Three adult women from the previous shot pass close to the camera and walk out of frame to the left. The camera stays behind. The final moment shows only empty wet sand, soft sea foam, distant palms and the three trails of footprints.", "turn.mp4",29941,context=9,long=True,alternate=True)),
        (take("orbit", "The camera arcs slowly around a stationary square perfume bottle from a straight front view to a three-quarter side view. The bottle stays centered while its right edge widens, revealing the side face. Highlights move around the copper cap. No zoom. One elegant continuous product shot.", "Perfume-native.png",29942,alternate=True),
         take("amberlight", "Extreme close-up of honey-colored light refracted through a thick glass edge, glowing on pale limestone. A slow arc of liquid golden light and small spectral rainbows travel smoothly left over the stone surface, organic elongated highlights. Warm backlit macro photography for a perfume commercial.", None,29943,long=True)),
        (take("passage", "Continue the previous slow camera glide into the living room through a wide open doorway. Keep the pool edges and the geometry of the same villa fixed, smooth forward movement.", "pool.mp4",29944,context=9),
         take("facade", "An empty modern beachfront villa, one continuous lateral camera movement to the right on perfectly level rails. Foreground palm leaves move left in the frame. The white roof stays horizontal, straight timber slats, reflections move on the glass. No tilt, no rise, no zoom.", "entrance.png",29945,long=True)),
        (take("breeze", "An intimate close-up through a translucent white linen curtain billowing slowly beside the open doorway of a luxury beach house. The breeze draws the fabric aside to reveal an out of focus turquoise infinity pool. Sunlight shines through the fine weave, soft shadows on light oak. Locked camera, continuous shot, no people.", None,29913,alternate=True),
         take("hands", "An intimate documentary close-up. The woman in her blue apron looks down and carefully lifts a small white ceramic cup with both hands. Her fingers gently cradle the cup as she inspects the rim. Natural window light, steady camera, quiet unbroken take.", "Portrait-native.png",29946,long=True))]
    if args.count==5:
        campaign.add(args.data/"phase298/rig1-stills/trio-0.png")
        assert hashlib.sha256(campaign.files["trio-0.png"]).hexdigest()==TRIO_SHA256
        pairs.append((take("walk",walk+" The camera keeps their feet and faces inside the wide frame, holding a constant distance. One continuous five second shot.", "trio-0.png",29911,alternate=True),
                      take("follow",walk+" The camera follows at an unchanging distance. The women gradually slow to a complete stop together at the water's edge. The camera slows and stops with them.", "walk.mp4",29947,context=9,long=True)))
    campaign.batches=[[dict(first,following=second) for first,second in pairs]]
    assert len(campaign.batches[0])==args.count
