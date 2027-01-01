"""Private order-two flow UniPC (BH2), with continuous state across the A14B handoff.

Reference conventions: Wan-Video/Wan2.2 at 1ea34ff48f87168174e12956e200b1d908b1c5ff.
Keep the small FP32 solver state on the host. A timestep threshold selects a denoiser.
"""
from dataclasses import dataclass

import numpy as np
import torch


@dataclass(frozen=True)
class Recipe:
    shift: float
    boundary: int
    high_cfg: float
    low_cfg: float


RECIPES={"t2v":Recipe(12.,875,4.,3.),"i2v":Recipe(5.,900,3.5,3.5)}


def schedule(task,steps=40):
    if task not in RECIPES or steps not in (40,50,60):
        raise ValueError("Unreviewed sampling controls")
    r=RECIPES[task]
    s=np.linspace(float(np.float32(.999)),0,steps+1)[:-1]
    sigma=r.shift*s/(1+(r.shift-1)*s)
    stamps=(sigma*1000).astype(np.int64)
    routing=[dict(t=int(t),expert="high" if t>=r.boundary else "low",
                  cfg=r.high_cfg if t>=r.boundary else r.low_cfg) for t in stamps]
    return torch.from_numpy(np.append(sigma,0.).astype(np.float32)),routing


class UniPC:
    def __init__(self,task,steps):
        self.s,self.route=schedule(task,steps)
        self.logsnr=torch.log(1-self.s)-torch.log(self.s)
        self.i=0
        self.prior=None
        self.older=None
        self.corrected=None

    def advance(self,i,x,model,next_model=None):
        # Predict forward one interval, or correct that same interval with the new model estimate.
        ratio=self.s[i+1]/self.s[i]
        h=self.logsnr[i]-self.logsnr[i+1]
        bh=torch.expm1(h)
        gain=(1-self.s[i+1])*bh
        out=ratio*x-gain*model
        if next_model is None and (i==0 or i+1==len(self.route)):
            return out
        if i==0:
            adj=.5*(next_model-model)
        else:
            r=(self.logsnr[i]-self.logsnr[i-1])/h
            difference=(self.older-model)/r
            if next_model is None:
                adj=.5*difference
            else:
                phi=bh/h-1
                matrix=torch.stack([r.new_ones(2),torch.stack([r,r.new_ones(())])])
                rhs=torch.stack([phi/bh,(phi/h-.5)*2/bh])
                a,b=torch.linalg.solve(matrix,rhs)
                adj=a*difference+b*(next_model-model)
        return out-gain*adj

    def step(self,x,velocity,stage):
        if self.i>=len(self.route) or self.route[self.i]["expert"]!=stage:
            raise ValueError("Incorrect expert or completed trajectory")
        if x.device.type!="cpu" or velocity.device!=x.device or x.shape!=velocity.shape or \
                x.dtype!=torch.float32 or velocity.dtype!=torch.float32 or not velocity.isfinite().all():
            raise ValueError("Invalid host flow field")
        estimate=x-self.s[self.i]*velocity
        if self.i:
            x=self.advance(self.i-1,self.corrected,self.prior,estimate)
        self.corrected=x
        self.older,self.prior=self.prior,estimate
        y=self.advance(self.i,x,estimate)
        self.i+=1
        return y
