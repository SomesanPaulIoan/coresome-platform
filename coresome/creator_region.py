"""Non-destructive, colour-guided local takes. No path, model or command is supplied by the editor."""
from contextlib import closing
from fractions import Fraction
import re

if __package__:
    from . import creator_media as media, creator_timeline as timeline
else:
    import creator_media as media
    import creator_timeline as timeline

COLOURS = {
    "red": (209, 44, 44), "burgundy": (113, 15, 44), "pink": (233, 85, 145),
    "blue": (32, 90, 201), "navy": (18, 38, 97), "teal": (12, 151, 155),
    "turquoise": (18, 188, 192), "green": (28, 141, 69), "emerald": (12, 130, 84),
    "orange": (240, 104, 22), "yellow": (249, 203, 30), "gold": (213, 158, 52),
    "violet": (138, 72, 196), "purple": (123, 51, 166), "silver": (170, 172, 181),
}


def instruction(value):
    """Bounded vocabulary. Reject ambiguous instructions instead of silently doing part of an edit."""
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 160:
        raise ValueError("Describe one colour change, blur or removal.")
    words = " ".join(value.strip(" .!?").lower().split())
    subject = r"(?:the |this |my |selected |a |an )*(?:[a-z-]+ ){0,4}"
    if re.fullmatch(r"(?:turn day into night|make it night|change daytime to night|day to night)", words):
        return {"action": "night"}
    if not re.search(r"\b(?:and|then|except|never|don't|not|without|or)\b", words):
        for verb, name in (("blur", "blur"), ("remove|erase", "remove")):
            if re.fullmatch(rf"(?:{verb}) {subject}[a-z-]+", words):
                return {"action": name}
        match = re.fullmatch(rf"(?:make|turn|change|recolou?r|paint|dye) {subject}([a-z]+)", words)
        if match and match[1] in COLOURS:
            return {"action": "colour", "colour": match[1]}
    raise ValueError("Try “Make the dress violet”, “Blur this object”, “Remove the spot” or “Make it night”.")


def settings(project, body, resolve):
    doc = project.get("timeline") or {}
    clip = next((c for c in doc.get("clips", []) if c["id"] == body.get("clip") and c["track"] == "video"), None)
    if not clip:
        raise ValueError("Select a saved video clip.")
    job = resolve(clip["asset"])
    if job["kind"] not in ("import", "video") or job["state"] != "completed":
        raise ValueError("Wait for the source to finish.")
    source = job["output"]
    clock = doc["fps"]
    start = timeline.number(body.get("start"), 0, clip["duration"]-1)
    stop = timeline.number(body.get("stop"), start+1, min(clip["duration"], start+clock*30))
    if source["width"]*source["height"] > 1920*1088 or max(source["width"], source["height"]) > 1920:
        raise ValueError("Choose a clip up to Full HD.")
    edit = instruction(body.get("instruction"))
    if edit["action"] != "night":
        box = body.get("box")
        if not isinstance(box, list) or len(box) != 4:
            raise ValueError("Select the object in the first frame.")
        x, y, w, h = [timeline.number(n, 0, 1, integer=False) for n in box]
        if min(w*source["width"], h*source["height"]) < 8 or x+w > 1.000001 or y+h > 1.000001 or w*h > .5:
            raise ValueError("Draw a box inside the picture, at least 8 pixels across and under half the frame.")
        if "outline" in body:
            points = body["outline"]
            if (not isinstance(points, list) or not 3 <= len(points) <= 32 or
                    not all(isinstance(p, list) and len(p) == 2 for p in points)):
                raise ValueError("Draw an outline with 3 to 32 corners.")
            edit["outline"] = [[timeline.number(px, x, x+w, integer=False),
                                timeline.number(py, y, y+h, integer=False)] for px, py in points]
        edit.update(box=box, tolerance=timeline.number(body.get("tolerance", 38), 8, 90),
                    feather=timeline.number(body.get("feather", 3), 0, 18))
    return dict(project_id=project["id"], title="Local edit · "+body["instruction"].strip()[:65],
                local_edit=edit, source_id=job["id"], source_clip=clip, start=start, stop=stop, clock=clock)


