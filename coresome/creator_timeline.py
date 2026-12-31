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
SPEEDS = (0, .25, .5, .75, 1, 1.5, 2, 4)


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


def source_end(item, offset, duration, step, maximum):
    """Exclusive source out survives rate changes, including fractional project ticks."""
    stop = number(item["sourceEnd"], 0, maximum, integer=False)
    # A split can leave one rounded tick on the right. Reject fabricated holds.
    if stop <= offset or (step and abs((stop - offset) / step - duration) >= 1 + 1e-7):
        raise ValueError("Check the source out point and playback speed.")
    return stop


def reframe(raw):
    """A bounded digital crop, never a request for new scene geometry."""
    if not isinstance(raw, dict) or set(raw)-{"move", "amount", "ease", "start", "end"}:
        raise ValueError("Invalid framing path.")
    start = number(raw.get("start", 0), 0, 1, integer=False)
    return dict(move=choice(raw.get("move"), ("in", "out", "left", "right", "up", "down")),
                amount=number(raw.get("amount"), 1, 25), ease=choice(raw.get("ease"), ("linear", "smooth", "accelerate", "decelerate")),
                start=start, end=number(raw.get("end", 1), start, 1, integer=False))


def crop_window(path, progress):
    """Return left, top and width as fractions of the original bounds."""
    t = path["start"] + (path["end"]-path["start"])*max(0., min(1., float(progress)))
    t = {"linear": t, "smooth": t*t*(3-2*t), "accelerate": t*t, "decelerate": t*(2-t)}[path["ease"]]
    move = path["move"]
    inset = path["amount"]/100 * {"in": t, "out": 1-t}.get(move, 1)
    return (inset*{"right": t, "left": 1-t}.get(move, .5),
            inset*{"down": t, "up": 1-t}.get(move, .5), 1-inset)


def move_layer(layer, bounds, clip, progress):
    from PIL import Image
    ratio = (min if clip.get("framing") == "contain" else max)(
        bounds[0]/layer.width, bounds[1]/layer.height)
    size = tuple(max(1, min(n, round(d*ratio))) for n, d in zip(bounds, layer.size))
    x, y, portion = crop_window(clip["reframe"], progress)
    w, h = layer.size
    view_w, view_h = min(w, bounds[0]/ratio), min(h, bounds[1]/ratio)
    left = (w-view_w)/2 + view_w*x
    top = (h-view_h)/2 + view_h*y
    box = (left, top, min(w, left+view_w*portion), min(h, top+view_h*portion))
    return layer.resize(size, Image.Resampling.LANCZOS, box=box)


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
                        offset=number(item.get("offset", 0), 0, LIMIT * fps, integer=False),
                        gain=number(item.get("gain", 1), 0, 2, integer=False),
                        loop=flag(item.get("loop", False)), normalize=flag(item.get("normalize", False)))
            if "linkedTo" in item:
                clip["linkedTo"] = key(item["linkedTo"])
            if "speed" in item:
                clip["speed"] = choice(number(item["speed"], 0, 4, integer=False), SPEEDS)
            if "sourceEnd" in item:
                clip["sourceEnd"] = source_end(item, clip["offset"], duration, clip.get("speed", 1), LIMIT * fps)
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
                    choice(speed, SPEEDS)
                    offset = number(item.get("offset", 0), 0, output["frames"], integer=False)
                    step = speed * output["fps"] / fps
                    if offset >= output["frames"] or offset + (duration - 1) * step >= output["frames"]:
                        raise ValueError("Trim the clip to fit its source media.")
                    if "sourceEnd" in item:
                        clip["sourceEnd"] = source_end(item, offset, duration, step, output["frames"])
                    if "framing" in item:
                        clip["framing"] = choice(item["framing"], ("contain", "cover"))
                    if "reframe" in item:
                        clip["reframe"] = reframe(item["reframe"])
                    clip.update(asset=source["id"], offset=offset, speed=speed,
                                dissolve=number(item.get("dissolve", 0), 0, min(duration, 3 * fps)))
        result["clips"].append(clip)
    videos = {c["id"]: c for c in result["clips"] if "asset" in c}
    linked = set()
    for c in result["clips"]:
        if "linkedTo" in c:
            video = videos.get(c["linkedTo"])
            if (not video or video["id"] in linked or c["loop"] or
                    (c["at"], c["duration"], c.get("speed", 1)) != (video["at"], video["duration"], video["speed"])):
                raise ValueError("Check the linked video and audio timing.")
            linked.add(video["id"])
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


