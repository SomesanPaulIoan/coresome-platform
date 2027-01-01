"""Quality experiments run only inside the signed internal rental."""
import hashlib
import json

from scripts.phase29audit.trials import HERE,PRO


def read(path):
    return json.loads(path.read_bytes())


def replace(text,old,new):
    if text.count(old)!=1:
        raise ValueError(f"Unexpected worker signature {old[:32]}")
    return text.replace(old,new)


def worker(raw):
    s=raw.decode()
    s=replace(s,'str(root/"text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors")',
              '(str(Path("precision.safetensors").resolve()) if settings.get("full_text") else str(root/"text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"))')
    s=replace(s,'_fp16.safetensors"),\n                                          disable_dynamic=True)',
              '_fp16.safetensors"),\n        model_options={"dtype":torch.bfloat16} if settings.get("bf16") else {},disable_dynamic=True)')
    s=replace(s,'    sampling = time.monotonic()', '''    from exchange import monitor
    info = monitor(model,settings.get("branch"))
    sampling = time.monotonic()''')
    s=replace(s,'    del model','''    if settings.get("branch") is not None:
        assert info["transactions"]>0
    del model''')
    s=replace(s,'return dict(latent=', 'return dict(execution=info,latent=')
    s=replace(s,'    tiling = settings.get("tiles")','''    import gc
    from exchange import scratch_slot
    gc.collect()
    torch.cuda.empty_cache()
    queued=time.monotonic()
    decoder=scratch_slot(Path.cwd())
    info["decode_wait_s"]=time.monotonic()-queued
    tiling = settings.get("tiles")''')
    s=replace(s,'    with av.open(settings["output"]) as src:', '''    decoder.close()
    with av.open(settings["output"]) as src:''')
    return s.encode()


def observe(t):
    t.add(HERE/"traffic.py")
    # Import the local module only after the payload is written. Keep the existing guard before transfer.
    t.probe=replace(t.probe,'def sample():','links={}\ndef sample():')
    t.probe=replace(t.probe,'    return [values[k] for k in expected]',
                    '    return [values[k]+[links[k](k) if k in links else None] for k in expected]')
    t.probe=replace(t.probe,'    report["transfer"]=transfer()', '''    import traffic
    links=traffic.reader(expected)
    report["transfer"]=transfer()''')
    t.probe=replace(t.probe,'pcie_gen_width=values[-1][i][4:]',
                    'pcie_gen_width=values[-1][i][4:6],pcie_tx_rx=traffic.stats([s[i][6] for s in values])')
    t.probe=replace(t.probe,'        report.update(fault=type(e).__name__,', '''        report["partial"]=dict(
            peak_cgroup_bytes=int(Path("/sys/fs/cgroup/memory.peak").read_text()),
            peak_mib=[max(s[i][0] for s in samples) for i in range(len(expected))],
            peak_c=[max(s[i][2] for s in samples) for i in range(len(expected))],
            samples=len(samples))
        report.update(fault=type(e).__name__,''')
    t.probe=replace(t.probe,'stop.set()\nreport.update(guard=', '''stop.set()
events=Path("/sys/fs/cgroup/memory.events")
if events.is_file():
    report["memory_events"]={k:int(v) for k,v in (line.split() for line in events.read_text().splitlines())}
report.update(guard=''')
    assert "for x in values.values()) < 80" in t.probe


def baseline(root,rig,count):
    doc=read(root/(rig+"-reproduction.json"))
    folder=root/(rig+"-replay")
    receipt=read(folder/"trial.json")
    original=read(root.parent/"phase299"/(rig+"-first")/"trial.json")
    if (doc["rig"]!=rig or len(doc["shots"])!=count or receipt.get("guard") is not False
            or not all(receipt.get(k) for k in ("exact_devices","mining_restored","storage_released"))
            or receipt["closed_intervals"]!=1 or receipt["rig"]!=rig or receipt["count"]!=count
            or receipt["probe_sha256"]!=doc["probe"] or len(receipt["artifacts"])!=count
            or set(receipt["artifacts"])!={s["name"] for s in doc["shots"]}
            or any(receipt[k]!=original[k] for k in ("input_sha256","probe_sha256","pins","manifest","artifacts"))):
        raise ValueError("Baseline verification missing")
    for s in doc["shots"]:
        name=s["name"]
        sha=receipt["artifacts"][name]
        if (s["frames"]!=121 or s["different_frames"] or s["files"]!=[sha,sha]
                or s["yuv420"][0]!=s["yuv420"][1] or name not in ("stride.mp4","glass.mp4",
                "linen.mp4","terrace.mp4","citrus.mp4")):
            raise ValueError("Non-identical baseline")
        with (folder/name).open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=sha:
                raise ValueError("Replay contents changed")


