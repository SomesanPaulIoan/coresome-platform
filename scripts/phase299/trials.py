"""Private, bounded, independent Pro rentals on the signed Studio path."""
import argparse
from decimal import Decimal
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import tempfile

from scripts.phase29 import qualify as q
from scripts.phase297 import trials as base
from scripts.phase298.trials import Bridge, BRACKET, WALK

PREFIX="video299-"
SHAPES={"rig2":(4, Decimal("1.40")), "rig4":(5, Decimal("1.35"))}
TRANCHE=9900
TILE=dict(tile_x=44,tile_y=40,overlap=8,tile_t=12,overlap_t=3)


def reserve(rows, rig, count, limit):
    if rig not in SHAPES or count != SHAPES[rig][0] or type(limit) is not int or limit<=0:
        raise ValueError("Check approved shape or duration")
    seconds=0
    for row in rows:
        if not row["name"].startswith(PREFIX):
            continue
        node=row["name"].split("-")[1]
        if node not in SHAPES or row["gpu_count"]!=SHAPES[node][0]:
            raise ValueError("Reconcile unrecognized interval")
        if node!=rig:
            continue
        t=Decimal(str(row["billable_seconds"]))
        if not row["stopped_at"] or not t.is_finite() or t<0:
            raise ValueError("Reconcile open or invalid Ready time")
        seconds+=math.ceil(t)
    if seconds+limit+180>TRANCHE:
        raise ValueError("Next run exceeds the remaining host tranche")
    return seconds*count


def shot(name,prompt,source,seed,*,steps=20,frames=121,shift=5,guide=3.5,**kwargs):
    return dict(output=name+".mp4",prompt=prompt,source=source,seed=seed,steps=steps,
                target=[1920,1088,frames],tiles=TILE,shift=shift,sampling=["uni_pc","simple",guide],
                stream_decode=True,**kwargs)


