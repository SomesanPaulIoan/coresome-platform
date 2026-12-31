"""Reproduce the two curated advertising cuts from signed internal takes and original stems."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from coresome.creator_effects import synthesize
from coresome.creator_media import encode_mp4
from coresome.creator_timeline import move_layer, reframe
from scripts.phase298.production import digest


# Frame numbers at 24 fps. The first edit uses the requested 96 BPM.
VILLA = [
    ("297/rig2-cinema4/lagoon", 1, 120),
    ("297/rig3-cinema/canopy", 12, 45),
    ("297/rig2-cinema4/facade", 12, 90),
    ("297/rig2-cinema4/pool", 28, 60),
    ("298/rig4-paired/salon", 10, 90),
    ("297/rig3-cinema/curtain", 16, 90),
    ("297/rig3-cinema/rooms", 10, 105),
    ("297/rig2-cinema4/dusk", 1, 120),
]
SCENT = [
    ("298/rig2-repeat/bottle", 0, 30),
    ("297/rig3-duet/silk", 32, 45),
    ("297/rig3-duet/fruit", 0, 60),
    ("297/rig3-duet/petals", 18, 45),
    ("297/rig3-scent/resin", 6, 75),
    ("298/rig1-coverage/amber", 5, 105),
]
MOVES = {"facade":("in",8), "salon":("right",6), "rooms":("left",13), "dusk":("out",6),
         "silk":("right",12), "fruit":("in",11), "resin":("out",13), "amber":("in",4)}


def typography(size, vertical):
    w, h = size
    im = Image.new("RGBA", size)
    draw = ImageDraw.Draw(im)
    serif = "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"
    title = ("NÉROLI", "EAU DE PARFUM") if vertical else ("AZUL", "PRIVATE RESIDENCE")
    ink = "#391c0c" if vertical else "#fff6e8"
    for text, face, scale, spacing, y in (
            (title[0], serif, .105 if vertical else .076, .019, .147 if vertical else .464),
            (title[1], "DejaVuSans.ttf", .020 if vertical else .012, .008 if vertical else .005, .209 if vertical else .588)):
        font = ImageFont.truetype(face, round(w*scale))
        widths = [font.getlength(c) for c in text]
        x = (w-sum(widths)-(len(widths)-1)*w*spacing)/2
        for c, width in zip(text, widths):
            draw.text((x, h*y), c, font=font, anchor="lm", fill=ink)
            x += width+w*spacing
    return im


def verified(source):
    row = json.loads((source.parent/"trial.json").read_bytes())
    if not (row["storage_released"] and row["mining_restored"] and digest(source) == row["artifacts"][source.name]):
        raise ValueError(f"Unverified take {source.name}")
    return row["artifacts"][source.name]


def frames(data, cuts, size, vertical, total):
    title = typography(size, vertical)
    shade = Image.new("RGB", size, "#130a04" if vertical else "#030e16")
    gains = (1.01, .995, .985) if vertical else (1.004, 1., 1.)
    table = [round(min(255, max(0, ((x-110)*1.028+110)*k))) for k in gains for x in range(256)]
    n = 0
    for name, begin, length in cuts:
        with av.open(str(data/("phase"+name+".mp4"))) as src:
            video = src.streams.video[0]
            assert video.average_rate == 24 and video.frames >= begin+length
            video.codec_context.thread_count = 2
            for i, frame in enumerate(src.decode(video=0)):
                if i < begin:
                    continue
                if i >= begin+length:
                    break
                move = MOVES.get(Path(name).name)
                if move:
                    path = reframe(dict(move=move[0],amount=move[1],ease="smooth"))
                    image = move_layer(frame.to_image(),size,dict(framing="cover",reframe=path),(i-begin)/(length-1))
                else:
                    image = ImageOps.fit(frame.to_image(), size, method=Image.Resampling.LANCZOS)
                base = image.point(table)
                remaining = total-n-1
                strength = max(0, min(1., ((87 if vertical else 109)-remaining)/15, remaining/11))
                if strength:
                    if not vertical:
                        base = Image.blend(base, shade, .38*strength)
                    base.paste(title, (0, 0), title.getchannel("A").point(lambda x: round(x*strength)))
                if min(n, remaining) < 14:
                    base = Image.blend(shade, base, min(1., n/8, remaining/14))
                yield av.VideoFrame.from_image(base).reformat(format="yuv420p")
                n += 1
    assert n == total


def render(data, vertical, *, first=False):
    dst = data/"phase298"
    name, size, duration, cuts = (("neroli", (720,1280), 15, SCENT) if vertical else
                                  ("azul", (1920,1080), 30, VILLA))
    assert duration*24 == sum(c[2] for c in cuts)
    target = dst/(name+".mp4")
    inputs = {path:verified(data/("phase"+path+".mp4")) for path,_,_ in cuts}
    score = dst/"rig1-coverage"/(name+".wav")
    inputs[score.name] = verified(score)
    if first:
        target=dst/(name+"-first.mp4")
    else:
        analysis=json.loads((dst/"rhythm.json").read_bytes())[name]
        assert inputs[score.name]==analysis["sha256"]
        if vertical:
            # Short local changes suit the irregular score. Keep the end point fixed.
            times=[0]+analysis["nearby_frames"]+[duration*24]
            assert times == [0,29,75,134,180,253,360]
            cuts=[(path,offset,times[i+1]-times[i]) for i,(path,offset,_) in enumerate(cuts)]
        else:
            assert analysis["attack_phase_seconds"]==.4 and analysis["shifted_strength"]>analysis["cut_strength"]
    effects = ([("cinematic whoosh", 2200, 2, .115), ("cinematic impact", 10950, 2, .13)]
               if vertical else [("ocean surf", 0, 14, .23), ("birds", 5300, 6, .045),
                                 ("wind", 15200, 13, .095), ("ocean surf", 22900, 7, .14)])
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)/"input"
        folder.mkdir()
        shutil.copyfile(score, folder/score.name)
        tracks = [dict(kind="music", file=score.name, offset_ms=0, trim_ms=0 if vertical or first else 400, length_ms=duration*1000,
                       volume=.79, fade_in_ms=230, fade_out_ms=1550)]
        for i, (effect, start, length, gain) in enumerate(effects):
            stem = f"{name}-fx-{i}.wav"
            synthesize(dict(seconds=length, seed=298901+i, intensity=45), {effect:1.}, folder/stem)
            shutil.copyfile(folder/stem, dst/stem)
            tracks.append(dict(kind="effect", file=stem, offset_ms=start, trim_ms=0, length_ms=length*1000,
                               volume=gain, fade_in_ms=100, fade_out_ms=470))
        result = encode_mp4([], target, size, 24, lambda:None, audio_root=folder.parent,
            composition=(duration*24, frames(data, cuts, size, vertical, duration*24)),
            edit=dict(crf=15, max_mbps=27, audio=tracks,
                      provenance="Coresome | assembled | Wan 2.2, ACE-Step | conventional fit to canvas"))
    with av.open(str(target)) as delivery:
        sound, video = delivery.streams.audio[0], delivery.streams.video[0]
        assert sound.duration*sound.time_base == video.duration*video.time_base == duration
        samples = np.concatenate([f.to_ndarray() for f in delivery.decode(audio=0)], axis=1)
        assert np.isfinite(samples).all() and .001 < np.sqrt(np.mean(samples**2)) < .8 and abs(samples).max() < 1.05
        result.update(audio_seconds=duration, rms=float(np.sqrt(np.mean(samples**2))), peak=float(abs(samples).max()))
    with av.open(str(target)) as delivery:
        pts = [round(frame.time*24, 5) for frame in delivery.decode(video=0)]
        assert pts == list(range(duration*24))
    result.update(sha256=digest(target), sources=inputs, edits=cuts, tracks=tracks, effects=effects,
                  assembled=True, native_full_hd=False, framing="center crop and Lanczos fit", automatic=False,
                  digital_moves={Path(c[0]).name:MOVES[Path(c[0]).name] for c in cuts if Path(c[0]).name in MOVES})
    target.with_suffix(".json").write_text(json.dumps(result, indent=2)+"\n")
    print(target.name, len(pts), result["peak"], flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("--first",action="store_true")
    args = p.parse_args()
    render(args.data, True, first=args.first)
    render(args.data, False, first=args.first)
