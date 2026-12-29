"""Private checks on approved coastal shots. Exercise real weights, timestamps and edit boundaries."""
import argparse
import hashlib
import json
from pathlib import Path
import uuid

import av
import numpy as np
from ridge import inference, timeline, media


def main(args):
    record = json.loads((args.source/"receipt.json").read_text())
    assert record["production"] and record["signed"] and record["mode"]=="tide"
    receipts = {j["file"]:j["sha256"] for j in record["jobs"]}
    assets,clips = {},[]
    for i,number in enumerate((1,3,5,7,9)):
        name = f"scene-{number:02d}.mp4"
        assert hashlib.sha256((args.source/name).read_bytes()).hexdigest()==receipts[name]
        key = str(uuid.uuid4())
        assets[key] = dict(id=key,kind="video",state="completed",
                           output=dict(filename=name,width=832,height=468,fps=24,frames=49))
        clips.append(dict(id=str(uuid.uuid4()),track="video",at=i*12,duration=12,offset=8,asset=key))
    project = dict(id=str(uuid.uuid4()),version=1,canvas=dict(output_width=832,output_height=468),
                   timeline=dict(schema=1,fps=24,clips=clips,tracks={}))
    args.output.mkdir(mode=0o700)
    def render(mode, pins, edge, fps):
        settings = timeline.render_settings(project, assets.__getitem__, "Salt and Sun",
            dict(resolution=edge,fps=fps,quality="high",burn=True,preset="project"),enhanced=True)
        engine = inference.Engine({pin:args.weights for pin in pins},device="cpu",tile=320,check=lambda:None) if pins else None
        actual = timeline.composite(settings,args.source,args.source,lambda:None,engine=engine)
        result = media.encode_mp4([],args.output/(mode+".mp4"),(settings["output_width"],settings["output_height"]),
                        fps,lambda:None,composition=(settings["length"],actual),edit=dict(crf=19,max_mbps=26))
        if engine:
            result["metrics"] = engine.metrics
            if engine.motion:
                assert engine.metrics["intermediate_frames"] == 110
        with av.open(str(args.output/(mode+".mp4"))) as c:
            thumbs = np.stack([f.reformat(width=160,height=90,format="gray").to_ndarray().astype(float)
                               for f in c.decode(video=0)])
        jumps = np.abs(np.diff(thumbs,axis=0)).mean(axis=(1,2))
        cuts = np.arange(1,5)*fps//2-1
        assert set(jumps.argsort()[-4:]) == set(cuts)
        result.update(cuts=(cuts+1).tolist(),mean_noncut=float(np.delete(jumps,cuts).mean()))
        (args.output/(mode+".json")).write_text(json.dumps(result,indent=2))
    render("original",(),0,24)
    render("baseline",(),720,24)
    render("motion",(inference.RIFE,),0,60)
    render("spatial",(inference.SPAN,),720,24)
    render("combined",(inference.RIFE,inference.SPAN),720,60)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("source","weights","output"):
        parser.add_argument(name,type=Path)
    if not __debug__:
        parser.error("Verification needs assertions")
    main(parser.parse_args())
