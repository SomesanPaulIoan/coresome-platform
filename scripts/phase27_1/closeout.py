"""Reconcile each launch against usage, browser receipts and unmodified fleet snapshots."""

from decimal import Decimal
import json
from pathlib import Path
import sys

from scripts.phase27.reconcile import closed


def report(root):
    def read(name):
        return json.loads((root / (name + ".json")).read_bytes())

    ledger = read("ledger-final")
    paid, failures = closed(ledger)
    accounts = read("accounts-final")
    assert len(ledger) == len(list(root.glob("gpu-*/receipt.json")))
    assert len(accounts) == 2 and all(
        r["open_usage_usd"] == 0 and r["billable_reservations"] == 0 for r in accounts
    )
    launches = []
    attempts = list(root.glob("gpu-*/receipt.json"))
    # Match the charged amount and exact device contract, never folder timestamps alone.
    for row in paid:
        assert row["editor"] is None
        matched = []
        for path in attempts:
            r = json.loads(path.read_bytes())
            if r.get("reconcile_required"):
                confirmation = json.loads((path.parent / "closure.json").read_bytes())
                assert confirmation["source"] == "reauthenticated owner and closed usage ledger"
                if confirmation["ledger_trial"] != row["trial"]:
                    continue
                for key in ("final_state", "internal_credit_delta_usd", "open_usage_usd"):
                    r[key] = confirmation[key]
            sku = "RTX 4080 Series" if r["gpu"] == "RTX 4080 SUPER" else "NVIDIA GeForce " + r["gpu"]
            if (
                r.get("internal_credit_delta_usd") == row["internal_credit_usd"]
                and row["model"] == sku
                and row["gpu_count"] == r["count"]
            ):
                matched.append(r)
        assert len(matched) == 1
        data = matched[0]
        assert data["logout"] and data["signed"] and data["final_state"] == "TERMINATED"
        assert data["open_usage_usd"] == 0 and data["launches"] == 1
        assert data["model"] == row["model_id"]
        assert row["qa"] == (
            "a" if (data["gpu"], data["count"]) in (("RTX 4090", 1), ("RTX 4080 SUPER", 1)) else "b"
        )
        if data.get("probe", {}).get("state") == "verified":
            assert data["probe"]["gpu"] == data["gpu"] and data["probe"]["count"] == data["count"]
            assert data["probe"]["seconds"] < row["ready_seconds"]
        cost = Decimal(str(data["rate"])) * Decimal(str(row["ready_seconds"])) / 3600
        assert abs(cost - Decimal(str(row["internal_credit_usd"]))) < Decimal("0.00000002")
        launches.append(
            dict(
                trial=row["trial"],
                gpu=data["gpu"],
                count=data["count"],
                rate=data["rate"],
                seconds=row["ready_seconds"],
                debit=row["internal_credit_usd"],
                state=data["final_state"],
                step_failed=data.get("failed_stage"),
                validated_worker=data.get("probe", {}).get("state") == "verified",
                signed=True,
                log_out=True,
                separate_close_check=bool(data.get("reconcile_required")),
                open_intervals=0,
            )
        )
    total = sum(Decimal(str(r["debit"])) for r in launches)
    remaining = sum(Decimal(str(a["remaining_usd"])) for a in accounts)
    assert total + remaining == Decimal("13.11883722")
    assert total == sum(Decimal(str(a["internal_credit_used_usd"])) for a in accounts)
    assert total <= Decimal("4.40236544")
    snapshots = {}
    previous = None
    holds = set()
    released = set()
    first_samples = {}
    for name in (
        "before",
        "middle1",
        "after1",
        "claimed-two",
        "after2",
        "active-snow",
        "after3",
        "active-ember",
        "active-pair",
        "after-arc",
        "afternow",
        "active-tide",
        "active-singles",
        "after-tide",
        "afterfinal",
        "end",
        "second",
        "latest",
    ):
        snap = read(name)
        cards = snap["boards"]
        assert len(cards) == 20 and not any(g["orphan"] for g in cards.values())
        released.update(k for k, g in cards.items() if g["claimed"])
        for k, g in cards.items():
            if g["miner"]:
                first_samples.setdefault((k, g["miner"]), g["shares"])
        if previous is not None:
            assert set(cards) == set(previous)
            assert all(
                (g["host"], g["gpu"]) == (previous[k]["host"], previous[k]["gpu"]) for k, g in cards.items()
            )
        rows = {}
        for node in ("rig1", "rig2", "rig3", "rig4"):
            group = {k: b for k, b in cards.items() if b["host"] == node}
            retained = [k for k, g in group.items() if previous and previous[k]["miner"] and g["miner"]]
            unchanged = sum(previous[k]["miner"] == group[k]["miner"] for k in retained)
            for key, g in group.items():
                if g["miner"] or g["claimed"]:
                    assert g["claimed"] != bool(g["miner"])
                    continue
                # Preserve the failed return-to-mining check. Only a documented
                # governor isolation can be reported separately from an orphan.
                incident = read("inspection")
                assert g["thermal"] == "inspection" and not g["eligible"] and key in released
                assert incident["guard"] == "active" and incident["decision"]["blocked"]
                assert incident["alias"] == key[:12] and incident["decision"]["status"] == "inspection"
                holds.add(key)
            assert unchanged == len(retained)
            rows[node] = dict(
                installed=len(group),
                miners=sum(bool(x["miner"]) for x in group.values()),
                retained_miner_ids=unchanged,
                claims=sum(x["claimed"] for x in group.values()),
                eligible=sum(x["eligible"] for x in group.values()),
                peak_snapshot_c=max(int(x["temperature"]) for x in group.values()),
                positive_hashrate=sum(bool(x["miner"] and x["hashrate"]) for x in group.values()),
                positive_shares=sum(bool(x["miner"] and x["shares"]) for x in group.values()),
                thermal_states=sorted(x["thermal"] for x in group.values()),
                limits_w=sorted(float(x["limit"]) for x in group.values()),
            )
        snapshots[name] = dict(utc=snap["utc"], hosts=rows)
        previous = cards
    assert snapshots["active-snow"]["hosts"]["rig2"]["retained_miner_ids"] == 1
    assert all(not x["claimed"] for x in previous.values())
    assert holds == {k for k, g in previous.items() if not g["miner"]}
    start = read("afterfinal")["boards"]
    assert all(
        start[k]["miner"] == g["miner"] and g["hashrate"] for k, g in previous.items() if k not in holds
    )
    new_shares = {}
    for node in ("rig1", "rig2", "rig3", "rig4"):
        keys = [k for k in released - holds if previous[k]["host"] == node]
        new_shares[node] = dict(
            restored=len(keys),
            accepted_after_relaunch=sum(
                previous[k]["shares"] > first_samples[k, previous[k]["miner"]] for k in keys
            ),
            pending_inspection=sum(previous[k]["host"] == node for k in holds),
            accepted_since_first_closed_snapshot=sum(
                previous[k]["shares"] > start[k]["shares"] for k in keys
            ),
        )
    return dict(
        all_miners_restored=all(g["miner"] for g in previous.values()),
        current_session_with_new_shares=sum(
            g["shares"] > first_samples[k, g["miner"]] for k, g in previous.items() if g["miner"]
        ),
        inspections=[key[:12] for key in sorted(holds)],
        new_shares=new_shares,
        currency="USD internal QA credit",
        launches=launches,
        failed_before_ready=failures,
        spent=float(total),
        previous=0.59763456,
        opening_credit=13.11883722,
        closing_credit=float(remaining),
        remaining_under_round_cap=float(Decimal("4.40236544") - total),
        cap_usd=5,
        snapshots=snapshots,
        final_orphans=0,
        open_billing=0,
        kernel_events=read("xid-final"),
    )


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("Verification needs assertions.")
    result = report(Path(sys.argv[1]))
    print(json.dumps(result, indent=2))
    if not result["all_miners_restored"]:
        sys.exit("Incomplete fleet restoration. Leave the inspection hold in place.")