def selection(project, resolve, clip_ids, include_sound=True):
    """Derive a delivery-only copy from a locked, version-checked project."""
    flag(include_sound)
    if clip_ids is None and include_sound:
        return project
    document = validate(project.get("timeline"), resolve)
    if clip_ids is not None:
        if not isinstance(clip_ids, list) or not 1 <= len(clip_ids) <= MAX_CLIPS:
            raise ValueError("Select one or more main video clips.")
        requested = {key(i) for i in clip_ids}
        chosen = [c for c in document["clips"] if c["id"] in requested and c["track"] == "video" and c.get("asset")]
        if len(chosen) != len(clip_ids) or document["tracks"].get("video", {}).get("muted"):
            raise ValueError("The clip selection changed. Reopen Export.")
        linked = {c["linkedTo"]: c for c in document["clips"] if c.get("linkedTo")}
        output = []
        at = 0
        # The server decides timeline order and ownership. Hard cuts only.
        for clip in chosen:
            output.append(dict(clip, at=at, dissolve=0))
            if include_sound and clip["id"] in linked:
                output.append(dict(linked[clip["id"]], at=at))
            at += clip["duration"]
        document["clips"] = output
    elif not include_sound:
        document["clips"] = [c for c in document["clips"] if c["track"] not in SOUND]
    return dict(project, timeline=document)


def _audio_plan(document):
    clock = document["fps"]
    def ms(ticks):
        return round(ticks * 1000 / clock)
    audio = []
    solo = any(t.get("solo") for k, t in document["tracks"].items() if k in SOUND)
    decode_budget = 0
    for clip in document["clips"]:
        track = clip["track"]
        props = document["tracks"].get(track, {})
        if track not in SOUND or props.get("muted"):
            continue
        if clip.get("speed") == 0 or (solo and not props.get("solo")):
            continue
        audio.append(dict(file=clip["file"], kind="narration" if track == "voice" else "background",
                          volume=clip["gain"] * props.get("gain", 1), offset_ms=ms(clip["at"]),
                          length_ms=ms(clip["duration"]), trim_ms=ms(clip["offset"]),
                          fade_in_ms=ms(clip["fadeIn"]), fade_out_ms=ms(clip["fadeOut"]),
                          loop=clip["loop"], normalize=clip["normalize"]))
        # Milliseconds remain presentation metadata. Use absolute sample positions for
        # consecutive trims so independently rounded millisecond values cannot drift.
        def samples(t):
            return round(t * media.AUDIO_RATE / clock)
        speed = clip.get("speed", 1)
        stop = clip.get("sourceEnd", clip["offset"] + speed * clip["duration"])
        if stop > LIMIT * clock and speed != 1:
            raise ValueError("Shorten the retimed audio source.")
        audio[-1].update(speed=speed, start_sample=samples(clip["at"]),
                         end_sample=samples(clip["at"] + clip["duration"]),
                         trim_sample=samples(clip["offset"]),
                         source_samples=max(1, samples(stop) - samples(clip["offset"])))
        decode_budget += ms(stop)
    if decode_budget > 1800000 or len(audio) > 64:
        raise ValueError("Reduce the number or source lengths of the edits in this export.")
    return audio, decode_budget


def mix_settings(project, resolve, title):
    document = validate(project.get("timeline"), resolve)
    tracks, _ = _audio_plan(document)
    if not any(t["volume"] > 0 for t in tracks):
        raise ValueError("Add or unmute audio in the selected range.")
    return dict(title=title, project_id=project["id"], project_version=project["version"],
                tracks=tracks, ticks=duration(document), clock=document["fps"])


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
    audio, decode_budget = _audio_plan(document)
    captions, sources, layers = [], {}, []
    for clip in document["clips"]:
        track = clip["track"]
        if track in SOUND or document["tracks"].get(track, {}).get("muted"):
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
    if decode_budget > 1800000:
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


