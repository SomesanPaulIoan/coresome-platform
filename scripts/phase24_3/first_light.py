"""Conform reviewed private Studio takes and use the real Studio CPU exporter and original surf bed."""
import argparse
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import wave

import av
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coresome.creator_media import encode_mp4
from scripts.phase24_2.film import HELPERS


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def conform(directory, target, start, end):
    run = json.loads((directory / "run.json").read_bytes())
    work = run["workload"]
    source = directory / "sample.mp4"
    if not (run["terminated"] and run["exact_gpu_scope"] and run["customer_charge_usd"] == 0
            and work["private_managed"] and digest(source) == work["sha256"]["sample.mp4"]
            and work["fps"] == 16 and 0 <= start < end <= work["frames"]):
        raise ValueError("Check approved source, trim and GPU provenance.")
    with av.open(str(source)) as clip, av.open(str(target),"w") as out:
        track = out.add_stream("libx264", rate=16)
        track.codec_context.width, track.codec_context.height = work["encoded"]
        track.codec_context.pix_fmt = "yuv420p"
        track.codec_context.options = {"crf":"0", "preset":"veryfast"}
        track.codec_context.thread_count = 2
        total = 0
        for index, frame in enumerate(clip.decode(video=0)):
            if frame.pts * frame.time_base != Fraction(index,16):
                raise ValueError("Non-native timestamp.")
            total += 1
            if start <= index < end:
                frame.pts, frame.time_base = index-start, Fraction(1,16)
                for packet in track.encode(frame):
                    out.mux(packet)
        for packet in track.encode():
            out.mux(packet)
        if total != work["frames"]:
            raise ValueError("Incomplete source.")
    seconds = Decimal(str(work["job_seconds"]))
    rate = Decimal(str(run["rate_usd"]))
    provenance = {key:run[key] for key in ("model_id","gpu_model","gpu_count","registry_digest","cache_revisions",
                  "ready_seconds","rate_usd","equivalent_usd","customer_charge_usd")}
    provenance.update({key:work[key] for key in ("native","encoded","frames","fps","prompt","negative_prompt","seed",
                       "steps","job_seconds","manifest_sha256")})
    provenance.update(source_sha256=digest(source),native_duration=total/16,retained_frames_half_open=[start,end],
                      generation_equivalent_usd=float(seconds*rate/3600))
    return (target, tuple(work["encoded"]), end-start,16), provenance


def export(cuts, folder):
    folder.mkdir(mode=0o700,exist_ok=False)
    final = folder / "First-Light.mp4"
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        (root / "input").mkdir()
        surf = root / "input" / "surf.wav"
        namespace = {"np":np, "wave":wave}
        exec(HELPERS[HELPERS.index("def original_surf("):], namespace)
        namespace["original_surf"](surf)
        sources, records = zip(*(conform(d, root / f"{i}.mp4", begin, end)
                                 for i, (d,begin,end) in enumerate(cuts)))
        seconds = sum(source[2] for source in sources)/16
        if not 15 <= seconds <= 29:
            raise ValueError("Check intended film duration.")
        edit = {"crf":17, "audio":[dict(file=surf.name,kind="background",volume=.87,offset_ms=0,trim_ms=0,
                                      length_ms=round(seconds*1000),fade_in_ms=950,fade_out_ms=1800)]}
        exported = encode_mp4(sources,final,(1920,1080),16,lambda:None,edit=edit,audio_root=root)
        exported.update(audio="Original Coresome procedural surf, AAC stereo",wav_sha256=digest(surf),
                        delivery="1920×1080 upscale, native 16 fps, no interpolation or loop",sha256=digest(final))
    boundary = sources[0][2]
    selected = sorted({0,1,exported["frames"]-1,*range(0,exported["frames"],16),
                       *([boundary-1,boundary] if len(records)>1 else [])})
    sheet = Image.new("RGB",(4*320, ((len(selected)+3)//4)*200))
    with av.open(str(final)) as video:
        for i,frame in enumerate(video.decode(video=0)):
            if frame.pts*frame.time_base != Fraction(i,16):
                raise ValueError("Cadence changed during delivery.")
            if i == 30:
                frame.to_image().save(folder / "First-Light-thumbnail.jpg",quality=95)
            if i in selected:
                index = selected.index(i)
                x,y = 320*(index%4),200*(index//4)
                sheet.paste(frame.to_image().resize((320,180)),(x,y))
                ImageDraw.Draw(sheet).text((x+4,y+182),f"{i/16:.3f} s")
    sheet.save(folder / "First-Light-review.jpg",quality=93)
    result = dict(title="First Light — Created with Coresome", sources=records, export=exported,
                  production_path="Private managed Creator Studio projects on production hardware. Editorial head trims and Studio CPU export on the qualification workstation. No funded customer session.",
                  edit="Two independent native shots with one editorial cut" if len(records)==2 else "One native shot",
                  cut_at_seconds=boundary/16 if len(records)==2 else None,
                  generated_seconds=sum(r["native_duration"] for r in records),
                  generation_seconds=round(sum(r["job_seconds"] for r in records),3),
                  ready_seconds=sum(r["ready_seconds"] for r in records),
                  generation_only_usd=round(sum(r["generation_equivalent_usd"] for r in records),6),
                  ready_equivalent_usd=round(sum(r["ready_seconds"]*r["rate_usd"]/3600 for r in records),6),
                  customer_charge_usd=0, published=False)
    (folder / "First-Light.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n")
    print(json.dumps(exported))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--cut",action="append",nargs=3,metavar=("INPUT","BEGIN","END"),required=True)
    args = parser.parse_args()
    if len(args.cut)>2:
        parser.error("Use a single take or one editorial cut.")
    export([(Path(d),int(begin),int(end)) for d,begin,end in args.cut],args.output)
