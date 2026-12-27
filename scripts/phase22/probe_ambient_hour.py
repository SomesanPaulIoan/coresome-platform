#!/usr/bin/env python3
"""Verify one hour of bounded video and AAC looping in the creative image."""

import argparse
import json
import shutil
import sys
import time
from fractions import Fraction
from pathlib import Path

import av

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coresome import creator_media as media


FPS = 24
SIZE = (360, 640)
SOURCE_SECONDS = 30


def prepare(source, root):
    trimmed = root / "native.mkv"
    audio = root / "input" / "authorized-mix.m4a"
    audio.parent.mkdir()
    with av.open(str(source)) as incoming, av.open(str(trimmed), "w") as video, av.open(str(audio), "w") as mix:
        original = incoming.streams.video[0]
        original.thread_type = "AUTO"
        original.codec_context.thread_count = 2
        out = video.add_stream("ffv1", rate=FPS)
        out.width, out.height, out.pix_fmt = *SIZE, "yuv420p"
        out.codec_context.thread_count = 2
        next_frame = 0
        for frame in incoming.decode(original):
            if frame.time * FPS < next_frame:
                continue
            scaled = frame.reformat(width=SIZE[0], height=SIZE[1], format="yuv420p")
            scaled.pts = next_frame
            scaled.time_base = Fraction(1, FPS)
            for packet in out.encode(scaled):
                video.mux(packet)
            next_frame += 1
            if next_frame == SOURCE_SECONDS * FPS:
                break
        if next_frame != SOURCE_SECONDS * FPS:
            raise RuntimeError("The original scene is too short.")
        for packet in out.encode():
            video.mux(packet)
        incoming.seek(0)
        track = incoming.streams.audio[0]
        copy = mix.add_stream_from_template(track)
        for packet in incoming.demux(track):
            if packet.dts is not None:
                packet.stream = copy
                mix.mux(packet)
    sample = root / "source.mp4"
    edit = {"audio": [{"file": audio.name, "kind": "narration", "volume": 1.0, "offset_ms": 0,
                       "trim_ms": 0, "length_ms": 30000, "fade_in_ms": 0, "fade_out_ms": 0}]}
    encoded = media.encode_mp4([(trimmed, SIZE, SOURCE_SECONDS * FPS, FPS)], sample, SIZE, FPS,
                               lambda: None, edit=edit, audio_root=root)
    return sample, encoded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    mark = time.monotonic()
    sample, encoded = prepare(args.source, args.workspace)
    repeats = 3600 // SOURCE_SECONDS
    estimated = (encoded["bytes"] + 65536) * repeats + 32 * 1024**2

    def check():
        disk = shutil.disk_usage(args.workspace)
        if disk.free - estimated < disk.total // 5:
            raise RuntimeError("The local storage reserve cannot accommodate the loop.")

    check()
    output = args.workspace / "ambient-hour.mp4"
    record = media.loop_mp4(lambda: sample.open("rb"), output, repeats, encoded, check)
    with av.open(str(output)) as media_file:
        frames = 0
        last_frame = -1
        stream = media_file.streams.video[0]
        stream.codec_context.thread_count = 2
        for frame in media_file.decode(stream):
            if frame.pts <= last_frame or (frame.width, frame.height) != SIZE:
                raise RuntimeError("The video loop lost presentation order or dimensions.")
            frames += 1
            last_frame = frame.pts
        video_end = float((last_frame + round((1 / FPS) / stream.time_base)) * stream.time_base)
    with av.open(str(output)) as media_file:
        channel = media_file.streams.audio[0]
        channel.codec_context.thread_count = 1
        audio_end = max(float(frame.pts * frame.time_base) + frame.samples / frame.sample_rate
                        for frame in media_file.decode(channel))
    if frames != 3600 * FPS or abs(video_end - audio_end) > 0.05:
        raise RuntimeError("The one-hour output did not decode in sync.")
    print(json.dumps({**record, "original_generated_seconds_used": SOURCE_SECONDS, "decoded_video_frames": frames,
                      "decoded_video_end_seconds": video_end, "decoded_audio_end_seconds": audio_end,
                      "estimated_disk_bytes": estimated, "processing_and_decode_seconds": round(time.monotonic() - mark, 3)},
                     indent=2))


if __name__ == "__main__":
    main()
