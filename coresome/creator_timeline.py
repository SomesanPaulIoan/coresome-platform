"""Frame-based edit decisions. Media paths and dimensions come from the workspace, never the client."""
import math
import os
import re
from contextlib import ExitStack
from fractions import Fraction
from pathlib import Path
from uuid import UUID

if __package__:
    from . import creator_media as media
else:
    import creator_media as media

SOUND = ("music", "voice", "effects", "ambience", "audio")
TRACKS = ("video", "overlay", "title", "caption", *SOUND)
LIMIT = 300
MAX_CLIPS = 240


def number(value, lower, upper, *, integer=True):
    if (type(value) not in ((int,) if integer else (int, float))
            or not lower <= value <= upper or not math.isfinite(value)):
        raise ValueError(f"Choose a value between {lower} and {upper}.")
    return value


def choice(value, options):
    if value not in options:
        raise ValueError("Unsupported track or clip option.")
    return value


def flag(value):
    if type(value) is not bool:
        raise ValueError("Invalid track switch.")
    return value


def key(value):
    if not isinstance(value, str) or str(UUID(value, version=4)) != value:
        raise ValueError("Invalid clip identity.")
    return value


def filename(name, extensions):
    if (not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9._ -]{0,180}", name, re.I)
            or Path(name).suffix.lower() not in extensions):
        raise ValueError("Choose a supported file from workspace Inputs.")
    return name


def validate(document, resolve, *, source_clock=False):
    if not isinstance(document, dict) or type(document.get("schema")) is not int or document.get("schema") != 1:
        raise ValueError("This timeline needs a compatible editor.")
    fps = number(document.get("fps"), 1, 60)
    choice(fps, (16, 24, 25, 30) if source_clock else (16, 24, 30))
    tracks = document.get("tracks", {})
    clips = document.get("clips")
    if (not isinstance(tracks, dict) or not set(tracks) <= set(TRACKS)
            or not isinstance(clips, list) or len(clips) > MAX_CLIPS):
        raise ValueError("Use up to 240 clips on the supported tracks.")
    result = {"schema": 1, "fps": fps, "tracks": {}, "clips": []}
    for track, props in tracks.items():
        if not isinstance(props, dict):
            raise ValueError("Invalid track properties.")
        result["tracks"][track] = dict(muted=flag(props.get("muted", False)),
                                      solo=flag(props.get("solo", False)),
                                      gain=number(props.get("gain", 1), 0, 2, integer=False))
    seen = set()
    for item in clips:
        if not isinstance(item, dict):
            raise ValueError("Invalid timeline entry.")
        uid = key(item.get("id"))
        if uid in seen:
            raise ValueError("Duplicate timeline clip.")
        seen.add(uid)
        track = choice(item.get("track"), TRACKS)
        at = number(item.get("at"), 0, LIMIT * fps - 1)
        duration = number(item.get("duration"), 1, LIMIT * fps - at)
        clip = dict(id=uid, track=track, at=at, duration=duration,
                    fadeIn=number(item.get("fadeIn", 0), 0, duration),
                    fadeOut=number(item.get("fadeOut", 0), 0, duration))
        if clip["fadeIn"] + clip["fadeOut"] > duration:
            raise ValueError("Fades must fit the clip.")
        if track in SOUND:
            clip.update(file=filename(item.get("file"), media.AUDIO_FORMATS),
                        offset=number(item.get("offset", 0), 0, LIMIT * fps),
                        gain=number(item.get("gain", 1), 0, 2, integer=False),
                        loop=flag(item.get("loop", False)), normalize=flag(item.get("normalize", False)))
        else:
            clip.update(x=number(item.get("x", 50), 0, 100, integer=False),
                        y=number(item.get("y", 85 if track == "caption" else 50), 0, 100, integer=False),
                        opacity=number(item.get("opacity", 1), 0, 1, integer=False))
            if track in ("title", "caption"):
                text = item.get("text")
                if not isinstance(text, str) or not text.strip() or len(text) > 160 or len(text.splitlines()) > 4:
                    raise ValueError("Enter up to 160 characters in four lines.")
                color = item.get("color", "#ffffff")
                if not isinstance(color, str) or not re.fullmatch("#[0-9a-fA-F]{6}", color):
                    raise ValueError("Choose a text color.")
                clip.update(text=text, color=color, size=number(item.get("size", 6), 1, 22),
                            align=choice(item.get("align", "center"), ("left", "center", "right")))
            else:
                clip["scale"] = number(item.get("scale", 100), 5, 150, integer=False)
                if track == "overlay" and item.get("file"):
                    clip["file"] = filename(item.get("file"), (".png", ".jpg", ".jpeg", ".webp"))
                else:
                    source = resolve(key(item.get("asset")))
                    if source["kind"] not in ("video", "import", "assembly", "timeline") or source["state"] != "completed":
                        raise ValueError("Choose a completed video from this workspace.")
                    output = source["output"]
                    speed = number(item.get("speed", 1), 0, 4, integer=False)
                    choice(speed, (0, .5, 1, 1.5, 2, 4))
                    offset = number(item.get("offset", 0), 0, output["frames"] - 1, integer=False)
                    if offset + (duration - 1) * speed * output["fps"] / fps >= output["frames"]:
                        raise ValueError("Trim the clip to fit its source media.")
                    if "framing" in item:
                        clip["framing"] = choice(item["framing"], ("contain", "cover"))
                    clip.update(asset=source["id"], offset=offset, speed=speed,
                                dissolve=number(item.get("dissolve", 0), 0, min(duration, 3 * fps)))
        result["clips"].append(clip)
    result["clips"].sort(key=lambda c: (TRACKS.index(c["track"]), c["at"]))
    for track in TRACKS:
        previous = None
        for clip in (c for c in result["clips"] if c["track"] == track):
            if track not in SOUND:
                overlap = max(0, previous["at"] + previous["duration"] - clip["at"]) if previous else 0
                if overlap != clip.get("dissolve", 0) or (overlap and (
                        overlap >= clip["duration"] or overlap + previous.get("dissolve", 0) >= previous["duration"])):
                    raise ValueError("Move overlapping clips apart or set a matching dissolve.")
            previous = clip
    # Limit simultaneous HTML media players and audio work even for overlapping edits.
    events = sorted((tick, delta) for clip in result["clips"] if clip["track"] in SOUND
                    for tick, delta in [(clip["at"], 1), (clip["at"]+clip["duration"], -1)])
    active = 0
    for _, delta in events:
        active += delta
        if active > 12:
            raise ValueError("Mix up to twelve overlapping audio clips.")
    return result


