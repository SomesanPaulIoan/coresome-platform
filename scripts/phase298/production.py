"""Finish one probe receipt without another model call or manual timeline. CPU and local files only."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from coresome import creator_media as media, creator_timeline as timeline
from coresome.creator_effects import synthesize


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def slate(title, sub, w, h):
    # Printed over motion during the final seconds, with a transparent background.
    im = Image.new("RGBA", (w, h))
    draw = ImageDraw.Draw(im)
    for line, size, gap, y, face in ((title, .102, .013, .46, "DejaVuSerif.ttf"),
                                    (sub, .021, .007, .60, "DejaVuSans.ttf")):
        font = ImageFont.truetype(face, round(h*size))
        widths = [font.getlength(c) for c in line]
        x = (w-sum(widths)-(len(widths)-1)*gap*w)/2
        for char, length in zip(line, widths):
            draw.text((x, h*y), char, (255, 249, 238, 255), font=font, anchor="lm")
            x += length+gap*w
    return im


def grade(stream, size, count, automatic):
    card = slate("AZURE" if automatic else "SOLEIL", "ISLAND RESIDENCE" if automatic else "RESORT COLLECTION", *size)
    black = Image.new("RGB", size, "#060e16")
    table = [round(min(255, max(0, ((x-115)*1.025+115)*factor))) for factor in (1.01, 1, .993) for x in range(256)]
    for i, frame in enumerate(stream):
        image = frame.to_image().point(table)
        remain = count-i-1
        if remain <= 83:
            alpha = min(1., (83-remain)/18, remain/12)
            image = Image.blend(image, black, .45*alpha)
            image.paste(card, (0, 0), card.getchannel("A").point(lambda x: round(x*alpha)))
        if min(i, remain) < 12:
            image = Image.blend(black, image, min(i, remain)/12)
        yield av.VideoFrame.from_image(image).reformat(format="yuv420p")


def finish(root, target, *, short=False, enhance=False, ending=None, motion=False, cutaway=False):
    report = json.loads((root/"trial.json").read_bytes())
    if not (report.get("mining_restored") and report.get("storage_released") and
            report.get("mode") in ("campaign", "automatic") and not report.get("guard")):
        raise ValueError("Check trial status before finishing")
    automatic = report["mode"] == "automatic"
    if motion and not automatic:
        raise ValueError("This crop study needs the three paired Director scenes.")
    if automatic:
        assert not short and not ending
        cuts = report["assembly"]["cuts"]
        track, size = "film.wav", (832, 468)
    else:
        cuts = [dict(file=name+".mp4", start=9 if i else 1, frames=120)
                for i, name in enumerate(("walk", "coast", "turn", "exit"))]
        track, size = "tide.wav", (1024, 576)
    assert len(cuts) == (6 if automatic else 4)
    if short:
        cuts = cuts[:3]
    if cutaway:
        assert not short and not automatic and ending is None
        ending = root.parents[1]/"phase297/rig4-refine/lagoon.mp4"
    if ending:
        retake = json.loads((ending.parent/"trial.json").read_bytes())
        assert not short and retake["storage_released"] and retake["mining_restored"]
        if not cutaway:
            assert retake["input_sha256"]["turn.mp4"] == report["artifacts"]["turn.mp4"]
        assert digest(ending) == retake["artifacts"][ending.name]
        assert ending.name not in report["artifacts"]
        report["artifacts"][ending.name] = digest(ending)
        cuts[-1] = dict(file=ending.name, start=1 if cutaway else 9, frames=120)
    def verified(name):
        path = ending if ending and ending.name == name else root/name
        if Path(name).name != name or path.is_symlink() or digest(path) != report["artifacts"][name]:
            raise ValueError("Unexpected media")
        return path
    identities = {}
    def uid(name):
        return identities.setdefault(name, str(uuid4()))
    jobs, clips = {}, []
    for i, cut in enumerate(cuts):
        name = cut["file"]
        with av.open(str(verified(name))) as src:
            v = src.streams.video[0]
            assert v.average_rate == 24 and v.frames == cut["start"]+120
            assert v.width == (832 if cutaway and i==3 else size[0])
            output = dict(filename=name, width=v.width, height=v.height, frames=v.frames, fps=24)
        jobs[uid(name)] = dict(kind="video", id=uid(name), state="completed", output=output)
        clips.append(dict(id=uid("edit-"+name), asset=uid(name), track="video", at=120*i, duration=120,
                          offset=cut["start"], sourceEnd=output["frames"], speed=1, framing="cover"))
        if motion:
            move, amount = (("in",14), ("right",8), ("out",10))[i//2]
            clips[-1]["reframe"] = dict(move=move, amount=amount, ease="smooth",
                                        start=(i%2)*120/239, end=((i%2)*120+119)/239)
    count = len(cuts)*120
    for lane, name, gain in (("music", track, .83), ("ambience", "surf.wav", .14)):
        clips.append(dict(id=uid(name), file=name, track=lane, gain=gain, at=0, duration=count,
                          fadeIn=12, fadeOut=40))
    project = dict(id=uid(target.stem), version=1, canvas=dict(output_width=size[0], output_height=size[1]),
                   timeline=dict(schema=1, fps=24, clips=clips, tracks={}))
    settings = timeline.render_settings(project, jobs.get, target.stem,
                                        dict(preset="project", resolution=1080 if enhance else 0, fps=24, quality="high", burn=True))
    size = settings["output_width"], settings["output_height"]
    with tempfile.TemporaryDirectory() as work:
        stage = Path(work)
        (stage/"input").mkdir()
        shutil.copyfile(verified(track), stage/"input"/track)
        synthesize(dict(seconds=count//24, seed=298912, intensity=45), {"ocean surf": 1.}, stage/"input/surf.wav")
        for cut in cuts:
            shutil.copyfile(verified(cut["file"]), stage/cut["file"])
        if enhance:
            import torch
            from coresome import creator_inference as inference
            torch.set_num_threads(2)
            models = [inference.Engine({inference.DETAIL: None}, device="cpu", tile=320, check=lambda: None) for _ in range(2)]
            stream = timeline.ordered_frames(settings, stage, stage, lambda: None, models)
        else:
            stream = timeline.composite(settings, stage, stage, lambda: None)
        provenance = "Coresome | assembled | Wan 2.2 + ACE-Step | review only"
        if motion:
            provenance += " | digital pan and zoom"
        if enhance:
            provenance += " | Detail 1 enhanced from 1024 x 576"
        if cutaway:
            provenance += " | final aerial cutaway from 832 x 480"
        edit = dict(settings["edit"], crf=15, max_mbps=24, provenance=provenance)
        result = media.encode_mp4([], target, size, 24, lambda: None, edit=edit, audio_root=stage,
                                 composition=(count, grade(stream, size, count, automatic)))
        shutil.copyfile(stage/"input/surf.wav", target.with_suffix(".wav"))
    with av.open(str(target)) as delivery:
        sound = delivery.streams.audio[0]
        assert sound.duration*sound.time_base == count//24
        samples = np.concatenate([f.to_ndarray() for f in delivery.decode(audio=0)], axis=1)
        assert np.isfinite(samples).all() and .001 < np.sqrt(np.mean(samples**2)) < .8
        result.update(audio_seconds=count//24, rms=float(np.sqrt(np.mean(samples**2))), peak=float(abs(samples).max()))
    result.update(sha256=digest(target), automatic=automatic and not motion, digital_framing=motion,
                  enhanced=enhance, native_full_hd=False, aerial_cutaway=cutaway,
                  finishing=[m.metrics for m in models] if enhance else [], brief=report.get("brief"), cuts=cuts,
                  sources={c["file"]:report["artifacts"][c["file"]] for c in cuts}, project=project, jobs=jobs,
                  stems=[track, target.with_suffix(".wav").name], assembly=report.get("assembly"))
    target.with_suffix(".json").write_text(json.dumps(result, indent=2)+"\n")
    print(target.name, result["sha256"], count, result["audio_seconds"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--short", action="store_true")
    parser.add_argument("--enhance", action="store_true")
    parser.add_argument("--ending", type=Path)
    parser.add_argument("--motion", action="store_true")
    parser.add_argument("--cutaway", action="store_true")
    args = parser.parse_args()
    finish(args.trial, args.target, short=args.short, enhance=args.enhance, ending=args.ending, motion=args.motion,
           cutaway=args.cutaway)
