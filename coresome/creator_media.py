"""Bounded reference decoding and H.264 export for Creator Studio."""

import io
import os
import stat
import time
import re
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path


MAX_REFERENCE_BYTES = 16 * 1024**2
MAX_IMAGE_EDGE = 4096
MAX_MEDIA_BYTES = 128 * 1024**2
MAX_LOOP_BYTES = 4 * 1024**3
MAX_LOOP_SECONDS = 3 * 60 * 60
MAX_AUDIO_BYTES = 32 * 1024**2
AUDIO_RATE = 48000
AUDIO_FORMATS = {".wav": "wav", ".mp3": "mp3", ".flac": "flac", ".oga": "ogg", ".ogg": "ogg",
                 ".opus": "ogg", ".aac": "aac", ".m4a": "mov", ".webm": "matroska"}
# The default millisecond movie clock can truncate a partial millisecond in
# the edit list. The 48 kHz clock represents every supported video rate.
MP4_OPTIONS = {"movflags": "+faststart", "movie_timescale": "48000"}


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


def decode_reference(stream, *, alpha=False):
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
            if alpha:
                result = image.convert("RGBA")
            elif "A" in image.getbands() or "transparency" in image.info:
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


def subtitle_text(cues, *, vtt):
    def timestamp(milliseconds):
        seconds, fraction = divmod(milliseconds, 1000)
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}{'.' if vtt else ','}{fraction:03d}"

    rows = ["WEBVTT\n"] if vtt else []
    for index, cue in enumerate(cues, 1):
        value = cue["text"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        rows.append(f"{'' if vtt else str(index) + chr(10)}{timestamp(cue['start_ms'])} --> "
                    f"{timestamp(cue['end_ms'])}\n{value}\n")
    return "\n".join(rows)


def _caption_overlay(value, size, style):
    from PIL import Image, ImageDraw, ImageFont

    w, h = size
    font_size = max(15, min(w // 19, h // 18))
    font = ImageFont.load_default(size=font_size)
    padding = max(4, font_size // 3)
    layer = Image.new("RGBA", (w, max(font_size * 7, h // 6)))
    draw = ImageDraw.Draw(layer)
    rows = []
    line = ""
    for word in re.findall(r"\S+", value):
        for character in (" " + word if line else word):
            if draw.textlength(line + character, font=font) > w * 0.86 and line:
                rows.append(line.rstrip())
                line = ""
            line += character
        if len(rows) >= 5:
            break
    if line:
        rows.append(line.rstrip())
    phrase = "\n".join(rows)
    color = "#ffe58f" if style == "amber" else "#ffffff"
    x, y = w // 2, layer.height - padding
    if style == "boxed":
        bounds = draw.multiline_textbbox((x, y), phrase, font=font, anchor="md", align="center", spacing=padding)
        draw.rounded_rectangle((bounds[0] - padding, bounds[1] - padding, bounds[2] + padding, bounds[3] + padding),
                               radius=padding, fill=(0, 0, 0, 210))
    draw.multiline_text((x, y), phrase, font=font, anchor="md", align="center", spacing=padding,
                        fill=color, stroke_width=max(1, font_size // 16), stroke_fill="#111111")
    return layer


def _tempo(samples, speed, length, check):
    """WSOLA time stretch of only the selected PCM. The edit clock owns the final sample count."""
    import av
    import numpy as np

    if speed not in (.25, .5, .75, 1.5, 2, 4):
        raise ValueError("Unsupported audio speed.")
    # Keep every stage in the 0.5–2 range. Larger atempo factors can skip samples.
    factors = {.25: (.5, .5), 4: (2, 2)}.get(speed, (speed,))
    graph = av.filter.Graph()
    clock = Fraction(1, AUDIO_RATE)
    src = graph.add_abuffer(sample_rate=AUDIO_RATE, format="fltp", layout="stereo", time_base=clock)
    sink = graph.add("abuffersink")
    graph.link_nodes(src, *(graph.add("atempo", str(n)) for n in factors),
                     graph.add("aformat", "sample_fmts=fltp"), sink)
    graph.configure()
    result = np.zeros((2, length), dtype=np.float32)
    # At 48 kHz atempo uses a 2048-sample overlap window. Slowing advances
    # transients by approximately half a window per stage, scaled by later
    # stages. Align those windows instead of leaving silence at the tail.
    lead = min(round(1024 * max(0, 1/speed-1)), length//4, samples.shape[1]//2)
    pos = lead

    def drain():
        nonlocal pos
        while True:
            check()
            try:
                block = sink.pull().to_ndarray()
            except (av.error.BlockingIOError, av.error.EOFError):
                return
            size = min(block.shape[1], length - pos)
            result[:, pos:pos+size] = block[:, :size]
            pos += size

    # Flush the analysis window even for very short cuts. Never borrow audio from the next clip.
    for offset in range(0, samples.shape[1] + 8192, 4096):
        check()
        chunk = samples[:, offset:offset+4096]
        if chunk.shape[1] < 4096:
            chunk = np.pad(chunk, ((0, 0), (0, 4096-chunk.shape[1])))
        frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(chunk), format="fltp", layout="stereo")
        frame.sample_rate, frame.time_base, frame.pts = AUDIO_RATE, clock, offset
        src.push(frame)
        drain()
    src.push(None)
    drain()
    if lead:
        # Keep the original attack and crossfade into the stretched signal.
        fade = min(1024, lead)
        result[:, :lead] = samples[:, :lead]
        mix = np.linspace(0, 1, fade, dtype=np.float32)
        result[:, lead:lead+fade] = ((1-mix)*samples[:, lead:lead+fade]
                                    + mix*result[:, lead:lead+fade])
    if pos == lead or not np.isfinite(result).all():
        raise ValueError("Could not retime the selected audio.")
    return result


def _mix_audio(root, tracks, seconds, check):
    import av
    import numpy as np

    count = round(seconds * AUDIO_RATE)
    music = np.zeros((2, count), dtype=np.float32)
    narration = np.zeros_like(music)
    for track in tracks:
        begin = track.get("start_sample", track["offset_ms"] * AUDIO_RATE // 1000)
        trim = track.get("trim_sample", track["trim_ms"] * AUDIO_RATE // 1000)
        end_sample = track.get("end_sample", begin + track["length_ms"] * AUDIO_RATE // 1000)
        maximum = min(count, end_sample) - begin
        speed = track.get("speed", 1)
        source_count = track.get("source_samples", maximum)
        if speed == 1:
            source_count = min(source_count, maximum)
        if not 0 < source_count <= 300 * AUDIO_RATE:
            raise ValueError("Invalid source audio length.")
        if maximum <= 0:
            raise ValueError("An audio track starts beyond the end of the video.")
        rendered = 0
        read = 0
        with open_owned(root, "input", track["file"]) as source:
            if os.fstat(source.fileno()).st_size > MAX_AUDIO_BYTES:
                raise ValueError("Use audio files up to 32 MiB for project mixing.")
            with av.open(source, format=AUDIO_FORMATS[Path(track["file"]).suffix.lower()],
                         options={"protocol_whitelist": "pipe"}) as audio:
                if len(audio.streams.audio) != 1 or audio.streams.video:
                    raise ValueError("Choose a supported file containing a single audio track.")
                stream = audio.streams.audio[0]
                stream.codec_context.thread_count = 1
                resampler = av.AudioResampler(format="fltp", layout="stereo", rate=AUDIO_RATE)
                target = narration if track["kind"] == "narration" else music
                clip = np.zeros((2, max(source_count, maximum) if speed == 1 else source_count), dtype=np.float32)

                def add(frame):
                    nonlocal read, rendered
                    samples = frame.to_ndarray()
                    start = min(samples.shape[1], max(0, trim - read))
                    read += samples.shape[1]
                    samples = samples[:, start:start + source_count - rendered]
                    size = samples.shape[1]
                    if not np.isfinite(samples).all():
                        raise ValueError("Invalid audio samples.")
                    clip[:, rendered:rendered + size] = samples
                    rendered += size

                for frame in audio.decode(stream):
                    check()
                    if not 8000 <= frame.sample_rate <= 192000 or not 1 <= len(frame.layout.channels) <= 8:
                        raise ValueError("The audio source has unsupported channels or sample rate.")
                    for converted in resampler.resample(frame):
                        add(converted)
                    if rendered >= source_count:
                        break
                if rendered < source_count:
                    for converted in resampler.resample(None):
                        add(converted)
        if not rendered:
            raise ValueError("An audio trim starts beyond the end of its source.")
        if speed != 1:
            clip = _tempo(clip[:, :rendered], speed, maximum, check)
            rendered = min(maximum, max(1, round(rendered / speed)))
        if track.get("loop"):
            while rendered < maximum:
                check()
                length = min(rendered, maximum - rendered)
                clip[:, rendered:rendered+length] = clip[:, :length]
                rendered += length
        gain = track["volume"]
        if track.get("normalize"):
            peak = float(np.max(np.abs(clip)))
            if peak:
                gain *= min(8, .85 / peak)
        fade_in = track["fade_in_ms"] * AUDIO_RATE // 1000
        fade_out = track["fade_out_ms"] * AUDIO_RATE // 1000
        for offset in range(0, rendered, AUDIO_RATE):
            check()
            end = min(rendered, offset + AUDIO_RATE)
            positions = np.arange(offset, end)
            volume = gain
            if fade_in:
                volume = volume * np.minimum(1, positions / fade_in)
            if fade_out:
                volume = volume * np.minimum(1, (rendered - positions - 1) / fade_out)
            target[:, begin + offset:begin + end] += clip[:, offset:end] * volume
        del clip
    if any(track["kind"] == "narration" for track in tracks):
        gain = 1.0
        for offset in range(0, count, 480):
            end = min(offset + 480, count)
            desired = 0.3 if np.max(np.abs(narration[:, offset:end])) > 0.008 else 1.0
            next_gain = gain + (desired - gain) * (0.4 if desired < gain else 0.055)
            music[:, offset:end] *= np.linspace(gain, next_gain, end - offset, dtype=np.float32)
            gain = next_gain
    music += narration
    peak = float(np.max(np.abs(music)))
    if peak > 0.97:
        music *= 0.97 / peak
    return music


def mix_wav(root, tracks, duration, target, check):
    """Write the same pre-AAC stereo bus as a timeline export, at the exact project clock."""
    import wave
    import numpy as np

    if not tracks or not 0 < duration <= 300:
        raise ValueError("Choose an audible selection up to five minutes long.")
    count = round(duration * AUDIO_RATE)
    bus = _mix_audio(root, tracks, duration, check)
    if bus.shape != (2, count) or not np.isfinite(bus).all():
        raise ValueError("Check the audio mix.")
    check()
    with target.open("xb") as file, wave.open(file, "wb") as stream:
        stream.setparams((2, 2, AUDIO_RATE, count, "NONE", "not compressed"))
        for offset in range(0, count, AUDIO_RATE):
            check()
            block = bus[:, offset:offset+AUDIO_RATE].T
            stream.writeframesraw(np.rint(np.clip(block, -1, 1)*32767).astype("<i2").tobytes())
    with wave.open(str(target), "rb") as stream:
        if (stream.getparams()[:4] != (2, 2, AUDIO_RATE, count)
                or target.stat().st_size != count*4+44):
            raise ValueError("Incomplete audio mix. Retry this export.")
    return dict(duration_seconds=count/AUDIO_RATE, sample_rate=AUDIO_RATE, channels=2,
                samples=count, bytes=target.stat().st_size)


class CameraReview:
    """Advisory screen-space motion for the editor's unambiguous direction presets."""

    presets = {
        "translate left with a level lens": ("Truck left", 0, 1),
        "translate right with a level lens": ("Truck right", 0, -1),
        "pan left from a fixed position": ("Pan left", 0, 1),
        "pan right from a fixed position": ("Pan right", 0, -1),
        "tilt up from a fixed position": ("Tilt up", 1, 1),
        "tilt down from a fixed position": ("Tilt down", 1, -1),
        "move closer to the subject on a straight dolly": ("Dolly in", 2, 1),
        "pull back on a straight dolly": ("Dolly out", 2, -1),
        "hold a locked tripod shot": ("Tripod", None, 0),
    }

    @classmethod
    def for_prompt(cls, prompt, fps):
        # Only the existing preset prefix has a defined direction. Guessing
        # physical camera poses from free-form instructions gives false alarms.
        if not isinstance(prompt, str):
            return None
        text = prompt.lower().removeprefix("single unbroken shot. ")
        for prefix, intent in cls.presets.items():
            if text.startswith("camera: " + prefix + ","):
                return cls(intent, fps)
        return None

    def __init__(self, intent, fps):
        self.intent = intent
        self.every = max(1, round(float(fps) / 3))
        self.frames = self.windows = 0
        self.anchor = None
        self.samples = []
        self.uniform = 0

    @staticmethod
    def fit(a, b, *, evidence=False):
        """Estimate translation and expansion from textured perimeter patches."""
        import numpy as np
        h, w = a.shape
        # Small local phase correlations. Ignore the centre where the main
        # subject tends to move independently. No unbounded search or model.
        points = [(x, y) for y in np.linspace(20, h-20, 5, dtype=int)
                  for x in np.linspace(20, w-20, 7, dtype=int)
                  if x in (20, w-20) or y in (20, h-20)]
        def patches(image):
            raw = np.stack([image[y-20:y+20, x-20:x+20] for x, y in points])
            return raw-raw.mean(axis=(1, 2), keepdims=True)
        left, right = patches(a), patches(b)
        textured = np.minimum(left.std(axis=(1, 2)), right.std(axis=(1, 2))) >= 5
        if textured.sum() < 7:
            return None
        taper = np.hanning(40)
        weight = np.outer(taper, taper)
        cross = np.fft.rfft2(right*weight) * np.fft.rfft2(left*weight).conj()
        corr = np.fft.irfft2(cross / np.maximum(abs(cross), 1e-6))
        peak = np.argmax(corr.reshape(len(points), -1), axis=1)
        batch = np.arange(len(points))
        y, x = np.divmod(peak, 40)
        strength = corr[batch, y, x]
        def offset(k, lo, hi):
            adjust = .5*(hi-lo)/np.maximum(2*strength-hi-lo, 1e-6)
            return (k+20)%40-20 + np.clip(adjust, -.5, .5)
        dx = offset(x, corr[batch, y, x-1], corr[batch, y, (x+1)%40])
        dy = offset(y, corr[batch, y-1, x], corr[batch, (y+1)%40, x])
        use = textured & (strength >= .16) & (np.hypot(dx, dy) < 14)
        # Fit a similarity transform with a rotation nuisance term, then
        # reject local movement. Require support on both sides of the frame.
        x, y = np.asarray(points, dtype=float).T
        x, y = x-w/2, y-h/2
        ones = np.ones_like(x)
        zeros = np.zeros_like(x)
        rows = np.stack([np.column_stack([ones, zeros, x, -y]),
                         np.column_stack([zeros, ones, y, x])], axis=1)
        obs = np.column_stack([dx, dy])
        for iteration in range(3):
            if (use.sum() < 7 or use.sum() < .5*textured.sum()
                    or np.ptp(x[use]) < .48*w or np.ptp(y[use]) < .48*h):
                return None
            fit = np.linalg.lstsq(rows[use].reshape(-1, 4), obs[use].ravel(), rcond=None)[0]
            error = np.linalg.norm(rows @ fit-obs, axis=1)
            if iteration < 2:
                use &= error < max(.7, min(2.5, 2*np.median(error[use])))
        if np.median(error[use]) > .8:
            return None
        step = float(fit[0]/w), float(fit[1]/h), float(fit[2])
        if evidence:
            # Include rejected textured patches here. Otherwise a well-fitted
            # coplanar subset could hide a moving foreground at the perimeter.
            flat = (textured.sum() >= 14 and use.sum() >= .85*textured.sum()
                    and np.quantile(error[textured], .85) < .48)
            return step, bool(flat)
        return step

    def observe(self, y):
        due = self.frames % self.every == 0
        self.frames += 1
        if not due:
            return
        if self.anchor is not None and self.anchor.shape == y.shape:
            self.windows += 1
            motion = self.fit(self.anchor, y, evidence=True)
            if motion is not None:
                step, uniform = motion
                self.samples.append(step)
                self.uniform += int(uniform)
        self.anchor = y

    def result(self):
        import numpy as np
        label, axis, sign = self.intent
        if len(self.samples) < max(3, self.windows*.7):
            return None
        steps = np.asarray(self.samples)
        totals = steps.sum(axis=0)
        if axis is None:
            unstable = np.max(abs(steps.cumsum(axis=0))) > .035
            return "Check the tripod shot. The background appears to move." if unstable else None
        signed = sign*totals[axis]
        if signed < -.015:
            return f"Review {label.lower()}. The visible motion may run in the opposite direction."
        drift = max(abs(totals[i]) for i in (0, 1) if i != axis)
        if drift > max(.05, 1.4*abs(signed)):
            return f"Review {label.lower()}. The framing drifts more than it moves in the requested direction."
        if abs(signed) < .01:
            return f"Review {label.lower()}. Very little motion was detected in that direction."
        if self.uniform >= max(4, .8*self.windows) and (axis == 2 or label.startswith("Truck ")):
            kind = "zoom" if axis == 2 else "slide"
            return (f"Review {label.lower()}. Background motion resembles a flat {kind}. "
                    "Check that nearby objects reveal or hide details behind them.")
        return None


class ShotReview:
    """Advisory on a single generated shot, never on cuts between shots or user imports."""

    def __init__(self, camera=None):
        self.camera = camera
        self.previous = None
        self.frames = self.flat = self.still = self.longest = 0
        self.change = self.peak = 0.0
        self.detail = self.delta = None
        self.unstable = self.run = self.first = 0
        self.last_dark = self.dropout = None
        self.highlight_run = self.longest_highlight_run = self.highlight_start = 0
        self.seen_light = False

    def observe(self, frame):
        import numpy as np
        gray = frame.reformat(width=96, height=54, format="gray").to_ndarray().astype(np.int16)
        self.frames += 1
        self.flat += int(gray.max() - gray.min() < 5)
        # A long near-white field can be intentional (studio sweeps, snow).
        # Keep this advisory separate from corrupt-frame and black dropout checks.
        self.highlight_run = self.highlight_run + 1 if np.count_nonzero(gray >= 248) * 2 >= gray.size else 0
        if self.highlight_run > self.longest_highlight_run:
            self.longest_highlight_run = self.highlight_run
            self.highlight_start = self.frames - self.highlight_run
        if gray.max() <= 6:
            if self.seen_light and self.last_dark is None:
                self.last_dark = self.frames - 1
        elif gray.mean() >= 20:
            if self.last_dark is not None and self.dropout is None:
                self.dropout = self.last_dark
            self.seen_light = True
            self.last_dark = None
        if self.previous is not None:
            delta = float(np.abs(gray - self.previous).mean())
            self.change += delta
            self.peak = max(self.peak, delta)
            self.still = self.still + 1 if delta < .05 else 0
            self.longest = max(self.longest, self.still)
        self.previous = gray
        # The coarse luma test missed collapsing architectural textures. A
        # second, bounded scale measures persistent local contrast reversals.
        # Motion over fine detail may also trigger this advisory.
        w, h = (320, 180) if frame.width >= frame.height else (180, 320)
        y = frame.reformat(width=w, height=h, format="gray").to_ndarray().astype(np.float32)
        if self.camera:
            self.camera.observe(y)
        if self.detail is not None and self.detail.shape == y.shape:
            delta = y - self.detail
            if self.delta is not None:
                rms2 = float(np.maximum(0, -delta * self.delta).mean())
                mean = float(np.abs(delta).mean())
                self.run = self.run + 1 if rms2 > max(100, (.85 * mean)**2) else 0
                if self.run > self.unstable:
                    self.unstable, self.first = self.run, self.frames - self.run
            self.delta = delta
        else:
            self.delta = None
        self.detail = y

    def warnings(self, fps):
        if self.frames < 2:
            return []
        messages = []
        if self.flat >= .8 * self.frames:
            messages.append("Most frames have almost no contrast.")
        elif self.longest >= fps or self.change / (self.frames - 1) < .5:
            messages.append("Check for very little movement or a frozen frame.")
        if self.dropout is not None:
            messages.append(f"Check for a black frame inside the shot near {float(self.dropout/fps):.2f} s.")
        if self.longest_highlight_run >= max(2, fps / 2):
            messages.append(f"Check bright areas for lost detail near {float(self.highlight_start/fps):.2f} s.")
        if self.peak >= 30:
            messages.append("Check for an abrupt change within the shot.")
        if self.unstable >= max(4, fps / 3):
            messages.append(f"Check for flicker or unstable detail near {float(self.first/fps):.2f} s.")
        if self.camera and (message := self.camera.result()):
            messages.append(message)
        return messages


class Filmstrip:
    """Small timeline previews sampled during the existing verification pass."""

    def __init__(self, count, fps, size):
        from PIL import Image
        n = min(count, 48, max(2, 1 + (count - 1) * 4 // fps))
        self.samples = {round(i * (count - 1) / max(1, n - 1)): i for i in range(n)}
        self.width = max(1, min(144, round(72 * size[0] / size[1])))
        self.columns = min(n, 8)
        self.image = Image.new("RGB", (self.width * self.columns, 72 * ((n + self.columns - 1) // self.columns)))

    def observe(self, frame, index):
        tile = self.samples.get(index)
        if tile is not None:
            from PIL import ImageOps
            preview = ImageOps.fit(frame.to_image(), (self.width, 72))
            self.image.paste(preview, (self.width * (tile % self.columns), 72 * (tile // self.columns)))

    def save(self, path):
        with path.open("xb") as f:
            self.image.save(f, format="PNG", compress_level=2)
        return dict(width=self.width, height=72, columns=self.columns, samples=list(self.samples))


def encode_mp4(sources, target, size, fps, check, *, continuity=None, opening=None, edit=None, audio_root=None,
               trim_boundaries=False, composition=None, operation=None, progress=None, filmstrip=None, camera_prompt=None,
               rgb_composition=False):
    """Encode and validate the full export and save the selected native frames."""
    import av

    started = time.monotonic()
    count = 0
    playback = Fraction(0)
    first_frame = None
    final_frame = None
    boundary_frame = None
    trimmed = 0
    trimmed_by_clip = []
    edit = edit or {}
    if rgb_composition and (composition is None or sources):
        raise ValueError("Only a rendered RGB timeline can declare its colour conversion.")
    interpolate = edit.get("interpolate", False)
    if interpolate and (fps != 60 or trim_boundaries):
        raise ValueError("Choose a supported motion interpolation export.")
    cues = edit.get("captions", ()) if composition is None else ()
    cue_index = 0
    cue_image = None
    audio_tracks = edit.get("audio", ())
    duration = sum(Fraction(length, rate) for _, _, length, rate in sources)
    if composition is not None:
        duration = Fraction(composition[0], fps)
    if operation and audio_tracks:
        operation("Mixing audio")
    audio_samples = _mix_audio(audio_root, audio_tracks, duration, check) if audio_tracks else None
    with av.open(str(target), "w", format="mp4", options=MP4_OPTIONS) as mux:
        output = mux.add_stream("libx264", rate=fps)
        encoder = output.codec_context
        encoder.width, encoder.height = size
        encoder.pix_fmt = "yuv420p"
        encoder.thread_count = 2
        if rgb_composition:
            # Timeline images are composed in display RGB and converted to
            # limited-range YUV with the 601 matrix. Without an explicit VUI
            # Chrome decodes HD as 709. Never infer tags for a supplied YUV file.
            encoder.colorspace = 6  # AVCOL_SPC_SMPTE170M
            encoder.color_range = 1  # AVCOL_RANGE_MPEG
            encoder.color_primaries = 1
            encoder.color_trc = 1
        limit = edit.get("max_mbps", 8)
        encoder.options = {"preset": "veryfast", "crf": str(edit.get("crf", 19)),
                           "maxrate": f"{limit}M", "bufsize": f"{limit*2}M"}
        if edit.get("provenance"):
            mux.metadata["comment"] = edit["provenance"]
        audio_output = None
        audio_offset = 0
        if audio_samples is not None:
            audio_output = mux.add_stream("aac", rate=AUDIO_RATE)
            audio_output.codec_context.layout = "stereo"
            audio_output.codec_context.bit_rate = 160000

        def encode_audio(until):
            nonlocal audio_offset
            if audio_output is None:
                return
            while audio_offset < min(audio_samples.shape[1], until):
                samples = audio_samples[:, audio_offset:audio_offset + 1024].copy()
                frame = av.AudioFrame.from_ndarray(samples, format="fltp", layout="stereo")
                frame.sample_rate = AUDIO_RATE
                frame.pts = audio_offset
                frame.time_base = Fraction(1, AUDIO_RATE)
                for packet in audio_output.encode(frame):
                    mux.mux(packet)
                audio_offset += frame.samples

        def encode_video(normalized):
            nonlocal count, cue_index, cue_image
            moment = count * 1000 // fps
            while cue_index < len(cues) and moment >= cues[cue_index]["end_ms"]:
                cue_index += 1
                cue_image = None
            frame = normalized
            if edit.get("burn") and cue_index < len(cues) and moment >= cues[cue_index]["start_ms"]:
                if cue_image is None:
                    cue_image = _caption_overlay(cues[cue_index]["text"], size, edit["style"])
                picture = normalized.to_image()
                picture.paste(cue_image, (0, max(0, size[1] - cue_image.height - size[1] // 10)), cue_image)
                frame = av.VideoFrame.from_image(picture).reformat(format="yuv420p")
            frame.pts = count
            frame.time_base = Fraction(1, fps)
            for packet in output.encode(frame):
                mux.mux(packet)
            count += 1
            encode_audio(count * AUDIO_RATE // fps)

        if composition is not None:
            if operation:
                operation("Rendering video and transitions")
            for frame in composition[1]:
                encode_video(frame)
                if progress and (count % (5 if edit.get("provenance") else fps) == 0 or count == composition[0]):
                    progress(count, composition[0])
                if count % fps == 0 and target.stat().st_size > MAX_MEDIA_BYTES:
                    raise ValueError("The export exceeds 128 MiB. Shorten it or choose compact quality.")
            if count != composition[0]:
                raise ValueError("The timeline returned an unexpected number of frames.")
        for path, native_size, native_frames, native_fps in sources:
            segment_frames = 0
            segment_trim = 0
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
                graph = None
                if interpolate:
                    if not (9 <= native_frames <= 180 and native_size[0] * native_size[1] <= 832 * 480
                            and native_fps in (16, 24, 30)):
                        raise ValueError("Motion interpolation requires short source clips up to 480p.")
                    graph = av.filter.Graph()
                    graph.threads = 2
                    graph.link_nodes(graph.add_buffer(template=video), graph.add(
                        "minterpolate", "fps=60:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1",
                    ), graph.add("buffersink"))
                    graph.configure()
                cut_end = round((playback + Fraction(native_frames, native_fps)) * fps)
                first_pts = None
                last_input = None

                def emit_interpolated():
                    while count < cut_end:
                        try:
                            motion_frame = graph.pull()
                        except (av.error.BlockingIOError, av.error.EOFError):
                            return
                        check()
                        encode_video(_normalize_frame(motion_frame, size))

                for frame in clip.decode(video=0):
                    segment_frames += 1
                    if segment_frames > native_frames or (frame.width, frame.height) != native_size:
                        raise ValueError("The source clip does not match its saved settings.")
                    check()
                    if continuity:
                        final_frame = frame
                    if opening and first_frame is None:
                        first_frame = frame
                    if graph is not None:
                        if frame.pts is None:
                            raise ValueError("A source clip is missing timestamps required for interpolation.")
                        if first_pts is None:
                            first_pts = frame.pts
                        frame.pts -= first_pts
                        graph.push(frame)
                        emit_interpolated()
                        last_input = frame
                        continue
                    normalized = _normalize_frame(frame, size)
                    if trim_boundaries and segment_frames == 1 and boundary_frame is not None:
                        import numpy as np

                        first = np.asarray(normalized.to_image().resize((96, 54)), dtype=np.int16)
                        previous = np.asarray(boundary_frame.to_image().resize((96, 54)), dtype=np.int16)
                        absolute = np.abs(first - previous)
                        if float(absolute.mean()) <= 1.5 and float(np.quantile(absolute, 0.99)) <= 6:
                            segment_trim = 1
                    if trim_boundaries and segment_frames == native_frames:
                        boundary_frame = normalized
                    target_count = round((playback + Fraction(segment_frames - segment_trim, native_fps)) * fps)
                    while count < target_count:
                        encode_video(normalized)
                if graph is not None and last_input is not None:
                    step = round(1 / (native_fps * video.time_base))
                    for _ in range(3):
                        if count >= cut_end:
                            break
                        last_input.pts += step
                        graph.push(last_input)
                        emit_interpolated()
                    if count != cut_end:
                        raise ValueError("Motion interpolation did not return all export frames.")
            if segment_frames != native_frames:
                raise ValueError("The source clip could not be decoded in full.")
            playback += Fraction(native_frames - segment_trim, native_fps)
            trimmed += segment_trim
            trimmed_by_clip.append(segment_trim)
        if operation:
            operation("Finalizing MP4")
        for packet in output.encode():
            mux.mux(packet)
        if audio_output is not None:
            encode_audio(audio_samples.shape[1])
            for packet in audio_output.encode():
                mux.mux(packet)
    if target.stat().st_size > MAX_MEDIA_BYTES:
        raise ValueError("The assembled output exceeds the export size limit.")
    if operation:
        operation("Validating output")
    with av.open(str(target)) as verified:
        stream = verified.streams.video[0]
        stream.codec_context.thread_count = 2
        if stream.codec_context.name != "h264" or stream.average_rate != fps or len(verified.streams.audio) != bool(audio_tracks):
            raise ValueError("The MP4 format could not be verified.")
        if stream.duration is None or stream.duration * stream.time_base != Fraction(count, fps):
            raise ValueError("The MP4 duration does not match its frame count.")
        review = ShotReview(CameraReview.for_prompt(camera_prompt, fps)) if opening and continuity else None
        strip = Filmstrip(count, fps, size) if filmstrip and count else None
        decoded = 0
        for frame in verified.decode(video=0):
            check()
            if (frame.width, frame.height) != size or frame.format.name != "yuv420p":
                raise ValueError("The MP4 dimensions or pixel format changed during export.")
            if frame.pts is None or frame.pts * frame.time_base != Fraction(decoded, fps):
                raise ValueError("The MP4 has invalid frame timestamps.")
            if review:
                review.observe(frame)
            if strip:
                strip.observe(frame, decoded)
            decoded += 1
        if decoded != count or count == 0:
            raise ValueError("The MP4 could not be decoded in full.")
    if audio_tracks:
        with av.open(str(target)) as verified:
            audio = verified.streams.audio[0]
            audio.codec_context.thread_count = 1
            tolerance = Fraction(1, fps) if edit.get("provenance") else Fraction(1, 20)
            if (audio.codec_context.name != "aac" or audio.duration is None or
                    abs(audio.duration * audio.time_base - Fraction(count, fps)) > tolerance or
                    (edit.get("provenance") and audio.start_time != 0)):
                raise ValueError("The MP4 audio duration does not match the video.")
            decoded_samples = sum(frame.samples for frame in verified.decode(audio=0))
            # A decoder may return the padded final AAC packet beyond the MP4 edit list.
            if abs(decoded_samples / AUDIO_RATE - count / fps) > min(.05, float(tolerance) + 1024 / AUDIO_RATE):
                raise ValueError("The MP4 audio could not be decoded in sync.")
    if continuity:
        final_frame.to_image().save(continuity, format="PNG")
    if opening:
        first_frame.to_image().save(opening, format="PNG")
    result = {"width": size[0], "height": size[1], "frames": count, "fps": fps,
              "duration_seconds": count / fps, "bytes": target.stat().st_size,
              "encode_seconds": round(time.monotonic() - started, 3), "codec": "h264"}
    if review and (warnings := review.warnings(fps)):
        result["review"] = warnings
    if strip:
        result["filmstrip"] = strip.save(filmstrip)
    if trim_boundaries:
        result.update(overlap_frames_removed=trimmed, overlap_frames_removed_by_clip=trimmed_by_clip)
    return result


def loop_mp4(open_source, target, repeats, expected, check):
    """Remux an existing visual sequence and its optional mix at whole-clip cuts."""
    import av

    started = time.monotonic()
    duration = Fraction(expected["frames"], expected["fps"])
    packet_counts = {}
    with open_source() as source, av.open(source) as first, av.open(
        str(target), "w", format="mp4", options=MP4_OPTIONS,
    ) as mux:
        videos, audio = first.streams.video, first.streams.audio
        if (len(videos) != 1 or len(audio) > 1 or videos[0].codec_context.name != "h264"
                or audio and audio[0].codec_context.name != "aac"):
            raise ValueError("Choose a Studio H.264 export with at most one AAC track.")
        if audio and (audio[0].duration is None or abs(float(audio[0].duration * audio[0].time_base - duration)) > 0.05):
            raise ValueError("The clip has mismatched audio and video durations.")
        inputs = [videos[0], *audio]
        outputs = {stream.index: mux.add_stream_from_template(stream) for stream in inputs}
        last_dts = {}
        for repeat in range(repeats):
            check()
            with open_source() as segment_file, av.open(segment_file) as segment:
                for packet in segment.demux(*[segment.streams[stream.index] for stream in inputs]):
                    if packet.dts is None or packet.pts is None:
                        continue
                    source_index = packet.stream.index
                    if packet.stream.type == "audio" and repeat and packet.pts < 0:
                        continue  # AAC encoder priming belongs only at the start of the final file.
                    offset = round(repeat * duration / packet.time_base)
                    packet.dts += offset
                    packet.pts += offset
                    if packet.dts <= last_dts.get(source_index, -10**15):
                        if packet.stream.type == "audio":
                            continue
                        raise ValueError("The source clip has overlapping video packet timestamps.")
                    last_dts[source_index] = packet.dts
                    packet.stream = outputs[source_index]
                    mux.mux(packet)
                    packet_counts[source_index] = packet_counts.get(source_index, 0) + 1
                    if sum(packet_counts.values()) % 256 == 0:
                        check()
                        if target.stat().st_size > MAX_LOOP_BYTES:
                            raise ValueError("The loop exceeded the 4 GiB file limit.")
        if packet_counts.get(videos[0].index) != expected["frames"] * repeats:
            raise ValueError("The loop lost video packets during assembly.")
    if target.stat().st_size > MAX_LOOP_BYTES:
        raise ValueError("The loop exceeded the 4 GiB file limit.")
    with av.open(str(target)) as verified:
        stream = verified.streams.video[0]
        expected_duration = duration * repeats
        if (stream.duration is None or stream.duration * stream.time_base != expected_duration
                or len(verified.streams.audio) != len(audio)):
            raise ValueError("The loop has an unexpected playback duration or track layout.")
        if audio:
            track = verified.streams.audio[0]
            if track.duration is None or abs(float(track.duration * track.time_base - expected_duration)) > 0.05:
                raise ValueError("The loop audio duration does not match the video.")
        # Verify seek/decode at the start and final loop boundary without
        # decoding every hour of copied frames.
        for timestamp in (0, round((expected_duration - duration) / stream.time_base)):
            verified.seek(timestamp, stream=stream, backward=True)
            frame = next(verified.decode(video=0), None)
            if frame is None or (frame.width, frame.height) != (expected["width"], expected["height"]):
                raise ValueError("A loop boundary could not be decoded.")
    return {"width": expected["width"], "height": expected["height"], "fps": expected["fps"],
            "frames": expected["frames"] * repeats, "duration_seconds": float(duration * repeats),
            "codec": "h264", "bytes": target.stat().st_size, "repeats": repeats, "exported_audio": bool(audio),
            "encode_seconds": round(time.monotonic() - started, 3)}


def assess_loop_seam(source):
    """Compare the first and final frames of a short completed Studio export."""
    import av
    import numpy as np

    with av.open(source) as video:
        stream = video.streams.video[0]
        stream.codec_context.thread_count = 1
        first = next(video.decode(video=0), None)
        if first is None or stream.duration is None or stream.frames > 4000:
            raise ValueError("This video does not have a supported loop preview.")
        final = None
        video.seek(max(0, stream.duration - 1), stream=stream, backward=True)
        for frame in video.decode(video=0):
            final = frame
        if final is None:
            raise ValueError("The clip's final frame could not be decoded.")
        first_image = np.asarray(first.to_image().resize((96, 54)), dtype=np.int16)
        final_image = np.asarray(final.to_image().resize((96, 54)), dtype=np.int16)
        delta = float(np.abs(first_image - final_image).mean())
    return {"mean_rgb_delta": round(delta, 2), "visible_cut_likely": delta > 18}
