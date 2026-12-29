"""One-second native-cadence calibration patterns through the real RIFE renderer and MP4 encoder."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import tempfile
import uuid

import av
import numpy as np
from PIL import Image, ImageDraw
from ridge import inference, media, timeline


def calibration(rate):
    for frame in range(rate):
        picture = Image.new("RGB",(192,128),"#172132")
        draw = ImageDraw.Draw(picture)
        x = round(24 + frame*125/rate)
        draw.ellipse((x-14,50,x+14,78),fill="#fafafa")
        yield av.VideoFrame.from_image(picture).reformat(format="yuv420p")


def exercise(weights, work):
    engine = inference.Engine({inference.RIFE:weights},device="cpu",tile=320,check=lambda:None)
    results = {}
    for rate,target in ((16,30),(16,60),(24,60),(25,60),(24,25),(30,50)):
        name = f"source-{rate}.mp4"
        item = media.encode_mp4([],work/name,(192,128),rate,lambda:None,
                                composition=(rate,calibration(rate)))
        uid = str(uuid.uuid4())
        source = dict(id=uid,kind="import",state="completed",output=dict(item,filename=name))
        document = dict(schema=1,fps=rate,tracks={},clips=[
            dict(track="video",at=0,duration=rate,id=str(uuid.uuid4()),asset=uid)])
        project = dict(id=str(uuid.uuid4()),version=1,timeline=document,canvas=dict(output_width=192,output_height=128))
        settings = timeline.render_settings(project,lambda _:source,"Test",dict(preset="project",
            resolution=0,fps=target,quality="high",burn=True),enhanced=True)
        frames = timeline.composite(settings,work,work,lambda:None,engine=engine)
        key = f"{rate}-{target}"
        path = work/(key+".mp4")
        before = engine.metrics["intermediate_frames"]
        result = media.encode_mp4([],path,(192,128),target,lambda:None,composition=(settings["length"],frames))
        assert result["frames"]==target and result["duration_seconds"]==1
        generated = engine.metrics["intermediate_frames"]-before
        assert generated == sum(bool(i*rate%target) and i*rate//target<rate-1 for i in range(target))
        centers = []
        with av.open(str(path)) as c:
            for index, frame in enumerate(c.decode(video=0)):
                assert frame.pts*frame.time_base == Fraction(index,target)
                ys,xs = np.nonzero(frame.to_ndarray(format="gray")>150)
                assert len(xs) > 400
                centers.append(float(xs.mean()))
        assert len(centers) == target and min(np.diff(centers)) > -.5
        errors = [abs(c-24-125*min(n/target,(rate-1)/rate)) for n,c in enumerate(centers)]
        assert max(errors)<2
        results[key]=dict(decoded=len(centers),seconds=1,intermediates=generated,
                          max_error_px=round(max(errors),3))
    return results


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights",type=Path)
    if not __debug__:
        parser.error("Verification needs assertions")
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps(exercise(parser.parse_args().weights,Path(work)),indent=2))
