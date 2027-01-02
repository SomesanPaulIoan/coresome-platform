"""Reconcile private QA evidence against the commercial ledger and produce a non-identifying gate receipt."""

import argparse
import json
import re
import shlex
import subprocess
from decimal import Decimal
from pathlib import Path

from scripts.creative_release.archives import compare
from scripts.creative_release.catalog import PRO
from scripts.phase28_1.cache import CONTROL, KEY, ssh_base

LEDGER = """
import sys,json,psycopg,subprocess
subprocess.run(["systemctl","is-active","--quiet","coresome-commercial.service"],check=True)
subprocess.run(["systemctl","is-active","--quiet","coresome-gateway.service"],check=True)
from pathlib import Path
from psycopg.rows import dict_row
names=json.load(sys.stdin)
assert len(names)==3 and len(set(names))==3
with psycopg.connect(Path('/etc/coresome-commercial/postgres.dsn').read_text().strip(),row_factory=dict_row) as db:
    db.execute('SET TRANSACTION READ ONLY')
    records=db.execute('''
      SELECT d.name, d.status, d.funding_mode, d.gpu_count, d.host_id, d.model, d.storage_gb, d.model_id,
      d.qualification_json::jsonb->>'image_pro_configuration' AS placement,
      u.display_name='Coresome QA 243 A' AS owner_a, count(*) AS intervals,
      bool_and(s.billed=1 AND s.stopped_at IS NOT NULL AND s.charge_kind='COMPUTE_RUNNING') AS settled,
      sum(s.billable_seconds) AS seconds, sum(s.cost_usd) AS cost,
      sum((SELECT -sum(l.amount_units) FROM real_credit_ledger l WHERE l.user_id=d.user_id
         AND l.reference_type='usage_snapshot' AND l.reference_id=s.usage_interval_id)) AS debited
      FROM deployments d JOIN users u ON d.user_id=u.id JOIN usage_snapshots s ON s.deployment_id=d.id
      WHERE d.name=ANY(%s) AND u.role='customer' AND u.status='APPROVED' AND u.email_verified=1
        AND ((u.display_name='Coresome QA 243 A' AND u.email LIKE '%%+coresome-qa243-a-%%')
          OR (u.display_name='Coresome QA 243 B' AND u.email LIKE '%%+coresome-qa243-b-%%'))
      GROUP BY d.id,u.display_name
    ''',(names,)).fetchall()
    assert len(records)==3
    print(json.dumps(records,default=str))
"""


def read(path):
    assert not path.is_symlink() and path.is_file()
    return json.loads(path.read_bytes())


def ledger(names):
    assert all(re.fullmatch(r"imagepro-[0-9a-f]{8}-[0-9a-f]{3}", n) for n in names)
    out = subprocess.run(
        ssh_base(KEY, "root", CONTROL) + [shlex.join(["python3", "-B", "-c", LEDGER])],
        input=json.dumps(names).encode(),
        capture_output=True,
        check=False,
        timeout=60,
    )
    if out.returncode:
        raise RuntimeError("Review billing evidence on the operator host")
    return {r.pop("name"): r for r in json.loads(out.stdout)}


def accept(source, expired, create, pair):
    expiry = read(expired / "expired/receipt.json")
    assert (
        expiry["completed"]
        and expiry["logout"]
        and expiry["expiredRejected"]
        and not expiry["launches"]
        and expiry["creditDebit"] == 0
    )
    receipts = {
        mode: read(folder / mode / "receipt.json")
        for mode, folder in (("create", create), ("isolate", pair), ("restore", pair))
    }
    runs = read(create / "hardware.json"), read(pair / "hardware.json")
    assert all(r["no_orphans"] and r["monitor_errors"] == 0 for r in runs)
    measurements = {k: v for r in runs for k, v in r["measurements"].items()}
    assert measurements["restore"]["board"] != measurements["create"]["board"]
    rows = ledger([r["label"] for r in receipts.values()])
    assert len(rows) == 3
    for mode, receipt in receipts.items():
        check = measurements[mode]
        row = rows[receipt["label"]]
        assert (
            receipt["authenticated"]
            and receipt["completed"]
            and receipt["logout"]
            and not receipt.get("reconcileRequired")
        )
        assert (
            receipt["profile"] == PRO
            and receipt["finalState"] == "TERMINATED"
            and receipt["launches"] == 1
            and receipt["openUsage"] == 0
        )
        assert (
            row["owner_a"] == (mode != "isolate")
            and row["placement"] == PRO
            and row["host_id"] == "rig2"
        )
        assert (
            row["status"] == "TERMINATED"
            and row["funding_mode"] == "REAL"
            and row["settled"]
            and row["intervals"] == 1
        )
        assert (
            row["gpu_count"] == 1
            and row["model"] == "NVIDIA GeForce RTX 4090"
            and row["storage_gb"] == 20
        )
        assert (
            check["storage_released"]
            and check["mining_restored"]
            and check["hashrate_hs"] > 0
            and check["accepted_shares"] > 0
        )
        assert abs(float(row["seconds"]) - check["ready_seconds"]) < 0.001
        debited = Decimal(row["debited"]) / 10**8
        cost = Decimal(str(row["cost"]))
        assert abs(cost - debited) <= Decimal("0.00000001") and abs(
            debited - Decimal(str(receipt["creditDebit"]))
        ) <= Decimal("0.000001")
        assert abs(
            cost - Decimal(str(row["seconds"])) * Decimal(".35") / 3600
        ) <= Decimal(".000001")
        check.update(
            credit_debit_usd=str(debited),
            provision_seconds=receipt["provisionSeconds"],
            operations=receipt["operations"],
        )
    assert (
        receipts["create"]["crossAccountStatus"] == 404
        and receipts["isolate"]["archiveDenied"]
    )
    assert receipts["restore"]["stopped"] and receipts["restore"][
        "workspaceAfterStop"
    ] in (401, 403, 404, 410)
    ops = receipts["create"]["operations"]
    assert sum(o["model"] == "flux2-klein-4b" and o["steps"] == 4 for o in ops) == 4
    q = [
        (o["operation"], o["views"])
        for o in ops
        if o["model"] == "qwen-image-edit-2511-fp8mixed" and o["steps"] == 40
    ]
    assert (
        q == [("generate", 1)] * 7 + [("generate", 2), ("edit", 1)]
        and receipts["restore"]["operations"][-1]["views"] == 1
    )
    proof = compare(create / "create/Campaign.zip", pair / "restore/Project.zip")
    return dict(
        source=source,
        placement=PRO,
        accounts=2,
        leases=len(rows),
        distinct_boards=len({r["board"] for r in measurements.values()}),
        authenticated=True,
        billing_closed=True,
        isolation_verified=True,
        mining_restored=True,
        qwen_multiple=True,
        klein_generation=True,
        no_orphans=True,
        expiry_verified=True,
        expiry_test="Expired quote rejected without a reservation or debit",
        service_healthy=True,
        measurements=measurements,
        **proof,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    for arg in ("expired", "create", "pair"):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    if not __debug__ or not re.fullmatch("[a-f0-9]{40}", args.source):
        p.error("Use a committed source with assertions")
    print(
        json.dumps(accept(args.source, args.expired, args.create, args.pair), indent=2)
    )
