"""Fixed inference graph for ZhengPeng7/BiRefNet_lite. MIT notice in models/candidates/BiRefNet-LICENSE.txt.

Only the reviewed SafeTensors are consumed. No hub, pickle, Python configuration,
model-supplied code, optional kernel download or node installation.
"""
import hashlib
from pathlib import Path

CACHE = "birefnet-lite"
REVISION = "2ae66b9b0d60c56f52edeb37328a1fa5e425bfcc"
FILE = "segmentation/model.safetensors"
SHA = "4417d89795250e698c3cb0ae8df15743810065f646f48a694fdfa7ca052d0815"
SIZE = 177634392


def load(path, device):
    from safetensors.torch import load as tensors
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size != SIZE:
        raise ValueError("Missing subject selection model.")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA:
        raise ValueError("Subject selection model failed validation.")
    return {k:v.to(device) for k,v in tensors(data).items()}


def subject(image, weights, progress=lambda value: None):
    import torch
    import torch.nn.functional as F
    import numpy as np
    from PIL import Image

    # Batch size is always one, with a fixed 1024px receptive field.
    def conv(x, name, stride=1):
        w = weights[name+".weight"]
        return F.conv2d(x,w,weights.get(name+".bias"),stride=stride,padding=w.shape[-1]//2 if stride==1 else 0)

    def norm(x, name):
        return F.layer_norm(x,(x.shape[-1],),weights[name+".weight"],weights[name+".bias"])

    def linear(x, name):
        return F.linear(x,weights[name+".weight"],weights.get(name+".bias"))

    def bn(x, name):
        return F.batch_norm(x,weights[name+".running_mean"],weights[name+".running_var"],
                            weights[name+".weight"],weights[name+".bias"])

    def resize(x, like):
        return F.interpolate(x,size=like.shape[-2:],mode="bilinear",align_corners=True)

    def windows(x):
        _,h,w,c=x.shape
        return x.reshape(1,h//7,7,w//7,7,c).transpose(2,3).reshape(-1,49,c)

    def attention(x, name, shift):
        _,h,w,c=x.shape
        y = F.pad(norm(x,name+".norm1"),(0,0,0,-w%7,0,-h%7))
        _,height,width,_=y.shape
        if shift:
            y = torch.roll(y,(-3,-3),(1,2))
        a=name+".attn"
        tokens=windows(y)
        q,k,v=linear(tokens,a+".qkv").reshape(-1,49,3,c//32,32).permute(2,0,3,1,4)
        scores=(q*(32**-.5))@k.transpose(-1,-2)
        bias=weights[a+".relative_position_bias_table"][weights[a+".relative_position_index"].long()]
        scores.add_(bias.permute(2,0,1))
        if shift:
            # Distinct labels prevent wrapping the opposite borders into the same window.
            labels=y.new_zeros((1,height,width,1))
            for i,rs in enumerate((slice(None,-7),slice(-7,-3),slice(-3,None))):
                for j,cs in enumerate((slice(None,-7),slice(-7,-3),slice(-3,None))):
                    labels[:,rs,cs,:]=3*i+j
            ids=windows(labels)
            scores.masked_fill_((ids!=ids.transpose(1,2)).unsqueeze(1),-100.)
        out=(scores.softmax(-1)@v).transpose(1,2).reshape(-1,49,c)
        y=linear(out,a+".proj").reshape(1,height//7,width//7,7,7,c).transpose(2,3).reshape(1,height,width,c)
        if shift:
            y=torch.roll(y,(3,3),(1,2))
        x=x+y[:,:h,:w]
        return x+linear(F.gelu(linear(norm(x,name+".norm2"),name+".mlp.fc1")),name+".mlp.fc2")

    def encoder(x):
        x=norm(conv(x,"bb.patch_embed.proj",4).permute(0,2,3,1),"bb.patch_embed.norm")
        result=[]
        for i,count in enumerate((2,2,6,2)):
            layer=f"bb.layers.{i}"
            for j in range(count):
                x=attention(x,layer+f".blocks.{j}",j%2)
            result.append(norm(x,f"bb.norm{i}").permute(0,3,1,2))
            if i<3:
                merged=torch.cat([x[:,r::2,s::2,:] for s in range(2) for r in range(2)],-1)
                x=linear(norm(merged,layer+".downsample.norm"),layer+".downsample.reduction")
        return result

    def deform(x, name):
        prefix=name+".atrous_conv"
        w=weights[prefix+".regular_conv.weight"]
        k=w.shape[-1]
        h,b=x.shape[-2:]
        offsets=conv(x,prefix+".offset_conv").reshape(1,k*k,2,h,b)
        mod=conv(x,prefix+".modulator_conv").sigmoid()*2
        # Accumulate shifted 1x1 projections. No additional binary extensions.
        yy,xx=torch.meshgrid(torch.arange(h,device=x.device),torch.arange(b,device=x.device),indexing="ij")
        y=0
        for index in range(k*k):
            r,s=divmod(index,k)
            dy,dx=offsets[:,index].unbind(1)
            grid=torch.stack(((xx+s-k//2+dx)*(2/(b-1))-1,(yy+r-k//2+dy)*(2/(h-1))-1),-1)
            values=F.grid_sample(x,grid,align_corners=True)*mod[:,index:index+1]
            y=y+F.conv2d(values,w[:,:,r:r+1,s:s+1])
        bias=weights.get(prefix+".regular_conv.bias")
        if bias is not None:
            y+=bias.view(1,-1,1,1)
        return bn(y,name+".bn").relu_()

    def block(x, name):
        x=bn(conv(x,name+".conv_in"),name+".bn_in").relu_()
        a=name+".dec_att"
        pooled=bn(conv(x.mean((-1,-2),keepdim=True),a+".global_avg_pool.1"),a+".global_avg_pool.2").relu_()
        branches=[deform(x,a+"."+m) for m in ("aspp1","aspp_deforms.0","aspp_deforms.1","aspp_deforms.2")]
        y=torch.cat([*branches,resize(pooled,x)],1)
        z=bn(conv(y,a+".conv1"),a+".bn1").relu_()
        return bn(conv(z,name+".conv_out"),name+".bn_out")

    def join(x, level):
        h,w=x.shape[-2:]
        grid=source.reshape(1,3,1024//h,h,1024//w,w).transpose(3,4).reshape(1,-1,h,w)
        name=f"decoder.ipt_blk{level}"
        edges=conv(conv(grid,name+".conv1"),name+".conv_out")
        return torch.cat((x,edges),1)

    with torch.inference_mode():
        pixels=np.array(image.convert("RGB").resize((1024,1024),Image.Resampling.BILINEAR))
        source=torch.from_numpy(pixels).to(weights["bb.patch_embed.proj.weight"]).div_(255)
        source=((source-source.new_tensor([.485,.456,.406]))/source.new_tensor([.229,.224,.225]))
        source=source.permute(2,0,1).unsqueeze(0)
        large=encoder(source)
        progress(27)
        small=encoder(F.interpolate(source,size=(512,512),mode="bilinear",align_corners=True))
        features=[torch.cat((a,resize(b,a)),1) for a,b in zip(large,small)]
        del large,small
        progress(44)
        x=block(torch.cat([resize(a,features[-1]) for a in features],1),"squeeze_module.0")
        for i in range(4,0,-1):
            x=block(join(x,i+1),f"decoder.decoder_block{i}")
            if i>1:
                g=f"decoder.gdt_convs_{i}"
                z=bn(conv(x,g+".0"),g+".1").relu_()
                x=x*conv(z,f"decoder.gdt_convs_attn_{i}.0").sigmoid()
                ref=features[i-2]
                x=resize(x,ref)+conv(ref,f"decoder.lateral_block{i}.conv")
            progress(44+(5-i)*12)
        prob=conv(join(resize(x,source),1),"decoder.conv_out1.0").sigmoid()
        matte=Image.fromarray(prob[0,0].mul(255).round().byte().cpu().numpy())
        return matte.resize(image.size,Image.Resampling.BILINEAR)
