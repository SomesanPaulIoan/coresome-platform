"""Reconcile each dedicated qualification interval. Never access or adjust customer balances."""
from decimal import Decimal
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.phase25_1.qualify import PROFILES, ControlBridge, request_ok


def reconcile(intervals,final=False):
    rows=[]
    total=Decimal(0)
    seconds=Decimal(0)
    for record in intervals:
        if not record["name"].startswith("qual-phase251-"):
            continue
        label,host,count,_=record["name"].removeprefix("qual-phase251-").rsplit("-",3)
        expected,model,devices,rate=PROFILES[label]
        elapsed=Decimal(str(record["billable_seconds"]))
        if (record["owner"]!="customer:phase2b2-qualification" or count!=f"{devices}g"
                or devices!=record["gpu_count"] or host!=expected or not elapsed.is_finite() or elapsed<0):
            raise ValueError("Unexpected qualification owner, hardware or usage.")
        closed=record["stopped_at"] is not None
        terminated=record["instance_status"]=="TERMINATED"
        if final and not (closed and terminated):
            raise RuntimeError("Reconcile open qualification work before finalizing.")
        cost=elapsed*Decimal(rate)/3600
        total+=cost
        seconds+=elapsed
        rows.append(dict(label=label,gpu=model,count=devices,rate_usd=float(rate),ready_seconds=float(elapsed),
                         closed=closed,terminated=terminated,equivalent_usd=float(round(cost,6))))
    if final and not rows:
        raise RuntimeError("Missing physical measurement history.")
    return dict(samples=rows,total_ready_seconds=float(seconds),equivalent_usd=float(round(total,6)),
                actual_customer_spending_usd=0,scope="Dedicated internal scheduler trials. Browser credit reconciled separately.")


if __name__=="__main__":
    bridge=ControlBridge(Path.home()/".ssh/pcg-hostinger-edge-ed25519","100.119.169.43")
    try:
        usage=request_ok(bridge,"GET","/api/v1/usage")[1]["intervals"]
        print(json.dumps(reconcile(usage,"--final" in sys.argv),indent=2))
    finally:
        bridge.close()
