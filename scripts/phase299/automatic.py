"""One private Director assembly from a brief, a fixed project inventory and a new rental receipt."""
from itertools import permutations
import json
from pathlib import Path
import re
import sys

import av
import numpy as np

from scripts.phase298.rhythm import measure,mono
from scripts.phase299.director import BRIEF,arrange
from scripts.phase299.master import verified
from scripts.phase299.spot import render


# These tags are supplied by the production library. They are deliberately
# independent of the model's words, and never confer access to other files.
INVENTORY={
    "headland":("long","aerial island sea coast tropical high water opening"),
    "terrace":("first","white wooden villa approach entrance facade day palm daylight exterior"),
    "pool":("extend","approach building outside daylight terrace pool villa architecture"),
    "waterline":("coverage","swimming water ripples turquoise pool close surface glide"),
    "linen":("first","interior airy curtain curtains detail linen fabric window light"),
    "atrium":("long","interior room warm window home inside sunlight architecture"),
    "blue":("long","blue dusk twilight evening light lights illuminated villa night sunset facade"),
}
LENGTHS=(96,96,108,96,144,180)
OVERLAPS=(0,0,8,0,12,16)


def order(brief,scenes,*,respect_sequence=False):
    # The seven categories belong to this project only. Plan six different
    # subjects using request order, planner language and available duration.
    if sum(LENGTHS)!=720 or len(scenes)!=3:
        raise ValueError("Check duration and plan")
    words=lambda s:re.findall("[a-z]+",s.lower())
    requests=words(brief.partition("Music:")[0])
    plan=[set(words(" ".join(scene.values()))) for scene in scenes]
    options={}
    for i,span in enumerate(LENGTHS):
        for name,(kind,labels) in INVENTORY.items():
            terms=set(words(labels))
            places=[j for j,t in enumerate(requests) if t in terms]
            # The time direction comes from the order of the brief. Shared
            # context such as "villa" occurs in several different scenes.
            focus=[j for j in places if requests[j] not in {"villa","water","light","architecture","facade"}]
            pos=float(np.mean(focus or places))/len(requests) if places else .5
            affinity=len(terms&plan[i//2])/max(1,len(terms))
            options[i,name]=round(affinity-1.6*abs(pos-(i+.5)/6),5)
    def legal(seq):
        if respect_sequence:
            ordered=[("wooden","terrace"),("swimming","waterline"),("curtains","linen")]
            required=[label for token,label in sorted(ordered,key=lambda pair:requests.index(pair[0]))]
            if [n for n in seq if n in required]!=required:
                return False
        # Follow the ordered visual instructions in this brief. Do not spend
        # two slots on competing approaches and miss the requested curtain.
        return (seq[0]=="headland" and seq[-1]=="blue" and
                "waterline" in seq and "linen" in seq and seq.index("waterline")<seq.index("linen") and
                all(frames<=120 or INVENTORY[n][0]=="long" for n,frames in zip(seq,LENGTHS)))
    def score(seq):
        return sum(options[i,n] for i,n in enumerate(seq))
    best=max((seq for seq in permutations(INVENTORY,6) if legal(seq)),key=score)
    return list(best),[options[i,n] for i,n in enumerate(best)]


def find_window(root,name,length,*,until=None):
    source,_,(a,b)=verified(root,name)
    with av.open(str(source)) as movie:
        movie.streams.video[0].codec_context.thread_count=2
        y=np.stack([f.reformat(width=320,height=180,format="gray").to_ndarray() for f in movie.decode(video=0)]).astype(np.float32)
    if a or len(y)<b or b<length:
        raise ValueError("Check untrimmed coverage")
    if until is not None:
        b=min(b,until)
        if b<length:
            raise ValueError("No complete stable window")
    result=[]
    for start in range(0,b-length+1,3):
        frames=y[start:start+length]
        delta=np.diff(frames,axis=0)
        activity=abs(delta).mean(axis=(1,2))
        flash=np.maximum(0,-delta[1:]*delta[:-1]).mean(axis=(1,2))
        peak=float(np.max(activity))
        avg=float(np.median(activity))
        flicker=float(np.sqrt(np.percentile(flash,90)))
        bad=int((activity<.05).sum())
        warnings=[]
        if avg<.5:
            warnings.append("Weak movement")
        if peak>=30:
            warnings.append("Possible cut")
        if bad>3:
            warnings.append("Repeated pictures")
        if flicker>10:
            warnings.append("Unstable edges")
        cost=len(warnings)*5+min(5,peak/max(.2,avg))+.5*flicker-.2*min(3,avg)
        result.append(dict(take=name,start=start,length=length,median_change=round(avg,3),peak=round(peak,3),
                           reversal=round(flicker,3),warnings=warnings,cost=round(cost,4)))
    winner=min(result,key=lambda r:r["cost"])
    return dict(winner,windows=len(result))


def edit(root,*,revision=False):
    directory=root/"rig1-coverage"
    report=json.loads((directory/"trial.json").read_bytes())
    if (report["brief"]!=BRIEF or report["coverage"]!=arrange(BRIEF,report["plan"])
            or report["planning_attempts"] not in (1,2) or report.get("fault")):
        raise ValueError("Check planning receipt")
    categories,affinity=order(BRIEF,report["plan"],respect_sequence=revision)
    music=directory/"casa.wav"
    samples=mono(music)
    amplitudes=np.max(abs(samples[:len(samples)//500*500].reshape(-1,500)),axis=1)
    audible=np.flatnonzero(amplitudes>max(.001,.01*amplitudes.max()))
    if len(audible)<120:
        raise ValueError("Check score")
    intro=max(0,min(144,720-int(audible[-1])-5))
    lengths=list(LENGTHS)
    stable={}
    if revision:
        from scripts.phase299.persistence import observations,primary
        for host in ("rig2","rig4"):
            take=host+"-long/headland"
            anchor=primary(observations(verified(root,take)[0]))
            if len(anchor)<48:
                raise ValueError("Review aerial manually")
            stable[take]=dict(visible=len(anchor),first=anchor[0],last=anchor[-1],safe=len(anchor)-12)
        # Leave room for placement on a nearby musical attack and a
        # half-second buffer before an unstable highlight. Carry the time
        # saved into the interior and final shot, preserving the total.
        shorten=max(0,lengths[0]+3-min(r["safe"] for r in stable.values()))
        lengths[0]-=shorten
        lengths[-2]+=shorten//2
        lengths[-1]+=shorten-shorten//2
    beats=measure(music,30,96,[(t-intro)/24 for t in np.cumsum(lengths)[:-1] if t>intro])
    bounds=[0]
    nearby=iter(beats["nearby_frames"])
    for boundary in np.cumsum(lengths)[:-1]:
        t=int(boundary)
        bounds.append(next(nearby)+intro if t>intro else t)
    bounds.append(720)
    decisions=[]
    cuts=[]
    for i,subject in enumerate(categories):
        kind=INVENTORY[subject][0]
        halves=[o//2 for o in OVERLAPS]+[0]
        length=bounds[i+1]-bounds[i]+halves[i]+halves[i+1]
        hosts=["rig1"] if kind=="coverage" else ["rig2","rig4"]
        choices=[]
        for host in hosts:
            take=f"{host}-{kind}/{subject}"
            options={"until":stable[take]["safe"]} if take in stable else {}
            choices.append(find_window(root,take,length,**options))
        winner=min(choices,key=lambda item:item["cost"])
        decisions.append(dict(beat=1+i//2,subject=subject,affinity=affinity[i],candidates=choices,selected=winner))
        cuts.append((winner["take"],winner["start"],length,OVERLAPS[i]))
    if sum(c[2]-c[3] for c in cuts)!=720:
        raise ValueError("Unexpected duration")
    decision=dict(brief=BRIEF,plan=report["plan"],planning_attempts=report["planning_attempts"],
        coverage=report["coverage"],music_start= intro,edits=decisions,extra_renders=0,
        method="Private library tags, request order, local three-beat plan, signal-based window selection and onset alignment")
    moves={}
    if revision:
        decision.update(ordered_subjects=True,highlight_tracking=stable,revision=2)
        # Restrained motion for static, already generated scenes. Record
        # every crop in the edit so this cannot be confused with parallax.
        for i,d in enumerate(decisions):
            if "Weak movement" in d["selected"]["warnings"]:
                moves[i]=("out" if d["subject"]=="blue" else "in",6,"smooth")
    render(root,"automatic",cuts,ambience=.07,intro=intro,decision=decision,moves=moves,
           target=root/("automatic-r2.mp4" if revision else "automatic.mp4"))


if __name__=="__main__":
    edit(Path(sys.argv[1]),revision="--revision" in sys.argv[2:])
