"""Private tracked cutouts, reference background swap and masked product edits."""
from pathlib import Path
import gc
import sys
import time

import av
import torch
import numpy as np
from PIL import Image,ImageFilter


def video(name,size):
    with av.open(name) as source:
        assert source.streams.video[0].average_rate==24
        out=[]
        for frame in source.decode(video=0):
            out.append(np.array(frame.to_image().resize(size,Image.Resampling.LANCZOS)))
            if len(out)==33:
                break
        assert len(out)==33
        return np.stack(out)


@torch.inference_mode()
def prepare(params,batches,report,artifact,check):
    from weights import receive
    from vace import write
    from creator_matte import composite,temporal_mattes
    import creator_subject as subject
    report["phase"]="segmentation"
    network=subject.load(Path("/opt/coresome/models")/subject.CACHE/subject.FILE,"cuda")
    def segment(frame):
        return subject.subject(Image.fromarray(frame),network)
    def save(name,pixels):
        write(name+".mp4",pixels)
        artifact(name+".mp4")
    start=time.monotonic()
    head=video("head.mp4",(832,480))
    pool=video("pool.mp4",(832,480))
    portrait_mask=np.stack(list(temporal_mattes(head,segment,check)))
    changed=[]
    for im,setting,mask in zip(head,pool,portrait_mask):
        background=np.array(Image.fromarray(setting).filter(ImageFilter.GaussianBlur(10)))
        changed.append(composite(im,background,1-mask))
    save("studio",head)
    save("terrace",np.stack(changed))
    save("matte",np.repeat((portrait_mask*255).astype("uint8")[...,None],3,axis=-1))
    del head,pool,changed
    report["phase"]="product"
    w,h=352,608
    frames=video("bottle.mp4",(w,h))
    save("amber",frames)
    alpha=np.stack(list(temporal_mattes(frames,segment,check)))
    del network
    gc.collect()
    torch.cuda.empty_cache()
    report["matte_s"]=time.monotonic()-start
    # Studio colour treatment inside the moving neural matte.
    out=[]
    masks=[]
    for f,a in zip(frames,alpha):
        hue,sat,value=np.array(Image.fromarray(f).convert("HSV")).transpose(2,0,1)
        strength=a*np.clip((sat.astype(float)-65)/65,0,1)*(hue<40)
        green=Image.fromarray(np.stack([np.full_like(hue,101),sat,value],axis=2),"HSV").convert("RGB")
        out.append(composite(f,np.array(green),strength))
        im=Image.fromarray((a>.15).astype("uint8")*255)
        im=im.resize((w//4,h//4)).filter(ImageFilter.MaxFilter(9)).resize((w,h)).filter(ImageFilter.GaussianBlur(3))
        masks.append(np.array(im).astype(np.float32)/255)
    save("teal",np.stack(out))
    mask=np.stack(masks)
    report["mask_mean"]=float(mask.mean())
    report["phase"]="weights"
    sys.path.insert(0,"/opt/ComfyUI")
    import comfy.options
    comfy.options.enable_args_parsing()
    import comfy.sd
    import comfy.utils
    import nodes
    from comfy_extras.nodes_wan import WanVaceToVideo
    from comfy_extras.nodes_model_advanced import ModelSamplingSD3
    receive(params["model"],check)
    encoder=nodes.CLIPTextEncode()
    path="/opt/coresome/models/wan2.2-ti2v-5b/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"
    clip=comfy.sd.load_clip([path],clip_type=comfy.sd.CLIPType.WAN,disable_dynamic=True)
    prompts={"clear":"An empty pale beige seamless studio tabletop. Smooth soft warm light beams on the empty cream backdrop, no visible objects.",
        "vessel":"A tall glossy dark navy blue ceramic vase with a narrow neck, elegant rounded form on the cream stone table. Side light, still life, realistic product photography.",
        "flower":"A single large pink peony flower in a small white porcelain vase on a clean beige table. Sunlit still life photography."}
    texts={k:encoder.encode(clip,v)[0] for k,v in prompts.items()}
    negatives={k:encoder.encode(clip,"perfume, glass, cap, hands, labels, text, watermarks, artifacts"+
                                (", bottle, vase, container, object" if k=="clear" else ""))[0] for k in prompts}
    del clip
    comfy.model_management.unload_all_models()
    state,meta=comfy.utils.load_torch_file("vae.safetensors",return_metadata=True)
    vae=comfy.sd.VAE(sd=state,metadata=meta)
    del state
    model=ModelSamplingSD3().patch(comfy.sd.load_diffusion_model("vace.safetensors",disable_dynamic=True),5.)[0]
    report["edits"]={}
    for i,name in enumerate(prompts):
        report["phase"]=name
        check()
        original=blank if name=="flower" else frames
        control=torch.from_numpy(original).float()/255
        control[torch.from_numpy(mask)>.01]=.5
        p,n,l,_=WanVaceToVideo.execute(texts[name],negatives[name],vae,w,h,33,1,1.,
                                    control_video=control,control_masks=torch.from_numpy(mask)).result
        start=time.monotonic()
        result=nodes.KSampler().sample(model,297710+i,26,5.5,"uni_pc","simple",p,n,l)[0]
        elapsed=time.monotonic()-start
        images=vae.decode(result["samples"]).reshape(33,h,w,3).clamp(0,1).mul(255).cpu().numpy()
        product=np.stack([composite(f,x,a) for f,x,a in zip(original,images,mask)])
        assert np.array_equal(product[mask==0],original[mask==0])
        if name=="clear":
            blank=product
        save(name,product)
        report["edits"][name]=dict(source="clear" if name=="flower" else "amber",prompt=prompts[name],
            steps=26,seed=297710+i,sample_s=elapsed,changed_exterior_pixels=0)
    report["phase"]="done"
    return dict(model="BiRefNet Lite and Wan VACE 1.3B",frames=33)
