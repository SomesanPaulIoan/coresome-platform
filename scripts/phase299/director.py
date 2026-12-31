"""Private project coverage planned once from a brief on the signed local worker."""
import hashlib
from pathlib import Path
import re

BRIEF=("Make a 30-second ad for Casa Lume, a tropical beach villa, from my project footage. "
       "Open high over the island, show the white villa and wooden slats in daylight, glide low over its turquoise swimming pool, "
       "go inside past the linen curtains and close on the lit facade at blue hour. No people. "
       "Music: original intimate instrumental with felt piano, airy strings, gentle hand percussion and a warm ending.")
PIN="e8083af7d2d0e180967b1f9c88791b2469b0e7a45d1f6357ad6792ecbe0a6581"


def arrange(brief,plan):
    # The inventory is a fixed private project with four categories and
    # one uncovered low-angle insert. No model output can specify a path.
    if not isinstance(plan,list) or len(plan)!=3 or not all(
        set(scene)=={"title","visual_prompt","camera"} and all(isinstance(s,str) and 0<len(s.strip())<=500
        for s in scene.values()) for scene in plan):
        raise ValueError("Check storyboard")
    visual,separator,music=brief.partition("Music:")
    if not separator or not music.strip() or not re.search(r"\bpool\b",visual,re.I):
        raise ValueError("This study requires a pool request and an original music brief")
    def score(i):
        words=set(re.findall("[a-z]+"," ".join(plan[i].values()).lower()))
        return (len(words&{"pool","swimming","water","glide","ripple","turquoise"}),i==1)
    index=max(range(len(plan)),key=score)
    scene=plan[index]
    prompt=("At the surface of the same pool, sunlight ripples across the turquoise water. "
            "Slow forward camera drift. Keep the terrace, vertical timber slats, pool shape and glass doorway fixed. "
            "A quiet unoccupied villa. "+scene["visual_prompt"]+" "+scene["camera"])
    return dict(beat=index,prompt=prompt,score=music.strip())


def prepare(params,batches,report,artifact,check):
    from PIL import Image
    from creator_storyboard_cpu import propose
    import score
    assert len(batches)==len(batches[0])==1
    brief=params["brief"]
    plan=None
    for attempt in (0,1):
        check()
        candidate=propose(brief.partition("Music:")[0],3,bool(attempt))
        try:
            choice=arrange(brief,candidate)
        except ValueError:
            continue
        plan=candidate
        break
    if not plan:
        raise ValueError("No complete storyboard")
    report.update(brief=brief,plan=plan,planning_attempts=attempt+1,coverage=choice)
    # Choose the missing water-level composition from the same project reference.
    # This framing changes only the conditioning input. Sample the full latent grid.
    ref=Path("drone.png")
    assert hashlib.sha256(ref.read_bytes()).hexdigest()==PIN
    with Image.open(ref) as image:
        w,h=image.size
        top=h-round(w*1088/1920)
        assert 0<top<h
        image.crop((0,top,w,h)).save("waterline.png")
        report["conditioning"]=dict(source=PIN,crop=[0,top,w,h])
    artifact("waterline.png")
    batches[0][0]["prompt"]=choice["prompt"]
    params["cues"]=[("casa",choice["score"],29960,34,96)]
    score.prepare(params,[],report,artifact,check)
    if not Path("casa.wav").is_file():
        raise ValueError("Missing new score")
    return dict(planned=len(plan),coverage_shots=1)
