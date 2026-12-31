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


CUTS={"casa":casa}


if __name__=="__main__":
    for name in sys.argv[2:]:
        CUTS[name](Path(sys.argv[1]))
