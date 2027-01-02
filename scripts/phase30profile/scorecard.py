"""One row per measured input and precision. No allocation of shared time to fictional clips."""
import argparse
import csv
from io import StringIO
from pathlib import Path
from statistics import median

from scripts.phase30profile.receipts import ARMS,gather,require
from scripts.phase30.safepoint import json_bytes,write_new


def compare(group):
    runs=group["runs"]
    gpu_count=group["boards"]
    bench={r["seed"]:r for r in runs if r["precision"]=="bf16" and not r["diagnostic"]}
    require(len(bench)==len(group["seeds"]),"Missing BF16")
    def weights(precision):
        parts=[p for p in group["weights"] if p["precision"]==precision]
        require(len(parts)==(1 if group["family"]=="longcat" else 2),"Missing weight census")
        # These experts are never resident together. Keep the highest per-board reading.
        return [max(sum(p["weights"][i].values()) for p in parts) for i in range(gpu_count)]
    full=weights("bf16")
    rows=[]
    for r in runs:
        seed,precision=r["seed"],r["precision"]
        diag=r["diagnostic"]
        base=next(row for row in runs if row["precision"]=="bf16" and row["diagnostic"]==diag and row["seed"]==seed)
        part=r["denoising"]
        control=base["denoising"]
        require(r["initial"]==base["initial"] and r["shape"]==base["shape"] and part["steps"]==control["steps"],
                "Mismatched paired run")
        require(len(part["boards"])==gpu_count and len(control["boards"])==gpu_count,"Wrong number of slots")
        events=part["gpu_event_details"]
        spans=sum(e["wall_s"] for e in events)
        elapsed=part["wall_s"]
        require(spans>0 and elapsed>0,"Missing timed steps")
        extra=0 if diag else r["decode_s"]+r["encode_s"]
        packed=weights(precision)
        case=dict(model=group["family"],rig=group["rig"],gpus=gpu_count,precision=precision,seed=seed,
                  scope="one_step_only" if diag else "one_second",steps=part["steps"],
                  denoise_s=round(elapsed,4),median_step_s=round(part["median_step_s"],4),
                  paired_speed_ratio=round(control["wall_s"]/elapsed,5),
                  timed_self_attention_pct=round(100*sum(e["self_s"] for e in events)/spans,3),
                  timed_cross_attention_pct=round(100*sum(e["cross_s"] for e in events)/spans,3),
                  measured_step_count=len(events),bridge_s=round(part["bridges_s"],4),
                  staged_GiB_each_way=round(part["staged_bytes_each_direction"]/2**30,5),
                  native_decode_encode_s=None if diag else round(extra,4),
                  active_s=None if diag else round(elapsed+extra,4),
                  active_usd_equiv=round(group["usd_equivalent"]*(elapsed+extra)/group["ready_seconds"],8),
                  observed_Wh=round(sum(g["observed_joules"] for g in part["boards"])/3600,4),
                  min_coverage_pct=round(min(g["observed_seconds"] for g in part["boards"])*100/elapsed,3),
                  sha256=r["latent"])
        for i,(g,b) in enumerate(zip(part["boards"],control["boards"],strict=True)):
            obs=g["raw_by_stage"]
            n=sum(m["profile"]["samples"] for m in obs)
            require(n>0 and g["block_calls"]==b["block_calls"]>0,"Missing device work")
            avg=sum(m["mean_driver_util"]*m["profile"]["samples"] for m in obs)/n
            board=dict(slot=i,blocks=g["block_calls"],weight_MiB=round(packed[i]/2**20,3),
                       weights_saved_MiB=round((full[i]-packed[i])/2**20,3),
                       peak_used_MiB=g["peak_mib"],peak_saved_MiB=b["peak_mib"]-g["peak_mib"],
                       peak_allocated_MiB=round(g["peak_allocated_bytes"]/2**20,3),
                       peak_reserved_MiB=round(g["peak_reserved_bytes"]/2**20,3),
                       peak_above_pre_MiB=round(g["peak_extra_allocator_bytes"]/2**20,3),
                       mean_driver_load_pct=round(avg,3),max_c=g["peak_c"],
                       observed_board_Wh=round(g["observed_joules"]/3600,5),
                       observed_s=round(g["observed_seconds"],4))
            rows.append(dict(**case,**board))
    return rows