def position(clip, source, local, clock, *, final=False):
    """Only sample the half-open, trimmed source interval of this layer."""
    step = Fraction(str(clip["speed"])) * source["fps"] / clock
    start = Fraction(str(clip["offset"]))
    point = start + local * step
    stop = Fraction(str(clip["sourceEnd"])) if "sourceEnd" in clip else start + clip["duration"] * step
    last = max(int(start), min(source["frames"] - 1, math.ceil(stop - Fraction(1, 10**8)) - 1))
    if not step:
        return int(start), Fraction(0)
    if final and local > 0:
        return last, Fraction(0)
    # Normalize tiny errors from a fractional frame offset saved by the browser.
    if abs(point-round(point)) < Fraction(1, 10**8):
        point = Fraction(round(point))
    return min(int(point), last), point % 1 if int(point) < last else Fraction(0)


def scene_cut(a, b):
    # Conservative guard for embedded edits. Timeline cuts always have separate readers.
    import numpy as np
    left, right = (np.array(x.resize((64, 36)), dtype=np.int16) for x in (a, b))
    diff = np.abs(left - right)
    if diff.mean() >= 32 or (diff.max(axis=2) > 52).mean() > .38:
        return True
    # Detect dark, low-contrast edits. A histogram shift alone can also be a
    # gradual fade, so require a simultaneous collapse in spatial correlation.
    if diff.mean() < 5:
        return False
    x,y = (im.mean(axis=2) for im in (left,right))
    x -= x.mean()
    y -= y.mean()
    energy = float(np.sqrt((x*x).sum() * (y*y).sum()))
    return bool(energy and (x*y).sum() < .18*energy)


def motion_position(clip, source, local, clock, stride, last_time):
    """Keep subframes moving through the last pair without sampling outside the trim."""
    at = position(clip, source, local, clock)
    if not clip["speed"] or local <= 0 or last_time <= local:
        return at
    step = Fraction(str(clip["speed"])) * source["fps"] / clock
    start = Fraction(str(clip["offset"]))
    last, _ = position(clip, source, last_time, clock, final=True)
    # There is no following neighbour after the last source picture. Only
    # redistribute synthetic samples if two delivery ticks would use it.
    if last <= int(start) or start+(last_time-stride)*step < last-Fraction(1,10**8):
        return at
    anchor = max(start, last-1)
    point = start + local*step
    if point <= anchor:
        return at
    part = (point-anchor)/(start+last_time*step-anchor)
    return last-1, anchor-(last-1)+part*(last-anchor)


