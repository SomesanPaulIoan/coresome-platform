"""Train an original 2x residual model for repeated enlargement, on CPU and generated charts only."""
import argparse
import hashlib
from pathlib import Path
import sys
import time

import numpy as np
from PIL import Image, ImageDraw
import torch
from torch import nn
import torch.nn.functional as F
from safetensors.torch import save_file

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.phase27_1.train import charts


def pairs(rng, n, k):
    clean = charts(rng, n, k*2)
    for i, patch in enumerate(clean):
        frame = Image.fromarray(patch).resize((k*4,k*4),Image.Resampling.BICUBIC)
        draw = ImageDraw.Draw(frame)
        ink = int(rng.integers(10,242))
        spacing = int(rng.integers(6,27))
        slope = int(rng.integers(-k,k))
        if i%4 == 0:
            for x in range(-k,k*5,spacing):
                draw.line((x,0,x+slope,k*4),fill=ink,width=spacing//4)
        elif i%4 == 1:
            for _ in range(10):
                x,y = rng.integers(-k,4*k,2).tolist()
                d = int(rng.integers(6,100))
                draw.arc((x,y,x+d,y+d),0,230,ink,int(rng.integers(2,7)))
        elif i%4 == 2:
            for _ in range(20):
                x,y = rng.integers(0,4*k,2).tolist()
                draw.line((x,y,x+slope+int(rng.integers(-5,5)),y+spacing),
                          fill=int(rng.integers(32,224)),width=int(rng.integers(1,5)))
        clean[i] = frame.resize((2*k,2*k),Image.Resampling.LANCZOS)
    low = np.stack([np.asarray(Image.fromarray(p).resize(
        (k,k),Image.Resampling.BICUBIC if i%3==0 else Image.Resampling.LANCZOS))
        for i,p in enumerate(clean)])
    return tuple(torch.tensor(x[:,None],dtype=torch.float32)/255 for x in (clean,low))


def train(root, steps):
    torch.manual_seed(281)
    torch.set_num_threads(2)
    target, source = pairs(np.random.default_rng(281), 6144, 24)
    model = nn.Sequential(nn.Conv2d(1,32,3,padding=1),nn.LeakyReLU(.15),
                          nn.Conv2d(32,32,3,padding=1),nn.LeakyReLU(.15),
                          nn.Conv2d(32,24,3,padding=1),nn.LeakyReLU(.15),
                          nn.Conv2d(24,4,3,padding=1),nn.PixelShuffle(2))
    opt = torch.optim.Adam(model.parameters(),lr=.0018)
    start = time.monotonic()
    for i in range(1,steps+1):
        ids = torch.randint(len(target),(16,))
        truth, x = target[ids], source[ids]
        x = (x + torch.randn_like(x)*torch.rand(len(ids),1,1,1)*.003).clamp(0,1)
        high = (x - F.avg_pool2d(x,3,stride=1,padding=1,count_include_pad=False))*10
        base = F.interpolate(x,scale_factor=2,mode="bicubic",align_corners=False)
        error = (model(high) - 10*(truth-base))[:,:,8:-8,8:-8]
        # Fit signal and gradients. Penalize drift in the original frequency band.
        loss = (.48*error.square().mean() + .33*error.abs().mean()
                + .06*error.diff(dim=2).abs().mean() + .06*error.diff(dim=3).abs().mean()
                + .07*F.avg_pool2d(error,2).abs().mean())
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        if i in (steps*7//10,steps*9//10):
            opt.param_groups[0]["lr"] *= .3
        if i%1000==0 or i==steps:
            path=root/f"resolve-{i}.safetensors"
            save_file(model.state_dict(),str(path))
            print(i,round(time.monotonic()-start,2),float(loss.detach()),
                  hashlib.sha256(path.read_bytes()).hexdigest(),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--steps",type=int,default=12000)
    args=parser.parse_args()
    train(args.output,args.steps)