def summary(group):
    rows=compare(group)
    result=[]
    for kind in ARMS:
        all_boards=[r for r in rows if r["precision"]==kind and r["scope"]=="one_second"]
        clips=[r for r in all_boards if r["slot"]==0]
        require({r["seed"] for r in clips}==set(group["seeds"]) and len(clips)==len(group["seeds"]),"Wrong seed set")
        typical=lambda name:round(median(r[name] for r in clips),4)
        peaks=lambda name:[max(r[name] for r in all_boards if r["slot"]==i) for i in range(group["boards"])]
        result.append(dict(precision=kind,complete=len(clips),denoise_s=typical("denoise_s"),
            compute_s_per_display_s=typical("active_s"),median_step_s=typical("median_step_s"),
            paired_speed_ratio=typical("paired_speed_ratio"),peak_mib=peaks("peak_used_MiB"),
            weights_mib=peaks("weight_MiB"),attention_pct_sample=typical("timed_self_attention_pct"),
            bridge_s=typical("bridge_s"),observed_Wh=typical("observed_Wh"),
            min_coverage_pct=min(r["min_coverage_pct"] for r in clips)))
    return result


def device_table(group):
    """Keep distinct index spaces separate unless enumeration was checked inside this worker."""
    cuda = {"blocks", "weight_MiB", "weights_saved_MiB", "peak_allocated_MiB", "peak_reserved_MiB",
            "peak_above_pre_MiB"}
    driver = {"peak_used_MiB", "peak_saved_MiB", "mean_driver_load_pct", "max_c", "observed_board_Wh",
              "observed_s"}
    identity = {"model", "rig", "gpus", "precision", "seed", "scope", "sha256"}
    order = group.get("cuda_to_selection")
    if "cuda_to_selection" in group:
        from scripts.phase30profile.device_order import validate_order
        validate_order(order, group["boards"])
    source = compare(group)
    names = [name for name in source[0] if name != "slot"] + ["row_type", "cuda_slot", "selection_slot"]
    content = StringIO()
    table = csv.DictWriter(content, fieldnames=names, lineterminator="\n")
    table.writeheader()
    for row in source:
        i = row["slot"]
        keys = {k: row[k] for k in identity}
        if i == 0:
            trial = {k: v for k, v in row.items() if k not in cuda | driver | {"slot"}}
            table.writerow(dict(trial, row_type="run"))
        logic = {k: row[k] for k in cuda}
        readings = {k: row[k] for k in driver}
        if order is None:
            table.writerow(dict(keys, **logic, row_type="cuda", cuda_slot=i))
            table.writerow(dict(keys, **readings, row_type="driver", selection_slot=i))
        else:
            table.writerow(dict(keys, **logic, **readings, row_type="mapped",
                                cuda_slot=i, selection_slot=order[i]))
    return content.getvalue().encode()


def export(source,out):
    group=gather(source)
    rows=compare(group)
    totals=summary(group)
    content=StringIO()
    table=csv.DictWriter(content,fieldnames=rows[0].keys(),lineterminator="\n")
    table.writeheader()
    table.writerows(rows)
    out.mkdir(mode=0o700)
    write_new(out/"paired.csv",content.getvalue().encode())
    write_new(out/"devices.csv",device_table(group))
    write_new(out/"measurements.json",json_bytes(group))
    write_new(out/"summary.json",json_bytes(totals))
    print(source.name,group["ready_seconds"],group["usd_equivalent"],flush=True)
    for record in totals:
        print(record,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("out",type=Path)
    options=parser.parse_args()
    export(options.source,options.out)
