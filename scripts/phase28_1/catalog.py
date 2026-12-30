"""Install two single-GPU placements with exact evidence in one locked transaction."""
import hashlib
import json
from pathlib import Path
import time
from coresome.creator_capabilities import IMAGE_DEVICES, IMAGE_PINS, IMAGE_PRIMARY as MODEL, WAN_IMAGE
from scripts.phase21_2.catalog_qwen_image import insert
from scripts.phase22.publish_flux_ada import CACHE, IMAGE, psql, sql_value

EVIDENCE=Path("docs/evidence/phase28-1")


def build_rows(source,host):
    family,ram,trial,enhance,native,driver={
        "rig2":("4090",20480,"cycle2b","r4090","native4090","580.178.04"),
        "rig4":("5080",16384,"cycle4","r5080b","native4","580.196.07"),
    }[host]
    gpu="NVIDIA GeForce RTX "+family
    local=IMAGE_DEVICES[host,gpu]
    image = source / "docs/evidence/phase21-2/comfy-image-assessment.json"
    signing = source / "docs/evidence/phase21-2/comfy-signature-sbom.json"
    assessment, signature = (json.loads(item.read_bytes()) for item in (image, signing))
    if not (assessment["image_id"] == WAN_IMAGE and not assessment["blocked"]
            and signature["registry_digest"] == WAN_IMAGE and signature["signature_verified"]
            and signature["spdx_attestation_verified"]):
        raise RuntimeError("The ComfyUI signature, SBOM or final-image assessment failed.")
    revision=IMAGE_PINS[CACHE]
    files={}
    trials=[]
    for name in (trial,enhance,native):
        path=EVIDENCE/(name+".json")
        raw=(source/path).read_bytes()
        files[str(path)]=hashlib.sha256(raw).hexdigest()
        row=json.loads(raw)
        if not (row["rig"]==host and "NVIDIA GeForce "+row["gpu"]==gpu and row["exact_gpu"]
                and row["caches"].items()>=IMAGE_PINS.items() and row["registry_digest"]==WAN_IMAGE
                and row["local_image"]==local and row["ram_gib"]*1024==ram and row["ssd_gib"]>=20
                and row["mining_restored"] and row["storage_released"] and row["unaffected_miners"]==4
                and row["intervals_closed"]==1 and row["peak_bytes"]<ram*1024**2
                and all(j["state"]=="complete" and j["peak_mib_c_w"][1]<82 for j in row["runs"])):
            raise RuntimeError("Physical qualification does not match "+name)
        trials.append(row)
    cycle,sr,high=trials
    if not (cycle["cores"]==2 and cycle["driver"]==driver and cycle["cuda"]=="12.8"
            and cycle["cpu_policy_version"]==2 and cycle["unchanged_outside_mask"] and cycle["preserved_center"]
            and len(cycle["runs"])==13 and len(sr["runs"])>=20 and len(high["runs"])==8
            and sr["runs"][6]["size"]==[8192,8192] and sr["runs"][6]["sha256"]==sr["runs"][7]["sha256"]
            and high["runs"][3]["size"]==[2048,2048]):
        raise RuntimeError("Incomplete acceptance")
    scope=f"mc-image281-{host}-{family}-1g"
    proof=json.dumps({"files":files,"driver":driver,"studio_only":True},sort_keys=True)
    metrics=json.dumps({"benchmark_protocol":"image281-native","generation_seconds":cycle["runs"][0]["seconds"],
                        "width":1024,"height":1024,"steps":4,
                        "peak_gpu_memory_mib":max(j["peak_mib_c_w"][0] for j in cycle["runs"])},sort_keys=True)
    limits = json.dumps({"workflows": ["text_to_image", "image_edit"], "single_gpu": True, "shared_cache": True,
                         "presets": ["fast"]}, sort_keys=True)
    now = int(time.time())
    return scope, [
        insert("model_configurations", (
            "id", "model_id", "template_id", "host_id", "gpu_model", "gpu_count", "parallelism", "parallel_size",
            "precision", "runtime_version", "cache_ids_json", "minimum_vcpus", "minimum_memory_mb", "recommended_vcpus",
            "recommended_memory_mb", "default_storage_gb", "limits_json", "benchmarks_json", "qualification_state",
            "qualification_json", "active", "sort_order", "created_at", "updated_at",
        ), (scope, MODEL, "comfyui-image", host, gpu, 1, "single", 1,
            "FP8 diffusion weights, BF16 text encoder, FP32 VAE", "ComfyUI · PyTorch 2.10 · CUDA 12.8", json.dumps([CACHE]),
            2, ram, 8, ram, 20, limits, metrics, "qualified", proof, 0, 20, now, now), "id"),
        insert("model_runtime_qualifications", (
            "configuration_id", "id", "template_id", "host_id", "gpu_model", "gpu_count", "driver_min",
            "driver_max_exclusive", "cuda_version", "template_version", "min_vcpus", "min_memory_mb", "min_storage_bytes",
            "runtime_image", "registry_digest", "image_digest", "cache_revisions_json", "allow_shared_pcie",
            "allow_shared_iommu", "require_same_numa", "evidence_json", "validated_at", "updated_at", "active",
        ), (scope, "creative-" + scope, "comfyui-image", host, gpu, 1, "580.178.04", "581.0.0", "12.8", "phase5s",
            2, ram, 20 * 1024**3, IMAGE, WAN_IMAGE, local, json.dumps({CACHE: revision}),
            1, 1, int(host!="rig2"), proof, now, now, 0), "configuration_id"),
    ], proof



def transaction(root,enable):
    rows=[build_rows(root,host) for host in ("rig2","rig4")]
    sql=["BEGIN; SET LOCAL lock_timeout='3s'; LOCK TABLE model_configurations,model_runtime_qualifications IN SHARE ROW EXCLUSIVE MODE;"]
    for scope,inserts,proof in rows:
        key=sql_value(scope)
        if enable:
            sql.extend(inserts)
        sql.append(f"""
        DO $guard$ BEGIN
        IF NOT EXISTS (SELECT 1 FROM model_configurations c JOIN model_runtime_qualifications r
          ON c.id=r.configuration_id WHERE c.id={key} AND c.model_id={sql_value(MODEL)}
          AND c.active={int(not enable)} AND r.active=c.active AND c.qualification_json={sql_value(proof)}
          AND r.evidence_json=c.qualification_json AND r.runtime_image={sql_value(IMAGE)}
          AND r.gpu_model=c.gpu_model AND c.host_id=r.host_id AND r.gpu_count=1 AND c.gpu_count=1
          AND r.min_vcpus=2 AND c.minimum_vcpus=2 AND c.minimum_memory_mb=r.min_memory_mb
          AND r.registry_digest={sql_value(WAN_IMAGE)} AND r.require_same_numa=CASE WHEN r.host_id='rig2' THEN 0 ELSE 1 END)
        THEN RAISE EXCEPTION 'Catalog scope changed'; END IF;
        END $guard$;
        UPDATE model_configurations SET active={int(enable)} WHERE id={key};
        UPDATE model_runtime_qualifications SET active={int(enable)} WHERE configuration_id={key};
        """)
    return "".join(sql)+"COMMIT;"
