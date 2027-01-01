"""Image Studio v1. One private media store and serial worker per encrypted workspace."""
import contextlib
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import unicodedata
from pathlib import Path

if __package__:
    from . import creator_assets as creative, creator_asset_zip, creator_qwen_edit as qwen_edit
    from . import creator_media as media, creator_portability as portable, creator_image_models as extra
else:
    if __name__ == "__main__":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
    import creator_assets as creative
    import creator_asset_zip
    import creator_qwen_edit as qwen_edit
    import creator_media as media
    import creator_portability as portable
    import creator_image_models as extra

FLUX = "flux2-klein-4b"
SDXL = "sdxl-base-1.0"
PINS = {FLUX: ("flux2-klein-4b-fp8", "5b4408e59397a4a37ccb46afe426d8ed86379441"),
        SDXL: (SDXL, "462165984030d82259a11f4367a4eed129e94a7b")}
MAGIC = b"CORESI01"
NATIVE_KLEIN = ((1536,1536),(1536,1024),(1024,1536),(2048,2048))
MAX_PIXELS = 4096**2
MAX_SOURCE = 16 * 1024**2
MAX_ASSET = 68 * 1024**2
MAX_MASTER = 268 * 1024**2
MAX_PROJECT = 512 * 1024
ADJUST = {"brightness", "exposure", "contrast", "saturation", "temperature", "tint", "vibrance",
          "highlights", "shadows", "whites", "blacks", "sharpness", "gamma", "vignette", "noise", "curveLow", "curveMid", "curveHigh"}
BLENDS = {"source-over", "multiply", "screen", "overlay", "soft-light", "darken", "lighten", "difference"}


def require(ok, message="Invalid Image Studio project."):
    if not ok:
        raise ValueError(message)


def key(value, length=32):
    require(isinstance(value, str) and re.fullmatch("[a-f0-9]{%d}" % length, value), "Invalid media or project ID.")
    return value


def scalar(value, low, high, *, integer=False):
    require((type(value) is int or (not integer and type(value) is float)) and low <= value <= high,
            "Value outside the supported range.")
    return value


