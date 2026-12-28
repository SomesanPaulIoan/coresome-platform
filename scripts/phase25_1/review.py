"""Decode every frame and every audio sample. Human review of saved previews is a separate check."""
import argparse
import hashlib
import json
from pathlib import Path
import wave

import av
import numpy as np


def media(folder):
    source=folder/"run.json" if (folder/"run.json").is_file() else folder/"journal-report.json"
    run=json.loads(source.read_bytes())["workload"]
    checks={}
    for path in sorted(folder.iterdir()):
        if path.suffix not in (".mp4",".wav"):
            continue
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        if not any(digest==row.get("sha256") for row in run["runs"]):
            raise ValueError("Artifact missing from qualification receipt.")
        if path.suffix==".wav":
            with wave.open(str(path)) as stream:
                assert stream.getframerate()==48000 and stream.getnchannels()==2 and stream.getsampwidth()==2
                buf=np.frombuffer(stream.readframes(stream.getnframes()),dtype="<i2").astype(np.float32)/32768
                peak=float(np.max(np.abs(buf)))
                rms=float(np.sqrt(np.mean(buf**2)))
                assert .001<rms<.6 and peak<1.
                checks[path.name]=dict(seconds=stream.getnframes()/48000,peak=peak,rms=rms,
                                      distinct_channels=bool((buf[::2]!=buf[1::2]).any()))
            continue
        with av.open(str(path)) as container:
            video=container.streams.video[0]
            prev=None
            motion=[]
            for n,frame in enumerate(container.decode(video=0)):
                assert frame.pts*frame.time_base*video.average_rate==n
                luma=frame.to_ndarray(format="gray").astype(np.float32)
                if prev is not None:
                    motion.append(float(np.abs(luma-prev).mean()))
                if n in (0,24,48):
                    frame.to_image().save(folder/(path.stem+"-"+str(n)+".jpg"),quality=89)
                prev=luma
            assert len(motion)==48 and min(motion)>0
            checks[path.name]=dict(frames=n+1,fps=float(video.average_rate),width=video.width,height=video.height,
                                   mean_change=float(np.mean(motion)),min_change=min(motion),max_change=max(motion))
    return checks


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    folder=parser.parse_args().folder
    print(json.dumps(media(folder),indent=2))
