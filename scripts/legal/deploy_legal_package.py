#!/usr/bin/env python3
"""Activate an approved Coresome legal package on the commercial service.

The deployment is additive and versioned. It verifies an encrypted backup,
installs an immutable commercial release, applies the contact-notice
migration, switches the configured legal version atomically, restarts only
coresome-commercial.service, and verifies all 30 public language versions plus
the preserved financial, workload and protected-service state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.phase14 import deploy_commercial_release as commercial  # noqa: E402
from scripts.security.deploy_public_admin_access import (  # noqa: E402
    caddy_identity,
    verify_backup,
    verify_public_routes,
)


CONFIG_PATH = commercial.CONFIG_PATH
SERVICE = commercial.SERVICE
PUBLIC_ORIGIN = "https://coresome.eu"
PACKAGE_VERSION = "commercial-2026-12-25"
PUBLICATION_DATE = "2026-12-25"
EFFECTIVE_DATE = "2026-12-25"
MANIFEST_PATH = ROOT / "docs" / "legal" / "manifest.json"


def write_config_atomic(config_path: Path, payload: dict[str, Any]) -> None:
    metadata = config_path.stat()
    temporary = config_path.with_name(f".{config_path.name}.{os.getpid()}")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.chmod(temporary, metadata.st_mode & 0o777)
    os.chown(temporary, metadata.st_uid, metadata.st_gid)
    os.replace(temporary, config_path)


def load_manifest() -> dict[str, Any]:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if (
        manifest.get("status") != "ACTIVE"
        or manifest.get("package_version") != PACKAGE_VERSION
        or manifest.get("publication_date") != PUBLICATION_DATE
        or manifest.get("effective_date") != EFFECTIVE_DATE
    ):
        raise RuntimeError("approved legal manifest metadata does not match deployment")
    documents = manifest.get("documents")
    if not isinstance(documents, list) or len(documents) != 15:
        raise RuntimeError("approved legal manifest must contain 15 document pairs")
    return manifest


def approved_body(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    end = text.find("\n---\n", 4) if text.startswith("---\n") else -1
    if end < 0:
        raise RuntimeError(f"approved legal document has invalid front matter: {path}")
    body = text[end + 5 :].lstrip("\n")
    if not body.strip():
        raise RuntimeError(f"approved legal document body is empty: {path}")
    return body


def expected_documents(manifest: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    package_root = MANIFEST_PATH.parent
    expected: dict[tuple[str, str], dict[str, Any]] = {}
    for item in manifest["documents"]:
        slug = str(item["slug"])
        for language in ("en", "ro"):
            relative = str(item[language])
            path = (package_root / relative).resolve()
            if not path.is_file():
                raise RuntimeError(f"approved legal source is missing: {relative}")
            body = approved_body(path)
            expected[(slug, language)] = {
                "slug": slug,
                "language": language,
                "version": PACKAGE_VERSION,
                "public_path": f"/legal/{language}/{slug}",
                "content_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
                "required_at_registration": bool(
                    item.get("required_at_registration")
                )
                if language == "en"
                else False,
                "required_at_checkout": bool(item.get("required_at_checkout")),
            }
    if len(expected) != 30:
        raise RuntimeError("approved package must contain 30 language versions")
    return expected


def updated_config(
    config: dict[str, Any],
    manifest: dict[str, Any],
) -> dict[str, Any]:
    updated = json.loads(json.dumps(config))
    updated["billing"]["terms_version"] = PACKAGE_VERSION
    updated["billing"]["privacy_version"] = PACKAGE_VERSION
    legal = dict(updated.get("legal_operations") or {})
    legal.update(
        {
            "package_version": PACKAGE_VERSION,
            "publication_date": PUBLICATION_DATE,
            "effective_date": EFFECTIVE_DATE,
            "manifest_path": "docs/legal/manifest.json",
            "active_language": "en",
            "reacceptance_required": True,
            "reacceptance_slugs": ["terms", "privacy"],
            "contract_notice_enabled": True,
            "immediate_performance_version": "service-credit-immediate-2026-12-25",
            "document_versions": {
                str(item["slug"]): PACKAGE_VERSION
                for item in manifest["documents"]
            },
        }
    )
    updated["legal_operations"] = legal
    return updated


def config_preserved(before: dict[str, Any], after: dict[str, Any]) -> bool:
    before_copy = json.loads(json.dumps(before))
    after_copy = json.loads(json.dumps(after))
    for value in (before_copy, after_copy):
        value.pop("legal_operations", None)
        value.get("billing", {}).pop("terms_version", None)
        value.get("billing", {}).pop("privacy_version", None)
    return before_copy == after_copy


def document_state() -> dict[str, Any]:
    raw = commercial.psql(
        """
        SELECT jsonb_build_object(
          'documents', COALESCE((
            SELECT jsonb_agg(
              jsonb_build_object(
                'id', id, 'slug', slug, 'version', version,
                'language', language, 'status', status,
                'public_path', public_path,
                'content_sha256', content_sha256,
                'required_at_registration', required_at_registration,
                'required_at_checkout', required_at_checkout
              ) ORDER BY id
            ) FROM legal_documents
          ), '[]'::jsonb),
          'acceptances', (SELECT count(*) FROM legal_acceptances),
          'withdrawals', (SELECT count(*) FROM consumer_withdrawal_requests),
          'consents', (SELECT count(*) FROM immediate_performance_consents)
        );
        """
    )
    return json.loads(raw)


def verify_documents(
    manifest: dict[str, Any],
    expected: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    public = fetch_json(PUBLIC_ORIGIN + "/api/v1/public/legal-documents")
    if public.get("package", {}).get("version") != PACKAGE_VERSION:
        raise RuntimeError("public legal catalogue does not expose the active package")
    public_documents = public.get("documents") or []
    if len(public_documents) != 30:
        raise RuntimeError(
            f"public legal catalogue must contain 30 active language versions, found {len(public_documents)}"
        )
    if len(public.get("registration_requirements") or []) != 2:
        raise RuntimeError("registration must require exactly Terms and Privacy")
    if len(public.get("checkout_requirements") or []) != 15:
        raise RuntimeError("checkout must record all 15 approved English policies")
    verified_api = 0
    verified_routes = 0
    for item in manifest["documents"]:
        slug = str(item["slug"])
        for language in ("en", "ro"):
            wanted = expected[(slug, language)]
            content = fetch_json(
                f"{PUBLIC_ORIGIN}/api/v1/public/legal-documents/{language}/{slug}"
            )
            body = str(content.get("body_markdown") or "")
            digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
            if (
                content.get("version") != PACKAGE_VERSION
                or content.get("public_path") != wanted["public_path"]
                or digest != wanted["content_sha256"]
            ):
                raise RuntimeError(
                    f"public legal content verification failed for {language}/{slug}"
                )
            verified_api += 1
            status, _body, content_type = fetch_status(
                PUBLIC_ORIGIN + wanted["public_path"]
            )
            if status != 200 or "text/html" not in content_type:
                raise RuntimeError(
                    f"public legal page failed for {wanted['public_path']} ({status})"
                )
            verified_routes += 1
    raw = commercial.psql(
        f"""
        SELECT jsonb_build_object(
          'active_package', (
            SELECT count(*) FROM legal_documents
            WHERE status='ACTIVE' AND version='{PACKAGE_VERSION}'
          ),
          'active_other', (
            SELECT count(*) FROM legal_documents
            WHERE status='ACTIVE' AND version<>'{PACKAGE_VERSION}'
          ),
          'retired_previous', (
            SELECT count(*) FROM legal_documents
            WHERE status='RETIRED' AND version<>'{PACKAGE_VERSION}'
          ),
          'notice_gaps', (
            SELECT count(*)
            FROM users u
            WHERE u.role='customer' AND u.email_verified=1
              AND u.status IN ('APPROVED','SUSPENDED')
              AND u.closed_at IS NULL
              AND NOT (
                lower(split_part(u.email, '@', 2)) IN ('test','invalid','example','localhost')
                OR lower(split_part(u.email, '@', 2)) LIKE '%.test'
                OR lower(split_part(u.email, '@', 2)) LIKE '%.invalid'
                OR lower(split_part(u.email, '@', 2)) LIKE '%.example'
                OR lower(split_part(u.email, '@', 2)) LIKE '%.localhost'
              )
              AND EXISTS (
                SELECT 1 FROM legal_documents d
                WHERE d.status='ACTIVE' AND d.language='en'
                  AND d.slug IN ('terms','privacy')
                  AND NOT EXISTS (
                    SELECT 1 FROM legal_acceptances a
                    WHERE a.user_id=u.id AND a.document_id=d.id
                  )
              )
              AND NOT EXISTS (
                SELECT 1 FROM transactional_email_outbox o
                WHERE o.user_id=u.id
                  AND o.deduplication_key =
                      'legal-reacceptance:' || u.id || ':{PACKAGE_VERSION}'
              )
          )
        );
        """
    )
    database = json.loads(raw)
    if (
        database.get("active_package") != 30
        or database.get("active_other") != 0
        or database.get("notice_gaps") != 0
    ):
        raise RuntimeError(f"legal database activation invariants failed: {database}")
    return {
        "api_documents_verified": verified_api,
        "public_routes_verified": verified_routes,
        **database,
    }


def fetch_status(url: str) -> tuple[int, bytes, str]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "CoresomeLegalPackageVerifier/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return (
                response.status,
                response.read(),
                response.headers.get("Content-Type", ""),
            )
    except urllib.error.HTTPError as error:
        return (
            error.code,
            error.read(),
            error.headers.get("Content-Type", ""),
        )


def fetch_json(url: str) -> dict[str, Any]:
    status, body, _content_type = fetch_status(url)
    if status != 200:
        raise RuntimeError(f"public JSON request failed: {url} ({status})")
    payload = json.loads(body.decode("utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError(f"public JSON response is not an object: {url}")
    return payload


def restore_document_states(before: list[dict[str, Any]]) -> None:
    statements = [
        f"UPDATE legal_documents SET status='RETIRED', updated_at=EXTRACT(EPOCH FROM NOW()) "
        f"WHERE version='{PACKAGE_VERSION}';"
    ]
    for item in before:
        identifier = str(item["id"])
        status = str(item["status"])
        if not re.fullmatch(r"[A-Za-z0-9._:-]{1,160}", identifier):
            raise RuntimeError("unexpected legal document identifier during rollback")
        if status not in {"STAGED", "ACTIVE", "RETIRED"}:
            raise RuntimeError("unexpected legal document status during rollback")
        statements.append(
            f"UPDATE legal_documents SET status='{status}' WHERE id='{identifier}';"
        )
    statements.append(
        f"""
        UPDATE transactional_email_outbox
        SET status='CANCELLED', updated_at=EXTRACT(EPOCH FROM NOW()),
            last_error='legal_package_rollback'
        WHERE template='legal_notice'
          AND deduplication_key LIKE '%:{PACKAGE_VERSION}'
          AND status IN ('PENDING_CREDENTIALS','QUEUED','FAILED');
        """
    )
    commercial.psql("\n".join(statements), timeout=120)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-file", type=Path, required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the Coresome VPS")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,80}", args.release_id):
        raise SystemExit("invalid release id")
    for required in (
        args.source / "commercial",
        args.source / "coresome",
        args.source / "migrations",
        args.source / "web" / "dist" / "index.html",
        args.source / "docs" / "legal" / "manifest.json",
    ):
        if not required.exists():
            raise SystemExit(f"required deployment input is missing: {required}")
    manifest = load_manifest()
    expected = expected_documents(manifest)
    backup = verify_backup(args.backup_file)
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    commercial.validate_config(config)
    candidate = updated_config(config, manifest)
    if not config_preserved(config, candidate):
        raise SystemExit("legal activation changed an unrelated configuration section")
    before_fleet = commercial.control_snapshot()
    expected_fleet = {
        "hosts_online": 4,
        "gpus": 20,
        "mining": 20,
        "gpu_claims": 0,
        "active_instances": 0,
    }
    if before_fleet != expected_fleet:
        raise SystemExit(f"fleet precondition failed: {before_fleet}")
    before_ids = commercial.protected_docker_ids()
    before_caddy = caddy_identity()
    before_financial = commercial.financial_snapshot()
    before_documents = document_state()
    backup_dir = Path("/var/backups/coresome-commercial") / (
        "legal-publication-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    )
    backup_dir.mkdir(mode=0o700, parents=True)
    (backup_dir / "config.json").write_text(
        json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (backup_dir / "legal-state.json").write_text(
        json.dumps(before_documents, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    release_state = commercial.install_release(args.source, args.release_id)
    stopped = False
    started = False
    config_written = False
    try:
        run(["systemctl", "stop", SERVICE], timeout=60)
        stopped = True
        migrations = commercial.apply_migrations(args.source, before_financial)
        write_config_atomic(CONFIG_PATH, candidate)
        config_written = True
        run(["systemctl", "start", SERVICE], timeout=60)
        started = True
        if not commercial.wait_health():
            raise RuntimeError("commercial health check failed")
        legal_verification = verify_documents(manifest, expected)
        public_routes = verify_public_routes(
            PUBLIC_ORIGIN, "https://jupyter.coresome.eu"
        )
        after_documents = document_state()
        if (
            after_documents["acceptances"] != before_documents["acceptances"]
            or after_documents["withdrawals"] != before_documents["withdrawals"]
            or after_documents["consents"] != before_documents["consents"]
        ):
            raise RuntimeError("historical legal evidence changed during activation")
        after_financial = commercial.financial_snapshot()
        if after_financial != before_financial:
            raise RuntimeError("financial snapshot changed during legal activation")
        if commercial.control_snapshot() != before_fleet:
            raise RuntimeError("fleet state changed during legal activation")
        if commercial.protected_docker_ids() != before_ids:
            raise RuntimeError("protected container identities changed")
        if caddy_identity() != before_caddy:
            raise RuntimeError("Caddy container identity changed")
        result = {
            "package_version": PACKAGE_VERSION,
            "publication_date": PUBLICATION_DATE,
            "effective_date": EFFECTIVE_DATE,
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "release": release_state,
            "backup": backup,
            "migrations": migrations,
            "legal": legal_verification,
            "public_routes": public_routes,
            "historical_acceptances": before_documents["acceptances"],
            "historical_withdrawals": before_documents["withdrawals"],
            "historical_consents": before_documents["consents"],
            "financial_snapshot_unchanged": True,
            "fleet": before_fleet,
            "protected_container_identities_unchanged": True,
            "caddy_container_identity_unchanged": True,
        }
        evidence = backup_dir / "deployment.json"
        evidence.write_text(
            json.dumps(result, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.chmod(evidence, 0o600)
        print(json.dumps(result, sort_keys=True))
        return 0
    except BaseException:
        if started:
            subprocess.run(
                ["systemctl", "stop", SERVICE],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=60,
            )
        if config_written:
            write_config_atomic(CONFIG_PATH, config)
        if stopped:
            try:
                restore_document_states(before_documents["documents"])
            except Exception as rollback_error:
                print(
                    f"legal state rollback warning: {rollback_error}",
                    file=sys.stderr,
                )
        commercial.switch_release(release_state["previous"])
        if stopped:
            subprocess.run(
                ["systemctl", "start", SERVICE],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            commercial.wait_health()
        raise


def run(args: list[str], *, timeout: int = 120) -> str:
    return commercial.run(args, timeout=timeout)


if __name__ == "__main__":
    raise SystemExit(main())
