"""Install a temporary QA cohort, promote its verified release or restore the exact previous Image policy."""

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from coresome.creator_capabilities import IMAGE_RELEASE, _image_pins
from scripts.creative_release.catalog import GPU, PRO, ROOT, transaction
from scripts.phase22 import deploy_creator_gateway as workspace_guard
from scripts.phase28_1.release import (
    CONFIG,
    EDGE,
    FEATURES,
    ROWS,
    activate,
    check_pages,
    commercial,
    digest,
    healthy,
    idle,
    protected,
    qa_policy,
    replace_config,
    restart,
    site,
)
from scripts.phase28_5.release import GATEWAY_CONFIG, check_live, pages, verify

BASE = json.loads((ROOT / "docs/evidence/phase28-5/deployment.json").read_bytes())
BACK = ("commercial/service.py", "coresome/creator_capabilities.py")
FRONT = (
    "gateway/server.py",
    "gateway/static/image-studio.js",
    "gateway/static/image-studio.css",
    "gateway/static/coresome-assets.js",
)
EXTRA = ["creative", "qwen-edit", "creative-base"]
DIST = Path("web/dist")


def policy(original, qa=None, expiry=None):
    assert (
        original["release"] == IMAGE_RELEASE
        and original["qualified"] == ROWS
        and original["features"] == FEATURES
    )
    assert original["signed_projects"] is True and not set(original).intersection(
        (
            "audience",
            "pro_audience",
            "pro_account_ids",
            "previous",
            "temporary",
            "expires",
        )
    )
    updated = deepcopy(original)
    updated["features"] = FEATURES + EXTRA
    updated["qualified"]["rig2/" + GPU] = FEATURES + EXTRA
    if qa is not None:
        assert len(set(qa)) == 2 and not set(
            original["allow_account_ids"]
        ).intersection(qa)
        assert type(expiry) is int
        updated["allow_account_ids"] += qa
        updated.update(pro_account_ids=qa, temporary=qa, expires=expiry)
    else:
        updated.update(audience="approved", pro_audience="approved")
    return updated


def ready():
    import psycopg

    with psycopg.connect(Path("/etc/coresome/postgres.dsn").read_text().strip()) as db:
        db.execute("SET TRANSACTION READ ONLY")
        host = db.execute(
            "SELECT agent_version,model_cache_json FROM hosts WHERE host_id='rig2' AND status='ONLINE' AND operator_state='NORMAL'"
        ).fetchone()
        if not host or host[0] != "0.4.76-image-pro-rig2":
            return False
        state = json.loads(host[1]) if isinstance(host[1], str) else host[1]
        pins = {
            e["cache_id"]: e["revision"]
            for e in state["entries"]
            if e["state"] == "ready" and e["verified_files"] > 0 and e["pinned"]
        }
        # A normal heartbeat only checks structure. Require the separate full
        # hash verification made on the physical host for this release.
        expected = _image_pins(FEATURES + EXTRA)
        receipt = ROOT / "cache-verification.json"
        if not receipt.is_file() or receipt.is_symlink():
            return False
        doc = json.loads(receipt.read_bytes())
        return (
            expected.items() <= pins.items()
            and doc["verified"] == expected
            and doc["source"] == (ROOT / "revision").read_text().strip()
            and doc["agent"] == host[0]
        )


def acceptance(revision, sha):
    path = ROOT / "acceptance.json"
    assert (
        re.fullmatch("[a-f0-9]{64}", sha or "")
        and not path.is_symlink()
        and digest(path) == sha
    )
    d = json.loads(path.read_bytes())
    assert d["source"] == revision and d["placement"] == PRO
    assert d["accounts"] == 2 and d["leases"] >= 3 and d["distinct_boards"] >= 2
    assert all(
        d[k] is True
        for k in (
            "authenticated",
            "billing_closed",
            "isolation_verified",
            "archive_verified",
            "restored_exact",
            "mining_restored",
            "qwen_multiple",
            "klein_generation",
            "no_orphans",
            "expiry_verified",
            "service_healthy",
        )
    )