def string(value, limit=120):
    require(isinstance(value, str) and len(value) <= limit and "\x00" not in value)
    return value


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def parse(raw):
    def fields(pairs):
        record = dict(pairs)
        require(len(record) == len(pairs), "Duplicate field.")
        return record
    try:
        return json.loads(raw, object_pairs_hook=fields)
    except (RecursionError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("Unreadable Image Studio data.") from error


def remove_owned(fd, name, identity):
    # A workspace user can replace an intermediate while a job is running.
    with contextlib.suppress(FileNotFoundError):
        if os.path.samestat(identity, os.stat(name, dir_fd=fd, follow_symlinks=False)):
            os.unlink(name, dir_fd=fd)


def validate_project(doc):
    require(isinstance(doc, dict) and doc.get("schema") == 1, "Unsupported project version. Keep the original file.")
    key(doc.get("id"))
    require(string(doc.get("title")).strip(), "Enter a project name.")
    scalar(doc.get("version"), 0, 2**31, integer=True)
    for dim in ("width", "height"):
        scalar(doc.get(dim), 16, 4096, integer=True)
    if "saved" in doc:
        scalar(doc["saved"], 0, 2**40)
    seen = doc.get("seen", [])
    require(isinstance(seen, list) and len(seen) <= 128)
    for job in seen:
        key(job)
    refs = creative.validate(doc["creative"]) if "creative" in doc else set()
    for field in ("mask", "original"):
        if doc.get(field):
            refs.add(key(doc[field], 64))
    layers, assets = doc.get("layers"), doc.get("assets")
    require(isinstance(layers, list) and len(layers) <= 48 and isinstance(assets, list) and len(assets) <= 256,
            "Keep up to 48 layers and 256 images in a project.")
    ids = set()
    for layer in layers:
        require(isinstance(layer, dict) and layer.get("type") in ("image", "text", "shape"),
                "This project contains an unsupported layer.")
        uid = key(layer.get("id"))
        require(uid not in ids)
        ids.add(uid)
        for k in ("name", "group"):
            string(layer.get(k, ""))
        for k in ("x", "y", "angle"):
            scalar(layer.get(k), -32768, 32768)
        for k in ("w", "h"):
            scalar(layer.get(k), 1, 16384)
        scalar(layer.get("opacity"), 0, 1)
        scalar(layer.get("shadow", 0), 0, 100)
        require(layer.get("blend") in BLENDS)
        if layer["type"] == "image":
            refs.add(key(layer.get("src"), 64))
        else:
            require(re.fullmatch("#[0-9A-Fa-f]{6}", string(layer.get("color"))))
            if layer["type"] == "text":
                string(layer.get("text"), 2000)
                require(layer.get("font") in ("sans-serif", "serif", "monospace", "system-ui"))
                require(layer.get("align") in ("left", "center", "right"))
                scalar(layer.get("size"), 4, 1024)
            else:
                require(layer.get("shape") in ("rectangle", "ellipse"))
        if layer.get("mask"):
            refs.add(key(layer["mask"], 64))
        settings = layer.get("adjust", {})
        require(isinstance(settings, dict) and set(settings) <= ADJUST)
        for value in settings.values():
            scalar(value, -100, 100)
    # Asset identity is distinct from content identity. Two jobs may legitimately
    # produce identical PNGs. Legacy projects acquire IDs on their next edit.
    asset_ids = set()
    for asset in assets:
        require(isinstance(asset, dict))
        if "assetId" in asset:
            ident = key(asset["assetId"])
            require(ident not in asset_ids, "Duplicate asset ID.")
            asset_ids.add(ident)
        refs.add(key(asset.get("src"), 64))
        string(asset.get("name"))
        for k in ("parent", "mask", "source"):
            if asset.get(k):
                refs.add(key(asset[k], 64))
        for dim in ("width", "height"):
            scalar(asset.get(dim), 16, 8192, integer=True)
        string(asset.get("collection", ""))
        require(isinstance(asset.get("settings", {}), dict))
    for field in ("activeAsset", "inspectAsset"):
        if doc.get(field) is not None:
            require(key(doc[field]) in asset_ids, "Unknown active image.")
    # Inactive compositions share the project budget and signature. Only
    # canvas properties are accepted, never a nested project or file path.
    views = doc.get("views", {})
    require(isinstance(views, dict) and len(views) <= len(assets)+1)
    for ident, view in views.items():
        require(ident == "composition" or key(ident) in asset_ids)
        require(isinstance(view, dict) and set(view) <= {
            "width", "height", "layers", "original", "mask", "selected"})
        if view.get("selected") is not None:
            key(view["selected"])
        refs.update(validate_project(dict(view, schema=1, id=doc["id"], title=doc["title"], version=0, assets=[])))
    require(isinstance(doc.get("settings", {}), dict))
    require(len(encode(doc)) <= MAX_PROJECT and len(refs) <= 512, "This project is full. Start another project.")
    return refs


def archive_index(stream, body):
    """Read the account-sealed index. The caller must verify payload hashes before use."""
    expected, seal = portable._envelope(body)
    header = stream.read(portable.HEADER.size)
    require(len(header) == portable.HEADER.size)
    magic, digest, signature, length = portable.HEADER.unpack(header)
    require(magic == MAGIC and digest == expected.encode() and hmac.compare_digest(signature, seal.encode())
            and length <= portable.MANIFEST_LIMIT, "Check the account and project signature.")
    manifest = stream.read(length)
    require(hashlib.sha256(manifest).hexdigest() == expected)
    content = parse(manifest)
    require(isinstance(content, dict) and set(content) == {"kind", "project", "files"} and content["kind"] == "image-v1")
    refs = sorted(validate_project(content["project"]))
    files = content["files"]
    require(isinstance(files, list) and all(isinstance(item, list) and len(item)==2 for item in files)
            and [item[0] for item in files] == refs)
    masters={a["src"]: (a["width"],a["height"]) for a in content["project"]["assets"]
             if max(a["width"],a["height"])>4096}
    size = sum(scalar(n, 1, MAX_MASTER if digest in masters else MAX_ASSET, integer=True) for digest,n in files)
    require(size <= portable.LIMIT and stream.tell()+size == os.fstat(stream.fileno()).st_size)
    return content["project"], files, masters, size


def decode(raw, *, master=False):
    require(0 < len(raw) <= (MAX_MASTER if master else MAX_ASSET))
    from PIL import Image
    try:
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
            require(min(image.size) >= 16 and max(image.size) <= (8192 if master else 4096) and image.n_frames == 1)
            image.load()
            return image.convert("RGBA")
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("Invalid project image.") from error


def png(image):
    stream = io.BytesIO()
    image.info.clear()
    image.save(stream, format="PNG", compress_level=3)
    return stream.getvalue()


def composite(source, generated, mask):
    from PIL import Image
    require(source.size == mask.size == generated.size, "Mask and image dimensions must agree.")
    return Image.composite(generated.convert("RGBA"), source, mask.getchannel("A"))


def masked_graph(graph, mask_name):
    # LoadImage returns inverse alpha. Feed its mask into the standard VAE
    # inpaint node, then composite with the original, unexpanded mask.
    graph["201"] = {"class_type": "LoadImage", "inputs": {"image": mask_name}}
    graph["202"] = {"class_type": "VAEEncodeForInpaint", "inputs": {
        "pixels": ["12", 0], "vae": ["4", 2], "mask": ["201", 1], "grow_mask_by": 12}}
    graph["3"]["inputs"]["latent_image"] = ["202", 0]


def extended_input(source, mask):
    """Continue edge color and structure into a rectangular expansion before latent denoising."""
    from PIL import Image, ImageChops, ImageOps
    alpha = mask.getchannel("A")
    bounds = ImageOps.invert(alpha).getbbox()
    require(bounds, "Keep part of the original canvas.")
    left, top, right, bottom = bounds
    check = Image.new("L", source.size, 255)
    check.paste(0, bounds)
    require(not ImageChops.difference(check, alpha).getbbox(), "Use a rectangular extension mask.")
    result = source.convert("RGB")
    w, h = source.size
    require(right-left >= max(64, left, w-right) and bottom-top >= max(64, top, h-bottom),
            "Extend by at most the source width or height on each side.")
    if left:
        result.paste(ImageOps.mirror(result.crop((left, top, 2*left, bottom))), (0, top))
    if right < w:
        result.paste(ImageOps.mirror(result.crop((2*right-w, top, right, bottom))), (right, top))
    if top:
        result.paste(ImageOps.flip(result.crop((0, top, w, 2*top))), (0, 0))
    if bottom < h:
        result.paste(ImageOps.flip(result.crop((0, 2*bottom-h, w, bottom))), (0, bottom))
    return result


def localized_input(source, mask):
    """Give the sampler the selected region and surrounding context at full working resolution."""
    from PIL import Image
    bounds = mask.getchannel("A").getbbox()
    require(bounds, "Paint the area to replace.")
    left, top, right, bottom = bounds
    width, height = source.size
    scale = min(1., max(.35, 2.45*(right-left)/width, 2.45*(bottom-top)/height))
    w,h = round(width*scale), round(height*scale)
    x = max(0, min(width-w, (left+right-w)//2))
    y = max(0, min(height-h, (top+bottom-h)//2))
    area = (x,y,x+w,y+h)
    return (source.convert("RGB").crop(area).resize(source.size, Image.Resampling.LANCZOS),
            mask.crop(area).resize(source.size, Image.Resampling.BILINEAR), area)


def background_seed(source, mask):
    """Interpolate concealed pixels from visible neighbours at progressively finer scales."""
    from PIL import Image, ImageOps, ImageFilter
    field = source.convert("RGBA")
    field.putalpha(ImageOps.invert(mask.getchannel("A")))
    require(field.getchannel("A").getbbox(), "Leave some surroundings visible.")
    pyramid = [field]
    while min(field.size) > 4:
        field = field.resize(tuple(max(1, n//2) for n in field.size), Image.Resampling.BOX)
        pyramid.append(field)
    base = pyramid.pop()
    while pyramid:
        level = pyramid.pop()
        base = base.resize(level.size, Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(1))
        base = Image.composite(level, base, level.getchannel("A"))
        base.putalpha(255)
    return base.convert("RGB")


def edge_match(original, prediction, mask, radius=18):
    """Match the visible border's low frequencies inside a repair without transferring the defect."""
    from PIL import Image, ImageChops, ImageFilter, ImageOps
    alpha=mask.getchannel("A")
    # Estimate the color correction exclusively outside the removed area.
    delta=ImageChops.subtract(original.convert("RGB"),prediction.convert("RGB"),2,128)
    delta.putalpha(ImageOps.invert(alpha))
    smooth=delta.convert("RGBa").filter(ImageFilter.GaussianBlur(radius)).convert("RGBA")
    weight=smooth.getchannel("A").point(lambda x:min(255,6*x))
    neutral=Image.new("RGB",original.size,(128,128,128))
    bias=Image.composite(smooth.convert("RGB"),neutral,weight)
    corrected=prediction.convert("RGB")
    for _ in range(2):
        corrected=ImageChops.add(corrected,bias,1,-128)
    return corrected.convert("RGBA")


def repair_context(original, generated, mask):
    """Match lines and texture across a small selection without sampling its contents."""
    import numpy as np
    from PIL import Image, ImageFilter

    alpha=mask.getchannel("A")
    bounds=alpha.getbbox()
    if not bounds:
        return edge_match(original,generated,mask)
    x,y,r,b=bounds
    # Compare visible parallel strips just beyond either side of the hole.
    # This keeps a horizon, shadow gradient or shelf edge in registration.
    source=np.asarray(original.convert("RGB"),dtype=np.float32)
    candidates=[]
    for axis,lo,hi in ((1,x,r),(0,y,b)):
        field=np.moveaxis(source,axis,1)
        if lo<8 or hi+8>field.shape[1]:
            continue
        left=field[:,lo-8:lo]
        right=field[:,hi:hi+8]
        start,end=(y,b) if axis else (x,r)
        a=left.mean(1,keepdims=True)
        z=right.mean(1,keepdims=True)
        mismatch=np.abs(a[start:end]-z[start:end]).mean()
        candidates.append((float(mismatch),axis,lo,hi,start,end))
    if not candidates:
        return edge_match(original,generated,mask)
    mismatch,axis,lo,hi,start,end=min(candidates)
    if mismatch>48:
        return edge_match(original,generated,mask)
    field=np.moveaxis(source,axis,1)[start:end]
    span=hi-lo
    # Keep a pool from either side. Sample only unselected pixels in the
    # same scanline, so fine grain follows the shoreline or shelf edge.
    depth=min(lo,field.shape[1]-hi,max(12,min(96,span)))
    left,right=field[:,lo-depth:lo],field[:,hi:hi+depth]
    a,z=left[:,-min(20,depth):].mean(1,keepdims=True),right[:,:20].mean(1,keepdims=True)
    t=np.linspace(0,1,span,dtype=np.float32)[None,:,None]
    fill=(1-t)*a+t*z
    # Reject structures and large lighting changes from the context strips.
    # Preserve RMS energy during the crossfade rather than smearing it.
    def grain(strip):
        residual=strip-strip.mean(1,keepdims=True)
        return np.clip(residual,-18,18)
    k=np.arange(span)
    u=grain(left)[:,(-k-1)%depth]
    v=grain(right)[:,(span-k-1)%depth]
    residual=((1-t)*u+t*v)/np.hypot(1-t,t)
    residual=np.moveaxis(residual,1,axis)
    fill=np.moveaxis(fill,1,axis)
    patch=generated.crop(bounds).convert("RGB")
    signal=np.asarray(patch,dtype=np.float32)
    low=np.asarray(patch.filter(ImageFilter.GaussianBlur(4)),dtype=np.float32)
    # On a smooth background strong decoder bias reads as a colored stamp.
    # Keep neural texture and a bounded share of the predicted shading.
    accent=np.clip(low-fill,-22,22)*min(.55,.055+mismatch/100)
    detail=np.clip(signal-low,-36,36)
    def energy(x):
        return float(np.abs(np.diff(x,axis=axis)).mean()) if span>1 else 0
    blend=np.clip(1.-energy(detail)/(.1+energy(residual)),0,.98)
    output=fill+accent+detail+blend*residual
    corrected=generated.copy()
    corrected.paste(Image.fromarray(np.rint(output).clip(0,255).astype("uint8")),bounds)
    return corrected


def extension_blend(source,generated,mask):
    """Extend structure through the seam, then introduce the sampler's distant detail."""
    import numpy as np
    from PIL import Image, ImageFilter, ImageOps

    prior=extended_input(source,mask)
    left,top,right,bottom=ImageOps.invert(mask.getchannel("A")).getbbox()
    height,width=source.height,source.width
    yy,xx=np.ogrid[:height,:width]
    dx=np.maximum(0,np.maximum(left-xx,xx-right+1))
    dy=np.maximum(0,np.maximum(top-yy,yy-bottom+1))
    distance=np.hypot(dx,dy)
    # A wider transition for lighting than for fine detail. The available
    # margin sets the transition range, so even narrow strips receive detail.
    span=np.maximum(np.where(xx<left,left,np.where(xx>=right,width-right,0)),
                    np.where(yy<top,top,np.where(yy>=bottom,height-bottom,0)))
    def smooth(w):
        t=np.minimum(1,distance/np.maximum(1,np.minimum(w,span)))
        return (t*t*(3-2*t)).astype(np.float32)[:,:,None]
    fine=smooth(36)
    tone=smooth(108)
    base=np.asarray(prior,dtype=np.float32)
    patch=generated.convert("RGB")
    delta=np.asarray(patch,dtype=np.float32)-base
    blur=ImageFilter.GaussianBlur(6)
    slow=np.asarray(patch.filter(blur),dtype=np.float32)-np.asarray(prior.filter(blur),dtype=np.float32)
    blended=base+tone*slow+fine*(delta-slow)
    result=Image.fromarray(np.rint(blended).clip(0,255).astype("uint8"))
    return composite(source,result,mask)


def finish_mask(source, generated, mask, area=None, *, remove=False):
    """Blend just inside the selection. Pixels of the protected region stay byte-identical."""
    from PIL import Image, ImageFilter, ImageChops
    if area is not None:
        result = source.copy()
        x,y,r,b = area
        patch=generated.resize((r-x,b-y),Image.Resampling.LANCZOS)
        if remove:
            patch=repair_context(source.crop(area),patch,mask.crop(area))
        result.paste(patch, (x,y))
        radius = 3
    else:
        return extension_blend(source,generated,mask)
    alpha = mask.getchannel("A")
    inner = alpha.filter(ImageFilter.GaussianBlur(radius)).point(lambda n: max(0, 2*n-255))
    soft = mask.copy()
    soft.putalpha(ImageChops.darker(alpha,inner) if alpha.getextrema()[1]==255 else alpha)
    return composite(source,result,soft)


def neural_size(size, edge):
    """Match the long edge without stretching the image. No silent truncation."""
    w, h = size
    scalar(edge, max(size), min(8192, max(size)*8), integer=True)
    target = tuple(round(n*edge/max(size)) for n in size)
    require(min(w,h) >= 16 and max(w,h) <= 2048 and min(target) >= 16,
            "For neural enlargement use a source between 16 and 2048 pixels per side.")
    return target


def tiled_enhance(source, edge, restore=False, strength=45, *, device="cuda", tile=None,
                  check=lambda: None, progress=lambda done, total: None):
    """Still-image inference with CPU assembly. Caller controls the qualified edge."""
    from PIL import Image
    import torch
    if __package__:
        from . import creator_inference as engine
    else:
        import creator_inference as engine
    target = neural_size(source.size, edge)
    require(type(restore) is bool and (restore or target != source.size))
    scalar(strength, 1, 100, integer=True)
    check()
    if tile is None:
        free = torch.cuda.mem_get_info()[0] if device == "cuda" else 0
        tile = 384 if free > 3*1024**3 else 192 if free > 1024**3 else 96
    scalar(tile, 32, 512, integer=True)
    # A two-stage enlargement uses Detail at both stages. Intermediate long edge
    # never exceeds 2048. No model is loaded from the project or the network.
    sizes = [target]
    if edge > max(source.size)*4:
        sizes.insert(0, neural_size(source.size, (edge+3)//4))
    source = source.convert("RGBA")
    rgb = source.convert("RGB")
    stats = {"passes":len(sizes), "retries":0, "tiles":0}
    total = sum(w*h for w,h in [source.size]+sizes[:-1])
    done = 0
    for index, size in enumerate(sizes):
        scale = 1 if rgb.size == size else 4
        pins = {}
        if scale == 4:
            pins[engine.DETAIL] = None
        if restore and index == 0:
            pins[engine.NOISE] = None
        runner = engine.Engine(pins, device=device, tile=tile, check=check)
        surface = Image.new("RGB", tuple(n*scale for n in rgb.size))
        def infer(x, y, r, b):
            # Pooling + four convolutions need 5px per model. The extra overlap
            # covers interpolation. Keep only the valid centers, including corners.
            a, t = max(0, x-16), max(0, y-16)
            patch = rgb.crop((a, t, min(rgb.width,r+16), min(rgb.height,b+16)))
            predicted = runner.render(patch)
            box = tuple(i*scale for i in (x-a,y-t,r-a,b-t))
            core = predicted.crop(box)
            if strength < 100:
                base = patch.resize(predicted.size, Image.Resampling.BICUBIC)
                core = Image.blend(base.crop(box), core, strength/100)
            surface.paste(core, (x*scale,y*scale))
        def visit(x, y, r, b):
            nonlocal done, tile
            check()
            try:
                infer(x,y,r,b)
            except torch.cuda.OutOfMemoryError:
                if max(r-x,b-y) <= 48:
                    raise ValueError("Insufficient GPU memory for the minimum tile.")
            else:
                stats["tiles"] += 1
                done += (r-x)*(b-y)
                progress(done,total)
                return
            # Leave the exception scope to release the failed prediction's tensors.
            torch.cuda.empty_cache()
            stats["retries"] += 1
            tile = max(32, min(tile, max(r-x,b-y)//2))
            runner.tile = tile
            for top in range(y,b,tile):
                for left in range(x,r,tile):
                    visit(left,top,min(r,left+tile),min(b,top+tile))
        y = 0
        while y < rgb.height:
            bottom = min(y+tile,rgb.height)
            x = 0
            while x < rgb.width:
                right = min(x+tile,rgb.width)
                visit(x,y,right,bottom)
                x = right
            y = bottom
        check()
        rgb = surface.resize(size,Image.Resampling.LANCZOS) if surface.size != size else surface
        del surface, runner
    stats["final_tile"] = tile
    rgb.putalpha(source.getchannel("A").resize(target, Image.Resampling.LANCZOS))
    return rgb, stats


def enhance(source, factor, restore, *, device="cuda", check=lambda: None):
    if __package__:
        from . import creator_inference as engine
    else:
        import creator_inference as engine
    from PIL import Image
    require(factor in (1, 2, 4) and (restore or factor > 1))
    require(max(source.size) <= (1024 if factor > 1 else 1536), "Reduce the enhancement source size.")
    pins = {}
    if factor > 1:
        pins[engine.DETAIL] = None
    if restore:
        pins[engine.NOISE] = None
    runner = engine.Engine(pins, device=device, tile=256, check=check)
    result = runner.render(source.convert("RGB"))
    size = tuple(n * factor for n in source.size)
    result = result.resize(size, Image.Resampling.LANCZOS)
    result.putalpha(source.getchannel("A").resize(size, Image.Resampling.LANCZOS))
    return result, runner.metrics


def export_name(name):
    """Portable path component, also safe in the workspace download header."""
    stem = re.sub(r"\.(png|jpe?g|webp|tiff?|zip)$", "", string(name), flags=re.I)
    stem = re.sub(r"[^\w. -]+", "_", unicodedata.normalize("NFC", stem)).strip(" ._-")
    stem = stem[:80].encode("utf-8")[:140].decode("utf-8", "ignore").rstrip(" .")
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", stem, re.I):
        stem = "image-" + stem
    return stem or "image"


def export_size(width, height, resolution):
    if resolution == "original":
        return width, height
    require(resolution in ("4k", "8k"))
    edge = (4096 if width == height else 3840) * (2 if resolution == "8k" else 1)
    longest = max(width, height)
    minimum = edge // (4 if edge > 4096 else 8)
    require(min(width, height) >= 16 and longest >= minimum,
            f"{resolution.upper()} needs a long edge of at least {minimum} px. Choose a lower resolution.")
    require(longest <= edge and (longest <= 4096 or longest == edge),
            f"Already larger than the supported source for {resolution.upper()}. Choose Original or exclude it.")
    return tuple(round(n * edge / longest) for n in (width, height))


class ImageExports:
    """One bounded writer per rental. Resolve runs on the existing serial inference worker."""
    def __init__(self, store):
        self.store = store
        self.lock = threading.RLock()
        self.renders = {}
        self.partial = None
        self.plans = {}
        self.active = None
        self.reaper = None

    def expire(self):
        # Abandoned uploads and unconfirmed plans own only unnamed files. A
        # running job holds its own references, independent of the dialog.
        with self.lock:
            now = time.monotonic()
            self.renders = {k: v for k, v in self.renders.items() if v[2] > now}
            self.plans = {k: v for k, v in self.plans.items() if v["expires"] > now}
            if self.partial and self.partial[2] <= now:
                self.partial[1].close()
                self.partial = None
            self.reaper = None
            if self.partial or self.renders or self.plans:
                self.schedule_expiry()

    def schedule_expiry(self):
        if not self.reaper:
            self.reaper = threading.Timer(60, self.expire)
            self.reaper.daemon = True
            self.reaper.start()

    def revision(self, body):
        doc = self.store.project(key(body.get("project")))
        require(doc["version"] == body.get("version"), "Project changed. Reopen Export to review it.")
        return doc

    def render(self, route, chunk):
        # Only accept newly rendered bytes. Never let a browser nominate an arbitrary
        # workspace digest as the flattened version of a different project's sheet.
        _, project, version, view, upload, offset, end = route.split("/")
        doc = self.revision(dict(project=project, version=int(version)))
        sheet = doc if view == "active" else doc.get("views", {}).get(view)
        require(sheet and sheet["layers"], "This composition is no longer available.")
        tag = (project, doc["version"], view, upload)
        with self.lock:
            if offset == "0":
                if self.partial:
                    self.partial[1].close()
                self.space(MAX_ASSET + 2**26)
                self.partial = tag, tempfile.TemporaryFile(dir=self.store.root), time.monotonic() + 300
                self.schedule_expiry()
            require(self.partial and self.partial[0] == tag, "Another upload interrupted this render. Retry.")
            stream = self.partial[1]
            require(stream.tell() == int(offset) and 0 < len(chunk) <= MAX_ASSET - stream.tell())
            stream.write(chunk)
            if end == "more":
                return dict(offset=stream.tell())
            self.partial = None
        with stream:
            stream.seek(0)
            image = decode(stream.read(MAX_ASSET + 1))
            require(image.size == (sheet["width"], sheet["height"]), "The canvas dimensions changed.")
            raw = png(image)
        # Keep the canonical digest for prior Resolve matches without adding
        # flattened copies or thumbnails to the project's permanent media.
        staged = tempfile.TemporaryFile(dir=self.store.root)
        staged.write(raw)
        staged.flush()
        item = dict(src=hashlib.sha256(raw).hexdigest(), width=image.width, height=image.height, staged=staged)
        with self.lock:
            self.renders[upload] = tag, item, time.monotonic() + 900
            self.schedule_expiry()
            while len(self.renders) > 384:
                self.renders.pop(next(iter(self.renders)))
        return dict(render=upload)

    def history(self, project):
        try:
            return parse(self.store.read(key(project) + ".exports", 2**20))
        except FileNotFoundError:
            return {"files": [], "masters": {}}

    def remember(self, project, *, file=None, master=None):
        with self.lock:
            data = self.history(project)
            if file:
                data["files"] = [file] + [f for f in data["files"] if f["filename"] != file["filename"]][:29]
            if master:
                data["masters"][master[0]] = master[1]
                if len(data["masters"]) > 1024:
                    oldest = min(data["masters"], key=lambda k: data["masters"][k]["created"])
                    del data["masters"][oldest]
            self.store.write(project + ".exports", encode(data))

    def status(self, project, cancel=None):
        self.store.project(project)
        with self.lock:
            job = self.active
            current = None
            if job and job["project"] == project:
                if cancel and job["id"] == cancel and job["state"] in ("processing", "packaging"):
                    job["stop"].set()
                current = {k: v for k, v in job.items() if k != "stop"}
                inference = self.store.export_task
                if inference:
                    current["inference"] = inference.get("inference_percent", 0)
            elif cancel:
                raise FileNotFoundError
            files = self.history(project)["files"]
            with portable._directory(self.store.base, "output") as output:
                names = set(os.listdir(output))
            return dict(current=current, files=[f for f in files if f["filename"] in names])

    def source(self, doc, selector):
        if type(selector) is int:
            scalar(selector, 0, len(doc["assets"]) - 1, integer=True)
            return {k: doc["assets"][selector][k] for k in ("name", "width", "height", "src")}
        require(isinstance(selector, dict) and set(selector) == {"render", "view"})
        view, token = selector["view"], key(selector["render"])
        with self.lock:
            tag, item, _ = self.renders.get(token, (None, None, None))
        require(tag == (doc["id"], doc["version"], view, token), "Render expired. Prepare the composition again.")
        asset_id = doc.get("activeAsset") if view == "active" else view
        name = next((a["name"] for a in doc["assets"] if asset_id and a.get("assetId") == asset_id), doc["title"])
        return dict(item, name=export_name(name) + " - edited")

    def plan(self, body):
        from PIL import features
        doc = self.revision(body)
        project = doc["id"]
        fmt, res = body.get("format"), body.get("resolution")
        require(fmt in ("png", "jpeg", "webp", "tiff") and res in ("original", "4k", "8k"))
        require(fmt != "webp" or features.check("webp"), "WebP encoding is unavailable. Choose another format.")
        options = dict(format=fmt, quality=scalar(body.get("quality"), 1, 100, integer=True),
                       compression=body.get("compression"), alpha=body.get("alpha"))
        require(type(options["alpha"]) is bool and options["compression"] in ("standard", "fast", "small", "raw"))
        items, batch = body.get("items"), body.get("batch")
        require(type(batch) is bool and isinstance(items, list) and 1 <= len(items) <= (513 if batch else 1))
        cache = self.history(project)["masters"]
        with self.store.lock:
            jobs = [dict(j) for j in self.store.jobs.values() if j["settings"]["project"] == project]
        for job in jobs:
            s = job["settings"]
            if (s["operation"] == "enhance" and s.get("profile") == "preserve" and s.get("intensity") == 90
                    and s.get("restore") is False and job["state"] == "complete"):
                cache[s["source"] + ":" + str(s["edge"])] = job["output"]
        # A stored master can be carried by a signed import or a saved copy.
        # Only use assets that belong to this exact project and match the recipe.
        for asset in doc["assets"]:
            s = asset.get("settings", {})
            if (s.get("operation") == "enhance" and s.get("profile") == "preserve" and s.get("intensity") == 90
                    and s.get("restore") is False and asset.get("source") and s.get("source") == asset["source"]
                    and s.get("edge") == max(asset["width"], asset["height"])):
                cache[asset["source"] + ":" + str(s["edge"])] = asset
        rows, used, pending, problems = [], set(), {}, []
        reserved = peak = 0
        with self.store.directory() as directory:
            present = set(os.listdir(directory))
        for selector in items:
            source = self.source(doc, selector)
            stem = export_name(source["name"])
            name, number = stem, 1
            while name.casefold() in used:
                number += 1
                name = f"{stem} ({number})"
            used.add(name.casefold())
            size = source["width"], source["height"]
            try:
                target = export_size(*size, res)
                if "staged" not in source:
                    require(source["src"] + ".png" in present, "Restore the missing source or exclude this image.")
                    self.check_dimensions(source["src"], size)
            except ValueError as exc:
                problems.append(f"{name} ({size[0]} × {size[1]}) — {exc}")
                continue
            edge = max(target)
            recipe = source["src"] + ":" + str(edge)
            output = source["src"]
            pixels = target[0] * target[1]
            if target != size:
                master = cache.get(recipe, {})
                if ((master.get("width"), master.get("height")) == target
                        and key(master.get("src"), 64) + ".png" in present):
                    output = master["src"]
                    self.check_dimensions(output, target)
                else:
                    output = None
                    if recipe not in pending:
                        pending[recipe] = dict(source=source["src"], edge=edge, staged=source.get("staged"))
                        reserved += 5 * pixels + 1024**2
                        peak = max(peak, 12 * pixels + 2**26)
            rows.append(dict(name=name + "." + fmt, src=output, recipe=recipe, size=target,
                             staged=source.get("staged") if size == target else None))
            reserved += 6 * pixels + 65536
            peak = max(peak, 6 * pixels + 65536)
        if problems:
            return dict(problems=problems)
        if pending:
            require({"enhance", "photo", "resolve"} <= self.store.features
                    and (res != "8k" or "ultra" in self.store.features),
                    "This rental does not support the requested Resolve size. Choose Original or a lower resolution.")
            require(not self.store.queue_warning, self.store.queue_warning)
            require(all(j["state"] in ("failed", "cancelled", "complete") for j in jobs),
                    "Wait for this project’s existing jobs to finish, then check for matching masters again.")
        # Allow the qualified 180-second worker timeout per unique new inference.
        seconds = 180 * len(pending)
        need = reserved + peak + 256 * 1024**2
        self.space(need)
        uid = uuid.uuid4().hex
        filename = export_name(body.get("name") or doc["title"]) + "-" + uid[:12] + "." + ("zip" if batch else fmt)
        info = dict(id=uid, project=project, version=doc["version"], count=len(rows), new=len(pending),
                    seconds=seconds, required=need, filename=filename)
        with self.lock:
            self.plans[uid] = dict(info=info, options=options, rows=rows, pending=pending,
                                   batch=batch, expires=time.monotonic() + 300)
            for selector in items:
                if isinstance(selector, dict):
                    self.renders.pop(selector["render"], None)
            self.schedule_expiry()
            while len(self.plans) > 8 or sum(len(p["rows"]) for p in self.plans.values()) > 1024:
                self.plans.pop(next(iter(self.plans)))
        return info

    def check_dimensions(self, digest, size):
        from PIL import Image
        try:
            with media.open_owned(self.store.root, key(digest, 64) + ".png") as source:
                with Image.open(source, formats=["PNG"]) as image:
                    require(image.size == size and image.n_frames == 1, "Restore the source with its original dimensions.")
        except (OSError, Image.DecompressionBombError) as error:
            raise ValueError("Restore the missing or unreadable image.") from error

    def space(self, need):
        require(shutil.disk_usage(self.store.root).free > need,
                f"Allow {need / 1024**3:.2f} GiB of free workspace storage. Choose fewer images or a smaller size.")

    def start(self, body, approved):
        uid, project = key(body.get("id")), key(body.get("project"))
        with self.lock:
            if self.active and self.active["project"] == project and self.active["id"] == uid:
                return dict(id=uid)
            plan = self.plans.get(uid)
            require(plan and plan["info"]["project"] == project and time.monotonic() < plan["expires"],
                    "Export plan expired. Review the selection and retry.")
            info = plan["info"]
            self.revision(info)
            require(not self.active or self.active["state"] not in ("processing", "packaging"),
                    "Another export is running. Wait for it to finish.")
            require(not info["seconds"] or approved == str(info["seconds"]), "Check available rental credit again.")
            self.space(info["required"])
            if plan["pending"]:
                cache = self.history(project)["masters"]
                with self.store.directory() as directory:
                    present = set(os.listdir(directory))
                require(not any(k in cache and key(cache[k]["src"], 64) + ".png" in present for k in plan["pending"]),
                        "New masters are ready. Review this export again.")
            job = dict(info, state="processing", done=0, stop=threading.Event())
            self.active = job
            del self.plans[uid]
            threading.Thread(target=self.process, args=(job, plan), daemon=True).start()
            return dict(id=uid)

    def resolve(self, job, request):
        store = self.store
        settings = store.validate_request(dict(request, operation="enhance", project=job["project"],
                                               profile="preserve", intensity=90, restore=False))
        task = dict(id=uuid.uuid4().hex, settings=settings, state="queued",
                    event=threading.Event(), staged=request["staged"])
        with store.lock:
            require(store.export_task is None)
            store.export_task = task
            store.wake_worker()
        while not task["event"].wait(.2):
            if job["stop"].is_set():
                task["cancel"] = True
        if task["state"] == "cancelled":
            raise InterruptedError
        require(task["state"] == "complete", task.get("error", "Resolve failed. Retry this export."))
        return task["output"]

    @staticmethod
    def check(job):
        if job["stop"].is_set():
            raise InterruptedError

    def process(self, job, plan):
        try:
            results = {}
            for recipe, request in plan["pending"].items():
                self.check(job)
                output = self.resolve(job, request)
                results[recipe] = output["src"]
                self.remember(job["project"], master=(recipe, dict(output, created=time.time())))
                job["done"] += 1
            for row in plan["rows"]:
                if not row["src"]:
                    row["src"] = results[row["recipe"]]
            job.update(state="packaging", done=0)
            self.package(job, plan)
        except InterruptedError:
            job["state"] = "cancelled"
        except Exception as error:
            job.update(state="failed", error=str(error) if type(error) is ValueError else
                       "Export failed. Check source files and free workspace storage, then retry.")

    def package(self, job, plan):
        import zipfile
        with portable._directory(self.store.base, "output") as directory:
            fd = os.open(".", os.O_TMPFILE | os.O_RDWR, 0o600, dir_fd=directory)
            with os.fdopen(fd, "w+b") as target:
                container = zipfile.ZipFile(target, "w", allowZip64=True) if plan["batch"] else contextlib.nullcontext()
                with container as archive:
                    for row in plan["rows"]:
                        self.check(job)
                        with tempfile.TemporaryFile(dir=self.store.root) as encoded:
                            self.encode(row, plan["options"], encoded)
                            encoded.seek(0)
                            dest = archive.open(row["name"], "w") if archive else contextlib.nullcontext(target)
                            with dest as stream:
                                while block := encoded.read(1024**2):
                                    self.check(job)
                                    stream.write(block)
                        job["done"] += 1
                target.flush()
                os.fsync(fd)
                with self.lock:
                    self.check(job)
                    os.link(f"/proc/self/fd/{fd}", job["filename"], dst_dir_fd=directory, follow_symlinks=True)
                    os.fsync(directory)
                    job.update(state="complete", bytes=target.tell())
                    self.remember(job["project"], file={k: job[k] for k in ("id", "filename", "count", "bytes")})

    def encode(self, row, options, stream):
        from PIL import Image
        fmt, compression = options["format"], options["compression"]
        file = row["staged"]
        if file:
            file.seek(0)
        with (contextlib.nullcontext(file) if file else
              media.open_owned(self.store.root, key(row["src"], 64) + ".png")) as source:
            size = os.fstat(source.fileno()).st_size
            scalar(size, 1, MAX_MASTER, integer=True)
            direct = fmt == "png" and options["alpha"] and compression == "standard"
            digest = portable._copy(source, size, stream if direct else None)
            require(digest == row["src"] and not source.read(1), "Source media changed. Restore it and retry.")
            source.seek(0)
            with Image.open(source, formats=["PNG"]) as image:
                require(image.size == row["size"] and image.n_frames == 1, "Image dimensions changed.")
                if direct:
                    return
                image.load()
                image.info.clear()
                if fmt == "jpeg" or not options["alpha"]:
                    opaque = Image.new("RGB", image.size, "white")
                    opaque.paste(image, mask=image.getchannel("A") if "A" in image.getbands() else None)
                    image = opaque
                if fmt == "png":
                    image.save(stream, "PNG", compress_level={"small": 9, "fast": 1}.get(compression, 3))
                elif fmt == "tiff":
                    image.save(stream, "TIFF", compression="raw" if compression == "raw" else "tiff_deflate")
                elif fmt == "webp":
                    image.save(stream, "WEBP", lossless=compression == "small", quality=options["quality"], exact=True)
                else:
                    image.save(stream, "JPEG", quality=options["quality"], subsampling=0)


class Store:
    def __init__(self, base, runtime, models, *, features=()):
        self.base = Path(base)
        self.root = self.base.parent / ".coresome-images"
        self.root.mkdir(mode=0o700, exist_ok=True)
        require(not self.root.is_symlink() and self.root.is_dir())
        self.runtime = runtime
        self.models = tuple(models)
        self.features = frozenset(features)
        self.lock = threading.RLock()
        self.io_slots = threading.BoundedSemaphore(2)
        self.jobs = {}
        self.worker = None
        self.export_task = None
        self.exports = ImageExports(self)
        self.resident = None
        self.verified = set()
        self.queue_warning = None
        try:
            self.recover()
        except (ValueError, KeyError, TypeError, OSError):
            self.jobs.clear()
            self.queue_warning = "Queue history could not be read. Restore queue.json or move it aside and restart."

    @contextlib.contextmanager
    def directory(self):
        fd = os.open(self.root, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        try:
            yield fd
        finally:
            os.close(fd)

    @contextlib.contextmanager
    def publish(self, name):
        with self.directory() as fd:
            part = "." + uuid.uuid4().hex
            handle = os.open(part, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            try:
                with os.fdopen(handle, "wb") as stream:
                    yield stream
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(part, name, src_dir_fd=fd, dst_dir_fd=fd)
                os.fsync(fd)
            finally:
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(part, dir_fd=fd)

    def write(self, name, raw):
        with self.publish(name) as stream:
            stream.write(raw)

    def read(self, name, limit=MAX_PROJECT):
        with media.open_owned(self.root, name) as stream:
            data = stream.read(limit+1)
        require(len(data) <= limit)
        return data

    def save_image(self, image, *, master=False):
        require(min(image.size) >= 16 and max(image.size) <= (8192 if master else 4096))
        raw = png(image)
        digest = hashlib.sha256(raw).hexdigest()
        self.store_png(digest, raw, image)
        return dict(src=digest, width=image.width, height=image.height)

    def store_png(self, digest, raw, image):
        self.write(digest+".png", raw)
        if max(image.size)>4096:
            # Store a bounded review copy only. The original remains the asset ID.
            preview=image.copy()
            preview.thumbnail((1536,1536))
            self.write(digest+".preview.png", png(preview))
            thumb=preview
        else:
            thumb = image.copy()
        thumb.thumbnail((240, 240))
        self.write(digest+".thumb.png", png(thumb))

    def image(self, digest):
        data = self.read(key(digest, 64)+".png", MAX_ASSET)
        require(hashlib.sha256(data).hexdigest() == digest, "This image has changed on disk.")
        return decode(data)

    def list_projects(self):
        with self.directory() as fd:
            names = [name for name in os.listdir(fd) if re.fullmatch(r"[0-9a-f]{32}\.project", name)]
        rows = []
        for name in names:
            try:
                doc = self.project(name[:-8])
                rows.append({k:doc[k] for k in ("id", "title", "version", "saved")})
            except (OSError, KeyError, ValueError, TypeError):
                rows.append(dict(id=name[:-8], title="Unreadable project", saved=0, damaged=True))
        return sorted(rows, key=lambda row: -row["saved"])

    def project(self, uid):
        doc = parse(self.read(key(uid)+".project"))
        require("creative" not in doc or "creative" in self.features, "Coresome Assets requires Image Studio Pro.")
        refs = validate_project(doc)
        require(doc["id"] == uid)
        with self.directory() as fd:
            doc["missing"] = sorted(refs - {p[:-4] for p in os.listdir(fd) if re.fullmatch("[a-f0-9]{64}\\.png", p)})
        return doc

    def save(self, body):
        with self.lock:
            doc = dict(body)
            doc.pop("missing", None)
            require("creative" not in doc or "creative" in self.features, "Coresome Assets requires Image Studio Pro.")
            validate_project(doc)
            try:
                old = self.project(doc["id"])
            except FileNotFoundError:
                require(len(self.list_projects()) < 128, "Project limit reached.")
                old = {"version": 0}
            if old["version"] != doc["version"]:
                raise self.runtime.CreatorConflict("Another tab saved this project. Save a copy or reopen it.")
            doc.update(version=doc["version"]+1, saved=time.time())
            validate_project(doc)
            self.write(doc["id"]+".project", encode(doc))
            return {k:doc[k] for k in ("id", "version", "saved")}

    def recover(self):
        try:
            saved = parse(self.read("queue.json", 2**21))
        except FileNotFoundError:
            return
        require(isinstance(saved, list) and len(saved) <= 128)
        for job in saved:
            key(job["id"])
            key(job["settings"]["project"])
            require(job["id"] not in self.jobs)
            if job.get("output"):
                key(job["output"]["src"], 64)
            if job["state"] not in ("complete", "failed", "cancelled"):
                job.update(state="failed", error="Workspace restarted. Review and retry this image.")
            self.jobs[job["id"]] = job

    def snapshot(self):
        with self.lock:
            return dict(jobs=[dict(j) for j in self.jobs.values()], resident=self.resident, warning=self.queue_warning)

    def persist(self):
        self.write("queue.json", encode(list(self.jobs.values())))

    def validate_request(self, data):
        require(isinstance(data, dict))
        project = key(data.get("project"))
        doc = self.project(project)
        operation = data.get("operation")
        require(operation in ("generate", "edit", "inpaint", "expand", "enhance", "segment"), "Unsupported image operation.")
        if operation in ("inpaint", "expand", "enhance", "segment"):
            require(operation in self.features, "This operation is unavailable on this rental.")
        body = dict(operation=operation, project=project)
        if data.get("target") is not None:
            require(operation == "generate" and "creative" in self.features and data.get("revision") == doc["version"],
                    "Save this profile and retry.")
            target = data["target"]
            creative.exact(target, "id version room view")
            item = next((i for i in doc.get("creative",{}).get("items",[]) if i["id"] == target["id"]),None)
            require(item, "The selected profile is unavailable.")
            version = item["versions"][item["cursor"]]
            require(target["version"] == version["id"] and
                    (target["room"] == "" or target["room"] in {r["id"] for r in version["rooms"]}))
            string(target["view"],120)
            body["target"] = dict(target)
        if data.get("bindings") or data.get("references"):
            require("creative" in self.features and operation == "generate" and data.get("bindings"),
                    "Select profiles in Coresome Assets first.")
        if operation != "generate":
            body["source"] = key(data.get("source"), 64)
        if operation in ("inpaint", "expand"):
            body["mask"] = key(data.get("mask"), 64)
        if operation == "segment":
            return body
        if operation == "enhance":
            if "edge" in data:
                require("photo" in self.features and "factor" not in data and type(data.get("restore")) is bool,
                        "The selected enhancement method is unavailable.")
                edge=scalar(data["edge"],16,8192 if "ultra" in self.features else 4096,integer=True)
                intensity=scalar(data.get("intensity",45),1,100,integer=True)
                if "profile" in data:
                    require("resolve" in self.features and data["profile"] in
                            ("preserve","product","landscape","portrait","restore","detail"),
                            "This enhancement profile is not available.")
                    require(data["restore"] is False, "Choose Restoration for noise reduction.")
                    body["profile"]=data["profile"]
                elif edge>4096 and "resolve" in self.features:
                    raise ValueError("Choose Resolve for outputs above 4096 pixels.")
                return dict(body, edge=edge, intensity=intensity, restore=data["restore"])
            require(type(data.get("restore")) is bool and type(data.get("factor")) is int and data["factor"] in (1,2,4))
            require(data["restore"] or data["factor"] > 1)
            return dict(body, factor=data["factor"], restore=data["restore"])
        model = data.get("model")
        require(model in self.models and (model in PINS or model in extra.PINS or model == qwen_edit.MODEL), "This model is unavailable on this rental.")
        prompt = string(data.get("prompt"), 2000).strip()
        require(prompt, "Describe the image or change first.")
        if "creative" in self.features and operation == "generate":
            body.update(creative.resolve(doc, data, prompt))
            if body.get("references"):
                require(model in (FLUX,qwen_edit.MODEL) or "creative-base" in self.features, "Choose Klein 4B for references.")
        dims = (data.get("width"),data.get("height"))
        if model == qwen_edit.MODEL:
            require({"creative","qwen-edit"} <= self.features and operation in ("generate","edit")
                    and (operation=="edit" or 1<=len(body.get("references",[]))<=3)
                    and dims==(1024,1024) and all(type(n) is int for n in dims)
                    and not set(data).intersection(("negative","cfg","strength")),
                    "Qwen Edit requires one to three views and 1024 × 1024 output.")
            return dict(body, model=model, prompt=prompt, width=1024,height=1024,
                        seed=scalar(data.get("seed"),0,2**32-1,integer=True),
                        steps=scalar(data.get("steps"),40,40,integer=True))
        if model in extra.PINS:
            steps=9 if model==extra.ZIMAGE else 50
            require(operation=="generate" and dims==(1024,1024)
                    and all(type(n) is int for n in dims)
                    and not set(data).intersection(("negative","cfg","strength")),
                    "Choose 1024 × 1024 text generation for this model.")
            return dict(body, model=model, prompt=prompt, width=1024, height=1024,
                        seed=scalar(data.get("seed"),0,2**32-1,integer=True),
                        steps=scalar(data.get("steps"),steps,steps,integer=True))
        if model==FLUX and operation=="generate" and "large" in self.features and dims in NATIVE_KLEIN:
            w,h=(scalar(n,1024,2048,integer=True) for n in dims)
        else:
            w, h, _ = self.runtime.creator_capabilities.dimensions(model, data)
            require(w*h <= 1024**2, "Use up to 1,048,576 pixels for this model and operation.")
        if operation in ("expand", "inpaint"):
            require(model == SDXL, "Masked editing needs SDXL.")
            if operation == "inpaint":
                require(type(data.get("remove", False)) is bool)
                require(not data.get("remove") or "remove" in self.features, "Object removal is unavailable.")
                body["remove"] = data.get("remove", False)
        body.update(model=model, prompt=prompt, width=w, height=h, seed=scalar(data.get("seed"), 0, 2**32-1, integer=True),
                    steps=scalar(data.get("steps"), 4, 4 if model == FLUX else 40, integer=True))
        if model == SDXL:
            body.update(negative=string(data.get("negative",""), 2000), cfg=scalar(data.get("cfg", 7), 1, 15))
            if operation != "generate":
                body.update(strength=scalar(data.get("strength", .65), .1, 1))
        else:
            require(not (set(data) & {"negative", "cfg", "strength"}), "These controls require SDXL.")
        return body

    def submit(self, body):
        require(not self.queue_warning, self.queue_warning)
        uid = key(body.get("id"))
        settings = self.validate_request(body)
        with self.lock:
            if uid in self.jobs:
                job = self.jobs[uid]
                require(job["settings"] == settings, "This request ID was already used.")
                return job
            require(sum(j["state"] not in ("complete","failed","cancelled") for j in self.jobs.values()) < 12,
                    "The queue is full. Wait for a job to finish.")
            while len(self.jobs) >= 128:
                del self.jobs[next(k for k, j in self.jobs.items() if j["state"] in ("complete","failed","cancelled"))]
            job = dict(id=uid, settings=settings, state="queued", created=time.time())
            self.jobs[uid] = job
            try:
                self.persist()
            except Exception:
                del self.jobs[uid]
                raise
            self.wake_worker()
            return job

    def wake_worker(self):
        if self.worker is None:
            self.worker = threading.Thread(target=self.process, daemon=True)
            self.worker.start()

    def cancel(self, uid):
        with self.lock:
            job = self.jobs.get(key(uid))
            if not job:
                raise FileNotFoundError
            if job["state"] == "queued":
                job.update(state="cancelled", finished=time.time())
            elif job["state"] not in ("complete","failed","cancelled"):
                job["cancel"] = True
            self.persist()
            return job

    def process(self):
        while True:
            with self.lock:
                job = next((j for j in self.jobs.values() if j["state"] == "queued"), self.export_task)
                if job is None:
                    self.worker = None
                    return
                job.update(state="preparing", started=time.time())
            try:
                require(shutil.disk_usage(self.root).free > 256*1024**2, "Free some workspace storage first.")
                result = self.run(job)
                with self.lock:
                    if job.get("cancel"):
                        raise InterruptedError
                    job.update(state="complete", output=result)
            except InterruptedError:
                job.update(state="cancelled")
            except Exception as error:
                self.resident = None
                job.update(state="failed", error=str(error) if type(error) is ValueError else
                           "Processing failed. Check free space and model availability, then retry a smaller image.")
            finally:
                with self.lock:
                    job.update(finished=time.time())
                    if job is self.export_task:
                        self.export_task = None
                        job["event"].set()
                    else:
                        try:
                            self.persist()
                        except OSError:
                            job["warning"] = "Could not save queue history. Check workspace space."

    def call(self, path, data=None):
        status, response = self.runtime._upstream_json(path, method="POST" if data is not None else "GET",
                                                       payload=data, timeout=30)
        require(status == 200, "The image engine could not complete this request.")
        return response

    def unload(self, job):
        job["state"] = "releasing memory"
        queue = self.call("/queue")
        require(not queue.get("queue_running") and not queue.get("queue_pending"), "The GPU is already busy.")
        self.call("/free", {"unload_models": True, "free_memory": True})
        self.resident = None

    def model_ready(self, model):
        try:
            if model==qwen_edit.MODEL:
                return model in self.models and "qwen-edit" in self.features and qwen_edit.verify(self.runtime)
            if model not in self.models or model not in extra.PINS:
                return False
            if self.runtime._comfy_model_state(FLUX).get("source")!="shared-cache":
                return False
            # The first queued job hashes the checkpoints. Do not block a metadata
            # request behind a multi-gigabyte disk read.
            return bool(extra.links(self.runtime,model))
        except (OSError,ValueError):
            return False

    def verify_subject(self):
        path=self.runtime.MODEL_CACHE_ROOT/"birefnet-lite/segmentation/model.safetensors"
        require(path.resolve()==path and path.is_file() and os.statvfs(path).f_flag & os.ST_RDONLY,
                "The verified subject selection cache is not mounted.")

    def verify(self, model):
        if model==qwen_edit.MODEL:
            require("qwen-edit" in self.features and model in self.models)
            return qwen_edit.verify(self.runtime, self.verified)
        if model in extra.PINS:
            self.verify(FLUX)
            extra.links(self.runtime,model,self.verified)
            return
        app = self.runtime
        files = app._comfy_shared_files(model)
        pins = app.COMFY_MODELS[model]["files"]
        require(files and len(files) == len(pins), "Model cache is incomplete.")
        for (path, dest), pin in zip(files, pins):
            require(path.is_file() and os.statvfs(path).f_flag & os.ST_RDONLY and path.stat().st_size == pin["size"]
                    and (app.COMFY_BASE/dest).is_symlink() and (app.COMFY_BASE/dest).resolve() == path,
                    "The verified read-only model is missing. Reopen this workspace.")
            identity = (path, path.stat().st_ino, path.stat().st_mtime_ns, pin["sha256"])
            if identity not in self.verified:
                require(app._sha256_file(path) == pin["sha256"], "Model integrity check failed.")
                self.verified.add(identity)

    def run(self, job):
        s = job["settings"]
        op = s["operation"]
        if job.get("staged"):
            raw = os.pread(job["staged"].fileno(), MAX_ASSET + 1, 0)
            require(hashlib.sha256(raw).hexdigest() == s["source"], "The rendered composition changed.")
            source = decode(raw)
            del raw
        else:
            source = self.image(s["source"]) if "source" in s else None
        mask = self.image(s["mask"]) if "mask" in s else None
        if job.get("cancel"):
            raise InterruptedError
        if op in ("enhance","segment"):
            edge=s.get("edge")
            mode=s.get("profile","legacy")
            target=source.size
            if op=="segment":
                mode="segment"
                self.verify_subject()
            elif mode!="legacy":
                require(edge is not None and edge>max(source.size), "Choose a larger output for Resolve.")
            if edge is not None:
                if mode=="legacy":
                    target=neural_size(source.size,edge)
                else:
                    require(edge<=max(source.size)*8 and (edge<=4096 or edge<=max(source.size)*4),
                            "Choose an original at least a quarter of the target size for large masters.")
                    target=tuple(round(n*edge/max(source.size)) for n in source.size)
                require(edge>max(source.size) or s["restore"], "Choose a larger size or reduce noise.")
                require(shutil.disk_usage(self.root).free > target[0]*target[1]*12+2**26,
                        "Free space for the enhanced file and its temporary copy.")
            self.unload(job)
            job["state"] = "selecting subject" if op=="segment" else "enhancing"
            # One isolated process releases CUDA allocations on completion or cancellation.
            with tempfile.TemporaryDirectory(dir=self.root) as tmp:
                stage = Path(tmp)
                (stage/"source.png").write_bytes(png(source))
                with subprocess.Popen([sys.executable, "-I", str(Path(__file__).resolve()), tmp,
                                       str(s.get("factor",0)),str(int(s.get("restore",False))),str(edge or 0),
                                       str(s.get("intensity",100)),mode], stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL) as child:
                    os.set_blocking(child.stdout.fileno(),False)
                    try:
                        end = time.monotonic()+180
                        while child.poll() is None:
                            if job.get("cancel"):
                                raise InterruptedError
                            require(time.monotonic() < end, "Enhancement timed out.")
                            # Only the trusted child writes a byte per measured percentage.
                            values=child.stdout.read(1024)
                            if values and values[-1]<=100:
                                job["inference_percent"]=values[-1]
                            time.sleep(.2)
                    finally:
                        if child.poll() is None:
                            child.kill()
                require(child.returncode == 0, "Subject selection failed. Try a manual mask." if op=="segment" else
                        "Enhancement failed. Try a smaller image.")
                with media.open_owned(stage, "result.png") as f:
                    master=bool(edge and edge>4096)
                    output=decode(f.read((MAX_MASTER if master else MAX_ASSET)+1),master=master)
                    require(output.size == (target if edge or op=="segment" else tuple(n*s["factor"] for n in source.size)),
                            "The enhancement output dimensions changed.")
                    return self.save_image(output,master=master)
        model = s["model"]
        if self.resident != model:
            self.unload(job)
        job["state"] = "checking model"
        self.verify(model)
        app = self.runtime
        params = dict(model_id=model, workflow="text_to_image" if op=="generate" else "image_to_image",
                      width=s["width"], height=s["height"], steps=s["steps"], seed=s["seed"], prompt=s["prompt"],
                      negative_prompt=s.get("negative",""), cfg=s.get("cfg",7), denoise=s.get("strength",1))
        with contextlib.ExitStack() as stack:
            def stage(image):
                name = "studio-"+uuid.uuid4().hex+".png"
                fd = os.open(self.base/"input", os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
                stack.callback(os.close, fd)
                with os.fdopen(os.open(name, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600, dir_fd=fd), "wb") as f:
                    stack.callback(remove_owned, fd, name, os.fstat(f.fileno()))
                    f.write(png(image))
                return name
            area = None
            engine_mask = mask
            if source:
                if mask:
                    require(source.size == mask.size == (s["width"],s["height"]) and mask.getchannel("A").getbbox(),
                            "Paint a mask on a matching native canvas first.")
                if op == "expand":
                    params["denoise"] = .48
                    params["image_name"] = stage(extended_input(source, mask))
                    from PIL import ImageFilter
                    engine_mask = mask.copy()
                    engine_mask.putalpha(mask.getchannel("A").filter(ImageFilter.MaxFilter(17)))
                elif op == "inpaint":
                    patch,engine_mask,area = localized_input(source,mask)
                    if s.get("remove"):
                        patch = background_seed(patch,engine_mask)
                        params["denoise"] = .46
                    params["image_name"] = stage(patch)
                else:
                    params["image_name"] = stage(source.convert("RGB"))
            if model == qwen_edit.MODEL:
                names = [params["image_name"]] if source else [stage(self.image(d).convert("RGB")) for d in s["references"]]
                graph=qwen_edit.graph(s.get("conditioning",s["prompt"]),s["seed"],names)
            elif model in extra.PINS:
                graph=extra.graph(app,model,s["width"],s["height"],s["prompt"],s["seed"],
                                  compact="compact" in self.features)
            elif s["width"]*s["height"]>1024**2:
                require("large" in self.features and op=="generate" and model==FLUX and
                        (s["width"],s["height"]) in NATIVE_KLEIN)
                # Reuse the reviewed fixed graph, including its exact model files.
                # Set the latent AND scheduler inputs before sampling. No post-resize.
                _,graph=app._comfy_workflow(dict(params,width=1024,height=1024))
                for node in ("66","62"):
                    graph[node]["inputs"].update(width=s["width"],height=s["height"])
                graph["65"]["class_type"]="VAEDecodeTiled"
                graph["65"]["inputs"].update(tile_size=512,overlap=64,temporal_size=64,temporal_overlap=8)
            else:
                _,graph=app._comfy_workflow(params)
            if model != qwen_edit.MODEL and s.get("references"):
                require("creative" in self.features and op == "generate" and
                        (model == FLUX or (model == extra.BASE and "creative-base" in self.features)))
                graph["74"]["inputs"]["text"] = s["conditioning"]
                refs = s["references"]
                creative.condition(graph, [stage(creative.fit(self.image(d), len(refs))) for d in refs])
            if mask:
                inverse = engine_mask.copy()
                inverse.putalpha(engine_mask.getchannel("A").point(lambda x: 255-x))
                masked_graph(graph, stage(inverse))
                if op == "expand" or s.get("remove"):
                    graph["202"] = {"class_type": "SetLatentNoiseMask", "inputs": {
                        "samples": ["11", 0], "mask": ["201", 1]}}
            if job.get("cancel"):
                raise InterruptedError
            job["state"] = "loading and sampling" if self.resident != model else "sampling"
            graph["9"]["inputs"]["filename_prefix"] = "studio-"+job["id"]
            start = time.monotonic()
            pid = self.call("/prompt", {"prompt":graph, "client_id":job["id"]}).get("prompt_id")
            require(isinstance(pid,str) and re.fullmatch("[a-f0-9-]{32,36}",pid))
            interrupted = False
            timeout = 900 if model==qwen_edit.MODEL else 300
            while True:
                if job.get("cancel") or time.monotonic()-start > timeout:
                    if not interrupted:
                        self.call("/queue", {"delete":[pid]})
                        active = self.call("/queue").get("queue_running", [])
                        if any(row[1] == pid for row in active):
                            self.call("/interrupt", {"prompt_id": pid})
                        interrupted = True
                    queue = self.call("/queue")
                    if not any(row[1] == pid for row in queue["queue_running"]+queue["queue_pending"]):
                        self.resident = None
                        if job.get("cancel"):
                            raise InterruptedError
                        raise ValueError("Generation timed out.")
                    require(time.monotonic()-start < timeout+40, "The engine is still stopping.")
                item = self.call("/history/"+pid).get(pid)
                if item:
                    require(item.get("status",{}).get("status_str") == "success",
                            "Generation failed. Try a smaller size. Memory will be released before retrying.")
                    output, = item["outputs"]["9"]["images"]
                    filename = output["filename"]
                    require(output.get("type") == "output" and not output.get("subfolder")
                            and re.fullmatch("studio-"+job["id"]+"_[0-9]+_?\\.png", filename))
                    directory = stack.enter_context(portable._directory(self.base, "output"))
                    with media.open_owned(self.base, "output", filename) as stream:
                        identity = os.fstat(stream.fileno())
                        generated = decode(stream.read(MAX_ASSET+1))
                    require(generated.size == (s["width"],s["height"]))
                    self.resident = model
                    result = self.save_image(finish_mask(source, generated, mask, area, remove=s.get("remove",False)) if mask else generated)
                    # Only this job's private intermediary. The canonical output is immutable.
                    remove_owned(directory, filename, identity)
                    return result
                time.sleep(.3)

    def archive(self, body, operation):
        require("portable" in self.features, "Transfer is unavailable for this account.")
        if body.get("format") == "coresome-assets" or (operation in ("inspect","import") and
                                                     str(body.get("file","")).endswith(".zip")):
            return creator_asset_zip.archive(sys.modules[__name__], self, body, operation)
        if operation in ("prepare", "export"):
            doc = self.project(body.get("id"))
            require(doc["version"] == body.get("version") and not doc.pop("missing"),
                    "Save the current revision and restore missing media first.")
            files = []
            for digest in sorted(validate_project(doc)):
                with media.open_owned(self.root, digest+".png") as source:
                    size = os.fstat(source.fileno()).st_size
                    scalar(size, 1, MAX_MASTER, integer=True)
                    files.append([digest, size])
            total = sum(size for _, size in files)
            manifest = encode(dict(kind="image-v1", project=doc, files=files))
            require(total <= portable.LIMIT and len(manifest) <= portable.MANIFEST_LIMIT, "Project exceeds transfer limits.")
            fingerprint = hashlib.sha256(manifest).hexdigest()
            if operation == "prepare":
                return dict(digest=fingerprint, files=len(files), bytes=total)
            expected, seal = portable._envelope(body)
            require(expected == fingerprint, "Project changed. Review the current revision.")
            filename = "image-"+expected+".csproject"
            with portable._directory(self.base, "output") as output:
                try:
                    with media.open_owned(self.base, "output", filename) as old:
                        self._inspect(old, body, False)
                    self.exports.remember(doc["id"], file=dict(filename=filename, count=len(doc["assets"]), id=expected))
                    return dict(filename=filename)
                except FileNotFoundError:
                    pass
                require(shutil.disk_usage(self.root).free > total+2**24, "Free space before exporting.")
                fd = os.open(".", os.O_TMPFILE | os.O_WRONLY, 0o600, dir_fd=output)
                with os.fdopen(fd, "wb") as target:
                    target.write(portable.HEADER.pack(MAGIC, expected.encode(), seal.encode(), len(manifest)))
                    target.write(manifest)
                    for digest, size in files:
                        with media.open_owned(self.root, digest+".png") as src:
                            require(portable._copy(src, size, target) == digest and not src.read(1))
                    target.flush()
                    os.fsync(fd)
                    os.link(f"/proc/self/fd/{fd}", filename, dst_dir_fd=output, follow_symlinks=True)
            self.exports.remember(doc["id"], file=dict(filename=filename, count=len(doc["assets"]), id=expected))
            return dict(filename=filename)
        require(operation in ("inspect", "import"))
        name = string(body.get("file"), 180)
        require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9. _-]*\.csproject", name))
        restore = operation == "import"
        require(not restore or body.get("confirm") is True)
        with media.open_owned(self.base, "input", name) as source:
            doc = self._inspect(source, body, restore)
        if not restore:
            return dict(title=doc["title"], images=len(doc["assets"]))
        # A retry cannot overwrite subsequent edits or create a second restored project.
        uid = hashlib.sha256(b"image-import-v1:" + body["digest"].encode()).hexdigest()[:32]
        with self.lock:
            try:
                current = self.project(uid)
            except FileNotFoundError:
                doc.update(id=uid, version=0, imported_from=body["digest"])
                return self.save(doc)
            require(current.get("imported_from") == body["digest"], "Import name conflict.")
            return {k: current[k] for k in ("id", "version", "saved")}

    def _inspect(self, stream, body, restore):
        project, files, masters, size = archive_index(stream, body)
        require("creative" not in project or "creative" in self.features, "Coresome Assets requires Image Studio Pro.")
        if restore:
            require(shutil.disk_usage(self.root).free > size+2**26, "Free space before importing.")
        for digest, n in files:
            raw = stream.read(n)
            require(len(raw) == n and hashlib.sha256(raw).hexdigest() == digest)
            image = decode(raw,master=digest in masters)
            if digest in masters:
                require(image.size==masters[digest], "Invalid master dimensions.")
            if restore:
                self.store_png(digest, raw, image)
        return project

    def bundle(self, body):
        import zipfile
        images = body.get("images")
        require(isinstance(images, list) and 1 <= len(images) <= 256)
        filename = "images-"+uuid.uuid4().hex+".zip"
        total = 0
        with portable._directory(self.base, "output") as output:
            fd = os.open(".", os.O_TMPFILE | os.O_WRONLY, 0o600, dir_fd=output)
            with os.fdopen(fd, "wb") as target:
                with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED) as archive:
                    for idx, digest in enumerate(images):
                        raw = self.read(key(digest, 64)+".png", MAX_MASTER)
                        require(hashlib.sha256(raw).hexdigest() == digest)
                        total += len(raw)
                        require(total <= portable.LIMIT, "Select a smaller batch.")
                        archive.writestr(f"image-{idx+1:03}.png", raw)
                target.flush()
                os.fsync(fd)
                os.link(f"/proc/self/fd/{fd}", filename, dst_dir_fd=output, follow_symlinks=True)
        return dict(filename=filename)

    def get(self, handler, route):
        if re.fullmatch(r"exports/[a-f0-9]{32}", route):
            return handler._json(200, self.exports.status(route[8:]))
        if route == "projects":
            return handler._json(200, {"projects": self.list_projects()})
        if route == "queue":
            return handler._json(200, self.snapshot())
        if route.startswith("projects/"):
            return handler._json(200, self.project(route[9:]))
        match = re.fullmatch(r"(media|thumb|preview)/([a-f0-9]{64})", route)
        if match:
            name = match[2]+{"media":".png","thumb":".thumb.png","preview":".preview.png"}[match[1]]
            with media.open_owned(self.root, name) as stream:
                require(os.fstat(stream.fileno()).st_size <= (MAX_MASTER if match[1]=="media" else MAX_ASSET))
                return handler._serve_stream(stream, name)
        raise FileNotFoundError

    def post(self, handler, route):
        if re.fullmatch(r"render/[a-f0-9]{32}/[0-9]{1,10}/(active|composition|[a-f0-9]{32})/[a-f0-9]{32}/[0-9]{1,9}/(more|end)", route):
            with self.io_slots:
                return handler._json(201, self.exports.render(route, handler._body(4 * 1024**2)))
        if route == "upload":
            with self.io_slots:
                raw = handler._body(MAX_SOURCE)
                image = media.decode_reference(io.BytesIO(raw), alpha=True)
                result = self.save_image(image)
                if "creative" in self.features:
                    result["quality"] = creative.quality(image)
                return handler._json(201, result)
        body = parse(handler._body(MAX_PROJECT))
        require(isinstance(body, dict))
        if route == "exports/plan":
            return handler._json(200, self.exports.plan(body))
        if route == "exports/start":
            return handler._json(202, self.exports.start(body, handler.headers.get("X-Image-Export-Seconds")))
        if route == "exports/cancel":
            return handler._json(200, self.exports.status(key(body.get("project")), key(body.get("id"))))
        if route == "import":
            with self.io_slots:
                file = string(body.get("name"), 180)
                require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._ -]*\.(?:png|jpe?g|webp)", file, flags=re.I))
                require(body.get("folder") in ("input", "output"))
                with media.open_owned(self.base, body["folder"], file) as stream:
                    image = media.decode_reference(stream, alpha=True)
                return handler._json(201, self.save_image(image))
        if route == "projects/save":
            return handler._json(200, self.save(body))
        if route == "jobs":
            return handler._json(202, self.submit(body))
        if route == "cancel":
            return handler._json(200, self.cancel(body.get("id")))
        if route == "zip":
            doc = self.exports.revision(body)
            allowed = {a["src"] for a in doc["assets"]}
            require(isinstance(body.get("images"), list) and all(key(d, 64) in allowed for d in body["images"]))
            with self.io_slots:
                return handler._json(200, self.bundle(body))
        raise FileNotFoundError


if __name__ == "__main__":
    root = Path(sys.argv[1])
    with media.open_owned(root, "source.png") as stream:
        source=decode(stream.read(MAX_ASSET+1))
        restore=bool(int(sys.argv[3]))
        mode=sys.argv[6] if len(sys.argv)>6 else "legacy"
        if mode=="segment":
            import creator_subject as subject
            from PIL import ImageChops
            path=Path(os.environ.get("CORESOME_MODEL_CACHE_ROOT","/opt/coresome/models"))/subject.CACHE/subject.FILE
            require(os.statvfs(path).f_flag & os.ST_RDONLY and path.resolve()==path)
            matte=subject.subject(source,subject.load(path,"cuda"),lambda n:os.write(1,bytes([n])))
            result=source.copy()
            result.putalpha(ImageChops.multiply(matte,source.getchannel("A")))
        elif len(sys.argv)>4 and int(sys.argv[4]):
            def report(done,total):
                os.write(1,bytes([done*100//total]))
            if mode=="legacy":
                result,_=tiled_enhance(source,int(sys.argv[4]),restore,int(sys.argv[5]),progress=report)
            else:
                import creator_resolve
                result,_=creator_resolve.resolve(source,int(sys.argv[4]),mode,int(sys.argv[5]),progress=report)
        else:
            result,_=enhance(source,int(sys.argv[2]),restore)
    with (root/"result.png").open("xb") as stream:
        stream.write(png(result))
