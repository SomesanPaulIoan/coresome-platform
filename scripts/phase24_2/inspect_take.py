"""Generate private review sheets and cadence measurements for internal Studio results."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw


def inspect(directory):
    work = json.loads((directory / "run.json").read_bytes())["workload"]
    master = "master.mp4" in work["sha256"]
    name = "master.mp4" if master else "sample.mp4"
    source = directory / name
    assert hashlib.sha256(source.read_bytes()).hexdigest() == work["sha256"][name]
    frames, rate = work["frames"], work["fps"]
    size = work["export"] if master else work["encoded"]
    joins = list(range(49, frames, 49)) if master or (work.get("handed_off_exact_native_pixels") and frames % 49 == 0) else []
    # Examine both sides of each handoff, the center of each clip and the endpoints.
    indices = sorted({0,frames-1,*[round(i*(frames-1)/min(20,frames-1)) for i in range(min(20,frames-1)+1)],
                      *[j + k for j in joins for k in (-2,-1,0,1)]})
    results, previous, count = [], None, 0
    tw, th = (384,216) if size[0] > size[1] else (216,384)
    columns = 3 if tw > th else 4
    sheet = Image.new("RGB",(columns*tw,((len(indices)+columns-1)//columns)*(th+18)))
    draw = ImageDraw.Draw(sheet)
    with av.open(str(source)) as movie:
        assert len(movie.streams.video) == 1 and len(movie.streams.audio) == int(master)
        video = movie.streams.video[0]
        video.codec_context.thread_count = 2
        for index, frame in enumerate(movie.decode(video=0)):
            count += 1
            assert frame.pts*frame.time_base == Fraction(index,rate)
            assert [frame.width,frame.height] == size
            if index in indices:
                slot = indices.index(index)
                x, y = slot % columns * tw, slot // columns * (th+18)
                sheet.paste(frame.to_image().resize((tw,th)),(x,y))
                draw.text((x+4, y+th+1),f"{index:03d}    {index/rate:.3f} s",fill="white")
            luma = frame.reformat(width=160,height=90,format="gray").to_ndarray().astype(np.float32)
            if previous is not None:
                results.append(round(float(np.abs(luma - previous).mean()),3))
            previous = luma
    assert frames == count
    sheet.save(directory/"review.jpg",quality=91)
    report = {"decoded":count,"rate":rate,"size":size,"timestamps_exact":True,
              "adjacent_mean_absolute_luma_difference":{"median":float(np.median(results)), "maximum":max(results),
                  "maximum_at_frame":results.index(max(results))+1,
                  "at_joins":{str(index):results[index-1] for index in joins}}}
    if master:
        with av.open(str(source)) as movie:
            track = movie.streams.audio[0]
            levels = np.concatenate([frame.to_ndarray().reshape(-1) for frame in movie.decode(audio=0)])
            # Measure both ends independently so an inaudible track cannot pass
            # merely because the container has an audio stream.
            hz = track.codec_context.sample_rate
            window = hz//10 * track.codec_context.channels
            report["audio"]={"codec":track.codec_context.name,"hz":hz,"peak":float(np.max(np.abs(levels))),
                             "first_100ms_rms":float(np.sqrt(np.mean(levels[:window]**2))),
                             "last_100ms_rms":float(np.sqrt(np.mean(levels[-window:]**2))),
                             "rms":float(np.sqrt(np.mean(levels**2))),"end_delta_s":abs(work["duration"]-work["audio_duration"])}
            assert 0 < report["audio"]["peak"] < 1 and report["audio"]["end_delta_s"] < .08
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    args = parser.parse_args()
    print(json.dumps(inspect(args.directory),indent=2))
