"""Generate private, fast-start web derivatives. Keep the master and copy its AAC packets."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import av


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def encode(ffmpeg, folder):
    master = folder / "combined.mp4"
    if digest(master) != json.loads(master.with_suffix(".json").read_bytes())["sha256"]:
        raise ValueError("Check the master receipt.")
    for name, height, crf, cap in (("web", 1080, 18, 8), ("mobile", 720, 21, 3)):
        target = folder / f"{name}.mp4"
        command = [
            str(ffmpeg),
            "-nostdin",
            "-loglevel",
            "error",
            "-n",
            "-threads",
            "2",
            "-i",
            str(master),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-map_metadata",
            "-1",
            "-c:a",
            "copy",
            "-c:v",
            "libx264",
            "-threads",
            "3",
            "-filter_threads",
            "2",
            "-vf",
            f"scale=-2:{height}:flags=lanczos",
            "-crf",
            str(crf),
            "-maxrate",
            f"{cap}M",
            "-bufsize",
            f"{cap * 2}M",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-metadata",
            "comment=Wan 832x480 at 16 fps, Coresome Detail 1 + RIFE 4.26, private review",
            str(target),
        ]
        subprocess.run(command, check=True, timeout=600)
        target.with_suffix(".json").write_text(
            json.dumps(
                dict(
                    parent=digest(master),
                    sha256=digest(target),
                    crf=crf,
                    max_mbps=cap,
                    height=height,
                    fps=60,
                    bytes=target.stat().st_size,
                ),
                indent=2,
            )
            + "\n"
        )
        with av.open(str(target)) as movie:
            stream = movie.streams.video[0]
            stream.codec_context.thread_count = 2
            for index, frame in enumerate(movie.decode(video=0)):
                if index == 60:
                    frame.to_image().save(folder / f"{name}-poster.webp", quality=92)
                    break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ffmpeg", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    encode(args.ffmpeg, args.folder)
