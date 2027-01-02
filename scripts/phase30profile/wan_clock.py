"""Verify the bounded MP4 edit-list rounding seen in the 17-picture Wan trials."""
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

import av
import numpy as np

from scripts.phase2912.quality import digest
from scripts.phase30.verify import verify_video


def rounded(duration, time_base, frames, rate):
    # 17/15 seconds truncated to 1,133 milliseconds, then converted to track ticks.
    return (time_base == Fraction(1, 15360) and frames == 17 and rate == 15
            and duration == round(Fraction(1133, 1000) / time_base))


def check(path):
    """Keep the original immutable. Require exact timestamp and pixel equality after remux."""
    with av.open(str(path)) as clip:
        stream, = clip.streams.video
        needs_copy = rounded(stream.duration, stream.time_base, stream.frames, stream.average_rate)
    if not needs_copy:
        return verify_video(path, 17, 15, [1920, 1088])
    with TemporaryDirectory() as work:
        out = Path(work) / "clock.mp4"
        options = dict(movie_timescale="15360", video_track_timescale="15360")
        with av.open(str(path)) as src, av.open(str(out), "w", options=options) as dst:
            video, = src.streams.video
            track = dst.add_stream_from_template(video)
            track.time_base = video.time_base
            for packet in src.demux(video):
                if packet.dts is None:
                    continue
                packet.stream = track
                dst.mux(packet)
        result = verify_video(out, 17, 15, [1920, 1088])
        with av.open(str(path)) as src, av.open(str(out)) as dst:
            for clip in (src, dst):
                clip.streams.video[0].codec_context.thread_count = 2
            for i, (a, b) in enumerate(zip(src.decode(video=0), dst.decode(video=0), strict=True)):
                for f in (a, b):
                    if (f.pts*f.time_base != Fraction(i, 15) or f.duration*f.time_base != Fraction(1, 15)
                            or (f.width, f.height, f.format.name) != (1920, 1088, "yuv420p")):
                        raise ValueError("Unexpected frame timing or aperture")
                if not np.array_equal(a.to_ndarray(), b.to_ndarray()):
                    raise ValueError("Remux changed source pixels")
        result.update(sha256=digest(path), source_track_ticks=17403, verified_track_ticks=17408,
                      ticks_per_second=15360, verified_by="lossless packet copy and all 17 YUV comparisons")
        return result
