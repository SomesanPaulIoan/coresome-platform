"""Generate exact, evidence-bound PostgreSQL rows. Only the controlled release calls this module."""
import json
from pathlib import Path
from coresome import creator_capabilities as caps

ROOT=Path(__file__).resolve().parents[2]/"docs/evidence"
STANDARD="mc-phase3d-comfyui-video-wan22-ti2v-5b-rig2-4090-single"
PREFIX="mc-phase252-wan-"
PROTOCOL="wan22-5b-614275-832x480-49f-20steps-cold"
CASES={"rig1":"super1","rig2":"high1","rig3":"bw1"}
BASE="100.106.202.56:9500/phase20/comfyui-remediated@"+caps.WAN_IMAGE


def original(scope):
    evidence=json.loads((ROOT/"phase25-1"/CASES[scope.host]/"run.json").read_bytes())
    cold,warm=evidence["workload"]["runs"][:2]
    if (evidence["gpu_model"]!="NVIDIA GeForce "+scope.gpu or evidence["gpu_count"]!=1
            or not evidence["exact_gpu_scope"] or not evidence["power_limits_unchanged"]
            or (evidence["image_id"],evidence["registry_digest"]) not in scope.runtime_images
            or cold["seed"]!=614275 or cold["conditioned"] or not warm["conditioned"]
            or not all(r["validated"] and r["renderer"]==caps.WAN and r["frames"]==49 and
                       r["fps"]==24 and r["elapsed"]>0 for r in (cold,warm))):
        raise RuntimeError("Review the original video measurements.")
    return dict(width=832,height=480,frames=49,steps=20,fps=24,benchmark_protocol=PROTOCOL,
                generation_seconds=cold["elapsed"],warm_generation_seconds=warm["elapsed"],
                peak_gpu_memory_mib=max(r["peak_mib_c_w"][0][0] for r in (cold,warm)),
                peak_container_memory_bytes=evidence["workload"]["peak_bytes"])


def evidence_for(scope):
    tag={"rig1":"super","rig3":"bw"}[scope.host]
    cases=["canvas-"+tag]+(["canvas-refined"] if tag=="super" else [])
    pairs=set()
    for case in cases:
        folder=ROOT/"phase25-2"/case
        run=json.loads((folder/"run.json").read_bytes())
        frames=json.loads((folder/"frames.json").read_bytes())
        if (run["gpu_count"]!=1 or run["gpu_model"]!="NVIDIA GeForce "+scope.gpu or run["image_id"]!=scope.image_id
                or run["registry_digest"]!=scope.registry_digest or not run["exact_gpu_scope"]
                or run["requested_resources"]["memory_mb"]!=scope.memory_mb or not run["closed_intervals"]
                or run["requested_resources"]["vcpus"]!=scope.vcpus or not run["power_limits_unchanged"]):
            raise RuntimeError("Check exact hardware and lifecycle evidence.")
        for item, decoded in zip(run["workload"]["runs"],frames,strict=True):
            if (not item["validated"] or item["frames"]!=decoded["frames"] or decoded["duplicate_frames"]
                    or decoded["fps"]!=24 or item["renderer"]!=caps.WAN):
                raise RuntimeError("Missing video decode evidence.")
            if item["conditioned"] and item.get("steps",16)!=caps.capability(
                    caps.WAN,studio=True,device=scope.gpu).get("fixed_steps",16):
                continue
            pairs.add((item["aspect"],item["frames"],item["conditioned"]))
    for (w,h),counts in caps.COMPACT_NATIVE[scope.gpu].items():
        for n in counts:
            if (w,h,n)==(832,480,49) and tag=="bw":
                continue
            if not all(("16:9" if w>h else "9:16",n,ref) in pairs for ref in (False,True)):
                raise RuntimeError("Unmeasured native duration or reference handoff.")
    return dict(suite="phase252",primary=CASES[scope.host],canvases=cases,protocol=PROTOCOL)


