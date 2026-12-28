"""Promote or revert the Studio bundle for the existing verified Founding Beta cohort only."""
import argparse
import contextlib
import fcntl
import io
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_1.release_browser import (
    CONFIG, EDGE, caps, check_health, commercial, digest, idle, qa_policy,
    replace_config, restart, site, workspace,
)

EVIDENCE = ROOT / "docs/evidence/phase25-1"
GATEWAY_CONFIG = Path("/etc/coresome-gateway/config.json")
ROLLBACK = CONFIG.with_name("config.before-studio-beta-251")
GUIDE_INDEX = "e715c6c7a17e0858d96b51de72650b8f57169f21938c3e5f57dd706802ccd085"
GUIDE = "phase251-guide-" + GUIDE_INDEX[:12]
CAMPAIGN = """
    SELECT json_agg(DISTINCT u.id ORDER BY u.id)
      FROM users u JOIN promotional_credit_grants g ON u.id=g.user_id
     WHERE g.campaign_id='founding-beta-001' AND u.role='customer'
       AND u.status='APPROVED' AND u.email_verified=1;
"""


def restricted_policy(settings, gateway, verified, qa):
    # Only existing campaign recipients who already have both reviewed gates on both services.
    if (not isinstance(verified, list) or len(verified) != 2 or not all(isinstance(v, str) and v for v in verified)
            or len(set(verified)) != 2 or set(verified).intersection(qa["allow_account_ids"])):
        raise RuntimeError("Verify the existing Founding Beta identities separately.")
    for config in (settings, gateway):
        for name in ("inference_api", "creator_portability"):
            gate = config.get(name, {})
            accounts = gate.get("allow_account_ids")
            if (gate.get("enabled") is not True or not isinstance(accounts, list)
                    or sorted(accounts) != sorted(verified)):
                raise RuntimeError("The reviewed service cohorts differ.")
    profiles = qa["profiles"]
    expected = {(s.host, s.model_id, s.count) for s in (*caps.PRO_WORKSPACES, caps.ESSENTIAL_4090)}
    if len(profiles) != 3 or {(p["host"], p["model"], p["gpu_count"]) for p in profiles} != expected:
        raise RuntimeError("The tested Studio configurations changed.")
    return dict(release=caps.EDITOR_RELEASE, bundle=caps.EDITOR_RELEASE,
                profiles=profiles, allow_account_ids=sorted(verified))


def check_builds():
    web = site.docs.CURRENT.resolve(strict=True)
    gateway = (EDGE.GATEWAY/"current").resolve(strict=True)
    for release, key, filename in ((web, "web", "offer-release.json"), (gateway, "gateway", "waveform-release.json")):
        record = json.loads((EVIDENCE/filename).read_bytes())
        if key == "web" and release.name == GUIDE:
            record["web"] = GUIDE
            record["sha256"]["web/dist/index.html"] = GUIDE_INDEX
        if release.name != record[key] or any(digest(release/f) != v for f, v in record["sha256"].items()):
            raise RuntimeError("The approved client or admission code changed.")
    return dict(web=web.name, gateway=gateway.name)


def check_trials():
    proof = json.loads((EVIDENCE/"production-browser.json").read_bytes())
    accepted = [t for t in proof if t["recovered_identical"] and t["signed"] and t["launches"] == 1
              and t["final_state"] == "TERMINATED" and t["open_usage_usd"] == 0
              and t["editor"] == caps.EDITOR_RELEASE and t["ready_intervals"] == 2 and t["verified_1080p"]]
    if {t["count"] for t in accepted if t["validated_library"]} != {1, 4, 5}:
        raise RuntimeError("The signed browser and recovery checks are incomplete.")
    if not any(t["count"] == 4 and t["validated_library"] and 30 <= t["duration"] <= 60 for t in accepted):
        raise RuntimeError("Missing complete production film.")
    if not any(t["narration_with_captions"] and len(t["voices"]) == 5 and
               {"alternate-score.wav", "alternate-surf.wav"}.issubset(j["file"] for j in t["jobs"]) for t in accepted):
        raise RuntimeError("Verify narration and independent audio regeneration.")
    if not any(t["cancellation"] and t["media_drop_and_clip_edits"] and t["mixer_controls"] for t in accepted):
        raise RuntimeError("Verify post-cancellation workspace recovery and editing.")
    fleet = json.loads((EVIDENCE/"recovered.json").read_bytes())
    if any(fleet[k] for k in ("gpu_claims", "orphan_claims", "open_test_usage_intervals",
                               "test_storage_allocations_not_released", "overlapping_test_usage_intervals")):
        raise RuntimeError("Check fleet and billing recovery.")


