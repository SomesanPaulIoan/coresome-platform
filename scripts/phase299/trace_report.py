"""Summarize private traces using only board aliases, sensor values and times."""
from collections import Counter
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


def report(root):
    fans = list(map(json.loads, (root/"fans.jsonl").read_text().splitlines()))
    assert len(fans) == 121
    assert all(x["alias"] == ALIAS and len(x["fans"]) == 2 and x["host"]["isolate"] for x in fans)
    result = dict(ranges="minimum, arithmetic mean, maximum",
                  idle=dict(samples=len(fans), start=fans[0]["utc"], end=fans[-1]["utc"],
                      fans=[{key:span(f["fans"][i][key] for f in fans) for key in ("rpm","target","policy","duty")}
                            for i in range(2)],
                      **{k:span(f["instant"][k] for f in fans) for k in fans[0]["instant"]}),
                  fleet={})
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
