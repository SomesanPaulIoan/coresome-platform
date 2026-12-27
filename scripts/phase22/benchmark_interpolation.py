#!/usr/bin/env python3
"""Measure local motion-compensated interpolation on an existing Studio MP4."""

import argparse
import hashlib
import json
import time
from fractions import Fraction
from pathlib import Path

import av


def interpolate(source, target, fps):
    started = time.monotonic()
    with av.open(str(source)) as input_video, av.open(
        str(target), "w", format="mp4", options={"movflags": "+faststart", "movie_timescale": "48000"},
    ) as output:
        stream, = input_video.streams.video
        width, height = stream.codec_context.width, stream.codec_context.height
        source_frames = stream.frames
        native_rate = Fraction(stream.average_rate)
        if not (9 <= source_frames <= 180 and 16 <= native_rate <= 30
                and width * height <= 832 * 480 and not input_video.streams.audio):
            raise ValueError("Choose a silent, short Studio sample of up to 180 native frames at 480p.")
        duration = Fraction(source_frames, native_rate)
        target_frames = round(fps * duration)
        stream.codec_context.thread_count = 1
        graph = av.filter.Graph()
        graph.threads = 1
        graph.link_nodes(graph.add_buffer(template=stream), graph.add(
            "minterpolate", f"fps={fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1",
        ), graph.add("buffersink"))
        graph.configure()
        coded = output.add_stream("libx264", rate=fps)
        coded.codec_context.width, coded.codec_context.height = width, height
        coded.codec_context.pix_fmt = "yuv420p"
        coded.codec_context.thread_count = 1
        coded.codec_context.options = {"preset": "veryfast", "crf": "19"}
        written = 0

        def drain():
            nonlocal written
            while written < target_frames:
                try:
                    frame = graph.pull()
                except (av.error.BlockingIOError, av.error.EOFError):
                    return
                frame.pts = written
                frame.time_base = Fraction(1, fps)
                for packet in coded.encode(frame):
                    output.mux(packet)
                written += 1

        first_pts = None
        last_frame = None
        for frame in input_video.decode(video=0):
            if first_pts is None:
                first_pts = frame.pts
            frame.pts -= first_pts
            graph.push(frame)
            drain()
            last_frame = frame
        step = round(1 / (native_rate * stream.time_base))
        # Supply visual context after the last source frame, then keep
        # exactly the requested number of frames in the output.
        for _ in range(3):
            last_frame.pts += step
            graph.push(last_frame)
            drain()
        for packet in coded.encode():
            output.mux(packet)
    if written != target_frames:
        raise RuntimeError("The motion filter did not generate the required number of frames.")
    with av.open(str(target)) as verified:
        previous, decoded = -1, 0
        for frame in verified.decode(video=0):
            if frame.pts <= previous or (frame.width, frame.height) != (width, height):
                raise RuntimeError("The interpolated output failed its dimensions or timestamp check.")
            previous = frame.pts
            decoded += 1
        if decoded != written:
            raise RuntimeError("The interpolated output failed its frame and timestamp check.")
    return {"pyav_version": av.__version__, "cpu_filter": "FFmpeg motion-compensated interpolation",
            "native_rate": float(native_rate), "interpolated_rate": fps, "source_frames": source_frames,
            "fully_decoded_frames": written, "width": width, "height": height,
            "source_duration_seconds": float(duration), "output_duration_seconds": written / fps,
            "elapsed_seconds": round(time.monotonic() - started, 3), "bytes": target.stat().st_size,
            "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--fps", type=int, default=60, choices=(30, 60))
    args = parser.parse_args()
    if args.target.exists():
        parser.error("Choose a new MP4 output path.")
    print(json.dumps(interpolate(args.source, args.target, args.fps), indent=2))


if __name__ == "__main__":
    main()
