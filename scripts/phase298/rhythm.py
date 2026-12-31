"""Measure stem attack regularity and cut proximity. Never infer a rights grant from sound analysis."""
import argparse
import json
from pathlib import Path

import av
import numpy as np

from scripts.phase298.production import digest


def mono(path):
    with av.open(str(path)) as clip:
        stream = clip.streams.audio[0]
        assert stream.rate==48000
        converter=av.AudioResampler(format="fltp", layout="mono",rate=12000)
        data = np.concatenate([out.to_ndarray()[0] for frame in clip.decode(audio=0)
                               for out in converter.resample(frame)])
    return data


def verify_mix(path, stem, delay, duration, *, at=0):
    a,b=mono(path),mono(stem)
    if not duration*12000-64 <= len(a) < duration*12000+512:
        raise ValueError("Check AAC duration")
    if not 0 <= at <= duration-5:
        raise ValueError("Check placement")
    a=a[round(at*12000):]
    duration=int(duration-at)
    offset=round(delay*12000)
    def correlation(x,y):
        return float(np.dot(x,y)/(np.linalg.norm(x)*np.linalg.norm(y)+1e-8))
    checks=[]
    quiet=[]
    # A quiet score under an audible effect cannot be aligned by cross-correlation.
    # Retain this finding, then separately measure the last full audible second.
    last=duration-3
    while last>duration//2 and np.sqrt(np.mean(b[offset+last*12000:offset+(last+1)*12000]**2)) < .02:
        quiet.append(last)
        last -= 1
    for second in (1,duration//2,last):
        start=second*12000
        x=a[start:start+12000]
        values=[correlation(x,b[start+offset+i:start+offset+i+12000]) for i in range(-60,61)]
        shift=int(np.argmax(values))-60
        checks.append(dict(second=at+second,offset_ms=round(shift/12,3),correlation=round(max(values),4)))
        assert abs(shift)<=12 and max(values)>.8,checks
    return dict(trim_ms=round(delay*1000),file=path.name,sha256=digest(path),checks=checks,
                unmeasurable_quiet_stem_seconds=quiet)


def measure(path, seconds, requested, cuts):
    data=mono(path)
    assert np.isfinite(data).all() and len(data)>=seconds*12000-64
    window = np.hanning(512)
    # Positive spectral flux at a 5 ms hop, pooled across bass, middle and treble.
    bands=[]
    frames = np.lib.stride_tricks.sliding_window_view(data,512)[::60]
    spectra = np.log1p(10*abs(np.fft.rfft(frames*window)))
    flux = np.maximum(0,np.diff(spectra,axis=0))
    for start,stop in ((1,9),(9,45),(45,200)):
        band=flux[:,start:stop].mean(axis=1)
        bands.append(band/max(1e-6,float(np.percentile(band,95))))
    onset = np.mean(bands,axis=0)
    local = np.convolve(onset,np.ones(41)/41,mode="same")
    envelope = np.maximum(onset-local,0.)
    envelope = np.convolve(envelope,np.hanning(11),mode="same")
    period = 12000/requested
    times = (np.arange(len(envelope)) + 1)/200+256/12000
    active = times<seconds
    strength = envelope[active]
    corr = np.correlate(strength-strength.mean(),strength-strength.mean(),"full")[len(strength)-1:]
    corr /= max(corr[0],1e-6)
    best = 75+np.argmax(corr[75:172])
    scores = []
    for offset in range(round(period)):
        beats = offset/200+np.arange(int(seconds*requested/60))*60/requested
        scores.append(float(np.interp(beats,times,envelope).mean()))
    def alignment(c):
        return float(np.mean([envelope[abs(times-t)<.04].max() for t in c]))
    phase = int(np.argmax(scores))/200
    def nearby(beat):
        frame=round(beat*24)
        grid=np.arange(frame-3,frame+4)
        support=np.interp(grid/24,times,envelope)
        return int(grid[np.argmax(support-.10*abs(grid-frame))])
    proposed = [nearby(k) for k in cuts]
    # The musical pulse may differ from the prompt. Never retime a score based solely on a peak.
    return dict(stem=path.name,sha256=digest(path),duration=seconds,requested_bpm=requested,
                pulse_candidate_bpm=round(12000/int(best),2),correlation_at_peak=round(float(corr[best]),3),
                requested_correlation=round(float(corr[round(period)]),3),attack_phase_seconds=phase,
                cuts_seconds=cuts,cut_strength=round(alignment(cuts),3),nearby_frames=proposed,
                nearby_strength=round(alignment([c/24 for c in proposed]),3),
                shifted_strength=round(alignment([c+phase for c in cuts]),3))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--check-deliveries",action="store_true")
    args=p.parse_args()
    root=args.root
    stems={}
    for folder,name,duration,cuts in (("coverage","azul",30,[5,6.875,10.625,13.125,16.875,20.625,25]),
        ("coverage","neroli",15,[1.25,3.125,5.625,7.5,10.625]),("campaign","tide",15,[5,10]),
        ("studio","film",30,[5,10,15,20,25])):
        path=root/("rig1-"+folder)/(name+".wav")
        receipt=json.loads((path.parent/"trial.json").read_bytes())
        assert digest(path)==receipt["artifacts"][path.name]
        record=stems[name]=measure(path,duration,receipt["scores"][name]["bpm"],cuts)
        if args.check_deliveries:
            title={"tide":"soleil-15","film":"azure"}.get(name,name)
            record["mix"]=verify_mix(root/(title+".mp4"),path,.4 if name=="azul" else 0,duration)
        print(name,record["pulse_candidate_bpm"],record["correlation_at_peak"],record["requested_correlation"],
              record["attack_phase_seconds"],record["cut_strength"],record["shifted_strength"])
    (root/"rhythm.json").write_text(json.dumps(stems,indent=2)+"\n")
