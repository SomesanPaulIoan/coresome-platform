"""Fresh Essential production. The planner can supply words only, never paths or settings."""
import time

PROMPT=("Create a 30-second travel film for Rime. Begin among black volcanic rocks at the edge of a "
        "glacial lagoon in Iceland, pass through luminous floating icebergs, and finish beneath green "
        "aurora reflected in the water. Cinematic live action, no people, no boats and no lettering. "
        "Music: instrumental atmospheric electronic pulse with felt piano, muted bass, shimmering "
        "bells and a long resolving chord. No vocals.")


def arrange(brief, beats):
    visual,sep,score=brief.partition("Music:")
    if not sep or not score.strip() or not visual.strip() or not isinstance(beats,list) or len(beats)!=3:
        raise ValueError("Check story")
    rows=[]
    for i,beat in enumerate(beats):
        if not isinstance(beat,dict) or set(beat)!={"title","camera","visual_prompt"} or any(
                type(v)!=str or not 1<=len(v.strip())<=500 for v in beat.values()):
            raise ValueError("Check act")
        for lens in ("Wide shot, travelling forward through foreground detail.",
                     "Close-up tracking along a surface, shallow focus, water moving."):
            rows.append(dict(act=i,title=beat["title"],camera=lens,
                prompt=f'{lens} {beat["visual_prompt"]} {beat["camera"]} One continuous live-action take. '
                       "Icelandic glacial lagoon, teal ice, black volcanic shore. No boats, people or titles."))
    return dict(shots=rows,seconds=30,fps=24,frames_per_cut=120,music=score.strip())


def prepare(params,batches,report,artifact,check):
    from creator_storyboard_cpu import propose
    import score
    start=time.monotonic()
    report.update(brief=params["brief"],drafts=[],phase="storyboard")
    for retry in (False,True):
        check()
        proposal=propose(params["brief"].partition("Music:")[0],3,retry)
        report["drafts"].append(proposal)
        try:
            plan=arrange(params["brief"],proposal)
        except ValueError:
            continue
        break
    else:
        raise ValueError("Planner returned no valid storyboard")
    report.update(plan=plan,planning_s=time.monotonic()-start,phase="music")
    first,=batches[0]
    for task,scene in zip([first,*first["sequence"]],plan["shots"],strict=True):
        task["prompt"]=scene["prompt"]
    cues=[("rime",plan["music"],30781,30,96)]
    result=score.prepare(dict(cues=cues),[],report,artifact,check)
    assert "rime.wav" in report["artifacts"]
    report["phase"]="takes"
    return result
