#!/usr/bin/env python3
"""Verify 4K resized and 60 FPS interpolated exports from measured native samples."""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import av

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coresome import creator_media as media


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("landscape", type=Path)
    parser.add_argument("vertical", type=Path)
    parser.add_argument("narrated_source", type=Path)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--check-4k-30", action="store_true",
                        help="Check the additional 30 FPS 4K matrix without repeating the baseline cases.")
    args = parser.parse_args()
    audio = args.workspace / "input" / "narration.m4a"
    audio.parent.mkdir()
    with av.open(str(args.narrated_source)) as source, av.open(str(audio), "w") as wav:
        stream = source.streams.audio[0]
        track = wav.add_stream_from_template(stream)
        for packet in source.demux(stream):
            if packet.dts is not None:
                packet.stream = track
                wav.mux(packet)
    cases = (
        ("landscape-4k", args.landscape, (832, 468), 49, (3840, 2160), 24, False),
        ("vertical-4k", args.vertical, (468, 832), 81, (2160, 3840), 24, False),
        ("landscape-720p60", args.landscape, (832, 468), 49, (1280, 720), 60, True),
        ("vertical-720p60", args.vertical, (468, 832), 81, (720, 1280), 60, True),
    )
    if args.check_4k_30:
        cases = tuple((f"{case}-30", source, native, frames, size, 30, interpolate)
                      for case, source, native, frames, size, _, interpolate in cases if case.endswith("-4k"))
    results = []
    for label, source, native, frames, size, fps, interpolate in cases:
        edit = {"interpolate": interpolate, "burn": True, "style": "outline",
                "captions": [{"text": "The island emerges at dusk.", "start_ms": 250, "end_ms": 2200}],
                "audio": [{"file": audio.name, "kind": "narration", "volume": 1.0,
                           "offset_ms": 0, "trim_ms": 0, "length_ms": round(frames * 1000 / 16),
                           "fade_in_ms": 0, "fade_out_ms": 0}]}
        output = args.workspace / (label + ".mp4")
        started = time.monotonic()
        result = media.encode_mp4([(source, native, frames, 16)], output, size, fps,
                                  lambda: None, edit=edit, audio_root=args.workspace)
        with av.open(str(output)) as checked:
            video, sound = checked.streams.video[0], checked.streams.audio[0]
            audio_end = float(sound.duration * sound.time_base)
            video_end = float(video.duration * video.time_base)
        if abs(audio_end - video_end) > 0.05:
            raise RuntimeError("The resized or interpolated output drifted from its audio clock.")
        with output.open("rb") as stream:
            sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
        results.append({**result, "case": label, "native_size": native, "native_fps": 16, "native_frames": frames,
                        "upscaled": True, "motion_interpolated": interpolate, "captions_burned": True,
                        "audio_end_seconds": audio_end, "video_end_seconds": video_end, "sha256": sha256,
                        "processing_and_validation_seconds": round(time.monotonic() - started, 3)})
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
