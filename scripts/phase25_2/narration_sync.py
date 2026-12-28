"""Measure the alignment of the approved QA voice sample against the actual, unchanged MP4."""
import argparse
import hashlib
import io
import json
from pathlib import Path

import av
import numpy as np


def mono(src):
    with av.open(io.BytesIO(src)) as f:
        resampler=av.AudioResampler(format="fltp",layout="mono",rate=48000)
        data=[x.to_ndarray().reshape(-1) for frame in f.decode(audio=0) for x in resampler.resample(frame)]
        data.extend(x.to_ndarray().reshape(-1) for x in resampler.resample(None))
    return np.concatenate(data).astype(float)


def compare(folder):
    receipt=json.loads((folder/"receipt.json").read_bytes())
    raw=(folder/"Edit.csproject").read_bytes()
    film=(folder/"Film.mp4").read_bytes()
    if (hashlib.sha256(raw).hexdigest()!=receipt["archive"]["sha256"] or
            not any(j["file"]=="Film.mp4" and j["sha256"]==hashlib.sha256(film).hexdigest()
                    for j in receipt["jobs"])):
        raise ValueError("Check the original browser downloads.")
    start=140+int.from_bytes(raw[136:140],"big")
    m=json.loads(raw[140:start])
    edit=m["project"]["composition"]["edit"]
    clip,=[c for c in edit["clips"] if c["track"]=="voice"]
    cap,=[c for c in edit["clips"] if c["track"]=="caption"]
    if (clip["at"],clip["duration"])!=(cap["at"],cap["duration"]) or clip["offset"]!=0:
        raise ValueError("This test expects one untrimmed narration and its matching caption.")
    index=clip["input_index"]
    pos=start+sum(item["size"] for item in m["files"][:index])
    voice=raw[pos:pos+m["files"][index]["size"]]
    if hashlib.sha256(voice).hexdigest()!=m["files"][index]["sha256"]:
        raise ValueError("Narration file integrity failure.")
    y,x=mono(voice),mono(film)
    fps=edit["fps"]
    at=round(clip["at"]*48000/fps)
    n=min(len(y),round(clip["duration"]*48000/fps))
    y=y[:n]
    # Search ±4096 samples around the intended onset. Use the project frame
    # clock as the tolerance and a normalized correlation at the best lag.
    x=np.pad(x,(4096,4096))[at:at+n+8192]
    size=1<<int(np.ceil(np.log2(len(x)+len(y))))
    r=np.fft.irfft(np.fft.rfft(x,size)*np.conj(np.fft.rfft(y,size)),size)[:8193]
    k=int(np.argmax(r))
    corr=float(np.corrcoef(y,x[k:k+n])[0,1])
    lag=1000*(k-4096)/48000
    if not (corr>.15 and abs(lag)<1000/fps):
        raise ValueError("Review missing or misaligned speech.")
    return dict(trial=folder.name,caption_starts_frame=cap["at"],narration_starts_frame=clip["at"],
                caption_and_voice_frames=clip["duration"],project_fps=fps,source_seconds=n/48000,
                measured_lag_ms=lag,normalized_correlation=corr)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders",nargs="+",type=Path)
    print(json.dumps([compare(folder) for folder in parser.parse_args().folders],indent=2))