def enhanced_layer(reader, clip, source, local, clock, engine, check, *, final=False, delivery=None):
    natural = position(clip, source, local, clock, final=final)
    index, part = natural
    if engine.motion and delivery and not final:
        index, part = motion_position(clip, source, local, clock, *delivery)
    if not engine.motion:
        part = Fraction(0)
    if getattr(reader, "pair_index", -1) != index:
        reader.left = reader.frame(index, check)
        reader.right = reader.processed = None
        reader.pair_index = index
    if part:
        if reader.right is None:
            reader.right = reader.frame(index+1, check)
            import numpy as np
            reader.duplicate = np.array_equal(np.asarray(reader.left), np.asarray(reader.right))
            reader.cut = not reader.duplicate and scene_cut(reader.left, reader.right)
        if not reader.cut and not reader.duplicate:
            return engine.render(reader.left, reader.right, part)
        if reader.cut and natural[0] > index:
            # Never move an embedded cut to the final delivery tick.
            engine.metrics["cut_holds"] = engine.metrics.get("cut_holds", 0) + 1
            return engine.render(reader.right) if engine.spatial else reader.right
        metric = "duplicate_holds" if reader.duplicate else "cut_holds"
    else:
        point = Fraction(str(clip["offset"])) + local * Fraction(str(clip["speed"])) * source["fps"] / clock
        metric = "endpoint_holds" if point > index and engine.motion and not final else "source_samples"
    engine.metrics[metric] = engine.metrics.get(metric, 0) + 1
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
                for fade, elapsed in ((clip["fadeIn"], local), (clip["fadeOut"], clip["duration"] - local),
                                       (clip.get("dissolve"), local)):
                    if fade:
                        alpha *= min(1, float(elapsed / fade))
                center = (round(clip["x"] * width / 100), round(clip["y"] * height / 100))
                if clip.get("asset"):
                    source = settings["sources"][clip["asset"]]
                    if uid not in readers:
                        readers[uid] = Reader(outputs, source)
                    # At fast rates a naive floor skips the last source picture. Pin the
                    # first and last *delivered* samples even when delivery and edit clocks differ.
                    stride = Fraction(settings["clock"], settings["fps"])
                    first = local < stride
                    final = not first and (index == settings["length"]-1 or local + stride >= clip["duration"])
                    if first:
                        local = Fraction(0)
                    if engine is not None:
                        stop = min(settings["length"], math.ceil((clip["at"]+clip["duration"])/stride))
                        delivery = stride, (stop-1)*stride-clip["at"]
                        layer = enhanced_layer(readers[uid], clip, source, local, settings["clock"], engine,
                                               check, final=final, delivery=delivery)
                    else:
                        frame, _ = position(clip, source, local, settings["clock"], final=final)
                        layer = readers[uid].frame(frame, check)
                    bounds = tuple(round(v * clip["scale"] / 100) for v in size)
                    if "reframe" in clip:
                        progress = 1 if final else local / max(1, clip["duration"]-1)
                        layer = move_layer(layer, bounds, clip, progress)
                    else:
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
            yield av.VideoFrame.from_image(image).reformat(format="yuv420p", dst_colorspace="ITU601")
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


IMPORT_FORMATS = {".mp4": "mov", ".mov": "mov", ".webm": "matroska"}


