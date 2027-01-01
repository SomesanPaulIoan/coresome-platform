"""Preserve real time across 24 fps native and 30 fps presentation, using an extra decoded neighbor."""
from fractions import Fraction
from pathlib import Path
import time

import av
import cv2
import numpy as np
from PIL import Image


def ticks(seconds):
    if type(seconds) is not int or seconds not in (3,15):
        raise ValueError("Require one qualified test duration")
    for tick in range(30*seconds):
        i,r=divmod(tick*4,5)
        yield tick,i,r


def midpoint(engine,a,b,numerator):
    if not 0<numerator<5 or a.shape!=b.shape or a.dtype!=np.uint8 or b.dtype!=np.uint8:
        raise ValueError("Unexpected interpolation input")
    left,right=Image.fromarray(a),Image.fromarray(b)
    ab=np.asarray(engine.render(left,right,numerator/5))
    ba=np.asarray(engine.render(right,left,(5-numerator)/5))
    result=cv2.addWeighted(ab,.5,ba,.5,0)
    if np.array_equal(a,result) or np.array_equal(b,result):
        raise ValueError("Predicted frame repeated an input")
    return result


def present(source,dest,engine,seconds):
    cv2.setNumThreads(1)
    if Path(dest).exists():
        raise FileExistsError(dest)
    before=engine.metrics["intermediate_frames"]
    started=time.monotonic()
    with av.open(str(source)) as clip,av.open(str(dest),"w",options={"movflags":"+faststart"}) as result:
        track,=clip.streams.video
        if ((track.width,track.height)!=(1920,1080) or track.average_rate!=24
                or track.frames!=24*seconds+1 or track.duration*track.time_base*24!=track.frames):
            raise ValueError("Missing or mistimed native support sample")
        track.codec_context.thread_count=2
        frames=clip.decode(video=0)
        def take(n):
            pic=next(frames)
            if pic.pts*pic.time_base*24!=n:
                raise ValueError("Changed source time")
            return pic,pic.to_ndarray(format="rgb24")
        v=result.add_stream("libx264",rate=30)
        v.width,v.height,v.pix_fmt=1920,1080,"yuv420p"
        v.options={"crf":"9","preset":"slow","threads":"2"}
        pos=0
        (native,a),(following,b)=take(0),take(1)
        for tick,index,remainder in ticks(seconds):
            if index>pos:
                pos+=1
                native,a=following,b
                following,b=take(pos+1)
            if index!=pos or np.array_equal(a,b):
                raise ValueError("Bad temporal support")
            # Preserve the decoded YUV samples at coincident timestamps.
            pic=av.VideoFrame.from_ndarray(midpoint(engine,a,b,remainder),format="rgb24") if remainder else native
            pic.pts=tick
            pic.time_base=Fraction(1,30)
            pic.pict_type=0
            result.mux(v.encode(pic))
            if tick%60==59:
                print(Path(dest).name,tick+1,"frames",round(time.monotonic()-started,1),flush=True)
        result.mux(v.encode())
    if engine.metrics["intermediate_frames"]-before!=48*seconds:
        raise ValueError("Incomplete bidirectional interpolation")
    return dict(seconds=time.monotonic()-started,native_fps=24,display_fps=30,original_times=6*seconds,
                synthesized_times=24*seconds,guard_index=24*seconds,spatial_scale=1,
                note="Each display time t uses the exact native position 24t. RIFE evaluated in both directions. "
                     "Every fifth display picture coincides with a native time. No slow motion or duplication.")
