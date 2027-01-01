"""Dense LongCat-Video 13.6B private study. No upstream Python or hub kernels loaded.

Checkpoint layout and equations from the Meituan LongCat-Video publisher release,
58eb336edc5c8c63389838727e40b8c18434e54e. See NOTICES. Two local branches
run on contiguous transformer shards and combine one velocity per noise step.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import gc
import hashlib
import math
import os
from pathlib import Path
import sys
import threading
import time

import torch
import torch.nn.functional as F

DT=torch.bfloat16
BATCH=3072


def placement(n,role):
    if n not in (4,5) or role not in (0,1):
        raise ValueError("Unapproved group")
    span=24 if n==4 else 19
    return [2*role]*span+[2*role+1]*span+[4]*(48-2*span)


def rotary(grid,device,dim=128):
    size=math.prod(grid)
    widths=(dim-4*(dim//6),2*(dim//6),2*(dim//6))
    axes=[]
    for i,(count,width) in enumerate(zip(grid,widths,strict=True)):
        xyz=[1,1,1,width//2]
        xyz[i]=count
        phase=torch.outer(torch.arange(count,device=device,dtype=torch.float32),
                          10000.**(-torch.arange(width//2,device=device,dtype=torch.float32)*2/width))
        axes.append(phase.reshape(xyz).expand(*grid,width//2).reshape(size,1,width//2))
    theta=torch.cat(axes,dim=-1)
    return torch.polar(torch.ones_like(theta),theta)


def rotation(x,freq):
    pairs=torch.view_as_complex(x.float().reshape(*x.shape[:-1],-1,2))
    return torch.view_as_real(pairs*freq).flatten(-2).to(x.dtype)


def linear(x,weights,name):
    return F.linear(x,weights[name+".weight"],weights.get(name+".bias"))


def norm(x,w=None,b=None):
    return F.layer_norm(x.float(),(x.shape[-1],),w,b,1e-6)


def rms(x,w):
    return F.rms_norm(x.float(),(x.shape[-1],),eps=1e-6).to(x.dtype)*w


def modified(x,offset,gain,positions):
    return (norm(x)*(1+gain[positions])+offset[positions]).to(x.dtype)


def attend(q,k,v):
    # Axes are tokens, heads, channels. Chunking the queries preserves the full key set.
    h=lambda x:x.transpose(0,1).unsqueeze(0)
    return F.scaled_dot_product_attention(h(q),h(k),h(v)).squeeze(0).transpose(0,1)


def block(x,y,clock,rope,context_tokens,area,p):
    dim=x.shape[-1]
    heads=dim//128
    offsets=linear(F.silu(clock),p,"adaLN_modulation.1").chunk(6,-1)
    bias,scale,gate,bias2,scale2,gate2=offsets
    def chunks(first=0):
        for i in range(first,len(x),BATCH):
            end=min(i+BATCH,len(x))
            yield slice(i,end),torch.arange(i,end,device=x.device)//area
    q,k,v=[torch.empty((len(x),heads,128),device=x.device,dtype=x.dtype) for _ in range(3)]
    for sl,pos in chunks():
        z=modified(x[sl],bias,scale,pos)
        a,b,c=linear(z,p,"attn.qkv").reshape(-1,3,heads,128).unbind(1)
        q[sl]=rotation(rms(a,p["attn.q_norm.weight"]),rope[sl])
        k[sl]=rotation(rms(b,p["attn.k_norm.weight"]),rope[sl])
        v[sl]=c
    # Clean tokens see only clean context. Noisy tokens may attend to the entire volume.
    for start,end,keys in ((0,context_tokens,context_tokens),(context_tokens,len(x),len(x))):
        for i in range(start,end,12288):
            sl=slice(i,min(i+12288,end))
            q[sl]=attend(q[sl],k[:keys],v[:keys])
    del k,v
    for sl,pos in chunks():
        update=linear(q[sl].flatten(1),p,"attn.proj")
        x[sl]=x[sl].float()+gate[pos]*update
    del q
    a,b=linear(y,p,"cross_attn.kv_linear").view(-1,2,heads,128).unbind(1)
    a=rms(a,p["cross_attn.k_norm.weight"])
    for sl,pos in chunks(context_tokens):
        z=norm(x[sl],p["pre_crs_attn_norm.weight"],p["pre_crs_attn_norm.bias"]).to(x.dtype)
        query=linear(z,p,"cross_attn.q_linear").view(-1,heads,128)
        cross=attend(rms(query,p["cross_attn.q_norm.weight"]),a,b)
        x[sl]+=linear(cross.flatten(1),p,"cross_attn.proj")
    for sl,pos in chunks():
        z=modified(x[sl],bias2,scale2,pos)
        hidden=F.silu(linear(z,p,"ffn.w1"))*linear(z,p,"ffn.w3")
        x[sl]=x[sl].float()+gate2[pos]*linear(hidden,p,"ffn.w2")
    return x


def unpatch(pixel,grid):
    t,h,w=grid
    return pixel.reshape(t,h,w,2,2,16).permute(5,0,1,3,2,4).reshape(1,16,t,h*2,w*2)


def step_schedule(steps,shift=12.):
    if steps<2 or shift<=0:
        raise ValueError("Invalid schedule")
    t=torch.linspace(1,.001,steps)
    return [*(shift*t/(1+(shift-1)*t)).tolist(),0.]


def guidance(positive,negative,strength):
    ref=negative.float()
    delta=positive.float()
    aligned=ref*((ref*delta).sum()/(ref.square().sum()+1e-8))
    return aligned+strength*(delta-aligned)


class Tower:
    def __init__(self,n,role,gate):
        self.order=placement(n,role)
        self.layers=[{} for _ in self.order]
        self.shared={}
        self.gate=gate
        self.calls=[0]*n
        self.transferred=0
        self.rope={}
        self.nbytes=Counter()

    def destination(self,name):
        if name.startswith("blocks."):
            _,layer,key=name.split(".",2)
            index=int(layer)
            target=self.layers[index]
            gpu=self.order[index]
        else:
            key=name
            target=self.shared
            gpu=self.order[-1] if name.startswith("final_layer.") else self.order[0]
        return target,key,gpu

    def tensor(self,name,value,peer=None):
        target,key,gpu=self.destination(name)
        if key in target:
            raise ValueError("Duplicate weight")
        if peer is not None:
            weights,other,owner=peer.destination(name)
            if owner==gpu:
                # The last shard on the fifth board is used by both guidance branches.
                # It is immutable, read under the same gate, and billed to its first owner.
                target[key]=weights[other]
                return
        fp32=key.startswith(("adaLN_modulation.","t_embedder.","pre_crs_attn_norm.","final_layer."))
        target[key]=value.to(device=torch.device("cuda",gpu),dtype=torch.float32 if fp32 else DT)
        self.nbytes[str(gpu)]+=target[key].nbytes

    @torch.inference_mode()
    def predict(self,latent,stamp,count,text,check):
        p=self.shared
        grid=(latent.size(2),latent.size(3)//2,latent.size(4)//2)
        pixels=grid[1]*grid[2]
        root=torch.device("cuda",self.order[0])
        x=F.conv3d(latent.to(root,DT),p["x_embedder.proj.weight"],p["x_embedder.proj.bias"],
                   stride=(1,2,2)).flatten(2).transpose(1,2).squeeze(0).contiguous()
        prompts,valid=text
        y=linear(F.gelu(linear(prompts.to(root,DT),p,"y_embedder.y_proj.0"),approximate="tanh"),p,"y_embedder.y_proj.2")
        y[valid:]=0
        ts=torch.full((grid[0],1),stamp,dtype=torch.float32,device=root)
        ts=ts.to(DT).float()
        ts[:count]=0
        angles=ts*torch.exp(-math.log(10000)*torch.arange(128,device=root)/128)
        clock=linear(F.silu(linear(torch.cat((angles.cos(),angles.sin()),-1),p,"t_embedder.mlp.0")),p,"t_embedder.mlp.2")
        for slot in dict.fromkeys(self.order):
            with (self.gate if slot==4 else nullcontext()),torch.cuda.device(slot):
                device=torch.device("cuda",slot)
                if x.device!=device:
                    self.transferred+=x.nbytes+y.nbytes+clock.nbytes
                    x,y,clock=[v.cpu().to(device) for v in (x,y,clock)]
                if (grid,slot) not in self.rope:
                    self.rope[(grid,slot)]=rotary(grid,device)
                freq=self.rope[(grid,slot)]
                for i,g in enumerate(self.order):
                    if g==slot:
                        check()
                        block(x,y,clock,freq,count*pixels,pixels,self.layers[i])
                        self.calls[g]+=1
                if slot==self.order[-1]:
                    offset,gain=linear(F.silu(clock),p,"final_layer.adaLN_modulation.1").chunk(2,-1)
                    out=[]
                    for i in range(0,len(x),BATCH):
                        ids=torch.arange(i,min(len(x),i+BATCH),device=device)//pixels
                        z=modified(x[i:i+BATCH],offset,gain,ids)
                        out.append(linear(z.float(),p,"final_layer.linear"))
                    return unpatch(torch.cat(out),grid).cpu()
                torch.cuda.synchronize(device)


def load_towers(files,n,check,report):
    from safetensors import safe_open
    lock=threading.Lock()
    pair=[Tower(n,role,lock) for role in (0,1)]
    report["execution"]=[dict(order=t.order,blocks=t.calls,bytes=t.nbytes) for t in pair]
    for name in sorted(files):
        if not name.startswith("dit--"):
            continue
        with safe_open(name,framework="pt",device="cpu") as f:
            for k in f.keys():
                check()
                weight=f.get_tensor(k)
                pair[0].tensor(k,weight)
                pair[1].tensor(k,weight,peer=pair[0])
                del weight
    assert all(len(t.shared)==14 and all(len(b)==21 for b in t.layers) for t in pair)
    if n==5:
        assert not pair[1].nbytes.get("4") and pair[0].nbytes["4"]
        assert all(pair[0].layers[j][key] is pair[1].layers[j][key]
                   for j in range(38,48) for key in pair[0].layers[j])
    return pair


def sample(pair,embeddings,context,s,check,history):
    w,h,n=s["target"]
    steps=step_schedule(s["steps"],s["shift"])
    rng=torch.Generator(device="cpu").manual_seed(s["seed"])
    x=torch.randn(1,16,1+(n-1)//4,h//8,w//8,generator=rng)
    count=context.shape[2]
    assert 0<count<x.shape[2]
    x[:,:,:count]=context
    with ThreadPoolExecutor(max_workers=2) as pool:
        for sigma,end in zip(steps[:-1],steps[1:],strict=True):
            tick=time.monotonic()
            check()
            futures=[pool.submit(t.predict,x,sigma*1000,count,emb,check) for t,emb in zip(pair,embeddings,strict=True)]
            pos,neg=(f.result() for f in futures)
            v=guidance(pos,neg,s["guidance"])
            assert v.isfinite().all()
            x[:,:,count:]+=(sigma-end)*v[:,:,count:]
            history.append(round(time.monotonic()-tick,4))
    return x


def text_pair(files,prompts):
    from transformers import AutoTokenizer,UMT5EncoderModel
    for name in files:
        if name.startswith(("tokenizer--","text_encoder--")):
            folder,base=name.split("--",1)
            assert Path(base).name==base
            Path(folder).mkdir(exist_ok=True)
            Path(name).rename(Path(folder)/base)
    tok=AutoTokenizer.from_pretrained("tokenizer",local_files_only=True,trust_remote_code=False)
    enc=UMT5EncoderModel.from_pretrained("text_encoder",local_files_only=True,
        trust_remote_code=False,use_safetensors=True,dtype=DT).eval().to("cuda:0")
    ids=tok(prompts,padding="max_length",max_length=512,truncation=True,return_tensors="pt")
    x=enc(**ids.to("cuda:0")).last_hidden_state.cpu()
    assert x.shape==(len(prompts),512,4096) and x.isfinite().all()
    return [(v.contiguous(),int(m.sum())) for v,m in zip(x,ids.attention_mask,strict=True)]


def history(anchor,tail,keep=4):
    if anchor.shape[2]!=1 or tail.shape[2]<=keep or keep<2:
        raise ValueError("Invalid memory")
    return torch.cat([anchor,tail[:,:,-keep:]],dim=2)


def latent_hash(latent):
    return hashlib.sha256(latent.detach().float().cpu().contiguous().numpy().tobytes()).hexdigest()


def volume(anchor,pieces):
    """Append newly diffused cells only. Every prefix must equal the pinned anchor and inherited cells."""
    if len(pieces)!=6 or anchor.size(2)!=1:
        raise ValueError("Incomplete scene")
    expected=anchor
    unique=[anchor]
    for (x,count),new in zip(pieces,(19,19,19,19,19,18),strict=True):
        if (count!=expected.size(2) or x.size(2)!=count+new or not torch.equal(x[:,:,:count],expected)
                or not x.isfinite().all()):
            raise ValueError("Mismatched conditional prefix or interval")
        unique.append(x[:,:,count:])
        expected=history(anchor,x,keep=3)
    return torch.cat(unique,dim=2)


def protected_opening(spec):
    """Load immutable latent history. Never fit the opening from compressed display frames."""
    import numpy as np
    expected=["latent0.npz","latent1.npz"]
    if set(spec["locked"])!=set(expected):
        raise ValueError("Invalid inherited windows")
    tensors=[]
    for name,length in zip(expected,(20,23),strict=True):
        path=Path(name)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=spec["locked"][name]:
            raise ValueError("Protected file mismatch")
        with np.load(path,allow_pickle=False) as data:
            x=torch.from_numpy(data["samples"])
        if x.dtype!=torch.float32 or x.shape!=(1,16,length,90,160) or not torch.isfinite(x).all():
            raise ValueError("Invalid parent tensor")
        tensors.append(x)
    anchor=tensors[0][:,:,:1]
    if latent_hash(anchor)!=spec["anchor"] or not torch.equal(history(anchor,tensors[0],3),tensors[1][:,:,:4]):
        raise ValueError("Discontinuous inherited scene")
    return tensors


@torch.inference_mode()
def prepare(params,batches,report,artifact,check):
    from weights import receive
    import av
    import numpy as np
    from PIL import Image,ImageOps
    os.environ.update(USE_HUB_KERNELS="NO",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1")
    n=params["boards"]
    assert torch.cuda.device_count()==n and n in (4,5) and not batches
    opening=[]
    if "retake" in params:
        assert params["scene"] and n==4
        opening=protected_opening(params["retake"])
        report["retake"]=params["retake"]
    sys.argv[1:]=[]
    sys.path.insert(0,"/opt/ComfyUI")
    import comfy.options
    comfy.options.enable_args_parsing()
    import comfy.sd
    import comfy.utils
    import comfy.latent_formats
    import comfy.model_management as management
    start=time.monotonic()
    report.update(checkpoint=params["checkpoint"],vae=params["vae"],downloads={},requests=params["shots"])
    s=params["shots"][0]
    w,h,_=s["target"]
    def fetch(model,select):
        for name,entry in model[2].items():
            if select(name):
                report["phase"]="download "+name
                tick=time.monotonic()
                receive([model[0],model[1],{name:entry}],check)
                report["downloads"][name]=time.monotonic()-tick
    fetch(params["vae"],lambda name:True)
    base=params["checkpoint"]
    fetch(base,lambda name:not name.startswith("dit--"))
    report["phase"]="text"
    embeddings=text_pair(base[2],[q["prompt"] for q in params["shots"]]+[s["negative_prompt"]])
    gc.collect()
    torch.cuda.empty_cache()
    report["phase"]="anchor"
    sd,meta=comfy.utils.load_torch_file("vae.safetensors",return_metadata=True)
    vae=comfy.sd.VAE(sd=sd,metadata=meta)
    del sd
    fmt=comfy.latent_formats.Wan21()
    if opening:
        anchor=opening[0][:,:,:1].clone()
    else:
        with Image.open(s["source"]) as inp:
            image=ImageOps.fit(inp.convert("RGB"),(w,h),method=Image.Resampling.LANCZOS)
        x=torch.from_numpy(np.array(image)).unsqueeze(0).float()/255
        anchor=fmt.process_in(vae.encode(x)).float().cpu()
    assert anchor.shape==(1,16,1,h//8,w//8)
    management.unload_all_models()
    gc.collect()
    torch.cuda.empty_cache()
    fetch(base,lambda name:name.startswith("dit--"))
    report["phase"]="shards"
    pair=load_towers(base[2],n,check,report)
    report["segments"]=[]
    pieces=[]
    context=anchor
    scene=params.get("scene",False)
    if scene:
        assert len(params["shots"])==6 and len({j["negative_prompt"] for j in params["shots"]})==1
        assert all(j["target"][:2]==[1280,720] and j["fps"]==15 and j["steps"]==50 for j in params["shots"])
        report["anchor_sha256"]=latent_hash(anchor)
    for i,job in enumerate(params["shots"]):
        report["phase"]="denoise "+str(i)
        entry=dict(context=context.shape[2],step_s=[],seed=job["seed"])
        report["segments"].append(entry)
        if scene:
            entry["context_sha256"]=latent_hash(context)
            for tower in pair:
                tower.rope.clear()
            # Do not keep the last guidance branch alive through the global VAE decode.
            del tower
            torch.cuda.empty_cache()
        if i<len(opening):
            latent=opening[i]
            entry["inherited"]=True
        else:
            latent=sample(pair,[embeddings[i],embeddings[-1]],context,job,check,entry["step_s"])
        assert torch.equal(latent[:,:,:context.size(2)],context)
        pieces.append((latent,context.shape[2]))
        context=history(anchor,latent,keep=3 if scene else 4)
        if scene:
            assert job["output"]==f"latent{i}.npz"
            entry.update(next_sha256=latent_hash(context),latent_sha256=latent_hash(latent))
            if i>=len(opening):
                np.savez(job["output"],samples=latent.cpu().numpy())
                artifact(job["output"])
    for t,measure in zip(pair,report["execution"],strict=True):
        measure.update(host_bytes=t.transferred)
        steps=sum(q["steps"] for q in params["shots"][len(opening):])
        assert all(t.calls[j]==t.order.count(j)*steps for j in set(t.order))
    del pair,t
    gc.collect()
    torch.cuda.empty_cache()
    report["phase"]="decode"
    jobs=params["shots"]
    if scene:
        combined=volume(anchor,pieces)
        assert combined.shape==(1,16,114,90,160)
        report["volume_sha256"]=latent_hash(combined)
        report["delivery"]=dict(output="scene.mp4",target=[w,h,450],fps=15,decoded=453,
            skip_start=1,skip_end=2,offsets=[0,76,152,228,304,380])
        jobs=[dict(output="scene.mp4",target=[w,h,453])]
        pieces=[(combined,1)]
    for job,(latent,count) in zip(jobs,pieces,strict=True):
        # The permanent reference and previous motion serve only as conditioning.
        # Independently decodable raw windows include the context for seam inspection.
        check()
        length=job["target"][2]
        frames=vae.decode_tiled(fmt.process_out(latent),tile_x=52,tile_y=44,overlap=8,tile_t=12,overlap_t=3)
        frames=frames.cpu().view(length,h,w,3)
        if scene:
            frames=frames[1:451]
            length=450
        path=job["output"]
        with av.open(path,"w",options={"movflags":"+faststart"}) as result:
            stream=result.add_stream("libx264",rate=15)
            stream.width,stream.height,stream.pix_fmt=w,h,"yuv420p"
            stream.options={"crf":"12","preset":"fast","threads":"4"}
            for frame_no,rgb in enumerate(frames):
                if frame_no%12==0:
                    check()
                assert rgb.isfinite().all()
                f=av.VideoFrame.from_ndarray((rgb*255).round().clamp(0,255).byte().numpy(),format="rgb24")
                f.pts=frame_no
                result.mux(stream.encode(f))
            result.mux(stream.encode())
        with av.open(path) as check_file:
            assert check_file.streams.video[0].average_rate==15
            assert sum(1 for frame in check_file.decode(video=0))==length
        artifact(path)
    report["phase"]="returned"
    return dict(elapsed_s=time.monotonic()-start,peak_cuda_reserved=[torch.cuda.max_memory_reserved(i) for i in range(n)])
