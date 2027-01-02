"""Validate local Qwen graph schemas on the signed engine without a GPU or inference."""

import json
import subprocess
from pathlib import Path

from coresome import creator_qwen_edit as qwen
from coresome.creator_capabilities import WAN_IMAGE

PROBE = r"""
import asyncio, json, os, sys
from pathlib import Path
assert not list(Path('/dev').glob('nvidia*'))
os.chdir('/opt/ComfyUI')
sys.path.insert(0,os.getcwd())
sys.argv=['comfy','--cpu','--disable-all-custom-nodes','--base-directory','/tmp']
import comfy.options
comfy.options.enable_args_parsing()
import nodes,execution,folder_paths
from PIL import Image
for i in range(3):
    Image.new('RGB',(16,16)).save(Path(folder_paths.get_input_directory())/f'{i}.png')
async def run():
    # Filename lookup needs directory entries only. These empty files are never loaded.
    for graph in cases:
        for i,key,folder in [('1','unet_name','diffusion_models'),('2','clip_name','text_encoders'),('3','vae_name','vae')]:
            path=Path('/tmp/models')/folder
            path.mkdir(parents=True,exist_ok=True)
            folder_paths.add_model_folder_path(folder,str(path))
            (path/graph[i]['inputs'][key]).touch()
    await nodes.init_extra_nodes(init_custom_nodes=False,init_api_nodes=False)
    for i,graph in enumerate(cases):
        ok,reason,outputs,errors=await execution.validate_prompt('schema',graph,None)
        assert ok and not errors and set(outputs)=={'9'}, (i,reason,errors)
    print('validated',len(cases),'graphs with zero exposed GPUs')
asyncio.run(run())
"""


DUAL_CHECK = r"""
import inspect
torch, mgmt, sd, utils, nodes, norm, latent, shift, plus = engine(cpu=True)
assert not torch.cuda.is_available()
for fn, args, kwargs in [
    (sd.load_clip, (["path"],), {"clip_type":sd.CLIPType.QWEN_IMAGE,"disable_dynamic":True}),
    (sd.load_diffusion_model,("path",),{"disable_dynamic":True}),
    (plus.execute, (None, "prompt", None, None, None, None), {}),
    (shift().patch_aura,(None,),{"shift":3.1}),
    (norm.execute,(None,),{"strength":1.0}),
    (nodes.KSampler().sample, (None,42,40,4.0,"euler","simple",None,None,None),{"denoise":1.0}),
    (nodes.VAEDecodeTiled().decode,(None,None),{"tile_size":512,"overlap":64,"temporal_size":64,"temporal_overlap":8}),
]:
    inspect.signature(fn).bind(*args,**kwargs)
assert latent.execute(1024,1024,1)[0]["samples"].shape==(1,16,128,128)
print("Dual probe node signatures checked with no GPU or checkpoint")
"""


def main():
    variants = ("fp8mixed", "bf16", "int8_convrot")
    cases = [
        qwen.graph(
            "Change the light", 32, [f"{i}.png" for i in range(n)], variant=variant
        )
        for variant in variants
        for n in (1, 2, 3)
    ]
    cases.extend(
        qwen.graph(
            "Single adult portrait",
            32,
            [f"{i}.png" for i in range(n)],
            portrait_anchor=True,
        )
        for n in (2, 3)
    )
    run = [
        "sudo",
        "-n",
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "-i",
        "--network=none",
        "--cpus=2",
        "--memory=5g",
        "--memory-swap=5g",
        "--pids-limit=128",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,nodev,size=256m",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "-e",
        "HOME=/tmp",
        "-e",
        "OPENBLAS_NUM_THREADS=1",
        "-e",
        "MKL_NUM_THREADS=1",
        "-e",
        "OMP_NUM_THREADS=1",
        "-e",
        "NVIDIA_VISIBLE_DEVICES=void",
        "-e",
        "USE_HUB_KERNELS=NO",
        "-e",
        "HF_HUB_OFFLINE=1",
        "-w",
        "/opt/ComfyUI",
        "--entrypoint",
        "python3",
        WAN_IMAGE,
        "-B",
        "-",
    ]
    subprocess.run(
        run,
        input="cases=" + repr(json.loads(json.dumps(cases))) + "\n" + PROBE,
        text=True,
        timeout=120,
        check=True,
    )

    subprocess.run(
        run,
        input=Path(__file__).with_name("dual.py").read_text() + "\n" + DUAL_CHECK,
        text=True,
        timeout=120,
        check=True,
    )


if __name__ == "__main__":
    main()