def review_placement(placement, rows, customers):
    """Recognize the independent, operator-owned parity job. No other claim is allowed."""
    assert customers == 0
    assert placement["active_instances"] == 1 and placement["gpu_claims"] == 2
    (row,) = rows
    host, state, count, name, owned, gpu_claims, model = row
    assert (host, state, count, owned, gpu_claims) == ("rig3", "READY", 2, True, 2)
    assert re.fullmatch(r"video30parity-rig3-[0-9a-f]{12}", name)
    assert model == "comfyui-video-wan22-ti2v-5b"
    return placement["claims_sha256"]


def independent_qualification():
    import psycopg

    workspace_guard.require_idle_gateway()
    placement = workspace_guard.stable_workload_placement()
    with psycopg.connect(Path("/etc/coresome/postgres.dsn").read_text().strip()) as db:
        db.execute("SET TRANSACTION READ ONLY")
        rows = db.execute("""
        SELECT host_id,status,gpu_count,name,owner='customer:'||name,
            (SELECT count(*) FROM gpu_claims g WHERE g.instance_id=i.id),model_id
        FROM instances i WHERE status NOT IN ('FAILED','TERMINATED')
        """).fetchall()
    customers = int(
        commercial.psql(
            "SELECT count(*) FROM deployments WHERE status NOT IN ('FAILED','TERMINATED');"
        )
    )
    proof = review_placement(placement, rows, customers)
    assert placement == workspace_guard.stable_workload_placement()
    return proof


def release_window(action, claim_digest):
    if claim_digest is None:
        idle()
        return
    assert action == "promote" and re.fullmatch(r"[a-f0-9]{64}", claim_digest)
    assert independent_qualification() == claim_digest


