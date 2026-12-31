"""Private motion scaffolds. All generated pixels are separately labelled video-to-video."""
import argparse
import json
from pathlib import Path
import cv2
import av
import numpy as np
from scripts.phase2912.quality import digest
from scripts.phase2912.edits import write


def guides(root):
    cv2.setNumThreads(1)
    target=root/"Guides"
    target.mkdir()
    folder=root/"PanoramaB"
    records={}
    def take(name,src,first,count,duplicate=False):
        with av.open(str(src)) as f:
            s,=f.streams.video
            assert s.average_rate==24
            s.codec_context.thread_count=2
            frames=[]
            for n,pic in enumerate(f.decode(video=0)):
                if n>=first+count:
                    break
                if n>=first:
                    assert pic.pts*pic.time_base*24==n
                    rgb=pic.to_ndarray(format="bgr24")
                    if rgb.shape[:2]!=(480,832):
                        assert rgb.shape[:2]==(1080,1920)
                        rgb=cv2.resize(rgb,(832,468),interpolation=cv2.INTER_AREA)
                        rgb=cv2.copyMakeBorder(rgb,6,6,0,0,cv2.BORDER_REPLICATE)
                    frames.append(rgb)
            assert len(frames)==count
        file=target/(name+".mp4")
        if duplicate:
            frames.insert(0,frames[0])
        write(file,np.stack(frames))
        records[file.name]=dict(source=str(src.relative_to(root)),parent=digest(src),first=first,
            frames=count,duplicate_head=duplicate,sha256=digest(file))
    plate=folder/"crossing.mp4"
    assert digest(plate)==json.loads(plate.with_suffix(".json").read_bytes())["sha256"]
    take("departure",plate,359,121)
    take("waves",plate,463,137)
    for i in [3,5,6]:
        src=root/f"Maquette/view{i}.mp4"
        assert digest(src)==json.loads((src.parent/"geometry.json").read_bytes())["angles"][src.name]
        take("geometry"+str(i),src,0,120,True)
    (target/"inputs.json").write_text(json.dumps(records,indent=2)+"\n")


def plan(trial,a):
    from scripts.phase2912.programme import take
    from scripts.phase2912.lanes import schedule
    assert (a.rig,a.count) in {("rig2",4),("rig4",5)}
    source=a.data/"Guides"
    inputs=json.loads((source/"inputs.json").read_bytes())
    for name,row in inputs.items():
        assert digest(source/name)==row["sha256"] and digest(a.data/row["source"])==row["parent"]
        trial.add(source/name)
    lanes=[]
    def conditioned(job,guide,amount):
        job.update(guide=guide+".mp4",denoise=amount,shift=3.,steps=14)
        return job
    for level in [22,42,62]:
        tag=f"g{level}"
        lane=[
            conditioned(take(tag+"pan","The camera pans steadily to the right, following the shore. Three adult "
                "women in green, white and burgundy walk straight ahead at different speeds, passing out of frame "
                "at the left edge. Blue sea on the right, tropical island, continuous natural motion.",None,30700),
                "departure",level/100),
            conditioned(take(tag+"sea","The camera finishes its turn to face a completely empty seascape. "
                "Blue ocean waves, gentle breakers, cloudless sky, horizon steady.",tag+"pan.mp4",30701,
                overlap=17,carry=True),"waves",level/100),
            take(tag+"end","Unbroken empty turquoise sea at eye level, low waves washing up across the sand. "
                "A steady horizon under a clear cloudless sky, white foam drifts naturally.",tag+"sea.mp4",30702,
                overlap=17,carry=True,steps=14)]
        lanes.append(lane)
    for level in [55,78][:a.count-3]:
        lanes.append([conditioned(take(f"m{level}v{view}",camera+" Photorealistic architectural film of a two-storey "
            "luxury villa in white limestone with floor to ceiling glass walls, thin bronze railings, cypress trees, "
            "swimming pool beside the open sea, oak floors. Natural light. Maintain the exact building and materials.",
            None,30710+view),"geometry"+str(view),level/100) for view,camera in [
                (3,"Sunlit aerial orbit over the pool looking down at the roof."),
                (5,"Glide forward through the living room into the sunlight toward open water."),
                (6,"Dusk. Blue hour falls on the building, warm lights come on behind the glass.")]])
    if a.count==5:
        for lane in lanes:
            for task in lane:
                task["stream_weights"]=True
    trial.limit=1160
    schedule(trial,lanes)
    install(trial)


