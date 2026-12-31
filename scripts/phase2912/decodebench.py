"""Measure serial and parallel VAE reconstruction on the same host and exact latent sequence.

Every process sees a single assigned CUDA device. No GPU peer access, NCCL, shared CUDA
allocations, host bind mounts or network transfers are used. Only temporary local scratch.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

STARTS=(0,6,12,18,24)


def submit(tag, value):
    name=Path(tag+".json")
    tmp=name.with_suffix(".writing")
    tmp.write_text(json.dumps(value))
    tmp.rename(name)


def worker(lane):
    import torch
    import av
    import numpy as np
    sys.argv[1:]=[]
    sys.path.insert(0,"/opt/ComfyUI")
    import comfy.options
    comfy.options.enable_args_parsing()
    import comfy.sd
    import comfy.utils
    import nodes  # Register the same VAE operators as the sampling worker.
    assert os.statvfs("/opt/coresome/models/wan2.2-ti2v-5b").f_flag & os.ST_RDONLY
    assert torch.cuda.device_count()==1
    state,info=comfy.utils.load_torch_file("/opt/coresome/models/wan2.2-ti2v-5b/vae/wan2.2_vae.safetensors",return_metadata=True)
    vae=comfy.sd.VAE(sd=state,metadata=info)
    del state
    with torch.inference_mode():
        if lane==0:
            with av.open("source.mp4") as clip:
                frames=np.stack([f.to_ndarray(format="rgb24") for f in clip.decode(video=0)])
            assert frames.shape==(121,480,832,3)
            z=vae.encode(torch.from_numpy(frames).float()/255.)
            assert list(z.shape)==[1,48,31,30,52]
            # Synthetic spatial enlargement stresses the decoder. Never count as a direct HD sample.
            z=torch.nn.functional.interpolate(z.float(),size=(31,68,120),mode="trilinear",align_corners=False)
            np.save("tmp.npy",z.cpu().numpy(),allow_pickle=False)
            Path("tmp.npy").rename("latent.npy")
            del z,frames
        while not Path("latent.npy").exists():
            time.sleep(.025)
        z=torch.from_numpy(np.load("latent.npy",allow_pickle=False))
        def decode(at,length):
            return vae.decode_tiled(z[:,:,at:at+length].contiguous(),tile_x=44,tile_y=40,overlap=8,
                                    tile_t=12,overlap_t=3).reshape(-1,1088,1920,3)
        decode(0,3)
        torch.cuda.synchronize()
        submit(f"ready-{lane}",dict(warm=True))
        for mode in ("serial","parallel","repeat"):
            key=f"{mode}-{lane}"
            task=Path(key+".json")
            while not task.exists():
                time.sleep(.025)
            rows=[]
            for at in json.loads(task.read_bytes()):
                assert at in STARTS
                length=min(9,31-at)
                start=time.monotonic()
                frames=decode(at,length)
                torch.cuda.synchronize()
                assert len(frames)==4*(length-1)+1
                end=time.monotonic()
                result=np.lib.format.open_memmap(f"{mode}-{at}.npy",mode="w+",shape=tuple(frames.shape),dtype=np.uint8)
                for i,pic in enumerate(frames):
                    assert pic.isfinite().all()
                    result[i]=pic.mul(255).round().clamp(0,255).byte().cpu().numpy()
                result.flush()
                del frames,pic,result
                rows.append(dict(start=at,decode_s=round(end-start,4),total_s=round(time.monotonic()-start,4)))
            submit(key+"-receipt",rows)


def compare(mode,check):
    import numpy as np
    error=maximum=pixels=0
    for at in STARTS:
        left=np.load(f"serial-{at}.npy",mmap_mode="r",allow_pickle=False)
        right=np.load(f"{mode}-{at}.npy",mmap_mode="r",allow_pickle=False)
        for a,b in zip(left,right,strict=True):
            check()
            diff=np.abs(a.astype(np.int16)-b)
            maximum=max(maximum,int(diff.max()))
            error+=int(diff.sum())
            pixels+=diff.size
    return dict(max_abs=maximum,mae=error/pixels,channel_values=pixels)


def assemble(mode,check):
    import numpy as np
    import av
    import torch
    from decode import coherent
    def read(segment):
        at=int(segment[0,0,0])
        assert at in STARTS
        data=np.load(f"{mode}-{at}.npy",mmap_mode="c",allow_pickle=False)
        return torch.from_numpy(data).float()
    samples=torch.arange(31).reshape(1,1,31)
    with av.open(mode+".mp4","w",options={"movflags":"+faststart"}) as out:
        s=out.add_stream("libx264",rate=24)
        s.width,s.height,s.pix_fmt=1920,1088,"yuv420p"
        s.options={"crf":"15","threads":"2","preset":"fast"}
        for n,rgb in enumerate(coherent(samples,read,size=9,stride=6,warm=5)):
            check()
            frame=av.VideoFrame.from_ndarray(rgb.round().byte().numpy(),format="rgb24")
            frame.pts=n
            out.mux(s.encode(frame))
        assert n==120
        out.mux(s.encode())


def prepare(params,batches,report,artifact,check):
    from supervisor import stop_group
    devices=params.pop("_assigned")
    assert len(set(devices))==len(devices) and len(devices) in (4,5)
    workers=[]
    start=time.monotonic()
    report.update(phase="worker launch",decoding={})
    def wait(keys):
        while not all(k.exists() for k in keys):
            check()
            for lane,(proc,key) in enumerate(zip(workers,keys,strict=True)):
                if proc.poll() is not None and not key.exists():
                    failure=Path(f"failure-{lane}.json")
                    report["failure"]=json.loads(failure.read_bytes()) if failure.exists() else {"code":proc.returncode}
                    raise RuntimeError("Decoder stopped before receipt")
            time.sleep(.025)
    try:
        for i,uid in enumerate(devices):
            workers.append(subprocess.Popen([sys.executable,"-B","setup_case.py",str(i)],
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True,
                env=dict(os.environ,CUDA_VISIBLE_DEVICES=uid,OMP_NUM_THREADS="2",OPENBLAS_NUM_THREADS="1",
                         USE_HUB_KERNELS="NO",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1")))
        wait([Path(f"ready-{i}.json") for i in range(len(devices))])
        report["warmup_s"]=round(time.monotonic()-start,4)
        for mode in ("serial","parallel","repeat"):
            report["phase"]=mode
            keys=[]
            start=time.monotonic()
            for i in range(len(devices)):
                tasks=(STARTS if i==0 else ()) if mode=="serial" else STARTS[i::len(devices)]
                submit(f"{mode}-{i}",tasks)
                keys.append(Path(f"{mode}-{i}-receipt.json"))
            wait(keys)
            rows=[json.loads(k.read_bytes()) for k in keys]
            assert sorted(x["start"] for lane in rows for x in lane)==list(STARTS)
            report["decoding"][mode]=dict(wall_s=round(time.monotonic()-start,4),workers=rows)
        for proc in workers:
            assert proc.wait(timeout=45)==0
    finally:
        stop_group([p for p in workers if p.poll() is None])
    report["phase"]="verification"
    for mode in ("parallel","repeat"):
        report["decoding"][mode]["delta"]=compare(mode,check)
    for mode in ("serial","parallel"):
        assemble(mode,check)
        artifact(mode+".mp4")
    report["phase"]="done"
    return dict(method="VAE only, local temporal windows with overlap",input="spatially enlarged latents",frames=121)


if __name__=="__main__":
    lane=int(sys.argv[1])
    try:
        worker(lane)
    except Exception as error:
        import traceback
        submit(f"failure-{lane}",dict(kind=type(error).__name__,frames=[
            (Path(f.filename).name,f.lineno) for f in traceback.extract_tb(error.__traceback__)[-5:]]))
        raise
