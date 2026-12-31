"""Attended policy regression on an existing failed brief. Preserve unaffected takes and score."""
import argparse
import json
from pathlib import Path


def prepare(params,batches,report,artifact,check):
    from creator_storyboard_cpu import propose, conflicts
    from shortform import arrange
    old=params["draft"]
    brief=params["brief"]
    assert conflicts(brief,old)==[(0,"people")]
    report.update(brief=brief,conflict_act=0,drafts=[],phase="new plan")
    for retry in (False,True):
        check()
        beats=propose(brief.partition("Music:")[0],3,retry)
        report["drafts"].append(beats)
        if beats is not None:
            break
    else:
        raise ValueError("No compatible storyboard")
    fixed=[beats[0],*old[1:]]
    assert not conflicts(brief,fixed)
    plan=arrange(brief,fixed)
    job,=batches[0]
    for task,scene in zip([job,*job["sequence"]],plan["shots"][:2],strict=True):
        task["prompt"]=scene["prompt"]
    report.update(plan=plan,phase="two replacement shots",max_retries=0)
    return dict(reused_acts=[1,2],regenerated_acts=[0])


def schedule_repair(trial,a):
    from coresome import creator_storyboard_cpu as cpu
    from scripts.phase2912.trials import HERE,base
    from scripts.phase2912.programme import take
    from scripts.phase2912.lanes import schedule
    from scripts.phase2912.shortform import PROMPT
    assert a.rig=="rig1" and a.count==1
    old=json.loads((a.data/"rig1-short/trial.json").read_bytes())
    assert old["storage_released"] and old["mining_restored"] and old["brief"]==PROMPT
    assert cpu.conflicts(PROMPT,old["drafts"][-1])==[(0,"people")]
    trial.pins["qwen3-0.6b"]=cpu.REVISION
    trial.add(HERE/"repair.py","setup_case.py")
    trial.add(HERE/"shortform.py")
    trial.add(base.ROOT/"coresome/creator_storyboard_cpu.py")
    trial.params.update(brief=PROMPT,draft=old["drafts"][-1])
    trial.limit=660
    # Compare identical seeds against the failed brief, with the corrected wording only.
    jobs=[take(f"rime{i:02d}", "", None, 30790+i,steps=16) for i in range(2)]
    for job in jobs:
        job["stream_weights"]=True
    schedule(trial,[jobs])


def conform(root):
    from scripts.phase2912.finish import director,render,resolve
    picks,decision=director(root,"rime")
    folder=root/"rig1-repair"
    report=json.loads((folder/"trial.json").read_bytes())
    review=json.loads((folder/"quality.json").read_bytes())
    assert report["plan"]["shots"][2:]==decision["story"]["shots"][2:]
    decision.update(story=report["plan"],manual_intervention="Separate planner regression triggered after visual review",
                    reused_shots=4,additional_takes=2)
    for i in (0,1):
        key=f"rime{i:02d}.mp4"
        src=f"rig1-repair/{key}"
        assert resolve(root,src)["prompt"]==report["plan"]["shots"][i]["prompt"]
        decision["choices"][i].update(source=src,flags=len(review[key]["warnings"]))
        picks[i]=(src,0,120)
    render(root,"rime",picks,automatic=decision,output="rime-repaired")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    conform(p.parse_args().root)