def import_video(base, name, target, stage, check, progress=None):
    """Normalize validated CFR media. Never pass a browser filename to a demuxer."""
    import av
    import wave

    name = filename(name, tuple(IMPORT_FORMATS))
    fmt = IMPORT_FORMATS[Path(name).suffix.lower()]
    options = {"protocol_whitelist": "pipe", "enable_drefs": "0", "use_absolute_path": "0",
               "probesize": "4194304", "analyzeduration": "5000000", "max_streams": "2"}
    def movie():
        file.seek(0)
        return av.open(file, format=fmt, options=options)
    with media.open_owned(base, "input", name) as file:
        if not 0 < os.fstat(file.fileno()).st_size <= media.MAX_MEDIA_BYTES:
            raise ValueError("Choose a video up to 128 MiB.")
        with movie() as container:
            if len(container.streams.video)!=1 or len(container.streams.audio)>1 or len(container.streams)!=1+len(container.streams.audio):
                raise ValueError("Choose a single video with at most one audio track.")
            video = container.streams.video[0]
            has_audio = bool(container.streams.audio)
            codec = video.codec_context
            rate = next((n for n in (16,24,25,30) if video.average_rate == n), None)
            size = video.width, video.height
            allowed = ("h264",) if fmt=="mov" else ("vp8","vp9")
            if (codec.name not in allowed or rate is None or min(size)<64 or max(size)>1920
                    or any(n%2 for n in size) or video.frames>120*rate
                    or video.sample_aspect_ratio not in (None,1) or codec.color_trc in (16,18)):
                raise ValueError("Use square-pixel SDR H.264 MP4/MOV or VP8/VP9 WebM at constant 16, 24, 25 or 30 fps, up to 1920 px and 2 minutes.")
            meta = dict(codec=codec.name, container=Path(name).suffix.lower()[1:], audio=has_audio,
                        matrix=codec.colorspace, color_range=codec.color_range, transfer=codec.color_trc,
                        aspect=f"{size[0]//math.gcd(*size)}:{size[1]//math.gcd(*size)}")
            # WebM need not have an index or a frame count. Bound the full
            # packet scan, then require exactly that many decoded pictures.
            count, start = 0, None
            for index, packet in enumerate(container.demux(video)):
                check()
                if not packet.size:
                    continue
                count += 1
                if count>120*rate or index>120*rate or packet.pts is None:
                    raise ValueError("Invalid video timestamps or duration over two minutes.")
                stamp = packet.pts*video.time_base
                start = stamp if start is None else min(stamp,start)
            if not count or video.frames not in (0,count) or abs(start)>1:
                raise ValueError("Invalid video length or start time.")
        edit = {}
        if has_audio:
            audio_dir = stage/"input"
            audio_dir.mkdir(mode=0o700)
            with movie() as container, wave.open(str(audio_dir/"source.wav"),"wb") as wav:
                audio = container.streams.audio[0]
                stream = audio.codec_context
                stream.thread_count = 1
                if (stream.name not in ("aac","opus","vorbis","pcm_s16le")
                        or not 8000 <= stream.sample_rate <= 96000 or not 1<=stream.channels<=2):
                    raise ValueError("Use mono or stereo AAC, Opus, Vorbis or 16-bit PCM audio.")
                meta["audio_codec"] = stream.name
                meta["channels"] = stream.channels
                wav.setparams((2,2,media.AUDIO_RATE,0,"NONE",""))
                resampler = av.AudioResampler(format="s16",layout="stereo",rate=media.AUDIO_RATE)
                cursor, skip, first = None, 0, True
                def write(samples):
                    nonlocal skip
                    for block in samples:
                        remove = min(skip,block.samples)
                        skip -= remove
                        wav.writeframesraw(block.to_ndarray().tobytes()[4*remove:])
                        if wav.tell()>121*media.AUDIO_RATE:
                            raise ValueError("Audio exceeds the import limit.")
                for frame in container.decode(audio=0):
                    check()
                    if frame.pts is None or frame.sample_rate != stream.sample_rate or len(frame.layout.channels)>2:
                        raise ValueError("Audio timestamps or layout changed.")
                    t = frame.pts*frame.time_base-start
                    if first:
                        first = False
                        if abs(t)>1:
                            raise ValueError("The audio start differs from the video by more than a second.")
                        lead = round(t*media.AUDIO_RATE)
                        skip = max(0,-lead)
                        wav.writeframesraw(bytes(4*max(0,lead)))
                        cursor = t
                    if abs(t-cursor)>Fraction(3,1000):
                        raise ValueError("The audio timeline is discontinuous. Normalize it before import.")
                    cursor += Fraction(frame.samples,frame.sample_rate)
                    write(resampler.resample(frame))
                write(resampler.resample(None))
                if not wav.tell() or abs(wav.tell()/media.AUDIO_RATE-count/rate)>.1:
                    raise ValueError("The audio and video durations differ. Trim them to the same length.")
            edit["audio"] = [dict(file="source.wav", kind="background", offset_ms=0, trim_ms=0,
                                  length_ms=math.ceil(count*1000/rate),volume=1,fade_in_ms=0,
                                  fade_out_ms=0,loop=False,normalize=False)]
        with movie() as container:
            video = container.streams.video[0]
            video.codec_context.thread_count = 1
            video.codec_context.options = {"max_pixels": str(1920*1920)}
            def frames():
                for index,frame in enumerate(container.decode(video=0)):
                    check()
                    if (index>=count or (frame.width,frame.height)!=size or frame.pts is None
                            or abs(frame.pts*frame.time_base-start-Fraction(index,rate))>Fraction(1,1000)):
                        raise ValueError("Use constant frame rate video with continuous timestamps.")
                    if getattr(frame,"rotation",0) or frame.format.name not in ("yuv420p","yuvj420p"):
                        raise ValueError("Bake rotation into the picture and use 8-bit 4:2:0 video.")
                    if index==0:
                        frame.to_image().save(stage/"start-frame.png")
                    if index==count-1:
                        frame.to_image().save(stage/"last-frame.png")
                    yield frame.reformat(format="yuv420p")
            output = media.encode_mp4([],target,size,rate,check,composition=(count,frames()),edit=edit,
                                      audio_root=stage,progress=progress,filmstrip=stage/"filmstrip.png")
            output["source_info"] = meta
            return output