def duration(document):
    return max((c["at"] + c["duration"] for c in document["clips"]), default=0)


def render_settings(project, resolve, title, options, *, enhanced=False):
    document = validate(project.get("timeline"), resolve, source_clock=enhanced)
    clock = document["fps"]
    frames = duration(document)
    if not frames:
        raise ValueError("Add clips to the timeline before exporting.")
    canvas = project["canvas"]
    width, height = canvas["output_width"], canvas["output_height"]
    w, h = {"landscape": (16, 9), "vertical": (9, 16), "square": (1, 1)}.get(options["preset"], (width, height))
    edge = options["resolution"] or min(width, height)
    size = tuple(round(n * edge / min(w, h) / 2) * 2 for n in (w, h))
    rate = options["fps"] or clock
    if not enhanced and (rate > 30 or edge > 1080 or max(size) > 2560):
        raise ValueError("Choose a timeline output up to 1080p and 30 fps.")
    def ms(ticks):
        return round(ticks * 1000 / clock)
    audio, captions, sources, layers = [], [], {}, []
    solo = any(t.get("solo") for k, t in document["tracks"].items() if k in SOUND)
    decode_budget = 0
    for clip in document["clips"]:
        track = clip["track"]
        props = document["tracks"].get(track, {})
        if props.get("muted"):
            continue
        if track in SOUND:
            if solo and not props.get("solo"):
                continue
            audio.append(dict(file=clip["file"], kind="narration" if track == "voice" else "background",
                              volume=clip["gain"] * props.get("gain", 1), offset_ms=ms(clip["at"]),
                              length_ms=ms(clip["duration"]), trim_ms=ms(clip["offset"]),
                              fade_in_ms=ms(clip["fadeIn"]), fade_out_ms=ms(clip["fadeOut"]),
                              loop=clip["loop"], normalize=clip["normalize"]))
            decode_budget += ms(clip["duration"] + clip["offset"])
            continue
        if track == "caption":
            captions.append(dict(text=clip["text"], start_ms=ms(clip["at"]), end_ms=ms(clip["at"] + clip["duration"])))
            if not options["burn"]:
                continue
        if clip.get("asset"):
            output = resolve(clip["asset"])["output"]
            sources[clip["asset"]] = {k: output[k] for k in ("filename", "width", "height", "frames", "fps")}
            decode_budget += int(clip["offset"] / output["fps"] * 1000)
        layers.append(clip)
    if decode_budget > 1800000 or len(audio) > 64:
        raise ValueError("Reduce the number or source lengths of the edits in this export.")
    return dict(title=title, project_id=project["id"], project_version=project["version"],
                output_width=size[0], output_height=size[1], fps=rate, length=max(1, round(Fraction(frames * rate, clock))),
                layers=layers, sources=sources, clock=clock, edit=dict(audio=audio, captions=captions,
                burn=options["burn"], crf=19 if options["quality"] == "high" else 24))


