"""Decode the delivered MP4, read each burned-in frame number and measure AAC pitch and cue alignment."""
from fractions import Fraction
import json
from pathlib import Path
import sys
import uuid
import wave

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from coresome import creator_media as media, creator_timeline as timeline


def uid():
    return str(uuid.uuid4())


def fixture(folder):
    folder.mkdir(exist_ok=True, parents=True)
    (folder/"input").mkdir(exist_ok=True)
    # A test oscillator and a short synchronized level change. No music.
    t = np.arange(480000)/48000
    level = np.where((t >= 5) & (t < 5.25), .65, .10)
    pcm = np.sin(2*np.pi*440*t)*level
    with wave.open(str(folder/"input"/"marker.wav"), "wb") as target:
        target.setparams((1, 2, 48000, 0, "NONE", "NONE"))
        target.writeframes((pcm*32767).astype("<i2").tobytes())

    def frames():
        for i in range(240):
            pic = Image.new("RGB", (320, 180), "#105448" if i == 239 else "#111b2c")
            d = ImageDraw.Draw(pic)
            d.text((24, 21), "SOURCE FRAME", fill="#9abbe1", font=ImageFont.load_default(size=13))
            d.text((20, 36), f"{i:03d}", fill="#f3f6f9", font=ImageFont.load_default(size=60))
            d.rectangle((24, 115, 24+round(i*270/239), 118), fill="#60edd2")
            if 120 <= i < 126:
                d.ellipse((230, 34, 286, 90), fill="#fdb85e")
            for bit in range(8):
                left = 24+bit*34
                d.rectangle((left, 139, left+24, 157), fill="white" if i & (1 << bit) else "black")
            yield av.VideoFrame.from_image(pic).reformat(format="yuv420p")
    track = dict(file="marker.wav", kind="background", volume=1, offset_ms=0, trim_ms=0,
                 length_ms=10000, fade_in_ms=0, fade_out_ms=0)
    out = media.encode_mp4([], folder/"clock.mp4", (320, 180), 24, lambda: None,
                           edit=dict(audio=[track], crf=14), audio_root=folder, composition=(240, frames()))
    return dict(id=uid(), kind="import", state="completed", output=dict(out, filename="clock.mp4"))


def readback(path):
    with av.open(str(path)) as clip:
        v, a = clip.streams.video[0], clip.streams.audio[0]
        fps = v.average_rate
        duration = v.duration*v.time_base
        assert duration == a.duration*a.time_base and a.start_time == v.start_time == 0
        indices = []
        for i, frame in enumerate(clip.decode(video=0)):
            assert i == frame.pts*frame.time_base*fps
            pic = frame.reformat(width=320, height=180, format="gray").to_ndarray()
            indices.append(sum(1 << bit for bit in range(8) if pic[148, 36+34*bit] > 128))
        assert len(indices) == v.frames == duration*fps
    with av.open(str(path)) as clip:
        audio = np.concatenate([f.to_ndarray()[0] for f in clip.decode(audio=0)])
    tone = audio[24000:72000]
    hz = np.argmax(abs(np.fft.rfft(tone*np.hanning(len(tone)))))*48000/len(tone)
    hits = np.where(abs(audio) > .21)[0]
    return indices, dict(seconds=float(duration), frames=len(indices), fps=float(fps), av_end_delta_ms=0,
                         first=indices[0], last=indices[-1], pitch_hz=float(hz),
                         cue_s=round(float(hits[0]/48000), 6) if hits.size else None)


def export(folder, job, cuts, name, clock=24, fps=24):
    clips, at = [], 0
    for start, stop, speed in cuts:
        length = max(1, int((stop-start)*clock/24/speed+.5))
        video = dict(id=uid(), asset=job["id"], track="video", speed=speed, offset=start,
                     sourceEnd=stop, at=at, duration=length)
        sound = dict(id=uid(), linkedTo=video["id"], track="audio", file="marker.wav",
                     offset=start*clock/24, sourceEnd=stop*clock/24, at=at, duration=length, speed=speed)
        clips.extend([video, sound])
        at += length
    doc = dict(id=uid(), version=1, canvas=dict(output_width=320, output_height=180),
               timeline=dict(schema=1, fps=clock, tracks={}, clips=clips))
    settings = timeline.render_settings(doc, lambda _: job, name,
        dict(quality="high", preset="project", resolution=0, fps=fps, burn=True))
    output = folder/(name+".mp4")
    stream = timeline.composite(settings, folder, folder, lambda: None)
    media.encode_mp4([], output, (320, 180), fps, lambda: None, edit=settings["edit"], audio_root=folder,
                     composition=(settings["length"], stream))
    return readback(output)


def matrix(folder):
    job = fixture(folder)
    results = {}
    for rate in (.25, .5, .75, 1, 1.5, 2, 4):
        name = f"speed-{rate}"
        ids, row = export(folder, job, [(0, 240, rate)], name)
        expected = [int(i*rate) for i in range(round(240/rate))]
        expected[-1] = 239
        assert ids == expected, (name, [(i, a, b) for i, (a, b) in enumerate(zip(ids, expected)) if a != b][:5])
        row["cue_error_ms"] = round(1000*(row["cue_s"]-5/rate), 2)
        assert abs(row["cue_error_ms"]) < 50 and abs(row["pitch_hz"]-440) < 4.4, row
        results[name] = row
    cuts = [(48, 96, .5), (144, 216, 1.5), (24, 120, 2)]
    ids, row = export(folder, job, cuts, "cuts", fps=30)
    assert len(ids) == 240
    assert [ids[i] for i in (0, 119, 120, 179, 180, 239)] == [48, 95, 144, 215, 24, 119]
    assert row["cue_s"] is None, "A tone leaked past the trim"
    results["cuts"] = row
    (folder/"results.json").write_text(json.dumps(results, indent=2)+"\n")
    return results


if __name__ == "__main__":
    print(json.dumps(matrix(Path(sys.argv[1])), indent=2))
