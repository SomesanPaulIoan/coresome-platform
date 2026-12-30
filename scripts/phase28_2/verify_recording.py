"""Cross-check the visible 20-image navigation recording against its 20 source files.

The lossless comparisons use canvas data in the browser suite. For the lossy VP8
recording, compare low-frequency RGB data within the known canvas rectangle.
"""
import json
from pathlib import Path
import sys

import av
from PIL import Image, ImageChops, ImageStat

from scripts.phase28_2.verify_media import digest


def signature(image):
    return image.convert("RGB").resize((24,24),Image.Resampling.BOX)


def inspect_video(video,expected,manifest):
    bounds=(259,133,895,769)
    matches=[[] for _ in expected]
    with av.open(str(video)) as c:
        assert not c.streams.audio
        c.seek(max(0,c.duration-55_000_000))
        for i,frame in enumerate(c.decode(video=0)):
            if i%4:
                continue
            assert (frame.width,frame.height)==(1440,950)
            current=signature(frame.to_image().crop(bounds))
            ranked=sorted((sum(ImageStat.Stat(ImageChops.difference(current,s)).mean)/3,k)
                          for k,s in enumerate(expected))
            (error,k),(other,_)=ranked[:2]
            if error<8 and other>error*2:
                matches[k].append((round(frame.time,3),round(error,3)))
    evidence=[]
    cursor=-1
    for item,hits in zip(manifest,matches,strict=True):
        sequence=[h for h in hits if h[0]>cursor]
        assert len(sequence)>=2, (item["src"],sequence)
        at,error=min(sequence,key=lambda v:v[1])
        evidence.append(dict(source=item["src"],time_seconds=at,mean_abs_rgb_24px=error,
                             matching_samples=len(sequence)))
        cursor=at
    return dict(video_sha256=digest(video),canvas_bounds=bounds,sample_step_frames=4,
                method="24px RGB, mean error under 8 and next closest over twice the error",
                in_order=evidence)


def excerpt(video,clip,start):
    """Keep the original frame order, timings and aspect ratio in a Mac-friendly excerpt."""
    assert not clip.exists()
    with av.open(str(video)) as c, av.open(str(clip),"w",options={"movflags":"+faststart"}) as output:
        stream=c.streams.video[0]
        assert stream.average_rate==25
        target=output.add_stream("libx264",rate=stream.average_rate)
        target.width=stream.width
        target.height=stream.height
        target.pix_fmt="yuv420p"
        target.thread_count=2
        target.options={"crf":"17","preset":"veryfast"}
        c.seek(int(start*1e6))
        origin=None
        for frame in c.decode(video=0):
            if frame.time<start:
                continue
            if origin is None:
                origin=frame.pts
            frame.pts-=origin
            frame.pict_type=0
            for packet in target.encode(frame):
                output.mux(packet)
        for packet in target.encode():
            output.mux(packet)


def verify(work,clip=None):
    folder=work/"retouch"
    manifest=json.loads((folder/"receipt.json").read_bytes())["portfolio"]
    sources={digest(f):f for f in [*(work/"fixtures").glob("*.png"),
                                   work/"tour2/villa-0.png",work/"tour2/night.png"]}
    assert len({item["src"] for item in manifest})==len(manifest)==20
    expected=[]
    for item in manifest:
        assert item["canvas"]==item["expected"]
        with Image.open(sources[item["src"]]) as photo:
            assert photo.size==(1024,1024)
            expected.append(signature(photo))
    video=folder/"workspace-0.webm"
    # This capture has a fixed 1440 x 950 CSS viewport at device scale 1.
    # The 1024-square plane is drawn at fit, between the sidebar and inspector.
    proof=inspect_video(video,expected,manifest)
    if clip:
        excerpt(video,clip,proof["in_order"][0]["time_seconds"]-1.6)
        proof["excerpt"]=inspect_video(clip,expected,manifest)
    return proof


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    print(json.dumps(verify(*map(Path,sys.argv[1:])),indent=2))
