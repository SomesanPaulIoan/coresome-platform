"""Inference-only Coresome Detail/Noise, SPAN and RIFE 4.26. No network, plugin loading or checkpoint code.

See docs/PHASE_27_MODELS.md and notices for author and license information.
"""
import hashlib
import io
import math
import sys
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


DETAIL = ("Coresome", "detail-1", "detail-6000.safetensors", 45528,
          "3994d37681991c28937047c5b5c56b37230da5b1d11a166ce2ab6a9ab4eb8e19")
NOISE = ("Coresome", "noise-1", "noise-6000.safetensors", 36828,
         "8026df91f7b74c83ac378e412e412e9dd81168db465e810544c9bc9c65c6c884")


def coefficients(pin):
    import base64
    from safetensors.torch import load
    if __package__:
        from . import creator_coefficients as frozen
    else:
        import creator_coefficients as frozen
    data = base64.b64decode({DETAIL: frozen.DETAIL, NOISE: frozen.NOISE}[pin], validate=True)
    if len(data) != pin[3] or hashlib.sha256(data).hexdigest() != pin[4]:
        raise ValueError("The installed enhancement coefficients failed verification.")
    return load(data)


def reconstruct(x, weights, scale):
    """Learned luma residual. Preserve color differences and the low-frequency signal."""
    import torch.nn.functional as f
    y = (x*x.new_tensor([.299, .587, .114]).view(1,3,1,1)).sum(dim=1, keepdim=True)
    h = (y-f.avg_pool2d(y, 3, stride=1, padding=1, count_include_pad=False))*10
    for layer in ("0", "2", "4", "6"):
        h = f.conv2d(h, weights[layer+".weight"], weights[layer+".bias"], padding=1)
        if layer != "6":
            h = f.leaky_relu(h, .15)
    base = x if scale == 1 else f.interpolate(x, scale_factor=scale, mode="bicubic", align_corners=False)
    return (base+f.pixel_shuffle(h, scale)/10).clamp_(0,1)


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