def prepare(t,a):
    root=a.output.parent
    for rig,count in PRO.items():
        baseline(root,rig,count)
    observe(t)
    original=t.batches[0]
    if a.mode=="memory":
        from scripts.phase29audit.memory import plan
        assert a.count==PRO[a.rig]
        plan(t,a)
        return
    if a.mode in ("longcat","horizon","retake"):
        from scripts.phase297 import trials as base
        from scripts.phase29audit.audit import NEGATIVE
        assert a.count==PRO[a.rig]
        t.limit=7600
        t.add(base.HERE/"weights.py","upstream.py")
        t.add(base.ROOT/"scripts/phase2912/weights.py")
        t.add(HERE/"longcat.py","setup_case.py")
        model=read(HERE/"expert.json")
        vae=[*model[:2],{"vae.safetensors":model[2]["vae.safetensors"]}]
        t.params=dict(boards=a.count,checkpoint=read(HERE/"longcat.json"),vae=vae,
                      shots=[dict(output="stride.mp4",source=original[1]["source"],prompt=original[1]["prompt"],
                        negative_prompt=NEGATIVE,seed=original[1]["seed"],target=[1280,720,77],fps=15,
                        steps=50,shift=12,guidance=4.,sampler="flow Euler",scheduler="linear shifted")])
        if a.mode in ("horizon","retake"):
            from scripts.phase29audit.memory import MOVES
            from scripts.phase29audit.audit import negative
            from scripts.phase29audit.trials import SCENE_SECONDS
            # Launch only from verified closed parent evidence, with the original reference.
            for rig in PRO:
                loc=root/(rig+"-longcat")
                prior=read(loc/"trial.json")
                assert prior["exact_devices"] and prior["phase"]=="returned" and not prior["guard"]
                assert prior["mining_restored"] and prior["storage_released"] and prior["closed_intervals"]==1
                assert prior["checkpoint"]==t.params["checkpoint"] and prior["vae"]==vae
                assert prior["artifacts"]["stride.mp4"]==hashlib.sha256((loc/"stride.mp4").read_bytes()).hexdigest()
            parent=root/(a.rig+"-memory")
            receipt=read(parent/"trial.json")
            assert receipt["rig"]==a.rig and receipt["mode"]=="memory" and receipt["exact_devices"]
            assert receipt["mining_restored"] and receipt["storage_released"] and receipt["closed_intervals"]==1
            assert not receipt.get("guard",True) and not receipt.get("fault")
            takes=[s for b in receipt["batches"] for s in b["shots"] if s["output"].startswith("shore")]
            assert [s["prompt"] for s in takes]==MOVES and [s["seed"] for s in takes]==list(range(31100,31106))
            assert takes[0]["source"]=="cast0.png"
            t.add(a.data/"phase2912/rig2-stills/cast0.png")
            assert hashlib.sha256(t.files["cast0.png"]).hexdigest()==receipt["input_sha256"]["cast0.png"]
            t.limit=SCENE_SECONDS[a.rig]-180
            template=t.params["shots"][0]
            t.params.update(scene=True,shots=[dict(template,output=f"latent{i}.npz",source="cast0.png",
                prompt=take["prompt"],negative_prompt=negative("memory.py"),seed=take["seed"],
                target=[1280,720,size]) for i,(take,size) in enumerate(zip(takes,[77,89,89,89,89,85],strict=True))])
            if a.mode=="retake":
                from scripts.phase29audit.retake import plan
                plan(t,root)
        t.batches=[]
        return
    if a.mode in ("expert","aperture"):
        from scripts.phase297 import trials as base
        from scripts.phase29audit.audit import NEGATIVE
        assert a.count==PRO[a.rig]
        wide=a.mode=="aperture"
        if wide:
            for rig in PRO:
                folder=root/(rig+"-expert")
                receipt=read(folder/"trial.json")
                assert receipt["mode"]=="expert" and receipt["exact_devices"] and not receipt["guard"]
                assert receipt["phase"]=="returned" and receipt["closed_intervals"]==1
                assert receipt["mining_restored"] and receipt["storage_released"]
                assert receipt["request"]["target"]==[1280,720,81]
                assert receipt["checkpoint"]==read(HERE/"expert.json")
                assert receipt["artifacts"]["stride.mp4"]==hashlib.sha256((folder/"stride.mp4").read_bytes()).hexdigest()
        t.limit=(9600 if a.count==4 else 11800) if wide else 9900
        t.add(base.HERE/"weights.py","upstream.py")
        t.add(base.ROOT/"scripts/phase2912/weights.py")
        t.add(base.ROOT/"scripts/phase299/window.py")
        t.add(HERE/"expert.py","setup_case.py")
        t.params=dict(boards=a.count,checkpoint=read(HERE/"expert.json"),
                      shot=dict(output="stride.mp4",source=original[1]["source"],prompt=original[1]["prompt"],
                        negative_prompt=NEGATIVE,seed=original[1]["seed"],target=[1920,1088,49] if wide else [1280,720,81],fps=16,
                        steps=40,shift=5,guidance=3.5,boundary=.9,sampler="uni_pc",scheduler="simple"))
        t.batches=[]
        return
    t.files["control.py"]=worker(t.files["wan.py"])
    t.add(HERE/"exchange.py")
    if a.mode=="optics":
        return optics(t,a,original)
    if a.mode=="pickup":
        return pickup(t,a,original)
    if a.mode=="framing":
        return framing(t,a,original)
    if a.mode=="polish":
        return polish(t,a,original)
    if a.mode=="finishing":
        return finishing(t,a,original)
    if a.mode in ("cross","solo"):
        assert a.count==(1 if a.mode=="solo" else PRO[a.rig])
        jobs=[dict(s,target=[1280,736,121],worker="control.py") for s in original]
        ref=jobs[1]
        if a.mode=="solo":
            t.limit=650
            t.batches=[[ref]]
        else:
            t.limit=1360
            branch=[dict(ref,branch=i,output=f"branch{i}.mp4") for i in (0,1)]
            branch.extend([dict(ref,bf16=True,output="castbf.mp4"),dict(ref,steps=32,output="longer.mp4")])
            if a.count==5:
                branch.append(dict(ref,seed=39911,output="alt.mp4"))
            t.batches=[jobs,branch]
        return
    raise ValueError("Unknown study")