def run(action, revision, reviewed=None, claim_digest=None):
    assert (ROOT / "revision").read_text().strip() == revision
    name = "imagepro-" + revision[:12]
    current = site.docs.CURRENT
    edge = EDGE.GATEWAY / "current"
    baseline = current.parent / "releases" / BASE["release"]
    old_edge = edge.parent / "releases" / BASE["gateway"]
    candidate, workspace = baseline.parent / name, old_edge.parent / name
    check = action == "check"
    initial = action in ("deploy", "check")
    rollback = action == "rollback"
    before, previous = (baseline, old_edge) if initial else (candidate, workspace)
    target, gateway = (baseline, old_edge) if rollback else (candidate, workspace)
    old = CONFIG.read_bytes()
    settings = json.loads(old)
    edge_settings = GATEWAY_CONFIG.read_bytes()
    assert (
        settings["creator_portability"]["enabled"]
        and json.loads(edge_settings)["creator_portability"]["enabled"]
    )
    snapshot = CONFIG.with_name("config.before-" + name)
    assert not snapshot.is_symlink()
    original = (
        settings["image_studio"]
        if initial
        else json.loads(snapshot.read_bytes())["image_studio"]
    )
    qa = qa_policy()["allow_account_ids"]
    if initial:
        proposed = policy(original, qa, int(time.time()) + 10800)
    else:
        actual = settings["image_studio"]
        if actual != policy(original):
            assert actual == policy(original, qa, actual["expires"])
        else:
            assert rollback
        if not rollback:
            acceptance(revision, reviewed)
        proposed = original if rollback else policy(original)
    settings["image_studio"] = proposed
    new = (json.dumps(settings, indent=2) + "\n").encode()
    if rollback and settings == json.loads(snapshot.read_bytes()):
        new = snapshot.read_bytes()
    changed = {**BASE["sha256"], **{k: digest(ROOT / k) for k in BACK + FRONT}}
    assert {k for k in changed if BASE["sha256"].get(k) != changed[k]} == set(
        BACK + FRONT
    )
    verify(baseline, old_edge, BASE["sha256"])
    if not initial:
        verify(candidate, workspace, changed)
    assert current.resolve() == before and edge.resolve() == previous
    old_assets = pages(baseline / DIST)
    new_assets = pages(ROOT / DIST)
    assert (
        old_assets == BASE["assets"]
        and old_assets["index.html"] != new_assets["index.html"]
    )
    assert all(
        old_assets[k] == new_assets[k]
        for k in old_assets.keys() & new_assets.keys()
        if k != "index.html"
    )
    check_live(before / DIST, old_assets if initial else new_assets)
    check_pages()
    hardware = ready()
    report = {
        "action": action,
        "source": revision,
        "previous": before.name,
        "previous_gateway": previous.name,
        "placement": PRO,
        "hardware": hardware,
        "services": len(healthy()),
        "sha256": BASE["sha256"] if rollback else changed,
        "assets": old_assets if rollback else new_assets,
    }
    assert report["services"] == 9
    if check:
        return dict(report, work=site.docs.active_work())
    assert hardware or rollback
    report["backup"] = site.verify_backup()
    if claim_digest is not None:
        # Only the already installed audience policy can change in this window.
        # Keep every scheduler placement, financial snapshot and gateway byte fixed.
        assert (
            action == "promote"
            and before == target == candidate
            and previous == gateway == workspace
        )
        assert digest(ROOT / "acceptance.json") == reviewed
        report["preserved_independent_qualification"] = True
    release_window(action, claim_digest)
    prior = protected()
    assert len(prior[0][0]) >= 4
    if initial:
        commercial.psql(transaction(True, dry=True))
        if not snapshot.exists():
            os.link(CONFIG, snapshot)
        assert snapshot.read_bytes() == old
        if not candidate.exists():
            installed = commercial.install_release(
                ROOT, name, activate=False, retain_assets=True, backend_overlay=BACK
            )
            assert (
                Path(installed["previous"]) == before
                and Path(installed["release"]) == candidate
            )
        if not workspace.exists():
            EDGE.GATEWAY_FILES = FRONT
            assert EDGE.install_gateway(ROOT, name) == (previous, workspace)
        subprocess.run(
            [
                sys.executable,
                "-IB",
                "-c",
                "import sys; sys.path.insert(0,sys.argv[1]); from commercial.service import CommercialService; from coresome.creator_capabilities import IMAGE_PRO_CONFIGURATION",
                str(candidate),
            ],
            check=True,
        )
    verify(target, gateway, report["sha256"])
    assert pages(target / DIST) == report["assets"]

    def unchanged(web, gw, config):
        assert current.resolve() == web and edge.resolve() == gw
        assert (
            CONFIG.read_bytes() == config
            and GATEWAY_CONFIG.read_bytes() == edge_settings
            and protected() == prior
        )

    unchanged(before, previous, old)
    release_window(action, claim_digest)
    switched = configured = published = False
    try:
        # Withdraw the placement before returning to an older server.
        if rollback:
            commercial.psql(transaction(False))
            published = True
        if gateway != previous:
            switched = True
            activate(gateway)
        release_window(action, claim_digest)
        replace_config(old, new)
        configured = True
        restart(target)
        if initial:
            idle()
            commercial.psql(transaction(True))
            published = True
        count = commercial.psql(
            f"SELECT count(*) FROM model_configurations m JOIN model_runtime_qualifications q ON m.id=q.configuration_id WHERE m.id='{PRO}' AND m.active=1 AND q.active=1;"
        )
        assert int(count) == int(not rollback)
        check_pages()
        check_live(target / DIST, report["assets"])
        assert len(healthy()) == 9
        unchanged(target, gateway, new)
        if claim_digest is not None:
            release_window(action, claim_digest)
        return dict(
            report,
            release=target.name,
            gateway=gateway.name,
            protected_unchanged=True,
            public_bytes_match=True,
            policy="original"
            if rollback
            else "temporary QA"
            if initial
            else "approved",
            expires=proposed.get("expires"),
            utc=datetime.now(UTC).isoformat(),
        )
    except BaseException:
        try:
            if published and initial:
                commercial.psql(transaction(False))
            if configured:
                replace_config(new, old)
                restart(before)
        finally:
            if switched:
                activate(previous)
            if published and rollback:
                commercial.psql(transaction(True))
        unchanged(before, previous, old)
        raise


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("check", "deploy", "promote", "rollback"))
    p.add_argument("revision")
    p.add_argument("--reviewed-acceptance-sha256")
    p.add_argument("--preserve-independent-qualification-sha256")
    a = p.parse_args()
    if (
        not __debug__
        or os.geteuid()
        or ROOT.parent != Path("/root")
        or not re.fullmatch("[a-f0-9]{40}", a.revision)
    ):
        p.error(
            "Use a committed release and the release operator with assertions enabled"
        )
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(
            json.dumps(
                run(
                    a.action,
                    a.revision,
                    a.reviewed_acceptance_sha256,
                    a.preserve_independent_qualification_sha256,
                ),
                indent=2,
            )
        )