# Static little-endian FP32 storage inventory of the exact RIFE checkpoint.
# Excludes the optimizer/training layers and all Python/pickle metadata.
RIFE_STORAGE = {
    'block0.conv0.0.0.bias': ('2087617120', (96,)),
    'block0.conv0.0.0.weight': ('2087925680', (96, 15, 3, 3)),
    'block0.conv0.1.0.bias': ('2088539984', (192,)),
    'block0.conv0.1.0.weight': ('2088012144', (192, 96, 3, 3)),
    'block0.convblock.0.beta': ('2088888080', (1, 192, 1, 1)),
    'block0.convblock.0.conv.bias': ('2087906256', (192,)),
    'block0.convblock.0.conv.weight': ('2087597776', (192, 192, 3, 3)),
    'block0.convblock.1.beta': ('2087262656', (1, 192, 1, 1)),
    'block0.convblock.1.conv.bias': ('2087357904', (192,)),
    'block0.convblock.1.conv.weight': ('2088738528', (192, 192, 3, 3)),
    'block0.convblock.2.beta': ('2087712608', (1, 192, 1, 1)),
    'block0.convblock.2.conv.bias': ('2087811488', (192,)),
    'block0.convblock.2.conv.weight': ('2088407200', (192, 192, 3, 3)),
    'block0.convblock.3.beta': ('2087991888', (1, 192, 1, 1)),
    'block0.convblock.3.conv.bias': ('2088461008', (192,)),
    'block0.convblock.3.conv.weight': ('2087276752', (192, 192, 3, 3)),
    'block0.convblock.4.beta': ('2087968960', (1, 192, 1, 1)),
    'block0.convblock.4.conv.bias': ('2087834704', (192,)),
    'block0.convblock.4.conv.weight': ('2088512144', (192, 192, 3, 3)),
    'block0.convblock.5.beta': ('2087888800', (1, 192, 1, 1)),
    'block0.convblock.5.conv.bias': ('2088729904', (192,)),
    'block0.convblock.5.conv.weight': ('2087883488', (192, 192, 3, 3)),
    'block0.convblock.6.beta': ('2088561984', (1, 192, 1, 1)),
    'block0.convblock.6.conv.bias': ('2088899152', (192,)),
    'block0.convblock.6.conv.weight': ('2088786544', (192, 192, 3, 3)),
    'block0.convblock.7.beta': ('2108534848', (1, 192, 1, 1)),
    'block0.convblock.7.conv.bias': ('2087672544', (192,)),
    'block0.convblock.7.conv.weight': ('2087697664', (192, 192, 3, 3)),
    'block0.lastconv.0.bias': ('2088412704', (52,)),
    'block0.lastconv.0.weight': ('2088416992', (192, 52, 4, 4)),
    'block1.conv0.0.0.bias': ('2088098992', (64,)),
    'block1.conv0.0.0.weight': ('2088210480', (64, 28, 3, 3)),
    'block1.conv0.1.0.bias': ('2108517584', (128,)),
    'block1.conv0.1.0.weight': ('2088395872', (128, 64, 3, 3)),
    'block1.convblock.0.beta': ('2087522576', (1, 128, 1, 1)),
    'block1.convblock.0.conv.bias': ('2087541184', (128,)),
    'block1.convblock.0.conv.weight': ('2088479552', (128, 128, 3, 3)),
    'block1.convblock.1.beta': ('2087885632', (1, 128, 1, 1)),
    'block1.convblock.1.conv.bias': ('2087574160', (128,)),
    'block1.convblock.1.conv.weight': ('2088947680', (128, 128, 3, 3)),
    'block1.convblock.2.beta': ('2088580144', (1, 128, 1, 1)),
    'block1.convblock.2.conv.bias': ('2087723568', (128,)),
    'block1.convblock.2.conv.weight': ('2088032256', (128, 128, 3, 3)),
    'block1.convblock.3.beta': ('2088016848', (1, 128, 1, 1)),
    'block1.convblock.3.conv.bias': ('2088402800', (128,)),
    'block1.convblock.3.conv.weight': ('2088075488', (128, 128, 3, 3)),
    'block1.convblock.4.beta': ('2088602048', (1, 128, 1, 1)),
    'block1.convblock.4.conv.bias': ('2087821552', (128,)),
    'block1.convblock.4.conv.weight': ('2087865504', (128, 128, 3, 3)),
    'block1.convblock.5.beta': ('2088420672', (1, 128, 1, 1)),
    'block1.convblock.5.conv.bias': ('2088080528', (128,)),
    'block1.convblock.5.conv.weight': ('2088516352', (128, 128, 3, 3)),
    'block1.convblock.6.beta': ('2088602928', (1, 128, 1, 1)),
    'block1.convblock.6.conv.bias': ('2087564800', (128,)),
    'block1.convblock.6.conv.weight': ('2088521872', (128, 128, 3, 3)),
    'block1.convblock.7.beta': ('2088625488', (1, 128, 1, 1)),
    'block1.convblock.7.conv.bias': ('2087390272', (128,)),
    'block1.convblock.7.conv.weight': ('2087816848', (128, 128, 3, 3)),
    'block1.lastconv.0.bias': ('2088566336', (52,)),
    'block1.lastconv.0.weight': ('2088600256', (128, 52, 4, 4)),
    'block2.conv0.0.0.bias': ('2087769152', (48,)),
    'block2.conv0.0.0.weight': ('2087853312', (48, 28, 3, 3)),
    'block2.conv0.1.0.bias': ('2088573760', (96,)),
    'block2.conv0.1.0.weight': ('2088576144', (96, 48, 3, 3)),
    'block2.convblock.0.beta': ('2088610224', (1, 96, 1, 1)),
    'block2.convblock.0.conv.bias': ('2087975680', (96,)),
    'block2.convblock.0.conv.weight': ('2087344048', (96, 96, 3, 3)),
    'block2.convblock.1.beta': ('2087493712', (1, 96, 1, 1)),
    'block2.convblock.1.conv.bias': ('2087439760', (96,)),
    'block2.convblock.1.conv.weight': ('2087680128', (96, 96, 3, 3)),
    'block2.convblock.2.beta': ('2087296512', (1, 96, 1, 1)),
    'block2.convblock.2.conv.bias': ('2088476112', (96,)),
    'block2.convblock.2.conv.weight': ('2087492144', (96, 96, 3, 3)),
    'block2.convblock.3.beta': ('2088560192', (1, 96, 1, 1)),
    'block2.convblock.3.conv.bias': ('2087289280', (96,)),
    'block2.convblock.3.conv.weight': ('2070355600', (96, 96, 3, 3)),
    'block2.convblock.4.beta': ('2087913312', (1, 96, 1, 1)),
    'block2.convblock.4.conv.bias': ('2088056448', (96,)),
    'block2.convblock.4.conv.weight': ('2087966048', (96, 96, 3, 3)),
    'block2.convblock.5.beta': ('2087321680', (1, 96, 1, 1)),
    'block2.convblock.5.conv.bias': ('2087754512', (96,)),
    'block2.convblock.5.conv.weight': ('2087917856', (96, 96, 3, 3)),
    'block2.convblock.6.beta': ('2088458864', (1, 96, 1, 1)),
    'block2.convblock.6.conv.bias': ('2088575376', (96,)),
    'block2.convblock.6.conv.weight': ('2088477888', (96, 96, 3, 3)),
    'block2.convblock.7.beta': ('2088044208', (1, 96, 1, 1)),
    'block2.convblock.7.conv.bias': ('2087309456', (96,)),
    'block2.convblock.7.conv.weight': ('2087345168', (96, 96, 3, 3)),
    'block2.lastconv.0.bias': ('2088458768', (52,)),
    'block2.lastconv.0.weight': ('2087293024', (96, 52, 4, 4)),
    'block3.conv0.0.0.bias': ('2088550352', (32,)),
    'block3.conv0.0.0.weight': ('2070355280', (32, 28, 3, 3)),
    'block3.conv0.1.0.bias': ('2087293760', (64,)),
    'block3.conv0.1.0.weight': ('2087708576', (64, 32, 3, 3)),
    'block3.convblock.0.beta': ('2088628896', (1, 64, 1, 1)),
    'block3.convblock.0.conv.bias': ('2087507680', (64,)),
    'block3.convblock.0.conv.weight': ('2088524992', (64, 64, 3, 3)),
    'block3.convblock.1.beta': ('2087809792', (1, 64, 1, 1)),
    'block3.convblock.1.conv.bias': ('2088570688', (64,)),
    'block3.convblock.1.conv.weight': ('2087897344', (64, 64, 3, 3)),
    'block3.convblock.2.beta': ('2088050240', (1, 64, 1, 1)),
    'block3.convblock.2.conv.bias': ('2087809584', (64,)),
    'block3.convblock.2.conv.weight': ('2088381104', (64, 64, 3, 3)),
    'block3.convblock.3.beta': ('2088016672', (1, 64, 1, 1)),
    'block3.convblock.3.conv.bias': ('2088210576', (64,)),
    'block3.convblock.3.conv.weight': ('2088784224', (64, 64, 3, 3)),
    'block3.convblock.4.beta': ('2087341248', (1, 64, 1, 1)),
    'block3.convblock.4.conv.bias': ('2088035424', (64,)),
    'block3.convblock.4.conv.weight': ('2088601936', (64, 64, 3, 3)),
    'block3.convblock.5.beta': ('2088578192', (1, 64, 1, 1)),
    'block3.convblock.5.conv.bias': ('2088625312', (64,)),
    'block3.convblock.5.conv.weight': ('2088044112', (64, 64, 3, 3)),
    'block3.convblock.6.beta': ('2087816672', (1, 64, 1, 1)),
    'block3.convblock.6.conv.bias': ('2088578032', (64,)),
    'block3.convblock.6.conv.weight': ('2088417936', (64, 64, 3, 3)),
    'block3.convblock.7.beta': ('2088043168', (1, 64, 1, 1)),
    'block3.convblock.7.conv.bias': ('2087856720', (64,)),
    'block3.convblock.7.conv.weight': ('2087481040', (64, 64, 3, 3)),
    'block3.lastconv.0.bias': ('2088645104', (52,)),
    'block3.lastconv.0.weight': ('2087997888', (64, 52, 4, 4)),
    'block4.conv0.0.0.bias': ('2087909616', (16,)),
    'block4.conv0.0.0.weight': ('2087964880', (16, 28, 3, 3)),
    'block4.conv0.1.0.bias': ('2088426336', (32,)),
    'block4.conv0.1.0.weight': ('2088955424', (32, 16, 3, 3)),
    'block4.convblock.0.beta': ('2087415728', (1, 32, 1, 1)),
    'block4.convblock.0.conv.bias': ('2087992976', (32,)),
    'block4.convblock.0.conv.weight': ('2087340688', (32, 32, 3, 3)),
    'block4.convblock.1.beta': ('2088031488', (1, 32, 1, 1)),
    'block4.convblock.1.conv.bias': ('2087986528', (32,)),
    'block4.convblock.1.conv.weight': ('2087970944', (32, 32, 3, 3)),
    'block4.convblock.2.beta': ('2087368544', (1, 32, 1, 1)),
    'block4.convblock.2.conv.bias': ('2071086064', (32,)),
    'block4.convblock.2.conv.weight': ('2088396976', (32, 32, 3, 3)),
    'block4.convblock.3.beta': ('2088020608', (1, 32, 1, 1)),
    'block4.convblock.3.conv.bias': ('2087373440', (32,)),
    'block4.convblock.3.conv.weight': ('2088463232', (32, 32, 3, 3)),
    'block4.convblock.4.beta': ('2087435616', (1, 32, 1, 1)),
    'block4.convblock.4.conv.bias': ('2088030720', (32,)),
    'block4.convblock.4.conv.weight': ('2088574528', (32, 32, 3, 3)),
    'block4.convblock.5.beta': ('2087594864', (1, 32, 1, 1)),
    'block4.convblock.5.conv.bias': ('2087950592', (32,)),
    'block4.convblock.5.conv.weight': ('2087981152', (32, 32, 3, 3)),
    'block4.convblock.6.beta': ('2087982688', (1, 32, 1, 1)),
    'block4.convblock.6.conv.bias': ('2087971712', (32,)),
    'block4.convblock.6.conv.weight': ('2087322768', (32, 32, 3, 3)),
    'block4.convblock.7.beta': ('2087540032', (1, 32, 1, 1)),
    'block4.convblock.7.conv.bias': ('2087296400', (32,)),
    'block4.convblock.7.conv.weight': ('2088394272', (32, 32, 3, 3)),
    'block4.lastconv.0.bias': ('2088477472', (52,)),
    'block4.lastconv.0.weight': ('2087698656', (32, 52, 4, 4)),
    'encode.cnn0.bias': ('2087965712', (16,)),
    'encode.cnn0.weight': ('2087960384', (16, 3, 3, 3)),
    'encode.cnn1.bias': ('2087983456', (16,)),
    'encode.cnn1.weight': ('2088208992', (16, 16, 3, 3)),
    'encode.cnn2.bias': ('2088572224', (16,)),
    'encode.cnn2.weight': ('2087317280', (16, 16, 3, 3)),
    'encode.cnn3.bias': ('2087997312', (4,)),
    'encode.cnn3.weight': ('2088534928', (16, 4, 4, 4)),
}


