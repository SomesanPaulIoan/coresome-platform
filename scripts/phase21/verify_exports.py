#!/usr/bin/env python3
"""Independently decode both demo exports and measure assembly scaling."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import av
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coresome.creator_media import encode_mp4


def verify(path, expected_count, contact_indices=()):
    contacts = []
    with av.open(str(path)) as clip:
        stream = clip.streams.video[0]
        if stream.codec_context.name != "h264" or clip.streams.audio:
            raise ValueError(f"{path.name} has an unexpected codec or audio stream.")
        assert stream.average_rate == 24
        frames = 0
        for index, frame in enumerate(clip.decode(video=0)):
            assert (frame.width, frame.height, frame.format.name) == (468, 832, "yuv420p")
            if index in contact_indices:
                thumb = frame.to_image()
                thumb.thumbnail((200, 320))
                contacts.append((index, thumb))
            frames += 1
        assert frames == expected_count
        duration = stream.duration * stream.time_base
        assert abs(float(duration) - expected_count / 24) < 0.00001
    with path.open("rb") as stream:
        return {
            "frames": frames, "fps": 24, "width": 468, "height": 832, "seconds": float(duration),
            "bytes": path.stat().st_size, "digest": hashlib.file_digest(stream, "sha256").hexdigest(),
        }, contacts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--media", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    vertical, _ = verify(args.media / "vertical.mp4", 49)
    source = args.media / "connected.mp4"
    sequence, contacts = verify(source, 179, (0, 48, 49, 97, 98, 178))
    cell = 192
    sheet = Image.new("RGB", (cell * len(contacts), 356), "#09111e")
    labels = ImageDraw.Draw(sheet)
    for position, (frame, preview) in enumerate(contacts):
        sheet.paste(preview, (position * cell + (cell - preview.width) // 2, 8))
        labels.text((position * cell + 10, 333), f"Frame {frame + 1} · {frame / 24:.2f} s", fill="white")
    sheet.save(args.output / "continuity-contact-sheet.jpg", quality=89)
    assembly = []
    with tempfile.TemporaryDirectory(prefix="coresome-phase21-exports-") as directory:
        for repetitions in (2, 4, 8):
            target = Path(directory) / "scale.mp4"
            result = encode_mp4([(source, (468, 832), 179, 24)] * repetitions, target,
                                (468, 832), 24, lambda: None)
            decoded, _ = verify(target, 179 * repetitions)
            assembly.append({**result, "independent_decoded_frames": decoded["frames"], "repeated_sources": repetitions})
            target.unlink()
    record = {"vertical": vertical, "connected": sequence, "assembly_scale": assembly,
              "scale_method": "Repeated the measured 179-frame source; did not run additional model inference."}
    (args.output / "export-verification.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
