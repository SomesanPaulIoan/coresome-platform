"""Recompute the qualification table from scheduler-closed, anonymized host receipts."""
import json
from pathlib import Path
from statistics import median

EVIDENCE=Path(__file__).resolve().parents[2]/"docs/evidence/phase28-1"
GROUPS=[("r4080a","cycle1","fix1",.18),("r4080s","cycle1s","fix1s",.20),
        ("r4090","cycle2b","fix2",.35),("r5080","cycle3","fix3",.27),("r5080b","cycle4","fix4",.27)]


def read(key):
    d=json.loads((EVIDENCE/(key+".json")).read_bytes())
    assert d["exact_gpu"] and d["mining_restored"] and d["storage_released"] and d["intervals_closed"]==1
    return d


def table():
    print("| Host and card | $/h | CPU · RAM · SSD | Klein · next · SDXL | Select | 2K · 4K · 8K | 8K with encode | 8K equiv. | 8K MiB · RAM GiB · temporary MiB | °C |")
    print("|---|---:|---|---|---:|---|---:|---:|---|---:|")
    for up,cycle,repair,rate in GROUPS:
        d=read(up)
        c=read(cycle)
        r=read(repair)
        assert r["unchanged_outside_mask"] and r["preserved_center"]
        for x in (d,c,r):
            assert (d["rig"],d["gpu"])==(x["rig"],x["gpu"])
            assert all(j["state"]=="complete" for j in x["runs"])
        runs=d["runs"]
        assert runs[6]["full_sha256"]==runs[7]["full_sha256"] and runs[6]["size"]==[8192,8192]
        assert runs[8]["size"]==[7680,4320] and runs[9]["size"]==[4320,7680]
        masters=[j for j in runs if max(j["size"])>=7680]
        def peak(key):
            return max(j[key] for j in masters)
        def times(items):
            return " · ".join(str(round(j["seconds"],2)) for j in items)
        sec=median(j["with_encode_seconds"] for j in runs[6:8])
        print(f'| {d["rig"]} {d["gpu"]} | {rate:.2f} | {d["cores"]} · {d["ram_gib"]} · {d["ssd_gib"]} '
              f'| {times(c["runs"][:3])} | {runs[0]["seconds"]:.2f} | {times(runs[4:7])} '
              f'| {sec:.2f} | {sec*rate/3600:.6f} | {max(j["peak_mib_c_w"][0] for j in masters):.0f} · '
              f'{peak("peak_ram_bytes")/2**30:.2f} · {peak("temp_volume_delta_bytes")/2**20:.1f} '
              f'| {max(j["peak_mib_c_w"][1] for j in masters):.0f} |')


if __name__=="__main__":
    table()
