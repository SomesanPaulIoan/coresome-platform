"""Private editorial decisions made after viewing the original studio renders."""
from pathlib import Path
import sys
from scripts.phase299.spot import render


def casa(root,*,revised=True):
    # The first cue is the sound of the shore. Enter on the music and
    # centre the four following changes at nearby attacks of the score.
    # The first edit crosses a disappearing hull. Keep it as a control.
    # In the revision leave the aerial before the hull loses its shape.
    approach=[("rig2-long/headland",45,84),("rig2-first/terrace",4,98),
              ("rig1-coverage/waterline",19,78,8)]
    if revised:
        approach=[("rig2-long/headland",2,60),("rig2-first/terrace",1,115),
                  ("rig1-coverage/waterline",14,85,8)]
    render(root,"casa",approach+[
        ("rig4-first/linen",9,99),
        ("rig2-long/atrium",31,112,12),
        ("rig4-extend/foam",3,113,16),
        ("rig4-long/blue",18,188,16)],
        target=root/("casa-r2.mp4" if revised else "casa.mp4"),
        intro=84,ambience=.085,moves={
            0:("in",8,"linear"),3:("right",6,"smooth"),4:("in",6,"decelerate"),
            6:("out",9,"smooth")})


def mare(root):
    # A short island reveal, then both five-second walking windows on one clock.
    # Eight presentation positions were interpolated to smooth the actual join.
    render(root,"mare",[
        ("rig2-long/headland",5,26),
        ("Motion/pace-4090",0,238),
        ("rig4-extend/foam",23,96)],
        ambience=.065,moves={0:("in",4,"linear"),2:("right",7,"smooth")})


def verre(root):
    # Stay on the copper cap and shoulder as the bottle starts to turn.
    # Leave before the lower body narrows. End on the independently tracked print.
    render(root,"verre",[
        ("rig2-session/amberlight",0,49),
        ("rig4-first/citrus",0,45),
        ("rig2-session/orbit",5,64),
        ("rig2-session/amberlight",87,88,6),
        ("Tracked/rig2-ink",0,120)],
        ambience=0,moves={0:("right",17,"smooth"),1:("in",8,"linear"),
                           3:("out",18,"decelerate")},crops={2:(150,50,75)})


CUTS={"casa":casa,"mare":mare,"verre":verre}


if __name__=="__main__":
    for name in sys.argv[2:]:
        CUTS[name](Path(sys.argv[1]))
