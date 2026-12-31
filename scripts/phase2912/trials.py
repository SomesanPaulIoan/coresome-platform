"""Attended, signed, private studio canaries. No changes to host or product settings."""
import argparse
import fcntl
import hashlib
import math
import os
from pathlib import Path
import signal
import tempfile

from scripts.phase29 import qualify as q
from scripts.phase297 import trials as base
from scripts.phase298.trials import Bridge, BRACKET

PREFIX = "video2912-"
SHAPES = {"rig1": (1,), "rig2": (1, 4), "rig3": (1,), "rig4": (1, 5)}
HERE = Path(__file__).resolve().parent
CAST = ("Exactly three adult women in their thirties, walking barefoot toward camera along the "
        "water's edge. Left, a brunette with wavy dark brown hair wearing an emerald green silk "
        "sundress. Centre, a blonde with pale golden hair in a white linen sundress. Right, a "
        "copper redhead in a deep burgundy sundress. Three distinct faces, different heights, "
        "loose hair and skirts lifted by sea breeze. Full length, visible feet and clear space "
        "around each person. Empty tropical coastline, distant palm grove on left, turquoise sea "
        "on right, low sunlight, pale wet sand. Natural light editorial fashion photograph.")
CAR = ("A single unbranded deep metallic forest green vintage European two-door fastback coupe, "
       "two round headlights, polished chrome bumpers, silver five spoke wheels, black leather. "
       "Empty winding asphalt road above the Atlantic on Madeira, low golden sunrise, cinematic "
       "automotive photography, restrained colours, realistic optics. ")
HOUSE = ("One modernist low two storey ivory limestone villa on a rocky Greek headland, a copper "
         "circular staircase on the left end, a long overhanging flat roof, one tall cypress on the "
         "right and an aquamarine rectangular pool running parallel to the glass living room, "
         "warm oak shutters. Empty. Architectural photography. ")
GLASS = ("One unmarked squat rectangular smoky azure perfume bottle, heavy luminous glass base, "
         "short ribbed cylindrical brushed silver cap, resting on a dark wet basalt plinth against "
         "a deep blue studio background. A thin slash of white light. High end product photography. ")


def references():
    refs = [(f"cast{i}", CAST + " Eye level wide shot.", 30100+i) for i in range(5)]
    for prefix, subject, views, seed in (
        ("car", CAR, ["Low front three-quarter tracking view.", "Side profile.", "Low rear three-quarter view.",
                      "Tight low angle of front light and wheel.", "Distant aerial following the hairpin bend."], 30110),
        ("house", HOUSE, ["Front entrance at noon.", "Looking along the narrow side through leaves.",
                          "Rear pool elevation.", "High oblique drone photograph.", "Eye level over pool water.",
                          "Interior looking out past oak shelving toward the sea.", "Blue hour, warm interior lights."], 30120),
        ("glass", GLASS, ["Front product portrait.", "Three quarter view.", "Extreme macro of the glass corner."], 30130)):
        refs.extend((prefix+str(i), subject+view, seed+i) for i,view in enumerate(views))
    return refs


def reserve(rows, rig, count, limit):
    if count not in SHAPES[rig] or type(limit) is not int or limit <= 0:
        raise ValueError("Invalid placement or time")
    seconds = boards = 0
    for row in rows:
        if not row["name"].startswith(PREFIX+rig+"-"):
            continue
        t = float(row["billable_seconds"])
        if not row["stopped_at"] or not math.isfinite(t) or t < 0 or row["gpu_count"] not in SHAPES[rig]:
            raise ValueError("Reconcile open or unexpected usage")
        seconds += math.ceil(t)
        boards += math.ceil(t)*row["gpu_count"]
    if seconds + limit + 180 > 12000:
        raise ValueError("Insufficient time including release reserve")
    return boards


class Trial(base.Trial):
    prefix = PREFIX
    reserve = staticmethod(reserve)

    def __init__(self, a):
        self.pins = dict([q.caps.WAN_CACHE])
        self.files, self.batches, self.params = {}, [], {}
        self.mode = a.mode
        self.add(base.HERE/"supervisor.py")
        self.add(q.HERE/"wan.py")
        assert hashlib.sha256(self.files["wan.py"]).hexdigest() == BRACKET
        self.probe = (base.HERE/"probe.py").read_text().replace("for x in values.values()) < 82",
                                                               "for x in values.values()) < 80")
        assert "for x in values.values()) < 80" in self.probe
        if a.mode == "stills":
            from coresome import image_studio as studio
            assert a.count == 1
            self.limit = 460
            self.scope = "comfyui-image-" + studio.FLUX
            self.pins = dict([studio.PINS[studio.FLUX]])
            for path in (base.ROOT/"coresome").glob("creator_*.py"):
                self.add(path)
            for name in ("application_server.py", "image_studio.py"):
                self.add(base.ROOT/"coresome"/name)
            self.add(base.ROOT/"scripts/phase298/reference.py", "setup_case.py")
            self.params["references"] = references()
        else:
            from scripts.phase2912.programme import plan
            plan(self, a)
        self.digest = hashlib.sha256(self.probe.encode()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig", choices=SHAPES)
    p.add_argument("count", type=int)
    p.add_argument("mode")
    p.add_argument("output", type=Path)
    p.add_argument("--attended-internal-trial", required=True, action="store_true")
    p.add_argument("--base4080", action="store_true")
    a = p.parse_args()
    if not __debug__ or a.count not in SHAPES[a.rig] or not a.output.name.startswith(a.rig+"-"):
        p.error("Use an approved shape, enabled assertions and a new host-labelled path")
    a.data = a.output.parent
    os.umask(0o077)
    campaign = Trial(a)
    campaign.script(["test"] * a.count)

    def interrupt(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGINT, interrupt)
    with (Path.home()/f".coresome-video29-{a.rig}.lock").open("a") as fence:
        fcntl.flock(fence, fcntl.LOCK_EX | fcntl.LOCK_NB)
        bridge = Bridge()
        try:
            code, view = bridge.request("GET", "/api/v1/overview")
            assert code == 200 and all(i["status"] == "TERMINATED" for i in view["instances"]
                                       if i["name"].startswith(PREFIX+a.rig+"-"))
            a.output.mkdir(mode=0o700)
            with tempfile.TemporaryDirectory() as work:
                from scripts.phase2912.isolation import witness
                q.run(a, bridge, Path(work), campaign, coexistence=witness if a.mode=="coexist" else None)
        finally:
            bridge.close()


if __name__ == "__main__":
    main()
