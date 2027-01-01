"""Attest the original publisher checkpoints. Never substitute a third-party precision conversion."""
import hashlib
import json
from pathlib import Path
import re

PINS={"i2v":"206a9ee1b7bfaaf8f7e4d81335650533490646a3","t2v":"c8c270b13ee05bfa474194ac9fb07a5868a97cea"}
INDEX=Path(__file__).resolve().parents[2]/"docs/evidence/phase30/weights.json"


def model(task):
    name=f"Wan-AI/Wan2.2-{task.upper()}-A14B"
    raw=INDEX.read_bytes()
    if INDEX.is_symlink() or hashlib.sha256(raw).hexdigest()!="0b5845f8e2101fe5b49612c8fa80489d7086a3785a30e70e439ede8cd7aed5d7":
        raise ValueError("Check upstream licenses and shard manifest")
    d=json.loads(raw)[name]
    if d["declared"]!="apache-2.0" or d["revision"]!=PINS[task]:
        raise ValueError("Unreviewed source")
    paths={"encoder.pth":"models_t5_umt5-xxl-enc-bf16.pth","vae.pth":"Wan2.1_VAE.pth",
           "vocab.model":"google/umt5-xxl/spiece.model"}
    for kind in ("high","low"):
        for i in range(1,7):
            paths[f"{kind}-{i}.safetensors"]=f"{kind}_noise_model/diffusion_pytorch_model-{i:05d}-of-00006.safetensors"
    files={}
    for path,remote in paths.items():
        size,sha=d["files"][remote]
        if not (0<size<12_000_000_000 and re.fullmatch("[a-f0-9]{64}",sha)):
            raise ValueError("Invalid publisher pin")
        files[path]=[remote,size,sha]
    return [name,PINS[task],files]