def health():
    result = dict(services=check_health(), private_status=site.docs.fetch("https://coresome.eu/api/v1/workspace/models")[0])
    if result["private_status"] != 401 or any(site.docs.fetch(url)[0] != 200 for url in
            ("https://coresome.eu/apps/video", "https://zecelaexamene.ro/", "https://zecelainfo.ro/")):
        raise RuntimeError("Private catalog or public site status changed.")
    return result


def release(operation):
    current = CONFIG.read_bytes()
    settings = json.loads(current)
    other = GATEWAY_CONFIG.read_bytes()
    qa = qa_policy()
    previous = settings.get("creator_editor")
    builds = check_builds()
    if operation == "revert":
        if ROLLBACK.is_symlink() or not ROLLBACK.is_file():
            raise RuntimeError("Missing verified rollback settings.")
        desired = ROLLBACK.read_bytes()
        restored = json.loads(desired)
        if (restored.get("creator_editor") != qa or previous.get("bundle") != caps.EDITOR_RELEASE
                or {**settings, "creator_editor": qa} != restored):
            raise RuntimeError("The previous policy cannot safely replace the current one.")
    else:
        approved = restricted_policy(settings, json.loads(other), json.loads(commercial.psql(CAMPAIGN)), qa)
        if previous != (approved if operation in ("verify", "guide") else qa):
            raise RuntimeError("The current Studio cohort changed.")
        desired = (json.dumps({**settings, "creator_editor": approved}, indent=2)+"\n").encode()
    report = dict(**builds, operation=operation, **health(), profiles=qa["profiles"])
    if operation == "verify":
        return dict(**report, verified_approved_campaign_accounts=2, qa_removed_from_editor=True)
    if operation != "revert":
        check_trials()
        report["backup"] = site.verify_backup()
    if operation == "check":
        return report
    if operation == "guide":
        idle()
        if (builds["web"] == GUIDE or digest(ROOT/"web/dist/index.html") != GUIDE_INDEX
                or any(f.is_symlink() for f in (ROOT/"web/dist").rglob("*"))):
            raise RuntimeError("Verify the customer documentation build.")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            site.deploy(ROOT, GUIDE)
        try:
            report.update(check_builds())
            report.update(health())
            if CONFIG.read_bytes() != current or GATEWAY_CONFIG.read_bytes() != other:
                raise RuntimeError("The admission settings changed.")
        except BaseException:
            site.docs.restore_release(str(site.docs.APP_ROOT/"releases"/builds["web"]))
            raise
        return dict(**report, static=json.loads(out.getvalue()))
    idle()
    before = workspace.protected_state()
    if len(before[0]) < 4 or GATEWAY_CONFIG.read_bytes() != other:
        raise RuntimeError("Recheck protected workloads and gateway settings.")
    if operation == "activate":
        if ROLLBACK.is_symlink() or (ROLLBACK.exists() and ROLLBACK.read_bytes() != current):
            raise RuntimeError("Existing rollback settings changed.")
        if not ROLLBACK.exists():
            os.link(CONFIG, ROLLBACK)
    idle()
    if operation == "activate" and approved != restricted_policy(
            settings, json.loads(other), json.loads(commercial.psql(CAMPAIGN)), qa_policy()):
        raise RuntimeError("Approval changed before activation.")
    try:
        replace_config(current, desired)
        restart()
        report.update(health())
        if (CONFIG.read_bytes() != desired or GATEWAY_CONFIG.read_bytes() != other
                or workspace.protected_state() != before or check_builds() != builds):
            raise RuntimeError("Protected services, financial state or release settings changed.")
        return dict(**report, protected_state_preserved=True, verified_approved_campaign_accounts=(
            2 if operation == "activate" else 0), qa_removed_from_editor=operation == "activate")
    except BaseException:
        if CONFIG.read_bytes() == desired:
            replace_config(desired, current)
            restart()
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("check", "activate", "guide", "verify", "revert"))
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Use the existing release operator on the commercial host.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(release(args.operation), indent=2))
