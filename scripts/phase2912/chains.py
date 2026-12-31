"""Conform every complete uninterrupted chain. No cut repair, motion synthesis or grade."""
import argparse
import json
from pathlib import Path
import tempfile
import os

import av
from scripts.phase2912.quality import digest, verified


def cuts(folder, level):
    return [(f"{folder.name}/take{level}w{i}.mp4", 17 if i else 1, 120) for i in range(6)]


def conform(folder, level):
    root = folder.parent
    out = root/"Chains"
    out.mkdir(exist_ok=True)
    file = out/f"{folder.name}-{level}.mp4"
    report = json.loads((folder/"trial.json").read_bytes())
    assert report["mode"] == "full" and report["rig"] in ("rig2", "rig4")
    assert level in (0, 32, 52, 72) or level == 1 and report["rig"] == "rig4"
    records = []
    with tempfile.TemporaryDirectory(dir=out) as stage:
        video = Path(stage)/"chain.mp4"
        with av.open(str(video), "w", options={"movflags":"+faststart"}) as result:
            stream = result.add_stream("libx264", rate=24)
            stream.width, stream.height, stream.pix_fmt = 832, 480, "yuv420p"
            stream.options = {"crf":"12","threads":"2","preset":"fast"}
            n = 0
            for i, (name, first, length) in enumerate(cuts(folder, level)):
                source = root/name
                row = verified(source, report)
                assert row["target"] == [832,480,first+length] and row["seed"] == 30800+i
                if i:
                    assert row["source"] == Path(records[-1]["source"]).name and row["carry"]
                if level > 1 and i < 5:
                    assert row["guide"] == f"block{i}.mp4" and row["denoise"] == level/100
                else:
                    assert not row.get("guide")
                records.append(dict(source=name, first=first, frames=length, start=n,
                                    guide=row.get("guide"), sha256=row["sha256"]))
                with av.open(str(source)) as clip:
                    track, = clip.streams.video
                    track.codec_context.thread_count = 2
                    for j, frame in enumerate(clip.decode(video=0)):
                        assert frame.pts*frame.time_base*24 == j
                        if j < first:
                            continue
                        frame.pts = n
                        frame.time_base = 1/track.average_rate
                        result.mux(stream.encode(frame))
                        n += 1
                    assert n == (i+1)*120
            result.mux(stream.encode())
        with av.open(str(video)) as check:
            check.streams.video[0].codec_context.thread_count = 2
            for j, frame in enumerate(check.decode(video=0)):
                assert frame.pts*frame.time_base*24 == j
            assert j == 719
        proof = dict(sha256=digest(video), frames=n, fps=24, windows=records, guided_windows=5 if level>1 else 0,
                     intervention="Trim duplicate head and 17 context frames, encode continuous review copy")
        os.link(video, file)
        file.with_suffix(".json").write_text(json.dumps(proof,indent=2)+"\n")
        print(file.name, n)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("levels",type=int,nargs="+")
    a = p.parse_args()
    for level in a.levels:
        conform(a.folder, level)