def outline_mask(tracker, image, index):
    """Follow hand-marked boundaries with immutable patches and a robust translation prior."""
    import numpy as np
    from PIL import Image, ImageDraw
    w, h = image.size
    ratio = max(1, round(max(w, h)/640))
    small = np.asarray(image.resize((w//ratio,h//ratio), Image.Resampling.BILINEAR), dtype=np.float32)
    padded = np.pad(small, ((10,10),(10,10),(0,0)), mode="edge")
    if not index:
        points = np.array(tracker.spec["outline"], dtype=float)*[w/ratio,h/ratio]
        tracker.points = tracker.origin = points
        tracker.templates = [padded[round(y)+6:round(y)+15,round(x)+6:round(x)+15].copy() for x,y in points]
    offsets, good = [], []
    for (x,y), patch in zip(tracker.points, tracker.templates, strict=True):
        tx, ty = round(x), round(y)
        region = padded[ty:ty+21,tx:tx+21]
        if region.shape[:2] != (21,21):
            offsets.append([0,0])
            good.append(False)
            continue
        windows = np.lib.stride_tricks.sliding_window_view(region, (9,9), axis=(0,1))
        cost = np.mean(abs(windows-patch.transpose(2,0,1)),axis=(2,3,4))
        grid = np.arange(-6,7)**2
        dy, dx = np.unravel_index((cost+.08*(grid+grid[:,None])).argmin(), cost.shape)
        good.append(cost[dy,dx] < 28 and patch.std(axis=(0,1)).max() >= 5)
        offsets.append([dx-6,dy-6])
    if index:
        displacement = np.median(np.asarray(offsets)[good],axis=0) if any(good) else np.zeros(2)
        shift = np.where(np.array(good)[:,None],offsets,displacement)
        next_points = tracker.points + .55*shift + .45*displacement
        restored = tracker.origin + np.median(next_points-tracker.origin, axis=0)
        tracker.points = np.clip(restored+np.clip(next_points-restored,-3,3),[0,0],[small.shape[1]-1,small.shape[0]-1])
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).polygon([tuple(p) for p in tracker.points*ratio], fill=255)
    return mask, sum(good)/len(good)


class Tracker:
    """Track a distinct colour around the centre of a selection. An occlusion never updates the template."""
    def __init__(self, spec):
        self.spec = spec
        self.centre = self.seed = self.mass = None
        self.velocity = (0., 0.)
        self.lost = []
        self.confidences = []
        self.changed = 0

    @staticmethod
    def chroma(rgb):
        import numpy as np
        a = np.asarray(rgb, dtype=np.float32)
        # Keep a small luminance component so black on white is selectable.
        return a - .78*a.mean(axis=-1, keepdims=True)

    def apply(self, image, index):
        import numpy as np
        from PIL import Image, ImageFilter
        spec = self.spec
        action = spec["action"]
        width, height = image.size
        if action == "night":
            return image.point([round(min(255, bias+gain*255*(v/255)**1.17))
                                for gain, bias in ((.39, 2), (.50, 6), (.68, 15)) for v in range(256)]), None
        x, y, w, h = spec["box"]
        w, h = round(width*w), round(height*h)
        if self.centre is None:
            self.centre = (round(width*x+w/2), round(height*y+h/2))
            a, b = self.centre
            self.seed = np.median(self.chroma(image.crop((a-2,b-2,a+3,b+3))), axis=(0,1))
        cx, cy = [v+d for v,d in zip(self.centre, self.velocity)]
        left, top = max(0, round(cx-w*.75)), max(0, round(cy-h*.75))
        right, bottom = min(width, round(cx+w*.75)), min(height, round(cy+h*.75))
        tile = image.crop((left, top, right, bottom))
        rgb = np.asarray(tile, dtype=np.float32)
        yy, xx = np.ogrid[top:bottom,left:right]
        distance = np.linalg.norm(self.chroma(rgb)-self.seed, axis=2)
        similarity = np.clip(2.5-distance*(2/spec["tolerance"]), 0, 1)
        if "outline" in spec:
            border, support = outline_mask(self, image, index)
            similarity *= np.asarray(border.crop((left,top,right,bottom)), dtype=np.float32)/255
        else:
            support = 1.
        local = similarity * (abs(xx-cx) <= w*.5) * (abs(yy-cy) <= h*.5)
        mass = float(local.sum())
        if self.mass is None:
            if mass < max(12, .02*w*h):
                raise ValueError("Centre the box on a distinct colour or increase the colour tolerance.")
            self.mass = mass
        confidence = min(mass/self.mass, self.mass/max(1, mass), support)
        self.confidences.append(round(confidence, 3))
        if confidence < .26:
            self.lost.append(index)
            self.velocity = (0., 0.)
            return image, Image.new("L", image.size)
        # Bounded drift and a fixed template let a returning object recover without learning an occluder.
        dx = float(np.clip((local*(xx-cx)).sum()/mass, -w*.12, w*.12))
        dy = float(np.clip((local*(yy-cy)).sum()/mass, -h*.12, h*.12))
        ox, oy = self.centre
        cx, cy = float(np.clip(cx+.8*dx, 0, width-1)), float(np.clip(cy+.8*dy, 0, height-1))
        self.velocity = tuple(float(np.clip(.4*v+.6*d,-s*.10,s*.10))
                              for v,d,s in zip(self.velocity, (cx-ox,cy-oy), (w,h)))
        self.centre = cx, cy
        core = similarity * (abs(xx-cx) <= w*.5) * (abs(yy-cy) <= h*.5)
        alpha = Image.fromarray(np.rint(core*255).astype("uint8"))
        if spec["feather"]:
            softened = np.asarray(alpha.filter(ImageFilter.GaussianBlur(spec["feather"])))
            # Do not spread colour across a dissimilar occluder.
            alpha = Image.fromarray(np.minimum(softened, np.asarray(alpha)))
        if action == "blur":
            paint = tile.filter(ImageFilter.GaussianBlur(max(2, min(w,h)/8)))
        elif action == "remove":
            # Use immediate horizontal neighbours as a clean plate for small isolated marks.
            paint = Image.new("RGB", tile.size)
            a, b = max(0, round(cx-w*.5)-1), min(width-1, round(cx+w*.5)+1)
            for column, at in enumerate((a,b)):
                paint.paste(image.crop((at,top,at+1,bottom)), (column,0))
            paint = paint.crop((0,0,2,tile.height)).resize(tile.size, Image.Resampling.BILINEAR)
        else:
            target = np.array(COLOURS[spec["colour"]], dtype=np.float32)
            weights = np.array([.299,.587,.114], dtype=np.float32)
            luma = rgb @ weights
            chroma = target-target@weights
            gain = np.minimum(np.ptp(rgb,axis=-1)/np.ptp(chroma), np.minimum((255-luma)/chroma.max(), -luma/chroma.min()))
            value = luma[...,None] + chroma*gain[...,None]
            paint = Image.fromarray(np.clip(np.rint(value),0,255).astype("uint8"))
        result = image.copy()
        result.paste(paint, (left,top), alpha)
        full = Image.new("L", image.size)
        full.paste(alpha, (left,top))
        self.changed += int(bool(alpha.getbbox()))
        return result, full


def render(settings, source, outputs, target, stage, check, progress):
    import av
    tracker = Tracker(settings["local_edit"])
    clip, clock = settings["source_clip"], settings["clock"]
    start, stop = settings["start"], settings["stop"]
    count = stop-start
    size = source["width"], source["height"]
    reader = timeline.Reader(outputs, source)

    def frames():
        for i in range(start, stop):
            check()
            index, _ = timeline.position(clip, source, Fraction(i), clock, final=i==clip["duration"]-1)
            image = reader.frame(index, check)
            edited, _ = tracker.apply(image, i-start)
            if i in (start, stop-1):
                if i == start:
                    edited.save(stage/"start-frame.png")
                if i == stop-1:
                    edited.save(stage/"last-frame.png")
            yield av.VideoFrame.from_image(edited).reformat(format="yuv420p")

    with reader.stack, closing(frames()) as pictures:
        output = media.encode_mp4([], target, size, clock, check, composition=(count, pictures),
                                  rgb_composition=True, progress=progress, filmstrip=stage/"filmstrip.png")
    if tracker.confidences and not tracker.changed:
        raise ValueError("No matching region. Select the subject again.")
    output.update(source_info={"audio": False}, tracking=dict(held_frames=len(tracker.lost),
                  first_hold=tracker.lost[0] if tracker.lost else None,
                  minimum_support=min(tracker.confidences, default=None)))
    if tracker.lost:
        output["review"] = [f"Tracking paused on {len(tracker.lost)} frames. Check from {tracker.lost[0]/clock:.2f} s."]
    return output
