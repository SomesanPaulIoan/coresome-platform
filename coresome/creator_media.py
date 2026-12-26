"""Bounded reference decoding and silent H.264 export for Creator Studio."""

import io
import os
import stat
import time
from contextlib import contextmanager
from fractions import Fraction


MAX_REFERENCE_BYTES = 16 * 1024**2
MAX_IMAGE_EDGE = 4096
MAX_MEDIA_BYTES = 128 * 1024**2


@contextmanager
def open_owned(root, *parts):
    """Read an exact regular workspace file without following nested symlinks."""
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for folder in parts[:-1]:
            child = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(file_fd, "rb") as stream:
            mode = os.fstat(stream.fileno()).st_mode
            if not stat.S_ISREG(mode):
                raise ValueError("Select a regular workspace file.")
            yield stream
    finally:
        os.close(fd)


def decode_reference(stream):
    from PIL import Image, ImageOps, UnidentifiedImageError

    data = stream.read(MAX_REFERENCE_BYTES + 1)
    if not data or len(data) > MAX_REFERENCE_BYTES:
        raise ValueError("Choose an image up to 16 MiB.")
    try:
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as image:
            if min(image.size) < 16 or max(image.size) > MAX_IMAGE_EDGE:
                raise ValueError("Image dimensions must be between 16 and 4096 pixels per side.")
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError("Choose a still image.")
            image.load()
            image = ImageOps.exif_transpose(image)
            if "A" in image.getbands() or "transparency" in image.info:
                result = Image.new("RGB", image.size)
                rgba = image.convert("RGBA")
                result.paste(rgba, mask=rgba.getchannel("A"))
            else:
                result = image.convert("RGB")
            result.info.clear()
            return result
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("The PNG, JPEG or WebP could not be decoded.") from error


def fit_reference(image, size, mode):
    from PIL import Image, ImageOps

    if image.size == size:
        return image
    if mode == "crop":
        return ImageOps.fit(image, size, method=Image.Resampling.LANCZOS)
    return ImageOps.pad(image, size, method=Image.Resampling.LANCZOS, color="black")


def _normalize_frame(frame, size):
    if (frame.width, frame.height) == size:
        return frame.reformat(format="yuv420p")
    import av
    from PIL import ImageOps

    width, height = size
    delta_x, delta_y = frame.width - width, frame.height - height
    image = frame.to_image()
    if min(delta_x, delta_y) >= 0:
        left, top = delta_x // 2, delta_y // 2
        image = image.crop((left, top, left + width, top + height))
    else:
        image = ImageOps.fit(image, size)
    return av.VideoFrame.from_image(image).reformat(format="yuv420p")


def encode_mp4(sources, target, size, fps, check, *, continuity=None):
    """Encode all frames, validate the entire export, then save the native final frame."""
    import av

    started = time.monotonic()
    count = 0
    final_frame = None
    with av.open(str(target), "w", format="mp4", options={"movflags": "+faststart"}) as mux:
        output = mux.add_stream("libx264", rate=fps)
        encoder = output.codec_context
        encoder.width, encoder.height = size
        encoder.pix_fmt = "yuv420p"
        encoder.thread_count = 2
        encoder.options = {"preset": "veryfast", "crf": "19", "maxrate": "8M", "bufsize": "16M"}
        for path, native_size, native_frames, native_fps in sources:
            segment_frames = 0
            emitted = 0
            stat_result = path.stat()
            if stat_result.st_size > MAX_MEDIA_BYTES:
                raise ValueError("A source clip exceeds the video processing limit.")
            with av.open(str(path)) as clip:
                if len(clip.streams.video) != 1:
                    raise ValueError("The source clip has an unexpected video stream.")
                video = clip.streams.video[0]
                video.codec_context.thread_count = 2
                if video.average_rate and video.average_rate != native_fps:
                    raise ValueError("The source clip has an unexpected frame rate.")
                for frame in clip.decode(video=0):
                    segment_frames += 1
                    if segment_frames > native_frames or (frame.width, frame.height) != native_size:
                        raise ValueError("The source clip does not match its saved settings.")
                    check()
                    if continuity:
                        final_frame = frame
                    normalized = _normalize_frame(frame, size)
                    target_count = round(Fraction(segment_frames * fps, native_fps))
                    while emitted < target_count:
                        normalized.pts = count
                        normalized.time_base = Fraction(1, fps)
                        for packet in output.encode(normalized):
                            mux.mux(packet)
                        emitted += 1
                        count += 1
            if segment_frames != native_frames:
                raise ValueError("The source clip could not be decoded in full.")
        for packet in output.encode():
            mux.mux(packet)
    if target.stat().st_size > MAX_MEDIA_BYTES:
        raise ValueError("The assembled output exceeds the export size limit.")
    with av.open(str(target)) as verified:
        stream = verified.streams.video[0]
        stream.codec_context.thread_count = 2
        if stream.codec_context.name != "h264" or stream.average_rate != fps or verified.streams.audio:
            raise ValueError("The MP4 format could not be verified.")
        if stream.duration is None or stream.duration * stream.time_base != Fraction(count, fps):
            raise ValueError("The MP4 duration does not match its frame count.")
        decoded = 0
        for frame in verified.decode(video=0):
            check()
            if (frame.width, frame.height) != size or frame.format.name != "yuv420p":
                raise ValueError("The MP4 dimensions or pixel format changed during export.")
            decoded += 1
        if decoded != count or count == 0:
            raise ValueError("The MP4 could not be decoded in full.")
    if continuity:
        final_frame.to_image().save(continuity, format="PNG")
    return {"width": size[0], "height": size[1], "frames": count, "fps": fps,
            "duration_seconds": count / fps, "bytes": target.stat().st_size,
            "encode_seconds": round(time.monotonic() - started, 3), "codec": "h264"}
