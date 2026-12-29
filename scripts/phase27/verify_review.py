"""Decode the private Ridge review set and compare timestamps and audio to the approved master."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys

import av
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_1.verify_delivery import mix

EXPECTED = {"original": (1920,1080,24), "baseline": (3840,2160,16), "motion": (832,468,60),
            "spatial": (3840,2160,16), "combined": (3840,2160,60)}


def inspect(folder, *, delivery=False):
    receipt = json.loads((ROOT/"docs/evidence/phase25-4/mountain-provenance.json").read_text())
    reference = None
    results = {}
    expected = dict(EXPECTED)
    if delivery:
        expected.update(fullhd=(1920,1080,16),web=(1920,1080,60),mobile=(1280,720,60))
    for mode, size in expected.items():
        path = folder / (mode+".mp4")
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        if mode == "original":
            assert receipt["archive"]["delivery"] == checksum
        else:
            assert json.loads(path.with_suffix(".json").read_bytes())["sha256"] == checksum
        with av.open(str(path)) as c:
            assert len(c.streams) == 2
            video, audio = c.streams.video[0], c.streams.audio[0]
            assert (video.width,video.height,video.average_rate) == size
            assert video.codec_context.name == "h264" and video.format.name == "yuv420p"
            assert video.duration * video.time_base == Fraction(73,4)
            assert audio.start_time == video.start_time == 0
            delta = audio.time_base * audio.duration - Fraction(73,4)
            assert abs(delta) <= Fraction(1,size[-1])
            video.codec_context.thread_count = 2
            previous = None
            changes = []
            for n, frame in enumerate(c.decode(video=0),1):
                assert frame.pts*frame.time_base == Fraction(n-1,size[-1])
                pixels = frame.reformat(width=160,height=90,format="gray").to_ndarray().astype(float)
                if n < size[-1]*17:
                    assert pixels.mean() > 5
                if previous is not None:
                    changes.append(float(np.abs(previous-pixels).mean()))
                previous = pixels
            assert n == Fraction(73,4) * size[-1]
            data = dict(width=size[0], height=size[1], fps=size[2], frames=n, seconds=n/size[2],
                        sha256=checksum, bytes=path.stat().st_size, identical_thumbnails=changes.count(0.0),
                        audio_timeline_delta_ms=float(delta)*1000, profile=video.profile)
        stats, samples = mix(path, data)
        if reference is None:
            reference = samples
        data.update(stats, same_decoded_mix=bool(np.array_equal(reference,samples)))
        count = 48000*73//4
        similarity = np.corrcoef(samples[:count].ravel(),reference[:count].ravel())[0,1]
        assert similarity > .99
        data["mix_correlation"] = float(similarity)
        results[mode] = data
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    if not __debug__:
        parser.error("Verification requires assertions")
    parser.add_argument("--delivery",action="store_true")
    args = parser.parse_args()
    print(json.dumps(inspect(args.folder,delivery=args.delivery), indent=2))
