"""Inference-only SPAN and RIFE 4.26. No network, plugin loading or checkpoint code.

See docs/PHASE_27_MODELS.md and notices for author and license information.
"""
import hashlib
import io
import time
import zipfile

if __package__:
    from . import creator_media as media
else:
    import creator_media as media

# Author repositories, exact commits, filenames and upstream LFS size / SHA-256.
SPAN = ("Phips/4xNomosUni_span_multijpg", "eb7c9845fb088203dcc9b5d94735c2a5f6b6213a",
        "4xNomosUni_span_multijpg.safetensors", 4492232,
        "3bedff643a1ba51b12e0174ebca62649a930ae3e7b0868be9706d8659d4d32a2")
RIFE = ("hzwer/RIFE", "01fdc7e97404120c243c3ea7b427046e5dc7643e", "RIFEv4.26_0921.zip", 22869906,
        "1fa9b9cda3d9b8c3e301359e2595960902f97bf926c08598b0e9957a3f3f760e")


def verified(root, pin):
    with media.open_owned(root, pin[2]) as source:
        data = source.read(pin[3] + 1)
    if len(data) != pin[3] or hashlib.sha256(data).hexdigest() != pin[4]:
        raise ValueError("Enhancement weights failed verification. Contact workspace support.")
    return data


def fuse_span(state):
    """Fold 1x1 → 3x3 → 1x1 and the skip path from the actual training parameters."""
    import torch
    result = {}
    for key in state:
        if not key.endswith(".sk.weight"):
            continue
        name = key.removesuffix(".sk.weight")
        def param(part):
            return state[name + "." + part].float()
        a, b, c = [param(f"conv.{i}.weight") for i in range(3)]
        x, y, z = [param(f"conv.{i}.bias") for i in range(3)]
        weight = torch.einsum("op,pqhw,qi->oihw", c[:, :, 0, 0], b, a[:, :, 0, 0])
        weight[:, :, 1, 1] += param("sk.weight")[:, :, 0, 0]
        bias = c[:, :, 0, 0] @ (b.sum((2, 3)) @ x + y) + z + param("sk.bias")
        result[name + ".weight"] = weight
        result[name + ".bias"] = bias
    result.update({k: v for k, v in state.items() if k.startswith(("upsampler.", "conv_cat."))})
    return result


def span4(x, weights, *, normalize=True):
    import torch
    from torch.nn import functional as f
    def conv(tensor, name, pad=1):
        return f.conv2d(tensor, weights[name+".weight"], weights[name+".bias"], padding=pad)
    centered = (x - x.new_tensor([.4488, .4371, .4040]).view(1, 3, 1, 1)) * 255 if normalize else x
    stem = current = conv(centered, "conv_1")
    for block in range(1, 7):
        name = f"block_{block}.c"
        first = f.silu(conv(current, name+"1_r"))
        response = conv(f.silu(conv(first, name+"2_r")), name+"3_r")
        current = (response + current) * (response.sigmoid() - .5)
        if block == 1:
            skip = current
    features = torch.cat((stem, conv(current, "conv_2"), skip, first), 1)
    return f.pixel_shuffle(conv(conv(features, "conv_cat", 0), "upsampler.0"), 4)


