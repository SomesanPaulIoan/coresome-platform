"""One symmetric E4M3FN representation. No edits to Masterpiece or automatic dtype fallback."""
import torch
import torch.nn.functional as F


def selected(kind,model,layer,name):
    if kind not in ("bf16","mixed","fp8") or model not in ("longcat","wan"):
        raise ValueError("Invalid precision study")
    if kind=="bf16":
        return False
    if model=="longcat":
        mlp=("ffn.w1","ffn.w2","ffn.w3")
        others=("attn.qkv","attn.proj","cross_attn.kv_linear","cross_attn.q_linear","cross_attn.proj")
        depth=48
    else:
        mlp=("ffn.0","ffn.2")
        others=tuple(group+"."+x for group in ("self_attn","cross_attn") for x in ("q","k","v","o"))
        depth=40
    if not 0<=layer<depth:
        raise ValueError("Unexpected transformer layer")
    return name in mlp+others if kind=="fp8" else (name in mlp and 3<=layer<depth-3)


def pack(tensor):
    if tensor.dtype!=torch.bfloat16 or tensor.ndim!=2:
        raise ValueError("Expected the same BF16 matrix as the reference")
    # Row scales applied after FP32 accumulation. No transform is folded into the reference.
    scale=tensor.abs().amax(dim=1,keepdim=True).float().clamp_min_(1.e-12).div_(448.)
    return (tensor.float()/scale).clamp_(-448,448).to(torch.float8_e4m3fn),scale


def multiply(x,packed,bias=None):
    weight,sw=packed
    if x.dtype!=torch.bfloat16 or x.shape[-1]!=weight.shape[-1]:
        raise ValueError("Wrong activation dtype or matrix width")
    a,sx=pack(x.reshape(-1,x.shape[-1]))
    units=torch.ones((),dtype=torch.float32,device=a.device)
    y=torch._scaled_mm(a,weight.t(),scale_a=units,scale_b=units,out_dtype=torch.float32,use_fast_accum=False)
    y.mul_(sx).mul_(sw.t())
    if bias is not None:
        y.add_(bias)
    return y.to(x.dtype).view(*x.shape[:-1],weight.shape[0])
