"""Reconcile both founder cuts against archived render receipts. Offline, no fleet calls."""
import argparse
import csv
import json
from pathlib import Path

import av
from scripts.phase2912.quality import digest
from scripts.phase297.cases import VACE

ROOT=Path(__file__).resolve().parents[2]
EVIDENCE=ROOT/"docs/evidence"
WAN="wan2.2-ti2v-5b"
NEGATIVE="jitter, sudden cut, distorted architecture, text, watermark, flicker"


def negative(worker):
    if worker in ("chain.py","memory.py"):
        return ("cross dissolve, ghosting, duplicated people, changing clothes, crowd, extra limbs, "
                "synchronized marching, static photograph, "+NEGATIVE)
    if worker not in (None,"paired.py","repeat.py","bounded.py","control.py","optical.py"):
        raise ValueError(f"Unknown worker {worker}")
    return NEGATIVE


def read(path):
    return json.loads(path.read_bytes())


def subset(d,fields):
    return {k:d[k] for k in fields.split() if k in d}


def verify(path,sha):
    if digest(path)!=sha:
        raise ValueError(f"{path.name} differs from receipt")
    with av.open(str(path)) as file:
        v=file.streams.video[0]
        return [v.width,v.height,v.frames,float(v.average_rate)]


def layers(root,cut):
    if "case" in cut:
        name=cut["case"].split("-")[0]
        rig="rig3-vace-4" if name in ("insert","replace","remove") else "rig3-edit-2"
        return [f"{rig}/{name}.mp4"]
    key=cut["shot"].removesuffix(".mp4")
    if key.startswith("Panorama"):
        return [i["source"] for i in read(root/(key+".json"))["sources"]]
    if key=="Motion/pace-4090":
        return [i["take"]+".mp4" for i in read(root/"HD/pace-4090.json")["cuts"]]
    if key=="Tracked/rig2-ink":
        return ["rig2-first/glass.mp4"]
    if key.startswith(("Maquette/","Product/")):
        return []
    return [key+".mp4"]


