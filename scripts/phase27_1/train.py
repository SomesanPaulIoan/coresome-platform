"""Reproducible, CPU-only training from synthetic patches. Never reads customer material."""

import argparse
import hashlib
from pathlib import Path
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import torch
from torch import nn
import torch.nn.functional as F
from safetensors.torch import save_file


def charts(rng, n, size):
    """Band-limited textures, soft edges, fine lines, occlusions and perspective-like contours."""

    def sample(k):
        return int(rng.integers(k))

    target = np.empty((n, size, size), np.uint8)
    for i in range(n):

        def texture(k):
            noise = rng.normal(0, 1, (k, k)).astype(np.float32)
            return np.asarray(Image.fromarray(noise).resize((size, size), Image.Resampling.BICUBIC))

        base = texture(3) * 32 + 128
        for k, amp in ((6, 15), (12, 9), (24, 5), (48, 3), (72, 1.5)):
            base += texture(k) * amp * rng.uniform(0.15, 1.8)
        layer = Image.new("L", (size * 2, size * 2), 0)
        draw = ImageDraw.Draw(layer)
        for _ in range(sample(20) + 1):
            points = [tuple(rng.integers(-size, 3 * size, 2).tolist()) for j in range(3)]
            value = sample(201) + 20
            if sample(2):
                draw.line(points, fill=value, width=1 + sample(12))
            else:
                draw.polygon(points, fill=value)
        overlay = np.asarray(layer.resize((size, size), Image.Resampling.LANCZOS))
        alpha = (overlay > 5) * rng.uniform(0.12, 0.95)
        pixels = np.clip(base * (1 - alpha) + overlay * alpha, 0, 255).astype(np.uint8)
        target[i] = np.asarray(
            Image.fromarray(pixels).filter(ImageFilter.GaussianBlur(rng.uniform(0.1, 1.6)))
        )
    return target


def main(args):
    torch.manual_seed(271)
    torch.set_num_threads(3)
    rng = np.random.default_rng(271)
    scale = 4 if args.mode == "detail" else 1
    k = 20 if scale == 4 else 32
    clean = charts(rng, 3072, k * scale)
    target = torch.tensor(clean[:, None], dtype=torch.float32) / 255
    if scale == 4:
        low = np.stack(
            [np.asarray(Image.fromarray(p).resize((k, k), Image.Resampling.LANCZOS)) for p in clean]
        )
        source = torch.tensor(low[:, None], dtype=torch.float32) / 255
    else:
        source = target
    network = nn.Sequential(
        nn.Conv2d(1, 24, 3, padding=1),
        nn.LeakyReLU(0.15),
        nn.Conv2d(24, 24, 3, padding=1),
        nn.LeakyReLU(0.15),
        nn.Conv2d(24, 16, 3, padding=1),
        nn.LeakyReLU(0.15),
        nn.Conv2d(16, scale**2, 3, padding=1),
        nn.PixelShuffle(scale),
    )
    optimizer = torch.optim.Adam(network.parameters(), lr=0.002)
    started = time.perf_counter()
    for i in range(1, args.steps + 1):
        ids = torch.randint(len(clean), (12,))
        truth, x = target[ids], source[ids]
        noise = torch.rand(len(ids), 1, 1, 1) * (0.004 if scale == 4 else 0.06)
        x = (x + torch.randn_like(x) * noise).clamp(0, 1)
        baseline = F.interpolate(x, scale_factor=4, mode="bicubic", align_corners=False) if scale == 4 else x
        high = x - F.avg_pool2d(x, 3, stride=1, padding=1, count_include_pad=False)
        prediction = network(high * 10)
        border = scale * 3
        residual = (prediction - 10 * (truth - baseline))[:, :, border:-border, border:-border]
        loss = 0.65 * residual.square().mean() + 0.35 * residual.abs().mean()
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
        if i in (args.steps * 3 // 4, args.steps * 9 // 10):
            for group in optimizer.param_groups:
                group["lr"] *= 0.35
        if i % 500 == 0 or i == args.steps:
            path = args.output / f"{args.mode}-{i}.safetensors"
            save_file(network.state_dict(), str(path))
            print(
                i,
                round(time.perf_counter() - started, 2),
                float(loss.detach()),
                hashlib.sha256(path.read_bytes()).hexdigest(),
                flush=True,
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("detail", "noise"))
    p.add_argument("output", type=Path)
    p.add_argument("--steps", type=int, default=6000)
    main(p.parse_args())