class Trial(base.Trial):
    prefix=PREFIX

    def __init__(self,a):
        if a.rig not in SHAPES or a.count!=SHAPES[a.rig][0]:
            raise ValueError("Unsupported Pro shape")
        self.pins=dict([q.caps.WAN_CACHE])
        self.mode=a.mode
        self.files,self.params,self.batches={},{},[]
        self.add(base.HERE/"supervisor.py")
        self.add(q.HERE/"wan.py")
        assert hashlib.sha256(self.files["wan.py"]).hexdigest()==BRACKET
        self.probe=(base.HERE/"probe.py").read_text().replace("for x in values.values()) < 82","for x in values.values()) < 80")
        assert "for x in values.values()) < 80" in self.probe
        self.digest=hashlib.sha256(self.probe.encode()).hexdigest()
        if a.mode=="first":
            self.limit=1350 if a.count==4 else 1660
            self.ref(a,"entrance.png")
            self.ref(a,"Perfume-native.png")
            self.add(a.data/"phase298/rig1-stills/trio-0.png")
            assert hashlib.sha256(self.files["trio-0.png"]).hexdigest()=="88d4df3def1d2ac863eba47d3facdfa3d483b9ec9c7ad9ce3c0a56819b387cc8"
            jobs=[
                shot("terrace","The camera glides slowly forward at eye level along the terrace of this modern villa. The timber screens, roof line and glazing stay rigid and straight. A soft sea breeze stirs the palm leaves and their shadows on limestone. Warm sidelight, quiet late afternoon. One continuous architectural tracking shot.", "entrance.png",29910),
                shot("stride",WALK+" The camera keeps their feet and faces inside the wide frame, holding a constant distance. One continuous five second shot.", "trio-0.png",29911),
                shot("glass","One stationary square perfume bottle with its copper cap firmly closed, on the same stone plinth. The camera moves very slowly to the right. Sunlight reveals the thickness of the amber glass. A narrow bright reflection travels along its left bevel. Golden, precise macro cinematography, stable silhouette.", "Perfume-native.png",29912),
                shot("linen","An intimate close-up through a translucent white linen curtain billowing slowly beside the open doorway of a luxury beach house. The breeze draws the fabric aside to reveal an out of focus turquoise infinity pool. Sunlight shines through the fine weave, soft shadows on light oak. Locked camera, continuous shot, no people.",None,29913)]
            if a.count==5:
                jobs.append(shot("citrus","Extreme macro of a single citrus blossom, glistening white petals, amber stamens. A small drop of dew slides along one petal in golden sunlight. Warm defocused orange grove background. Slow real-time macro photography, fixed camera.",None,29914))
            self.batches=[jobs]
        elif a.mode=="long":
            from scripts.phase299.build import instrument
            self.limit=3380 if a.count==4 else 3970
            self.add(Path(__file__).with_name("window.py"))
            self.files["bounded.py"]=instrument(self.files["wan.py"])
            def long(name,prompt,image,seed,**kw):
                if image:
                    self.ref(a,image)
                return shot(name,prompt,image,seed,frames=241,worker="bounded.py",stream_weights=True,**kw)
            jobs=[
                long("headland",base.shots()[-1][-1],"Caribbean-native.png",29705,steps=16,guide=5.,shift=8),
                long("atrium","A single continuous moving shot through a restrained modern beach villa. From the dining table the camera slides slowly to the right past the end of a honey oak counter, revealing an infinity pool and the sea through the open sliding glass wall. Honed limestone floor, slender bronze mullions, soft afternoon side light, drifting linen curtains. Realistic architectural cinematography. The room remains empty.",None,29921),
                long("blue","One continuous blue-hour pool shot. Locked tripod framing of the villa and warm interior. Low ripples move across the surface of the blue pool, breaking up long golden reflections in the water. Subtle movement of palm fronds. Straight stationary lines of architecture. Very quiet luxury, natural light and soft shadows.","night.png",29922),
                long("portrait","A gentle intimate portrait. The same adult craftswoman in her indigo apron is trying to suppress a smile. She takes a breath, slowly looks down, then meets the camera with a faint smile. Side light picks up fine loose hairs. Eye level, natural skin texture, quiet unbroken observational take.","Portrait-native.png",29923),
            ]
            if a.count==5:
                jobs.append(long("prism","Slow elegant dolly toward the single amber perfume bottle. The bottle rests motionless on natural stone. The copper cap stays closed. An arc of sunlight refracted by a prism sweeps diagonally across the plinth. Long moving shadows and an amber glow, high end macro photography.","Perfume-native.png",29924))
            self.batches=[jobs]
        else:
            raise ValueError("Unknown study")

    def reserve(self,rows,rig,count,limit):
        return reserve(rows,rig,count,limit)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig",choices=SHAPES)
    p.add_argument("mode",choices=["first","long"])
    p.add_argument("output",type=Path)
    p.add_argument("--data",type=Path,default=Path("/mnt/data"))
    p.add_argument("--attended-internal-trial",action="store_true",required=True)
    a=p.parse_args()
    if not __debug__ or not a.output.name.startswith(a.rig+"-"):
        p.error("Use assertions and a new host-labelled directory")
    os.umask(0o077)
    a.count=SHAPES[a.rig][0]
    a.base4080=False
    campaign=Trial(a)
    campaign.script(["test"]*a.count)
    def cancel(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,cancel)
    signal.signal(signal.SIGINT,cancel)
    with (Path.home()/f".coresome-video29-{a.rig}.lock").open("a") as fence:
        fcntl.flock(fence,fcntl.LOCK_EX|fcntl.LOCK_NB)
        bridge=Bridge()
        try:
            code,view=bridge.request("GET","/api/v1/overview")
            assert code==200 and all(i["status"]=="TERMINATED" for i in view["instances"]
                                     if i["name"].startswith(PREFIX+a.rig+"-"))
            a.output.mkdir(mode=0o700)
            with tempfile.TemporaryDirectory() as work:
                q.run(a,bridge,Path(work),campaign)
        finally:
            bridge.close()


if __name__=="__main__":
    main()
