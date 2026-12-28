"""Cross-check redacted customer evidence. This offline check never grants access."""
from decimal import Decimal
import json
from pathlib import Path

EVIDENCE = Path(__file__).resolve().parents[2] / "docs/evidence/phase24-3/paid"


def verify(root=EVIDENCE):
    def read(name):
        return json.loads((root / (name + ".json")).read_text())

    def require(ok, label):
        if not ok:
            raise ValueError(f"Incomplete or inconsistent acceptance evidence: {label}")

    meter, budget = read("meter"), read("paid-reconciliation")
    receipts, wallets = read("credits")["customers"], read("closing-wallets")
    require(len(receipts) == len(wallets) == len(meter["accounts"]) == 2, "two wallets")
    for letter in ("A", "B"):
        receipt, = [r for r in receipts if r["account"] == letter]
        wallet, = [r for r in wallets if r["l"].upper() == letter]
        account, = [r for r in meter["accounts"] if r["account"] == letter]
        require(receipt["verified_approved_unique"] and receipt["audit_matches"]
                and receipt["adjustment_events"] == receipt["exact_authorized_receipts"] == 1
                and receipt["balance_units"] == 1_000_000_000, "audited adjustment")
        require(account["ledger_chain_verified"] and account["payment_orders"] == 0
                and wallet["reservations"] == wallet["open"] == wallet["orders"] == 0
                and Decimal(str(wallet["balance"])) == Decimal(account["balance_usd"])
                and Decimal(account["balance_usd"]) + Decimal(account["test_debits_usd"]) == 10, "wallet")
        charges = sum(Decimal(r["metered_usd"]) for r in meter["deployments"] if r["account"] == letter)
        require(charges == Decimal(account["test_debits_usd"]), "usage by owner")
    for row in meter["deployments"]:
        require(not row["open_intervals"] and (row["status"] == "TERMINATED"
                or (row["status"] == "FAILED" and row["compute_seconds"] == 0)), "rental closed")
        expected = Decimal(str(row["hourly_usd"])) * Decimal(str(row["compute_seconds"])) / 3600
        require(abs(expected - Decimal(row["metered_usd"])) < Decimal("0.000001"), "signed rate")
    debits = sum(Decimal(row["test_debits_usd"]) for row in meter["accounts"])
    require(debits == Decimal(meter["test_debits_usd"]) == Decimal(budget["qa_credit_debits_usd"])
            and Decimal(budget["remaining_usd"]) == Decimal("19.953642") - debits >= 0, "test ceiling")

    profiles = {"7", "14", "32", "72"}
    api = read("inference")
    require({x["k"] for x in api if x["event"] == "stream" and x["status"] == 200 and
             x["complete"] and x["content"] and x["usage"]} == profiles, "managed streams")
    for test in ("cross_account_models", "cross_account_chat"):
        denials = [x for x in api if x["event"] == test]
        require({x["k"] for x in denials} == profiles and all(x["status"] == 401 for x in denials), test)
    keys = [x for x in read("key-audit") if x["keys"]]
    require({x["k"] for x in keys} == profiles and all(
        x["status"] == "TERMINATED" and x["keys"] == x["revoked"] == x["matching_sha256"]
        for x in keys), "key lifecycle")
    require(all(v["raw_secret_matches"] == 0 for v in read("log-check").values()), "log scan")
    studio = read("studio")
    for case in ("foreign", "damaged"):
        require(any(x["event"] == "archive_review" and x["mode"] == case and not x["review"]
                    and x["status"] == 400 for x in studio), "rejected archive " + case)
    require([x["existing"] for x in studio if x["event"] == "archive_import" and
             x["http"] == 200 and x["k"] == "bridge"] == [False, True], "duplicate import")
    require(read("content")["asset_digests_match"] == 8 and any(
        x["event"] == "verified_studio_restart" and x["conditioned_sequence"] for x in studio), "project recovery")
    for k in ("src", "bridge", "ti", "vid5", "vid6"):
        require(any(x["event"] == "voice_previews" and x["k"] == k and len(x["voices"]) == 5
                    and all(ms > 0 for _, ms in x["voices"]) for x in studio), "voices " + k)
    require({"deep", "named", "mistral"} <= {x["k"] for x in read("playground")
            if x["event"] == "chat_restored" and x["match"]}, "Playground restarts")
    training = read("training")
    for k in ("ada", "bw"):
        for name in ("adapter_config.json", "adapter_model.safetensors"):
            downloads = [x for x in training if x["event"] == "artifact" and x["k"] == k and x["name"] == name]
            require(len(downloads) >= 2 and len({x["sha256"] for x in downloads}) == 1
                    and all(x["other_http"] == 401 for x in downloads), "adapter recovery " + k)
    fleet = read("fleet")
    require(fleet["online_hosts"] == 4 and fleet["mining_gpus"] + fleet["gpu_claims"] == 20
            and not any(fleet[k] for k in ("test_gpu_claims", "orphan_claims", "open_test_usage_intervals"))
            and all(rig["mining_cards"] == rig["cards_with_accepted_share_in_current_miner"]
                    and rig["live_miner_placement_matches_scheduler"] and rig["storage_above_mandatory_reserve"]
                    and rig["new_xid_errors"] == 0 for rig in fleet["rigs"].values()), "fleet")
    return {"qa_debits_usd": str(debits), "remaining_usd": budget["remaining_usd"],
            "checked_deployments": len(meter["deployments"]), "managed_models": len(profiles)}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
