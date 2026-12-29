"""Decode the same temporal positions for 1:1 inspection. Never synthesize comparison pixels."""

from fractions import Fraction
from pathlib import Path
import sys
import av


def crops(root, previous, target):
    target.mkdir(mode=0o700)
    for name in ("baseline", "spatial", "combined", "previous", "first-light-review"):
        path = (previous / "combined.mp4") if name == "previous" else (root / (name + ".mp4"))
        with av.open(str(path)) as clip:
            v = clip.streams.video[0]
            v.codec_context.thread_count = 2
            marks = (1, 3, 5) if name == "first-light-review" else (1, 7, 13, 17)
            for second in marks:
                clip.seek(int(Fraction(second) / v.time_base), stream=v)
                for frame in clip.decode(video=0):
                    if frame.pts * frame.time_base < second:
                        continue
                    if frame.pts * frame.time_base != second:
                        raise ValueError("Missing picture")
                    w, h = frame.width, frame.height
                    x, y = w // 2 - 320, h // 2 - 180
                    frame.to_image().crop((x, y, x + 640, y + 360)).save(target / f"{name}-{second}.png")
                    break
                else:
                    raise ValueError("Missing video")


if __name__ == "__main__":
    crops(*map(Path, sys.argv[1:]))