def prepare_reference(image, settings):
    """Fit the entire picture inside the portion that survives the native-to-media crop."""
    native = settings["width"], settings["height"]
    if settings.get("framing") != "contain" or settings["fit"] != "fit":
        return media.fit_reference(image, native, settings["fit"])
    if settings.get("handoff") and not settings["handoff"]["converted"] and image.size == native:
        return image
    from PIL import Image
    visible = settings["output_width"], settings["output_height"]
    fitted = media.fit_reference(image, visible, "fit")
    if visible == native:
        return fitted
    if any(v > n for v, n in zip(visible, native)):
        raise ValueError("Choose a compatible reference size.")
    canvas = Image.new("RGB", native)
    canvas.paste(fitted, tuple((n - v) // 2 for n, v in zip(native, visible)))
    return canvas


class Reader:
    def __init__(self, path, source):
        import av
        self.stack = ExitStack()
        try:
            file = self.stack.enter_context(media.open_owned(path, filename(source["filename"], (".mp4",))))
            if os.fstat(file.fileno()).st_size > media.MAX_MEDIA_BYTES:
                raise ValueError("Video exceeds the source limit.")
            container = self.stack.enter_context(av.open(file, format="mov", options={"protocol_whitelist": "pipe"}))
            stream, = container.streams.video
            stream.codec_context.thread_count = 1
            if (stream.codec_context.name != "h264" or stream.frames != source["frames"] or
                    (stream.width, stream.height, stream.average_rate) != (source["width"], source["height"], source["fps"])):
                raise ValueError("Source video changed. Check the original file.")
            self.expected = source
            self.frames = container.decode(video=0)
            self.index = -1
            self.image = None
        except BaseException:
            self.stack.close()
            raise

    def frame(self, index, check):
        while self.index < index:
            check()
            frame = next(self.frames, None)
            if frame is None:
                raise ValueError("A source video ended before its trim point.")
            self.index += 1
            if ((frame.width,frame.height) != (self.expected["width"],self.expected["height"])
                    or frame.pts is None or frame.pts * frame.time_base * self.expected["fps"] != self.index):
                raise ValueError("Source frames changed. Check the original file.")
            if self.index == index:
                self.image = frame.to_image()
        return self.image


def position(clip, source, local, clock):
    """Only sample the half-open, trimmed source interval of this layer."""
    step = Fraction(str(clip["speed"])) * source["fps"] / clock
    start = Fraction(str(clip["offset"]))
    point = start + local * step
    last = min(source["frames"] - 1, math.ceil(start + clip["duration"] * step) - 1)
    if not step:
        return int(start), Fraction(0)
    return min(int(point), last), point % 1 if int(point) < last else Fraction(0)


def scene_cut(a, b):
    # Conservative guard for embedded edits. Timeline cuts always have separate readers.
    import numpy as np
    left, right = (np.array(x.resize((64, 36)), dtype=np.int16) for x in (a, b))
    diff = np.abs(left - right)
    return diff.mean() >= 32 or (diff.max(axis=2) > 52).mean() > .38


def enhanced_layer(reader, clip, source, local, clock, engine, check):
    index, part = position(clip, source, local, clock)
    if not engine.motion:
        part = Fraction(0)
    if getattr(reader, "pair_index", -1) != index:
        reader.left = reader.frame(index, check)
        reader.right = reader.processed = None
        reader.pair_index = index
    if part:
        if reader.right is None:
            reader.right = reader.frame(index+1, check)
            reader.cut = scene_cut(reader.left, reader.right)
        if not reader.cut:
            return engine.render(reader.left, reader.right, part)
        engine.metrics["cut_holds"] += 1
    if reader.processed is None:
        reader.processed = engine.render(reader.left) if engine.spatial else reader.left
    return reader.processed


def composite(settings, base, outputs, check, *, engine=None, indices=None):
    """Keep only the active readers and a single frame per layer, including during dissolves."""
    import av
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    size = width, height = settings["output_width"], settings["output_height"]
    readers, graphics = {}, {}
    try:
        for index in (range(settings["length"]) if indices is None else indices):
            check()
            moment = Fraction(index * settings["clock"], settings["fps"])
            image = Image.new("RGB", size)
            active = [c for c in settings["layers"] if c["at"] <= moment < c["at"] + c["duration"]]
            ids = {c["id"] for c in active}
            for uid in set(readers) - ids:
                readers.pop(uid).stack.close()
            for uid in set(graphics) - ids:
                del graphics[uid]
            for clip in active:
                uid, local = clip["id"], moment - clip["at"]
                alpha = clip["opacity"]
                for fade, position in ((clip["fadeIn"], local), (clip["fadeOut"], clip["duration"] - local),
                                       (clip.get("dissolve"), local)):
                    if fade:
                        alpha *= min(1, float(position / fade))
                center = (round(clip["x"] * width / 100), round(clip["y"] * height / 100))
                if clip.get("asset"):
                    source = settings["sources"][clip["asset"]]
                    if uid not in readers:
                        readers[uid] = Reader(outputs, source)
                    if engine is not None:
                        layer = enhanced_layer(readers[uid], clip, source, local, settings["clock"], engine, check)
                    else:
                        frame = math.floor(clip["offset"] + float(local) * source["fps"] * clip["speed"] / settings["clock"])
                        layer = readers[uid].frame(min(frame, source["frames"] - 1), check)
                    bounds = tuple(round(v * clip["scale"] / 100) for v in size)
                    layer = (ImageOps.contain if clip.get("framing") == "contain" else ImageOps.fit)(layer, bounds)
                elif uid in graphics:
                    layer = graphics[uid]
                elif clip.get("file"):
                    with media.open_owned(base, "input", clip["file"]) as file:
                        layer = media.decode_reference(file, alpha=True)
                    w = round(width * clip["scale"] / 100)
                    layer.thumbnail((w, height))
                    graphics[uid] = layer
                else:
                    layer = Image.new("RGBA", size)
                    draw = ImageDraw.Draw(layer)
                    font = ImageFont.load_default(size=max(8, round(height * clip["size"] / 100)))
                    anchor = {"left": "lm", "center": "mm", "right": "rm"}[clip["align"]]
                    draw.multiline_text(center, clip["text"], font=font, anchor=anchor, align=clip["align"],
                                        fill=clip["color"], stroke_width=1, stroke_fill="#111111")
                    graphics[uid] = layer
                offset = (0, 0) if "text" in clip else (center[0] - layer.width // 2, center[1] - layer.height // 2)
                if layer.mode == "RGBA":
                    mask = layer.getchannel("A").point(lambda v: round(v * alpha))
                else:
                    mask = Image.new("L", layer.size, round(255 * alpha)) if alpha < 1 else None
                image.paste(layer, offset, mask)
            yield av.VideoFrame.from_image(image).reformat(format="yuv420p")
    finally:
        for reader in readers.values():
            reader.stack.close()


def ordered_frames(settings, base, outputs, check, engines):
    """One bounded reader per lane. Only stateless, pairwise inference can use this schedule."""
    from concurrent.futures import ThreadPoolExecutor

    count = min(settings["length"], len(engines))
    if not 1 <= count <= 5:
        raise ValueError("Invalid number of video workers.")
    if count == 1:
        yield from composite(settings, base, outputs, check, engine=engines[0])
        return
    # Each lane traverses the same edit with monotonic source timestamps.
    # No per-segment clock rebasing, out-of-order muxing or cross-cut pair.
    streams = [composite(settings, base, outputs, check, engine=engines[i],
                         indices=range(i, settings["length"], count)) for i in range(count)]
    try:
        with ThreadPoolExecutor(max_workers=count, thread_name_prefix="studio-frame") as pool:
            pending = [pool.submit(next, stream) for stream in streams]
            for index in range(settings["length"]):
                check()
                lane = index % count
                frame = pending[lane].result()
                if index + count < settings["length"]:
                    pending[lane] = pool.submit(next, streams[lane])
                yield frame
    finally:
        for stream in streams:
            stream.close()


def waveform(root, name):
    """Fixed-resolution mono display envelope. Each decoded block is discarded immediately."""
    import av
    import numpy as np
    name = filename(name, media.AUDIO_FORMATS)
    peaks, time = [], 0.0
    remainder = np.empty(0, dtype=np.float32)
    with media.open_owned(root, "input", name) as source:
        if os.fstat(source.fileno()).st_size > media.MAX_AUDIO_BYTES:
            raise ValueError("Choose audio up to 32 MiB.")
        with av.open(source, format=media.AUDIO_FORMATS[Path(name).suffix.lower()],
                     options={"protocol_whitelist": "pipe", "enable_drefs": "0"}) as audio:
            if len(audio.streams) != 1 or len(audio.streams.audio) != 1:
                raise ValueError("Choose a single audio stream.")
            stream = audio.streams.audio[0]
            stream.codec_context.thread_count = 1
            resample = av.AudioResampler(format="fltp", layout="mono", rate=8000)
            for block in audio.decode(stream):
                if not 8000 <= block.sample_rate <= 192000 or not 1 <= len(block.layout.channels) <= 8:
                    raise ValueError("Choose a standard audio rate and channel layout.")
                time += block.samples / block.sample_rate
                if time > LIMIT or len(peaks) > 31000:
                    raise ValueError("Use up to five minutes of audio.")
                for frame in resample.resample(block):
                    data = np.abs(frame.to_ndarray().ravel())
                    if not np.isfinite(data).all():
                        raise ValueError("Invalid samples.")
                    joined = np.concatenate((remainder, data))
                    used = len(joined) // 80 * 80
                    peaks.extend(joined[:used].reshape(-1, 80).max(axis=1).tolist())
                    remainder = joined[used:].copy()
    if len(remainder):
        peaks.append(float(remainder.max()))
    if not peaks:
        raise ValueError("The audio stream is empty.")
    step = math.ceil(len(peaks) / 600)
    return dict(seconds=round(time, 5), peaks=[round(min(1., max(peaks[i:i+step])), 3)
                                             for i in range(0, len(peaks), step)])


def import_video(base, name, target, stage, check):
    """Normalize an MP4 video stream through the same bounded encoder as generated media."""
    import av
    with media.open_owned(base, "input", filename(name, (".mp4",))) as file:
        if not 0 < os.fstat(file.fileno()).st_size <= media.MAX_MEDIA_BYTES:
            raise ValueError("Choose an MP4 up to 128 MiB.")
        with av.open(file, format="mov", options={"protocol_whitelist": "pipe", "enable_drefs": "0"}) as container:
            video, = container.streams.video
            video.codec_context.thread_count = 1
            # Deployed PyAV exposes AVRational. Match exactly before doing
            # arithmetic so fractional rates can never be silently rounded.
            rate = next((n for n in (16, 24, 25, 30) if video.average_rate == n), None)
            size = video.width, video.height
            if (video.codec_context.name != "h264" or rate is None
                    or min(size) < 64 or max(size) > 1920 or any(n % 2 for n in size)
                    or not 1 <= video.frames <= 120 * rate):
                raise ValueError("Choose constant 16, 24, 25 or 30 fps H.264 video up to 1920 px and two minutes.")
            def frames():
                for index, frame in enumerate(container.decode(video=0)):
                    check()
                    if (index >= video.frames or (frame.width, frame.height) != size or frame.pts is None
                            or abs(frame.pts * frame.time_base - index / rate) > Fraction(1, 1000)):
                        raise ValueError("The source video has inconsistent frames or timestamps.")
                    if index == 0:
                        frame.to_image().save(stage / "start-frame.png")
                    if index == video.frames-1:
                        frame.to_image().save(stage / "last-frame.png")
                    yield frame.reformat(format="yuv420p")
            return media.encode_mp4([], target, size, rate, check, composition=(video.frames, frames()))
