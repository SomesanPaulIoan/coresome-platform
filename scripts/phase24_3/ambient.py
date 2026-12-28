"""Decode three Studio loops of a ten-second authorized 24 fps audiovisual excerpt."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile

import av

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coresome import creator_media as media
from scripts.phase22 import probe_ambient_hour as probe


def measure(source, directory):
    # Reuse the Studio encoder and an authorized mix. Limit the CPU acceptance sample to 360p.
    probe.SIZE = (640, 360)
    probe.SOURCE_SECONDS = 10
    sample, encoded = probe.prepare(source, directory)
    results = []
    for seconds in (60, 600, 3600):
        repeats = seconds // probe.SOURCE_SECONDS
        estimate = repeats * (encoded["bytes"] + 65536) + 32 * 1024**2

        def guard():
            space = shutil.disk_usage(directory)
            if estimate > media.MAX_LOOP_BYTES or space.free - estimate < space.total // 5:
                raise RuntimeError("The estimated output exceeds the storage budget.")

        guard()
        target = directory / f"loop-{seconds}.mp4"
        row = media.loop_mp4(lambda: sample.open("rb"), target, repeats, encoded, guard)
        for kind in ("video", "audio"):
            with av.open(str(target)) as clip:
                track = getattr(clip.streams, kind)[0]
                track.codec_context.thread_count = 2
                end = 0
                count = 0
                for frame in clip.decode(track):
                    if abs(frame.time - end) > 0.05:
                        raise ValueError(f"{kind} timestamp discontinuity")
                    count += 1
                    end = frame.time + (1 / probe.FPS if kind == "video" else frame.samples / frame.sample_rate)
                if abs(end - seconds) > 0.05 or (kind == "video" and count != row["frames"]):
                    raise ValueError(f"{kind} duration mismatch")
                row[kind + "_decoded_end_seconds"] = round(end, 5)
                row[kind + "_decoded_frames"] = count
        with target.open("rb") as handle:
            row["sha256"] = hashlib.file_digest(handle, "sha256").hexdigest()
        results.append(row)
    return dict(source_seconds=probe.SOURCE_SECONDS, looped=True, newly_generated_seconds=0,
                environment="Isolated CPU Studio export and full decode", measurements=results)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="studio-ambient-") as root:
        print(json.dumps(measure(Path(sys.argv[1]), Path(root)), indent=2))
