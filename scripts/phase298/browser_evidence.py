"""Publish only the named, isolated UI fixtures. No host logs or session data."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess

import av


def collect(base, out, paths, ffmpeg, *, replacement=False):
    seen = set()
    reports = []
    for name in paths:
        root = base/name
        info = json.loads((root/"browser.json").read_bytes())
        readback = json.loads((root/"readback.json").read_bytes())
        if replacement:
            assert (readback["frames_checked"],readback["frames"],readback["last"],readback["pitch_hz"]) == (432,432,239,440)
            assert len(readback["errors"])==36 and max(readback["errors"])<12 and abs(readback["cue_s"]-8)<.05
            assert info["reopened"] == [[0,24],[47,47],[84,66],[431,239]]
            assert info["loop"] and info["undo"] and info["redo"]
            files = ("range.png","split.png","retake.png","replacement.mp4")
        else:
            assert (readback["frames"], readback["last"], readback["pitch_hz"]) == (480, 239, 440)
            assert readback["selection"] == dict(seconds=5, frames=120, last=239, audio=False)
            assert len(info["changes"]) == 10
            files = ("studio.png","speed.png","join.png","coast.png","direction.png","selection.png",
                     "framing.png","framing.mp4","timeline.mp4","selection.mp4")
        key = info["engine"], info["width"]
        assert key not in seen
        seen.add(key)
        dest = out/(key[0]+"-"+str(key[1]))
        dest.mkdir(exist_ok=True, parents=True)
        for file in ("browser.json","readback.json","session.webm",*files):
            shutil.copy2(root/file, dest/file)
        video = dest/"session.mp4"
        if not video.exists() or video.stat().st_mtime_ns < (dest/"session.webm").stat().st_mtime_ns:
            subprocess.run([ffmpeg, "-y", "-nostdin", "-v", "error", "-i", str(dest/"session.webm"), "-an",
                            "-c:v", "libx264", "-threads", "3", "-pix_fmt", "yuv420p", "-preset", "veryfast",
                            "-crf", "19", "-movflags", "+faststart", str(video)], check=True)
        with av.open(str(video)) as c:
            stream = c.streams.video[0]
            assert stream.width == key[1] and stream.duration*stream.time_base >= (5 if replacement else 20)
            reports.append(dict(info, readback=readback, screen_seconds=float(stream.duration*stream.time_base)))
        print(dest.name, reports[-1]["screen_seconds"], flush=True)
    assert seen == {(e, w) for e in ("chrome","firefox","webkit") for w in (390,1440)}
    (out/"runs.json").write_text(json.dumps(reports, indent=2)+"\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("paths", nargs=6)
    p.add_argument("--ffmpeg", default="ffmpeg")
    p.add_argument("--replacement", action="store_true")
    opts = p.parse_args()
    collect(opts.base, opts.out, opts.paths, opts.ffmpeg, replacement=opts.replacement)