def catalogue(phase,root):
    ledger=read(EVIDENCE/phase/"accounting.json")
    runs={}
    takes={}
    for run,cost in ledger["runs"].items():
        trial=read(root/run/"trial.json")
        runs[run]=dict(**subset(trial,"models count pins ready_seconds closed_intervals probe_sha256 input_sha256 scores references"),
                       equivalent_usd=cost.get("internal_usd",cost.get("usd")),
                       outcome=cost.get("outcome",cost.get("error") or "Returned"))
        def register(row):
            key=run+"/"+row["output"]
            assert key not in takes
            if "error" not in row:
                sha=trial["artifacts"][row["output"]]
                if row.get("sha256",sha)!=sha:
                    raise ValueError(key)
                grid=verify(root/key,sha)
                assert grid[:3]==row["target"], (key,grid)
                row.update(sha256=sha,encoded_fps=grid[3])
            rate=float(cost.get("rate",cost.get("hourly")))/trial["count"]
            seconds=row.get("seconds",row.get("sample_s"))
            row.update(rental=run,physical=trial["models"][0],reserved=trial["count"],devices_per_sample=1,
                       equivalent_lane_usd=round(seconds*rate/3600,9) if seconds else None,used_by=[])
            takes[key]=row

        for b in trial.get("batches",[]):
            for lane,shot in enumerate(b["shots"]):
                h={**trial["input_sha256"],**trial.get("artifacts",{})}
                row=subset(shot,"output prompt source seed steps target tiles shift sampling stream_decode stream_weights overlap carry worker inherited_tail warm latent sample_s seconds prep_s enhancement context_frames guide denoise sha256 error oom lane")
                row.update(model=WAN,negative=negative(shot.get('worker')),reference_sha256=h.get(shot.get("source")),
                           guide_sha256=h.get(shot.get("guide")),batch_wall_s=b["wall_s"])
                row.setdefault("lane",lane)
                register(row)
        for name,edit in trial.get("edits",{}).items():
            mask=run=="rig3-vace-4"
            row=dict(edit,output=name+".mp4",model="VACE" if mask else "Bernini",
                     target=[832,480,49] if mask else [544,320,49],shift=5,
                     sampling=["uni_pc","simple",5] if mask else ["Euler","shifted linear",4],
                     source="island.mp4" if mask else name+"-input.mp4",
                     reference_sha256=trial["input_sha256"]["island.mp4"] if mask else trial["artifacts"][name+"-input.mp4"])
            row["negative"]=("text, logo, distorted, watermark, sudden changes, blur"+
                (", ship, boat, yacht, white objects" if name=="remove" else "")) if mask else ""
            if "total_s" in row:
                row["seconds"]=row["total_s"]
            register(row)
    films={}
    for raw in sorted(root.glob("*.mp4")):
        name=raw.stem
        master=root/"Films"/raw.name if phase=="phase299" else raw
        m=read(master.with_suffix(".json"))
        edit=read(raw.with_suffix(".json"))
        row=subset(edit,"score stems editorial human_selection title")
        row.update(sha256=m["sha256"],export=verify(master,m["sha256"]),edit_encode_s=edit["encode_seconds"])
        row["cuts"]=[]
        keys={}
        for cut in edit["cuts"]:
            sources=layers(root,cut)
            for key in sources:
                keys[key]=takes[key]
                if cut.get("shot","").startswith("rig"):
                    assert cut["sha256"]==takes[key]["sha256"], (name,key)
            row["cuts"].append(dict(cut,raw_keys=sources))
        for take in keys.values():
            take["used_by"].append(name)
        row["unique_raws"]=len(keys)
        row["source_gpu_s"]=round(sum(t.get("seconds",t["sample_s"]) for t in keys.values()),3)
        row["source_lane_usd"]=round(sum(t["equivalent_lane_usd"] for t in keys.values()),8)
        row["sampler_only"]=any("seconds" not in t for t in keys.values())
        row["known_displaced_takes"]={"ember":["rig2-ember/ember01.mp4"],"rime":["rig1-short/rime03.mp4"]}.get(name)
        row["creative_rejections_total"]=None
        uhd=root/("Films" if phase=="phase299" else "finish")/(name+"-4k.json")
        if uhd.exists():
            u=read(uhd)
            assert u["source"] in (m["sha256"],edit["sha256"])
            row["enhanced"]=dict(subset(u,"treatment model sha256 native source wall_s"),
                                 export=verify(uhd.with_suffix(".mp4"),u["sha256"]))
        films[name]=row
    return dict(internal_usd=ledger["internal_usd"],runs=runs,takes=takes,films=films)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    data={p:catalogue(p,args.data/p) for p in ("phase299","phase2912")}
    data["components"]={WAN:read(ROOT/f"models/cache/{WAN}.json"),"VACE":VACE,
                        "Bernini":read(ROOT/"scripts/phase297/bernini.json")}
    (args.out/"lineage.json").write_text(json.dumps(data,ensure_ascii=False,indent=1)+"\n")
    with (args.out/"productions.csv").open("w",newline="") as stream:
        writer=csv.writer(stream,lineterminator="\n")
        writer.writerow("phase master export_W_H_frames_fps frame cut raw model hardware reserved per_take grid_W_H_frames steps sampler_schedule_CFG shift seed source overlap guide denoise batch_s sample_s lane_s lane_USD".split())
        for phase in ("phase299","phase2912"):
            r=data[phase]
            print(phase,len(r["films"]),len(r["takes"]),sum(bool(x["used_by"]) for x in r["takes"].values()))
            for name,m in r["films"].items():
                for label,row in [(name,m)]+([(name+"-4k",m["enhanced"])] if "enhanced" in m else []):
                    for c in m["cuts"]:
                        for key in c["raw_keys"] or ["authored 3D"]:
                            t=r["takes"].get(key,{})
                            writer.writerow([phase,label,row["export"],c["at"],c.get("shot",c.get("case")),key]+
                                [t.get(k) for k in "model physical reserved devices_per_sample target steps sampling shift seed source overlap guide denoise batch_wall_s sample_s seconds equivalent_lane_usd".split()])


if __name__=="__main__":
    main()
