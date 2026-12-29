"""Publish only aggregate fleet comparisons and reconciled trial metrics, never identities."""
import argparse
from decimal import Decimal
import json
from pathlib import Path


def fleet(folder):
    def boards(key):
        return json.loads((folder/f"health-{key}.json").read_bytes())["boards"]
    before, during, concurrent, end = [boards(k) for k in ("before","claimed","5080","end")]
    assert len(before)==20 and set(before)==set(during)==set(concurrent)==set(end)
    result = {}
    for group, snapshot, previous, claims in (("before",before,before,[0,0,0,0]),
          ("essential_and_pro",during,before,[1,4,0,0]),("two_rentals_same_host",concurrent,during,[0,0,6,0]),
          ("restored",end,before,[0,0,0,0])):
        assert not any(b["orphan"] for b in snapshot.values())
        rows = result[group] = {}
        for i, count in enumerate(claims,1):
            host = f"rig{i}"
            keys = [k for k,b in before.items() if b["host"]==host]
            assert all(snapshot[k]["host"]==host and snapshot[k]["gpu"]==before[k]["gpu"] for k in keys)
            assert sum(snapshot[k]["claimed"] for k in keys)==count
            assert all(bool(snapshot[k]["miner"])!=snapshot[k]["claimed"] for k in keys)
            unaffected = [k for k in keys if previous[k]["miner"] and snapshot[k]["miner"]]
            unchanged = sum(snapshot[k]["miner"]==previous[k]["miner"] for k in unaffected)
            if group!="restored":
                assert unchanged == len(unaffected)
            rows[host]=dict(claims=count,miners=len(keys)-count,unchanged_miner_ids=unchanged,
                            eligible=sum(snapshot[k]["eligible"] for k in keys),
                            peak_snapshot_c=max(int(snapshot[k]["temperature"]) for k in keys),
                            power_limits_w=sorted(float(snapshot[k]["limit"]) for k in keys),
                            thermal_states=sorted(snapshot[k]["thermal"] for k in keys),
                            pcie_widths=sorted(int(snapshot[k]["pcie"][1]) for k in keys),
                            reporting_hashrate=sum(bool(snapshot[k]["hashrate"]) for k in keys),
                            reporting_shares=sum(bool(snapshot[k]["shares"]) for k in keys))
    return result


def closed(ledger):
    """Account for every trial before sending charged rows to the billing checker."""
    assert [row["trial"] for row in ledger]==list(range(1, len(ledger)+1))
    failed = []
    paid = []
    for row in ledger:
        assert row["qa"] in {"a","b"} and row["open_intervals"]==0
        if row["status"]=="FAILED":
            assert not row["intervals"] and not row["ready_seconds"] and not row["ready_intervals"]
            assert row["internal_credit_usd"]==0
            failed.append(dict(trial=row["trial"],gpu=row["model"],count=row["gpu_count"],
                               status=row["status"],ready_seconds=0,actual_internal_usd=0))
        else:
            assert row["status"]=="TERMINATED" and row["ready_intervals"]==1 and row["ready_seconds"]>0
            assert row["internal_credit_usd"]>0 and row["intervals"]
            assert all(i["stop"] and i["billed"] for i in row["intervals"])
            paid.append(row)
    return paid, failed


def trials(folder):
    ledger=json.loads((folder/"ledger-end.json").read_bytes())
    ledger, failed = closed(ledger)
    summary=json.loads((folder/"reconciled.json").read_bytes())
    jobs = []
    order = ("tide","snow","glass","arc","ember","parallel")
    assert len(ledger)==len(order)
    for name,row in zip(order,ledger):
        data=json.loads((folder/(name+".json")).read_bytes())
        assert row["gpu_count"]==data["count"] and row["status"]==data["final_state"]=="TERMINATED"
        assert not row["open_intervals"] and row["ready_intervals"]==1
        assert data["actual_internal_usd"]==row["internal_credit_usd"]
        assert row["model"]=={"RTX 4080 SUPER":"RTX 4080 Series","RTX 5080":"NVIDIA GeForce RTX 5080","RTX 4090":"NVIDIA GeForce RTX 4090"}[data["gpu"]]
        assert data.get("reconciled_trial") in (None,row["trial"])
        assert row["qa"]==("a" if data["count"]==1 else "b")
        assert abs(row["ready_seconds"]*data["hourly_usd"]/3600-row["internal_credit_usd"]) < 1e-8
        assert data["seconds"] < row["ready_seconds"]
        jobs.append(dict(data,trial=row["trial"],ready_seconds=row["ready_seconds"]))
    actual=sum(Decimal(str(t["actual_internal_usd"])) for t in jobs)
    assert actual==sum(Decimal(str(d["internal_credit_used_usd"])) for d in summary)
    remaining=sum(Decimal(str(d["remaining_usd"])) for d in summary)
    assert actual < 5 and actual+remaining==Decimal("13.71647178")
    assert not any(d["open_usage_usd"] or d["billable_reservations"] for d in summary)
    return dict(trials=jobs,failed_before_ready=failed,internal_credit_used_usd=float(actual),remaining_internal_credit_usd=float(remaining),
                initial_round_allowance_remaining_usd=float(5-actual),open_usage_usd=0,billable_reservations=0)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    if not __debug__:
        parser.error("Verification needs assertions")
    parser.add_argument("--closed-billing-rows",action="store_true")
    args=parser.parse_args()
    root=args.folder
    if args.closed_billing_rows:
        rows, _ = closed(json.loads((root/"ledger-end.json").read_bytes()))
        print(json.dumps(rows,indent=2))
    else:
        print(json.dumps(dict(**trials(root),fleet=fleet(root)),indent=2))
