"""Summarize private traces using only board aliases, sensor values and times."""
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import statistics
import sys
from scripts.phase299.telemetry import ALIAS, FIELDS


def span(values):
    seq = [v for v in values if v is not None]
    if not seq:
        return None
    return [min(seq), round(statistics.mean(seq), 3), max(seq)]


def loaded(root):
    data = list(map(json.loads, (root/"witness.jsonl").read_text().splitlines()))
    journal = json.loads((root/"work.json").read_bytes())
    # UTC timestamps from the observed operator interventions. Do not infer
    # a graphics clock frequency from the requested range ceiling.
    phases = [("14:01:04",None), ("14:02:19",2100), ("14:07:24",2175), ("14:12:26",2250)]
    samples = [v for v in data if v["utc"][11:19] >= phases[0][0]]
    assert all(v["alias"]==ALIAS and len(v["fans"])==2 and v["utc"].startswith("2026-12-31T")
               and v["instant"]["enforced_mw"]==252000 and v["host"]["core_stop"]==80 for v in samples)
    stamps = [datetime.fromisoformat(v["utc"]).timestamp() for v in samples]
    gaps = [b-a for a,b in zip(stamps,stamps[1:])]
    assert min(gaps)>0
    def aggregate(rows):
        if not rows:
            raise ValueError("Missing monitored interval")
        return dict(start=rows[0]["utc"], end=rows[-1]["utc"], samples=len(rows),
            core_c=span(r["instant"]["core"] for r in rows),
            watts=span(r["instant"]["milliwatts"]/1000 for r in rows), limit=252,
            fans=[{key:span(r["fans"][i][key] for r in rows) for key in ("rpm","duty","policy")}
                  for i in range(2)],
            **{k:span(r["host"][k] for r in rows) for k in ("memory","hotspot","margin")},
            above_target=sum(r["instant"]["core"]>75 for r in rows),
            at_stop=sum(r["instant"]["core"]>=80 for r in rows),
            isolated=sum(r["host"]["isolate"] for r in rows))
    summary = aggregate(samples)
    summary.update(duration_s=round(stamps[-1]-stamps[0],3), max_gap_s=round(max(gaps),3),
                   limits=[], counter_increments={}, miner_actions=journal["transitions"])
    for k in ("hw_us","sw_us","brake_us"):
        sequence = [r["host"][k] for r in samples]
        summary["counter_increments"][k] = (sequence[-1]-sequence[0] if None not in sequence
                                            and sequence==sorted(sequence) else None)
    for (a,cap),(b,_) in zip(phases,phases[1:]+[("24:00:00",None)]):
        def during(rows):
            return [r for r in rows if a<=r["utc"][11:19]<b and samples[0]["utc"]<=r["utc"]<=samples[-1]["utc"]]
        values = during(samples)
        records,acks = during(journal["records"]),during(journal["submissions"])
        group = aggregate(values)
        group.update(ceiling_mhz=cap, hashrate_ths=span(r["ths"] for r in records),
                     hashrate_samples=len(records), accepted=sum(x["accepted"] for x in acks),
                     rejected=sum(not x["accepted"] for x in acks))
        if len(values)>120:
            group["after_first_minute"] = aggregate(values[60:])
        summary["limits"].append(group)
    summary["minute_buckets"] = [dict(utc=rows[0]["utc"],core_c=span(r["instant"]["core"] for r in rows),
                watts=span(r["instant"]["milliwatts"]/1000 for r in rows),
                rpm=[span(r["fans"][j]["rpm"] for r in rows) for j in range(2)])
            for i in range(0,len(samples),60) if (rows:=samples[i:i+60])]
    return summary


def report(root):
    fans = list(map(json.loads, (root/"fans.jsonl").read_text().splitlines()))
    assert len(fans) == 121
    assert all(x["alias"] == ALIAS and len(x["fans"]) == 2 and x["host"]["isolate"] for x in fans)
    result = dict(ranges="minimum, arithmetic mean, maximum",
                  idle=dict(samples=len(fans), start=fans[0]["utc"], end=fans[-1]["utc"],
                      fans=[{key:span(f["fans"][i][key] for f in fans) for key in ("rpm","target","policy","duty")}
                            for i in range(2)],
                      **{k:span(f["instant"][k] for f in fans) for k in fans[0]["instant"]}),
                  fleet={}, recovery=loaded(root))
    for i in range(1,5):
        rig = f"rig{i}"
        data = [json.loads(v) for v in (root/(rig+".jsonl")).read_text().splitlines()]
        before = json.loads((root/"pre"/(rig+".json")).read_text())
        assert all(r["boards"].keys() == before["boards"].keys() and tuple(r["fields"]) == FIELDS for r in data)
        boards = {}
        for uid, board in before["boards"].items():
            values = [dict(zip(FIELDS,r["boards"][uid])) for r in data]
            points = [{k:v[k] for k in ("role","status","isolate","requested","blocked")} for v in values]
            changes = [dict(utc=data[j]["utc"],**p) for j,p in enumerate(points) if j==0 or points[j-1]!=p]
            counters = {}
            for k in ("hw_us","sw_us","brake_us"):
                series = [r[k] for r in values]
                counters[k] = (sum(max(b-a,0) for a,b in zip(series,series[1:]))
                               if None not in series and series==sorted(series) else None)
            boards[uid] = dict(gpu=board["model"], changes=changes, counter_increments=counters,
                roles=dict(Counter(v["role"] for v in values)),
                above_target=sum(v["core"]>75 for v in values), at_stop=sum(v["core"]>=80 for v in values),
                isolated=sum(v["isolate"] for v in values),
                **{k:span(r[k] for r in values) for k in ("core","margin","memory","hotspot","draw","minimum",
                   "requested","enforced","min_fan_rpm","fan","trend")})
        result["fleet"][rig] = dict(samples=len(data), start=data[0]["utc"], end=data[-1]["utc"], boards=boards,
            max_gap_s=round(max(b["at"]-a["at"] for a,b in zip(data,data[1:])),3))
    assert sum(len(h["boards"]) for h in result["fleet"].values()) == 20
    return result


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])),indent=2))
