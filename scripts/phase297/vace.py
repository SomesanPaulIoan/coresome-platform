"""Wan VACE mask experiments. Preserve decoded exterior pixels before delivery encoding."""
from pathlib import Path
import sys
import time

import av
import torch
import numpy as np


def write(name,frames):
    with av.open(name,"w",options={"movflags":"+faststart"}) as out:
        track=out.add_stream("libx264",rate=24)
        track.width,track.height,track.pix_fmt=frames.shape[2],frames.shape[1],"yuv420p"
        track.options={"crf":"13","threads":"2"}
        for n,rgb in enumerate(frames):
            frame=av.VideoFrame.from_ndarray(np.ascontiguousarray(rgb),format="rgb24")
            frame.pts=n
            out.mux(track.encode(frame))
        out.mux(track.encode())


def track_boat(frames):
    # Reacquire the bright hull inside a bounded window around its previous location.
    h,w=frames.shape[1:3]
    y,x=np.ogrid[:h,:w]
    cx,cy=580,386
    positions=[]
    for f in frames:
        window=(abs(x-cx)<27)&(abs(y-cy)<16)&(f.min(axis=2)>138)
        iy,ix=np.nonzero(window)
        if len(ix)<8:
            raise ValueError("Track lost")
        cx,cy=int(np.median(ix)),int(np.median(iy))
        positions.append((cx,cy))
    return positions


def masks(positions,kind):
    y,x=np.ogrid[:480,:832]
    for cx,cy in positions:
        if kind=="insert":
            cx,cy=335,396
        rx,ry=(38,49) if kind=="remove" else (64,72)
        dist=np.hypot((x-cx)/rx,(y-cy+14)/ry)
        yield np.clip((1.-dist)*10,0.,1.).astype("float32")


@torch.inference_mode()
def prepare(params,batches,report,artifact,check):
    from weights import receive
    begin=time.monotonic()
    report["phase"]="load island"
    with av.open("island.mp4") as clip:
        assert clip.streams.video[0].average_rate==24
        frames=np.stack([f.to_ndarray(format="rgb24") for f in clip.decode(video=0)])
    assert frames.shape==(49,480,832,3)
    report["boat_track"]=track_boat(frames)
    report["phase"]="load nodes"
    sys.path.insert(0,"/opt/ComfyUI")
    import comfy.options
    comfy.options.enable_args_parsing()
    import comfy.sd
    import comfy.utils
    import nodes
    from comfy_extras.nodes_wan import WanVaceToVideo
    from comfy_extras.nodes_model_advanced import ModelSamplingSD3
    report["phase"]="download"
    receive(params["model"],check)
    report["download_s"]=time.monotonic()-begin
    report["phase"]="encode"
    prompts={
        "remove":"An aerial tracking shot of a tropical green island and uninterrupted deep blue ocean water, just small natural waves across empty water.",
        "insert":"A bright red sailboat with a tall red triangular sail floats in the turquoise water near the beach of a forested island. Aerial cinematic view.",
        "replace":"A small sleek yellow motor speedboat with black windshield floating on dark turquoise sea. Top down aerial island view, small ripples."}
    encoder=nodes.CLIPTextEncode()
    path="/opt/coresome/models/wan2.2-ti2v-5b/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"
    clip=comfy.sd.load_clip([path],clip_type=comfy.sd.CLIPType.WAN,disable_dynamic=True)
    positives={k:encoder.encode(clip,p)[0] for k,p in prompts.items()}
    negatives={k:encoder.encode(clip,"text, logo, distorted, watermark, sudden changes, blur"+
        (", ship, boat, yacht, white objects" if k=="remove" else ""))[0] for k in prompts}
    del clip
    comfy.model_management.unload_all_models()
    state,meta=comfy.utils.load_torch_file("vae.safetensors",return_metadata=True)
    vae=comfy.sd.VAE(sd=state,metadata=meta)
    del state
    model=comfy.sd.load_diffusion_model("vace.safetensors",disable_dynamic=True)
    model=ModelSamplingSD3().patch(model,5.)[0]
    report["edits"]={}
    for i,kind in enumerate(prompts):
        report["phase"]=kind
        check()
        start=time.monotonic()
        mask=np.stack(list(masks(report["boat_track"],kind)))
        control=torch.from_numpy(frames).float()/255
        control[torch.from_numpy(mask)>0]=.5
        positive,negative,latent,trim=WanVaceToVideo.execute(positives[kind],negatives[kind],vae,832,480,49,1,
            1.,control_video=control,control_masks=torch.from_numpy(mask)).result
        assert trim==0
        seed=29740+i
        sampling=time.monotonic()
        samples=nodes.KSampler().sample(model,seed,22,5.,"uni_pc","simple",positive,negative,latent)[0]
        sampled=time.monotonic()
        new=vae.decode(samples["samples"]).reshape(49,480,832,3).clamp(0,1).mul(255).cpu().numpy()
        out=np.rint(new*mask[...,None]+frames*(1-mask[...,None])).astype("uint8")
        assert np.array_equal(out[mask==0],frames[mask==0])
        write(kind+".mp4",out)
        artifact(kind+".mp4")
        if kind=="remove":
            write("tracking.mp4",np.repeat((mask*255).astype("uint8")[...,None],3,axis=-1))
            artifact("tracking.mp4")
        report["edits"][kind]=dict(seed=seed,prompt=prompts[kind],sample_s=sampled-sampling,steps=22,
            total_s=time.monotonic()-start,changed_exterior_pixels=0,mask_fraction=float((mask>0).mean()))
    report["phase"]="done"
    return dict(model="Wan VACE 1.3B",frames=49)