def literal(obj):
    return "'"+json.dumps(obj,sort_keys=True,separators=(",",":")).replace("'","''")+"'"


def insert(scope):
    case=PREFIX+scope.host
    gpu="NVIDIA GeForce "+scope.gpu
    evidence=literal(evidence_for(scope))
    bench=literal(original(scope))
    controls=caps.capability(caps.WAN,studio=True,device=scope.gpu)
    profiles=literal(controls["native_sizes"])
    pins=dict(scope.caches)
    for grant in (caps.EFFECT_RELEASES,caps.MUSIC_RELEASES):
        cache,pin,digest=grant[scope]
        if digest!=scope.registry_digest:
            raise RuntimeError("Audio image changed.")
        pins[cache]=pin
    return f"""
INSERT INTO model_configurations
(id,model_id,template_id,host_id,gpu_model,gpu_count,parallelism,parallel_size,precision,
runtime_version,cache_ids_json,minimum_vcpus,minimum_memory_mb,recommended_vcpus,recommended_memory_mb,
default_storage_gb,limits_json,benchmarks_json,qualification_state,qualification_json,active,sort_order,created_at,updated_at)
SELECT '{case}',model_id,template_id,'{scope.host}','{gpu}',1,parallelism,1,precision,
runtime_version,{literal(list(pins))},{scope.vcpus},{scope.memory_mb},{scope.vcpus},{scope.memory_mb},
20,jsonb_set(limits_json::jsonb,'{{native_profiles}}',{profiles}::jsonb)::text,{bench},
'qualified',{evidence},1,sort_order,{NOW},{NOW}
FROM model_configurations WHERE id='{STANDARD}' AND model_id='{caps.WAN_SCOPE}' AND active=1
AND qualification_state='qualified' AND template_id='comfyui-video' AND gpu_count=1;
INSERT INTO model_runtime_qualifications
(configuration_id,id,template_id,host_id,gpu_model,gpu_count,driver_min,driver_max_exclusive,cuda_version,
template_version,min_vcpus,min_memory_mb,min_storage_bytes,runtime_image,registry_digest,image_digest,
cache_revisions_json,allow_shared_pcie,allow_shared_iommu,require_same_numa,active,evidence_json,validated_at,updated_at)
VALUES ('{case}','signed-{case}','comfyui-video','{scope.host}','{gpu}',1,
'580.178.04','581.0.0','12.8','phase5s',{scope.vcpus},{scope.memory_mb},21474836480,'{BASE}',
'{scope.registry_digest}','{scope.image_id}',{literal(pins)},1,1,0,1,{evidence},{NOW},{NOW});
"""


NOW="floor(extract(epoch from now()))::bigint"


def stage_sql():
    # Keep the original data for old quotes. Only the comparable benchmark is
    # overlaid on catalog reads for the 4090, leaving the rental rate untouched.
    return ("BEGIN; SET LOCAL lock_timeout='3s';\n"+"".join(insert(s) for s in caps.ESSENTIAL_16)+
        f"""DO $$ BEGIN IF (SELECT count(*) FROM model_runtime_qualifications r JOIN model_configurations c
         ON r.configuration_id=c.id WHERE c.id IN ('{PREFIX}rig1','{PREFIX}rig3') AND c.active=1 AND r.active=1)<>2
         THEN RAISE EXCEPTION 'Missing Studio configuration'; END IF; END $$;\nCOMMIT;""")


def disable_sql():
    ids=f"('{PREFIX}rig1','{PREFIX}rig3')"
    return f"""BEGIN; SET LOCAL lock_timeout='3s';
UPDATE model_runtime_qualifications SET active=0, updated_at={NOW} WHERE configuration_id IN {ids} AND evidence_json::jsonb->>'suite'='phase252';
UPDATE model_configurations SET active=0,updated_at={NOW} WHERE id IN {ids} AND qualification_json::jsonb->>'suite'='phase252';
COMMIT;"""
