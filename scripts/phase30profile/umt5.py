"""Offline UMT5 XXL conditioning, same BF16 encoder for every Wan precision arm."""
import math
from pathlib import Path

import torch
from torch.nn import functional as F


def tensor_archive(path):
    # Caller must have validated the publisher revision, byte count and SHA-256.
    state=torch.load(path,map_location="cpu",weights_only=True,mmap=True)
    if not isinstance(state,dict) or not state or not all(isinstance(k,str) and isinstance(v,torch.Tensor)
        and v.device.type=="cpu" for k,v in state.items()):
        raise ValueError("Invalid tensor archive")
    return state


def positions(n,device):
    idx=torch.arange(n,device=device)
    delta=idx[None,:]-idx[:,None]
    distance=delta.abs()
    bucket=(torch.log(distance.float().clamp_min(8)/8)/math.log(16)*8).long()+8
    return (delta>0).long()*16+torch.where(distance<8,distance,bucket.clamp_max(15))


def norm(x,w):
    y=x*torch.rsqrt(x.float().square().mean(dim=-1,keepdim=True)+1e-6)
    return w*y.to(w.dtype)


def forward(x,p,buckets,mask,heads):
    def linear(z,name):
        return F.linear(z,p[name+".weight"])
    a=norm(x,p["norm1.weight"])
    q,k,v=[linear(a,"attn."+name).view(len(x),x.shape[1],heads,-1) for name in "qkv"]
    bias=F.embedding(buckets,p["pos_embedding.embedding.weight"]).permute(2,0,1).unsqueeze(0)
    bias=bias.expand(len(x),-1,-1,-1).clone()
    bias.masked_fill_(~mask[:,None,None,:],torch.finfo(x.dtype).min)
    scores=torch.einsum("bihd,bjhd->bhij",q,k)+bias
    probs=F.softmax(scores.float(),dim=-1).to(x.dtype)
    update=torch.einsum("bhij,bjhd->bihd",probs,v).reshape_as(x)
    x=x+linear(update,"attn.o")
    y=norm(x,p["norm2.weight"])
    gate=linear(y,"ffn.gate.0")
    smooth=.5*gate*(1+torch.tanh(math.sqrt(2/math.pi)*(gate+.044715*gate.pow(3.))))
    return x+linear(linear(y,"ffn.fc1")*smooth,"ffn.fc2")


@torch.inference_mode()
def encode(prompts,weights,vocabulary,check):
    import sentencepiece as spm
    tok=spm.SentencePieceProcessor(model_file=str(vocabulary))
    assert tok.eos_id()==1 and tok.pad_id()==0
    state=tensor_archive(Path(weights))
    assert len(state)==242 and all(t.dtype==torch.bfloat16 for t in state.values())
    assert state["token_embedding.weight"].shape==(256384,4096)
    device=torch.device("cuda",0)
    results=[]
    for prompt in prompts:
        if not prompt.isascii() or " ".join(prompt.split())!=prompt or "&" in prompt:
            raise ValueError("Use audited normalized prompts")
        seq=tok.encode(prompt,out_type=int)
        if not 0<len(seq)<512:
            raise ValueError("Truncated text")
        ids=torch.tensor([seq+[tok.eos_id()]+[0]*(511-len(seq))],device=device)
        mask=ids!=0
        # A gather on CPU avoids copying unused vocabulary rows into accelerator memory.
        x=F.embedding(ids.cpu(),state["token_embedding.weight"]).to(device)
        buckets=positions(512,device)
        for i in range(24):
            check()
            prefix=f"blocks.{i}."
            p={k[len(prefix):]:v.to(device) for k,v in state.items() if k.startswith(prefix)}
            assert len(p)==10
            x=forward(x,p,buckets,mask,64)
            del p
        x=norm(x,state["norm.weight"].to(device))
        assert torch.isfinite(x).all()
        x[~mask]=0
        results.append(x[0].cpu())
    return results