def verified_files(t,*,optics=False):
    from scripts.phase297 import trials as base
    t.add(base.HERE/"weights.py","upstream.py")
    t.add(base.ROOT/"scripts/phase2912/weights.py")
    t.add(HERE/"fetch.py","setup_case.py")
    record=read(HERE/"expert.json")
    t.params={"verified":[[*record[:2],{"precision.safetensors":record[2]["precision.safetensors"]}]]}
    if optics:
        t.params["verified"].append(read(HERE/"optics.json"))


def optics_worker(raw):
    s=raw.decode()
    start=s.index('    model = comfy.sd.load_diffusion_model(')
    end=s.index('    model = ModelSamplingSD3()',start)
    s=s[:start]+'''    from camera import load
    model,motion=load(settings,vae,latent,reference)
'''+s[end:]
    s=replace(s,'("uni_pc", "simple", 5.), ("uni_pc", "simple", 3.5),',
                 '("uni_pc", "simple", 6.), ("uni_pc", "simple", 3.5),')
    from scripts.phase29audit.audit import NEGATIVE
    s=replace(s,json.dumps(NEGATIVE),'settings["negative_prompt"]')
    s=replace(s,'return dict(execution=info,','''assert motion["calls"]==info["forwards"] and motion["calls"]>0
    return dict(pose_control=motion,execution=info,''')
    compile(s,"optical.py","exec")
    return s.encode()