def motion_weights(raw):
    import torch
    if sys.byteorder != "little":
        raise ValueError("Unsupported motion checkpoint byte order.")
    result = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for name, (entry, shape) in RIFE_STORAGE.items():
            member = archive.getinfo("archive/data/"+entry)
            if member.file_size != math.prod(shape)*4 or member.compress_type != zipfile.ZIP_STORED:
                raise ValueError("Invalid motion tensor storage.")
            data = bytearray(archive.read(member))
            result[name] = torch.frombuffer(data,dtype=torch.float32).reshape(shape)
    return result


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
    flow = mask = context = None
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
        self.spatial = any(pin in roots for pin in (SPAN, DETAIL, NOISE))
        self.models = {}
        self.metrics = dict(intermediate_frames=0, upscaled_frames=0, cut_holds=0, restored_frames=0,
                            source_samples=0, duplicate_holds=0, endpoint_holds=0, motion_seconds=0.,
                            spatial_seconds=0., restore_seconds=0.)
        for pin, root in roots.items():
            check()
            data = None if pin in (DETAIL, NOISE) else verified(root, pin)
            if pin in (DETAIL, NOISE):
                weights = coefficients(pin)
            elif pin == SPAN:
                from safetensors.torch import load
                weights = fuse_span(load(data))
            elif pin == RIFE:
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    entry = archive.getinfo("RIFEv4.26_0921/flownet.pkl")
                    if entry.file_size != 24636301:
                        raise ValueError("Unexpected motion checkpoint size.")
                    raw = archive.read(entry)
                    if hashlib.sha256(raw).hexdigest() != "45c7f74156704769dc9f85cfcaf8552e1e926f9399dcfa3a553dee88fac6f53f":
                        raise ValueError("Unexpected motion checkpoint digest.")
                weights = motion_weights(raw)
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
            right = self.tensor(second) if second is not None else None
            if NOISE in self.models:
                start = time.monotonic()
                current = reconstruct(current, self.models[NOISE], 1)
                if right is not None:
                    right = reconstruct(right, self.models[NOISE], 1)
                self.metrics["restored_frames"] += 1
                self.metrics["restore_seconds"] += time.monotonic()-start
            if right is not None:
                start = time.monotonic()
                current = rife(current, right, fraction, self.models[RIFE])
                self.metrics["motion_seconds"] += time.monotonic()-start
                self.metrics["intermediate_frames"] += 1
            if SPAN not in self.models and DETAIL not in self.models:
                return self.image(current)
            start = time.monotonic()
            w, h = first.size
            result = Image.new("RGB", (4*w, 4*h))
            halo = 6 if DETAIL in self.models else 24  # Include pooling, all convolutions and margin.
            for y in range(0, h, self.tile):
                for x in range(0, w, self.tile):
                    self.check()
                    l, t = max(0, x-halo), max(0, y-halo)
                    r, b = min(w, x+self.tile), min(h, y+self.tile)
                    patch = current[:, :, t:b+halo, l:r+halo]
                    up = (reconstruct(patch, self.models[DETAIL], 4) if DETAIL in self.models
                          else span4(patch, self.models[SPAN]))
                    core = up[:, :, 4*(y-t):4*(b-t), 4*(x-l):4*(r-l)]
                    result.paste(self.image(core), (4*x, 4*y))
                    del up, core
            self.metrics["spatial_seconds"] += time.monotonic()-start
            self.metrics["upscaled_frames"] += 1
            return result