def install(trial):
    # This branch is confined to the private study. Preserve the causal history
    # already inserted by the worker, then seed only the unfrozen time range.
    code=trial.files["chain.py"].decode()
    where='    if settings.get("refine"):'
    assert code.count(where)==1
    code=code.replace(where,'''    if settings.get("guide"):
        path=Path(settings["guide"])
        with av.open(str(path)) as clip:
            assert clip.streams.video[0].average_rate==24
            frames=np.stack([f.to_ndarray(format="rgb24") for f in clip.decode(video=0)])
        assert list(frames.shape)==[length,480,832,3] and 0<settings["denoise"]<1
        z=vae.encode(torch.from_numpy(frames).float()/255.)
        assert latent["samples"].shape==z.shape
        start=5 if overlap else 0
        latent["samples"][:,:,start:].copy_(z[:,:,start:])
        refinement=dict(method="motion guide",input=list(frames.shape),frozen_cells=start,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),denoise=settings["denoise"])
        del z,frames
'''+where)
    compile(code,"chain.py","exec")
    trial.files["chain.py"]=code.encode()


def windows(root):
    """Five full consecutive guides, with exact causal context for each continuation."""
    src=root/"PanoramaB/crossing.mp4"
    assert digest(src)==json.loads(src.with_suffix(".json").read_bytes())["sha256"]
    folder=root/"Guides"
    records={}
    with av.open(str(src)) as f:
        f.streams.video[0].codec_context.thread_count=2
        pictures=[v.to_ndarray(format="bgr24") for v in f.decode(video=0)]
    assert len(pictures)==600
    for i in range(5):
        start=max(0,i*120-17)
        frames=pictures[start:(i+1)*120]
        if i==0:
            frames=[frames[0],*frames]
        assert len(frames)==(137 if i else 121)
        file=folder/f"block{i}.mp4"
        write(file,np.stack(frames))
        records[file.name]=dict(first=start,duplicate_head=i==0,frames=len(frames),
                                source=digest(src),sha256=digest(file))
    (folder/"windows.json").write_text(json.dumps(records,indent=2)+"\n")


def full(trial,a):
    from scripts.phase2912.programme import take,add_reference
    from scripts.phase2912.lanes import schedule
    assert (a.rig,a.count) in {("rig2",4),("rig4",5)}
    source=a.data/"Guides"
    windows=json.loads((source/"windows.json").read_bytes())
    for i in range(5):
        file=source/f"block{i}.mp4"
        row=windows[file.name]
        assert digest(file)==row["sha256"] and digest(a.data/"PanoramaB/crossing.mp4")==row["source"]
        trial.add(file)
    prompts=[
        "The camera tracks backwards smoothly along a tropical shoreline in front of exactly three adult women. "
        "Brunette in emerald on left, blonde in white in centre, redhead in burgundy on right. Natural walking, "
        "individual timing, arms and hair swinging at different rates, each woman walking straight ahead.",
        "The camera continues travelling backwards while the same three adult women walk barefoot in green, white "
        "and burgundy summer dresses. Natural wind in the hair, small rippling waves on the right.",
        "The three women in green, white and burgundy gradually slow their walking on wet sand in the sun, "
        "each looking in a slightly different direction. The camera decelerates. Sea to the right.",
        "The camera swings steadily to the right to reveal the sea. All three women continue straight past "
        "the left boundary one by one. The view moves away from the women towards the empty water.",
        "The camera completes a right pan, the edge of a burgundy dress slips off the far left side and the view "
        "is entirely filled with empty coastline and a straight ocean horizon. Small natural breaking waves.",
        "The camera holds on an empty seashore in bright sunlight. Foam rolls up a tropical beach. Level horizon. "
        "Only the turquoise ocean, sand and sky are visible."]
    lanes=[]
    for level in (32,52,72,0,1)[:a.count]:
        ref=add_reference(trial,a,"cast1" if level==0 else "cast3") if level<=1 else None
        name="take"+str(level)
        lane=[]
        for i,prompt in enumerate(prompts):
            job=take(name+"w"+str(i),prompt,ref if not i else lane[-1]["output"],30800+i,
                     steps=14,overlap=17 if i else 0,carry=bool(i))
            if level>1 and i<5:
                job.update(guide=f"block{i}.mp4",denoise=level/100,shift=3.)
            if a.count==5:
                job["stream_weights"]=True
            lane.append(job)
        lanes.append(lane)
    trial.limit=1390
    schedule(trial,lanes)
    install(trial)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    guides(p.parse_args().root)