def optics(t,a,original):
    from scripts.phase29audit.audit import negative
    assert a.count==PRO[a.rig]
    verified_files(t,optics=True)
    t.add(HERE/"camera.py")
    t.files["optical.py"]=optics_worker(t.files["control.py"])
    def path(index,mode):
        row=original[index]
        return dict(row,output=row["output"].replace(".mp4","-"+mode+".mp4"),
                    steps=50,sampling=["uni_pc","simple",6.],target=[1280,736,121],
                    full_text=True,camera=mode,worker="optical.py",negative_prompt=negative(row.get("worker")))
    jobs=[path(0,"static"),path(0,"approach"),path(2,"static"),path(2,"orbit")]
    if a.count==5:
        # Reserve the additional translation for a moving subject. This is a pipeline comparison.
        prior=read(a.output.parent/(a.rig+"-memory")/"trial.json")
        assert prior["closed_intervals"]==1 and prior["storage_released"] and prior["mining_restored"]
        car,=[s for b in prior["batches"] for s in b["shots"] if s["output"]=="drive0.mp4"]
        assert car["source"]=="car0.png" and car["sha256"]==prior["artifacts"][car["output"]]
        t.add(a.data/"phase2912/rig2-stills/car0.png")
        assert hashlib.sha256(t.files["car0.png"]).hexdigest()==prior["input_sha256"]["car0.png"]
        jobs.append(dict(path(0,"dolly"),output="drive-dolly.mp4",source="car0.png",seed=car["seed"],
                         prompt=car["prompt"],negative_prompt=negative(car["worker"])))
    t.batches=[jobs]
    t.limit=2150


def framing(t,a,original):
    """Reduce the exposure drift of the orbit and examine the surfaces hidden by the terrace."""
    assert a.rig=="rig2" and a.count==4
    folder=a.output.parent/"rig2-optics"
    prior=read(folder/"trial.json")
    assert prior["mode"]=="optics" and prior["rig"]==a.rig and prior["exact_devices"]
    assert prior["mining_restored"] and prior["storage_released"] and prior["closed_intervals"]==1 and not prior["guard"]
    optics(t,a,original)
    jobs=[]
    for i,extra in ((1,"pass"),(3,"arc")):
        old=t.batches[0][i]
        take=prior["batches"][0]["shots"][i]
        assert all(take[k]==v for k,v in old.items()) and take["guidance"]==6.
        assert take["pose_control"]["calls"]==50 and take["execution"]["compute_device"]=="cuda"
        assert prior["artifacts"][old["output"]]==hashlib.sha256((folder/old["output"]).read_bytes()).hexdigest()
        assert prior["input_sha256"][old["source"]]==hashlib.sha256(t.files[old["source"]]).hexdigest()
        same=dict(old,sampling=["uni_pc","simple",3.5])
        jobs.extend([same,dict(same,camera=extra,output=same["output"].replace(same["camera"],extra))])
    t.batches=[jobs]
    t.limit=1680


def polish(t,a,original):
    """Keep the geometry controls, then test a full target-grid re-encode before diffusion."""
    framing(t,a,original)
    folder=a.output.parent/"rig2-finishing"
    prior=read(folder/"trial.json")
    assert prior["mode"]=="finishing" and prior["rig"]==a.rig and prior["exact_devices"]
    assert prior["mining_restored"] and prior["storage_released"] and prior["closed_intervals"]==1 and not prior["guard"]
    failed,=[j for j in prior["batches"][0]["shots"] if j["output"]=="refined.mp4"]
    assert prior["artifacts"]["refined.mp4"]==hashlib.sha256((folder/"refined.mp4").read_bytes()).hexdigest()
    assert failed["enhancement"]["input_latent"]==[1,48,31,46,80] and failed["denoise"]==.32
    assert all(failed[k]==v for k,v in original[1].items() if k!="output")
    t.add(a.output.parent/"rig2-cross/stride.mp4","stage1.mp4")
    assert hashlib.sha256(t.files["stage1.mp4"]).hexdigest()==prior["input_sha256"]["stage1.mp4"]
    t.add(HERE/"reencode.py")
    code=t.files["control.py"].decode()
    start=code.index('        with av.open(settings["refine"])')
    end=code.index('    model = comfy.sd.load_diffusion_model(',start)
    code=code[:start]+'''        from reencode import initialize
        refinement=initialize(settings,latent,vae)
'''+code[end:]
    compile(code,"control.py","exec")
    t.files["control.py"]=code.encode()
    jobs=[dict(original[1],output=name+".mp4",worker="control.py",refine="stage1.mp4",denoise=dose)
          for name,dose in (("aligned",.32),("light",.18))]
    for row,i in ((t.batches[0][1],0),(t.batches[0][3],2)):
        assert all(original[i][k]==row[k] for k in ("seed","prompt","source"))
        jobs.append(dict(original[i],output=row["output"].replace(".mp4","-hd.mp4"),
                         worker="control.py",full_text=True,refine=row["output"],denoise=.18))
    t.batches.append(jobs)
    t.limit=2200


