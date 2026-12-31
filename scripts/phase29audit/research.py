"""Condense public, publisher-supplied snapshot metadata without transferring any weights."""
from pathlib import Path
import argparse
import hashlib
import json
import re


def select(repo,path):
    if repo.endswith("SANA-Video_2.5"):
        return False  # Disallowed runtime dependency. No artifacts enumerated for staging.
    if repo=="Comfy-Org/Wan-2.2":
        return path.split("/")[-1] in {
            "wan2.2_i2v_high_noise_14B_fp16.safetensors","wan2.2_i2v_low_noise_14B_fp16.safetensors",
            "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors","wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors",
            "wan2.2_ti2v_5B_fp16.safetensors","wan2.2_vae.safetensors","wan_2.1_vae.safetensors",
            "umt5_xxl_fp8_e4m3fn_scaled.safetensors","umt5_xxl_fp16.safetensors"}
    if repo=="Comfy-Org/Wan-2.1":
        return "vace" in path.lower() or path.endswith("wan_2.1_vae.safetensors")
    if repo=="sand-ai/MAGI-1":
        return path.startswith(("ckpt/magi1.1/24B_base/","ckpt/t5/","ckpt/vae/"))
    return True


def index(folder):
    result={}
    for path in sorted(folder.glob("*.json")):
        d=json.loads(path.read_bytes())
        if "siblings" not in d or not d.get("sha"):
            continue
        model,sha=d["id"],d["sha"]
        if not re.fullmatch(r"[a-zA-Z0-9._-]+/[a-zA-Z0-9._-]+",model) or not re.fullmatch("[a-f0-9]{40}",sha):
            raise ValueError("Invalid snapshot")
        meta=d.get("cardData",{})
        record=dict(revision=sha,tree=f"https://huggingface.co/{model}/tree/{sha}",
                    declared=meta.get("license_name") or meta.get("license"),
                    evidence={},files={})
        for item in d["siblings"]:
            remote=item["rfilename"]
            if remote.lower() in ("license","license.md","license.txt","notice","readme.md"):
                local=path.with_suffix("."+remote)
                if local.exists():
                    body=local.read_bytes()
                    if item.get("blobId") and hashlib.sha1(f"blob {len(body)}\0".encode()+body).hexdigest()!=item["blobId"]:
                        raise ValueError("Attestation disagrees with publisher")
                    record["evidence"][remote]=hashlib.sha256(body).hexdigest()
            if "lfs" not in item or not select(model,remote) or not remote.lower().endswith(
                    (".pt",".pth",".safetensors",".bin",".ckpt",".onnx",".model",".gguf")):
                continue
            if re.search(r"(?i)(?:^|[/_-])ltx",remote):
                continue
            assert re.fullmatch("[a-f0-9]{64}",item["lfs"]["sha256"])
            record["files"][remote]=[item["size"],item["lfs"]["sha256"]]
        result[model]=record
    return result


def verify(entries,manifest):
    repo,revision,files=manifest
    d=entries[repo]
    assert d["revision"]==revision
    for name,length,sha in files.values():
        if name.endswith(".safetensors"):
            assert d["files"][name]==[length,sha],name


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshots",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    entries=index(a.snapshots)
    for recipe in ("longcat.json","expert.json"):
        verify(entries,json.loads(Path(__file__).with_name(recipe).read_bytes()))
    a.out.write_text(json.dumps(entries,indent=1,sort_keys=True)+"\n")
    print(len(entries),sum(len(row["files"]) for row in entries.values()))
