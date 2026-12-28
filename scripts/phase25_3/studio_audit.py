"""Read-only customer package verification. No browser sessions, access tokens or account IDs in output."""

import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from commercial.config import load_config
from commercial.service import CommercialService, Database, InfraClient
from scripts.phase25_1.release_browser import CONFIG, commercial
from scripts.phase25_1.activate_editor import CAMPAIGN
from coresome import creator_capabilities as caps

RATES = {
    ("Essential", "RTX 4080 SUPER", 1): 0.20,
    ("Essential", "RTX 5080", 1): 0.27,
    ("Essential", "RTX 4090", 1): 0.35,
    ("Pro", "RTX 5080", 5): 1.35,
    ("Pro", "RTX 4090", 4): 1.40,
}


def approved_owner(expected):
    if not re.fullmatch("[a-f0-9]{64}", expected):
        raise ValueError("Provide the approved account fingerprint on stdin")
    rows = json.loads(
        commercial.psql("""
      SELECT json_agg(json_build_array(id,email)) FROM users
      WHERE role='admin' AND email_verified=1 AND status='APPROVED'
    """)
    )
    matches = [
        uid
        for uid, email in rows
        if hashlib.sha256(email.lower().encode()).hexdigest() == expected
    ]
    if len(matches) != 1:
        raise RuntimeError("The exact approved owner account could not be verified")
    return matches[0]


def owner_settings(raw, uid, cohort):
    settings = json.loads(raw)
    policy = settings["creator_editor"]
    profiles = {(p["host"], p["model"], p["gpu_count"]) for p in policy["profiles"]}
    if (
        len(cohort) != 2
        or uid in cohort
        or len(set(cohort)) != 2
        or sorted(policy["allow_account_ids"]) != sorted(cohort)
        or set(policy) != {"allow_account_ids", "release", "bundle", "profiles"}
        or policy["release"] != caps.EDITOR_RELEASE
        or policy["bundle"] != caps.EDITOR_RELEASE
        or len(policy["profiles"]) != 5
        or profiles != {(s.host, s.model_id, s.count) for s in caps.AUDIO_IMAGES}
    ):
        raise RuntimeError("Review Studio baseline before changing membership")
    policy["allow_account_ids"].append(uid)
    return (json.dumps(settings, indent=2) + "\n").encode()


class ReadOnlyCatalog(CommercialService):
    """Use the production catalog reader without starting workers or running migrations."""

    def __init__(self, config):
        self.config = config
        self.database = Database(config["database"], config["migrations_dir"])
        if self.database.backend != "postgresql":
            raise RuntimeError("Use the deployed commercial PostgreSQL configuration")
        self.infra = InfraClient(config["infra"])

    def _connection(self):
        connection = super()._connection()
        connection.execute("BEGIN READ ONLY")
        return connection


def inspect_catalog(config, uid, *, compare=False):
    catalog = ReadOnlyCatalog(config)
    overview = catalog._overview()
    offers = catalog._build_offers(overview)
    result = []
    for identity in (uid, None):
        models = catalog._public_models(
            overview, offers, studio_user=identity, studio_only=True
        )
        seen = {}
        for model in models["models"]:
            for item in model["configurations"]:
                bundle = item["creative_workspace"]
                key = (
                    bundle["tier"],
                    item["gpu_model"].removeprefix("NVIDIA GeForce "),
                    item["gpu_count"],
                )
                if (
                    key in seen
                    or RATES.get(key) != item["hourly_usd"]
                    or bool(bundle.get("editor")) != bool(identity)
                    or item["available"]
                    != bool(identity and bundle["hardware_available"])
                    or not (bundle["effects"] and bundle["music"])
                    or len(bundle["models"]) != (3 if key[0] == "Pro" else 1)
                ):
                    raise RuntimeError(
                        "Review package contract, access or signed price"
                    )
                seen[key] = item["hourly_usd"]
                if identity:
                    result.append(
                        dict(
                            tier=key[0],
                            gpu=key[1],
                            count=key[2],
                            rate=item["hourly_usd"],
                            models=[r["name"] for r in bundle["models"]],
                            available=item["available"],
                            editor=bundle["editor"],
                            music=bundle["music"],
                            effects=bundle["effects"],
                            runtime=item["runtime_version"],
                        )
                    )
        if seen != RATES:
            raise RuntimeError("Incomplete hardware matrix " + str(sorted(seen)))
        if identity and compare:
            return models
    return result


if __name__ == "__main__":
    uid = approved_owner(sys.stdin.readline().strip())
    config = load_config(CONFIG)
    before = uid in config["creator_editor"]["allow_account_ids"]
    if not before:
        candidate = owner_settings(
            CONFIG.read_bytes(), uid, json.loads(commercial.psql(CAMPAIGN))
        )
        config["creator_editor"] = json.loads(candidate)["creator_editor"]
    report = inspect_catalog(config, uid, compare="--comparison" in sys.argv)
    if "--comparison" in sys.argv:
        print(json.dumps(report))
    else:
        print(
            json.dumps(
                dict(
                    owner_in_production_gate=before,
                    verified_approved_admin=True,
                    browser_session=False,
                    packages=report,
                ),
                indent=2,
            )
        )
