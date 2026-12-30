"""Reconcile internal live trials without copying browser credentials or database identifiers."""
from collections import Counter
from decimal import Decimal
from pathlib import Path
import argparse
import hashlib
import json

RATES={"RTX 4080":.18,"RTX 4080 SUPER":.20,"RTX 5080":.27,"RTX 4090":.35}
PILOTS=("pilot4","pilot2b","film281","pilot3","pilot1","retouch3","pilot1s")
TRIALS=Path(__file__).resolve().parents[2]/"docs/evidence/phase28-1"
ALLOWANCE=Decimal("3.80315650")


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def reconcile(w):
    def read(name):
        return json.loads((w/(name+".json")).read_bytes())
    before,after=read("budget"),read("budget-final")
    ledger=read("ledger-final")
    rows=read("usage-final")
    charges={}
    for a,b in zip(before,after,strict=True):
        assert a["owner"]==b["owner"] and a["approval_verified"] and b["approval_verified"]
        assert a["unclosed"]==b["unclosed"]==a["open_usage"]==b["open_usage"]==0
        paid=sum(Decimal(str(r["cost_usd"] or 0)) for r in ledger if r["qa"].lower()==a["owner"])
        assert paid==Decimal(str(a["balance"]))-Decimal(str(b["balance"]))
        charges[a["owner"]]=paid
    total=sum(charges.values())
    assert set(charges)=={"a","b"} and 0<total<ALLOWANCE
    assert all(r["status"]=="TERMINATED" for r in ledger)
    assert len({r["started_at"] for r in rows})==len(rows)
    for r in rows:
        assert r["instance_status"]=="TERMINATED" and abs(r["stopped_at"]-r["started_at"]-r["billable_seconds"])<.0001
        gpu,=r["gpu_models"]
        rate=RATES[gpu.removeprefix("NVIDIA GeForce ")]
        r["equivalent"]=round(rate*r["billable_seconds"]/3600,8)
    for charge in ledger:
        if charge["cost_usd"]:
            assert charge["billed"]==1
            r,=[r for r in rows if r["started_at"]==charge["started_at"]]
            assert "account" not in r and r["gpu_models"]==json.loads(charge["gpu_models_json"])
            assert r["stopped_at"]==charge["stopped_at"] and abs(r["equivalent"]-charge["cost_usd"])<1e-7
            r.update(account=charge["qa"],internal_credit=charge["cost_usd"])
    states=Counter()
    elapsed=0.
    for p in sorted(w.glob("*/report.json")):
        d=json.loads(p.read_bytes())
        assert d["mining_restored"] and d["storage_released"]
        if not d["ready_seconds"]:
            assert d["intervals_closed"]==0
            continue
        assert d["exact_gpu"] and d["intervals_closed"]==1
        r,=[r for r in rows if abs(r["billable_seconds"]-d["ready_seconds"])<.00001
            and r["gpu_models"]==["NVIDIA GeForce "+d["gpu"]]]
        assert "account" not in r and "trial" not in r
        r["trial"]=p.parent.name
        states.update(j["state"] for j in d["runs"])
        elapsed+=sum(j["seconds"] for j in d["runs"])
    assert all(("trial" in r)!=("account" in r) for r in rows)
    b=[r for r in rows if "account" in r]
    assert len(b)==len(PILOTS)+1
    assert sum(Decimal(str(r["internal_credit"])) for r in b)==total
    assert all(read(k+"/receipt")["logout"] for k in (*PILOTS,"retouch","pilot2","review3"))
    pending=read("retouch/receipt")
    assert pending["final_state"]=="TERMINATED" and pending["internal_credit_delta_usd"]==pending["open_usage_usd"]==0
    sessions={}
    for k in PILOTS:
        d=read(k+"/receipt")
        assert d["signed"] and d["production"] and d["decision"]==202 and d["launches"]==1 and d["final_state"]=="TERMINATED"
        assert d["unexpected"]==([[400,"inspect"]] if k=="pilot4" else [])
        assert d["rate"]==RATES["RTX "+d["gpu"]]
        for f in d["files"]:
            p=w/k/f["name"]
            assert p.parent==w/k and p.stat().st_size==f["bytes"] and sha(p)==f["sha256"]
        sessions[k]=d
    assert sessions["pilot4"]["recovered"] and sessions["film281"]["first_frame_verified"]
    assert read("film281/decode")["distinct_y_planes"]==49
    assert (w/"pilot3/Reopened.png").is_file() and (w/"pilot1/Lucerne-verified.png").is_file()
    assert sha(w/"pilot2b/Evening.csproject")==sha(w/"pilot3/Evening.csproject")
    assert sha(w/"pilot4/Lucerne.csproject")==sha(w/"pilot1/Lucerne.csproject")
    assert sha(w/"pilot2b/Perfume.csproject")==sha(w/"pilot4/Other-qa.csproject")
    assert sha(w/"film281/frame-48.png")==sha(w/"pilot1/frame-48.png")
    assert sha(w/"pilot4/Caribbean-native.png")==sessions["film281"]["reference_sha256"]
    assert sessions["pilot1"]["files"] and (w/"pilot1/Preserve-8k.png").is_file()
    assert (w/"pilot1s/Portrait-studio-8k.png").is_file() and (w/"retouch3/Coastal.csproject").is_file()
    assert all(read("grained"+str(i))["activated"] for i in range(1,5))
    assert "OK" in (w/"suite4.log").read_text().splitlines()[-1]
    summary=dict(qa_credit_usd=str(total.quantize(Decimal("0.00000001"))),
                 remaining_usd=str(ALLOWANCE-total),opening_usd=str(ALLOWANCE),
                 qa_ready_seconds=sum(r["billable_seconds"] for r in b),engineering_job_seconds=round(elapsed,3),
                 engineering_ready_seconds=sum(r["billable_seconds"] for r in rows if "trial" in r),
                 engineering_equivalent=round(sum(r["equivalent"] for r in rows if "trial" in r),8),
                 engineering_outcomes=states,usage=rows)
    (w/"operations.json").write_text(json.dumps(summary,indent=2)+"\n")
    receipt=dict(revision=read("stage1-deploy")["release"].split("-")[-1],billing_closed=True,isolation_verified=True,
                 qualified=read("stage1-deploy")["qualified"],operations=sha(w/"operations.json"),
                 authenticated={k:sha(w/k/"receipt.json") for k in PILOTS},
                 agents={str(i):sha(w/("grained"+str(i)+".json")) for i in range(1,5)})
    (w/"acceptance.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print({k:v for k,v in summary.items() if k!="usage"})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    if not __debug__:
        p.error("Enable assertions")
    reconcile(p.parse_args().folder.resolve())