def rife(a, b, fraction, weights):
    """Refine two backward flows and visibility at the requested sub-frame time."""
    import torch
    from torch.nn import functional as f
    h, w = a.shape[-2:]
    pad = (0, -w % 64, 0, -h % 64)
    pair = f.pad(torch.cat((a, b)), pad, mode="replicate")
    height, width = pair.shape[-2:]
    def conv(x, name, stride=1, transpose=False):
        fn = f.conv_transpose2d if transpose else f.conv2d
        return fn(x, weights[name+".weight"], weights[name+".bias"], stride=stride, padding=1)
    def resize(x, scale):
        return f.interpolate(x, scale_factor=scale, mode="bilinear", align_corners=False)
    features = pair
    for i in range(3):
        features = f.leaky_relu(conv(features, f"encode.cnn{i}", 1 if i else 2), .2)
    features = conv(features, "encode.cnn3", 2, True)
    originals = torch.cat((pair, features), 1)
    time_map = pair.new_full((1, 1, height, width), float(fraction))
    # FP32 coordinates keep the two warps precise at the right and bottom edges.
    y, x = torch.meshgrid(torch.linspace(-1, 1, height, device=a.device),
                          torch.linspace(-1, 1, width, device=a.device), indexing="ij")
    grid = torch.stack((x, y), -1)
    unit = grid.new_tensor([2 / (width - 1), 2 / (height - 1)])
    warped = originals
    flow = None
    for i, scale in enumerate((16, 8, 4, 2, 1)):
        prefix = f"block{i}."
        left, right = warped.split(1)
        fields = [left[:, :3], right[:, :3], left[:, 3:], right[:, 3:], time_map]
        if flow is not None:
            fields.extend((mask, context, flow / scale))
        state = resize(torch.cat(fields, 1), 1 / scale)
        for j in range(2):
            state = f.leaky_relu(conv(state, prefix+f"conv0.{j}.0", 2), .2)
        for j in range(8):
            layer = prefix+f"convblock.{j}."
            state = f.leaky_relu(state + weights[layer+"beta"] * conv(state, layer+"conv"), .2)
        updated = resize(f.pixel_shuffle(conv(state, prefix+"lastconv.0", 2, True), 2), scale)
        delta, mask, context = updated.split((4, 1, 8), 1)
        flow = delta * scale if flow is None else flow + delta * scale
        coords = grid + flow.view(2, 2, height, width).permute(0, 2, 3, 1).float() * unit
        warped = f.grid_sample(originals.float(), coords, padding_mode="border", align_corners=True).to(a.dtype)
    return torch.lerp(warped[1:2, :3, :h, :w], warped[:1, :3, :h, :w], mask[:, :, :h, :w].sigmoid())


class Engine:
    """One bounded job in the allocated workspace. CPU is only for offline evaluation."""
    def __init__(self, roots, *, device, tile, check, precision="float32"):
        import torch
        started = time.monotonic()
        self.device = device
        self.dtype = {"float16": torch.float16, "float32": torch.float32}[precision]
        self.tile = tile
        self.check = check
        self.motion = RIFE in roots
        self.spatial = SPAN in roots
        self.models = {}
        self.metrics = dict(intermediate_frames=0, upscaled_frames=0, cut_holds=0)
        for pin, root in roots.items():
            check()
            data = verified(root, pin)
            if pin == SPAN:
                from safetensors.torch import load
                weights = fuse_span(load(data))
            elif pin == RIFE:
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    raw = archive.read("RIFEv4.26_0921/flownet.pkl")
                state = torch.load(io.BytesIO(raw), weights_only=True, map_location="cpu")
                weights = {k.removeprefix("module."): v for k, v in state.items()
                           if k.startswith(("module.block", "module.encode."))}
            else:
                raise ValueError("Unsupported enhancement model.")
            self.models[pin] = {k: v.to(device=device, dtype=self.dtype) for k, v in weights.items()}
        self.metrics["load_seconds"] = round(time.monotonic() - started, 3)

    def tensor(self, image):
        import numpy as np
        import torch
        return torch.from_numpy(np.array(image)).permute(2, 0, 1).unsqueeze(0).to(
            device=self.device, dtype=self.dtype).div_(255)

    @staticmethod
    def image(tensor):
        from PIL import Image
        if not tensor.isfinite().all().item():
            raise ValueError("The enhancement model returned invalid pixels.")
        return Image.fromarray(tensor[0].permute(1, 2, 0).mul(255).round().clamp_(0, 255).byte().cpu().numpy())

    def render(self, first, second=None, fraction=0):
        import torch
        from PIL import Image
        with torch.inference_mode():
            self.check()
            current = self.tensor(first)
            if second is not None:
                current = rife(current, self.tensor(second), fraction, self.models[RIFE])
                self.metrics["intermediate_frames"] += 1
            if SPAN not in self.models:
                return self.image(current)
            w, h = first.size
            result = Image.new("RGB", (4*w, 4*h))
            halo = 24  # 21 successive radius-one convolutions, plus margin.
            for y in range(0, h, self.tile):
                for x in range(0, w, self.tile):
                    self.check()
                    l, t = max(0, x-halo), max(0, y-halo)
                    r, b = min(w, x+self.tile), min(h, y+self.tile)
                    patch = current[:, :, t:b+halo, l:r+halo]
                    up = span4(patch, self.models[SPAN])
                    core = up[:, :, 4*(y-t):4*(b-t), 4*(x-l):4*(r-l)]
                    result.paste(self.image(core), (4*x, 4*y))
                    del up, core
            self.metrics["upscaled_frames"] += 1
            return result