def pickup(t,a,original):
    """Revisit just the interval where three walkers first lose their blocking."""
    from scripts.phase29audit.audit import negative
    from scripts.phase29audit.memory import MOVES
    assert a.rig=="rig2" and a.count==4
    folder=a.output.parent/"rig2-memory"
    prior=read(folder/"trial.json")
    assert prior["mode"]=="memory" and prior["rig"]==a.rig and prior["exact_devices"]
    assert prior["mining_restored"] and prior["storage_released"] and prior["closed_intervals"]==1 and not prior["guard"]
    rows={s["output"]:s for b in prior["batches"] for s in b["shots"]}
    source,previous,task,car=[rows[key+".mp4"] for key in ("shore0","shore2","shore3","drive0")]
    assert (source["source"],task["source"],car["source"])==("cast0.png","shore2.mp4","car0.png")
    assert task["prompt"]==MOVES[3] and task["overlap"]==17 and task["seed"]==31103
    assert source["initial_sha"]==previous["initial_sha"]==task["initial_sha"]
    assert task["inherited_tail"]==previous["tail_sha256"]
    for row in (source,previous,task,car):
        assert prior["artifacts"][row["output"]]==row["sha256"] and not row.get("error")
    t.add(folder/task["source"])
    assert hashlib.sha256(t.files[task["source"]]).hexdigest()==previous["sha256"]
    for row in (car,source):
        name=row["source"]
        t.add(a.data/"phase2912/rig2-stills"/name)
        assert hashlib.sha256(t.files[name]).hexdigest()==prior["input_sha256"][name]
    optics(t,a,original)
    template=t.batches[0][0]
    def job(row,label,mode):
        return dict(template,output=label+"-"+mode+".mp4",camera=mode,source=row["source"],seed=row["seed"],
                    target=row["target"],prompt=row["prompt"],negative_prompt=negative(row["worker"]))
    repairs=[dict(job(task,"exit",mode),anchor=source["source"],overlap=17) for mode in ("static","pan","sweep")]
    t.batches=[[*repairs,job(car,"drive","dolly")]]
    code=t.files["optical.py"].decode()
    code=replace(code,'    model,motion=load(settings,vae,latent,reference)', '''    anchor=None
    if settings.get("anchor"):
        assert overlap==17 and length==137
        with Image.open(settings["anchor"]) as im:
            cast=torch.from_numpy(np.array(im.convert("RGB"))).unsqueeze(0).float().div_(255)
        first,=Wan22ImageToVideoLatent.execute(vae,width,height,1,1,start_image=cast).result
        anchor=first["samples"]
    model,motion=load(settings,vae,latent,reference,anchor)''')
    code=replace(code,'    samples = generated["samples"]','''    samples = generated["samples"]
    if anchor is not None:
        assert samples.shape[2]==36 and motion["clean_cells"]==6
        samples=samples[:,:,1:].contiguous()
    assert samples.shape[2]==(length-1)//4+1''')
    compile(code,"optical.py","exec")
    t.files["optical.py"]=code.encode()
    t.limit=1850


def finishing(t,a,original):
    assert a.count==PRO[a.rig]
    folder=a.output.parent/(a.rig+"-cross")
    prior=read(folder/"trial.json")
    assert prior["mode"]=="cross" and prior["rig"]==a.rig and prior["exact_devices"]
    assert prior["mining_restored"] and prior["storage_released"] and prior["closed_intervals"]==1 and not prior["guard"]
    dance=dict(original[1],worker="control.py")
    parent=next(r for r in prior["batches"][0]["shots"] if r["output"]==dance["output"])
    assert all(parent[k]==v for k,v in dance.items() if k!="target")
    assert parent["target"]==[1280,736,121] and not parent.get("enhancement")
    assert prior["input_sha256"][dance["source"]]==hashlib.sha256(t.files[dance["source"]]).hexdigest()
    t.add(folder/parent["output"],"stage1.mp4")
    assert hashlib.sha256(t.files["stage1.mp4"]).hexdigest()==parent["sha256"]==prior["artifacts"][parent["output"]]
    verified_files(t)
    jobs=[dict(dance,steps=36,output="steps.mp4"),
          dict(dance,full_text=True,output="encoder.mp4"),
          dict(dance,steps=36,full_text=True,output="both.mp4"),
          dict(dance,steps=20,refine="stage1.mp4",denoise=.32,output="refined.mp4")]
    if a.count==5:
        jobs.append(dict(dance,steps=20,refine="stage1.mp4",denoise=.5,output="stronger.mp4"))
    t.batches=[jobs]
    t.limit=2880
