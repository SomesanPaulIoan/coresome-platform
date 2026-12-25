from __future__ import annotations

import json
import unittest
from pathlib import Path

from scripts.legal.build_public_legal import build_bundle
from scripts.legal.deploy_legal_package import (
    PACKAGE_VERSION,
    config_preserved,
    expected_documents,
    load_manifest,
    updated_config,
)
from tests.test_commercial_platform import CommercialFixture


class LegalPublicationTests(unittest.TestCase):
    def test_manifest_and_bundle_pin_the_same_30_approved_versions(self) -> None:
        manifest = load_manifest()
        expected = expected_documents(manifest)
        bundle = build_bundle("manifest.json")
        self.assertEqual(bundle["package_version"], PACKAGE_VERSION)
        self.assertEqual(len(expected), 30)
        self.assertEqual(len(bundle["documents"]), 30)
        bundle_hashes = {
            (str(item["slug"]), str(item["language"])): item["content_sha256"]
            for item in bundle["documents"]
        }
        self.assertEqual(
            bundle_hashes,
            {
                key: value["content_sha256"]
                for key, value in expected.items()
            },
        )
        self.assertEqual(
            {item["public_path"] for item in bundle["documents"]},
            {str(value["public_path"]) for value in expected.values()},
        )

    def test_phase17_publishes_only_changed_legal_versions(self) -> None:
        previous = build_bundle("manifest.json")
        current = build_bundle("manifest-phase17.json")
        indexed = {(row["slug"], row["language"]): row for row in previous["documents"]}
        changed = []
        for row in current["documents"]:
            old = indexed[(row["slug"], row["language"])]
            if old["version"] != row["version"]:
                self.assertNotEqual(old["content_sha256"], row["content_sha256"])
                changed.append(row["slug"])
            else:
                self.assertEqual(old, row)
        self.assertEqual(sorted(changed), sorted([
            "terms", "payment-billing-credit-policy", "storage-retention-deletion-policy",
        ] * 2))
        self.assertEqual(len(current["documents"]), 30)

    def test_phase17_publication_retains_prior_acceptances_and_privacy_version(self) -> None:
        from commercial.config import _validate_financial_settings

        fixture = CommercialFixture()
        self.addCleanup(fixture.close)
        package = build_bundle("manifest-phase17.json")
        versions = {row["slug"]: row["version"] for row in package["documents"]}
        config = json.loads(json.dumps(fixture.config))
        config["billing"]["terms_version"] = versions["terms"]
        config["legal_operations"].update({
            "package_version": package["package_version"],
            "manifest_path": "docs/legal/manifest-phase17.json",
            "document_versions": versions,
        })
        _validate_financial_settings(config, require_billing_match=True)
        service = fixture.service.legal
        connection = fixture.service._connection()
        try:
            before = connection.execute("SELECT COUNT(*) AS n FROM legal_acceptances").fetchone()["n"]
            service.config = config
            service.legal_config = config["legal_operations"]
            service.ensure_active_documents()
            after = connection.execute("SELECT COUNT(*) AS n FROM legal_acceptances").fetchone()["n"]
            self.assertEqual(after, before)
            self.assertEqual(service.public_document("en", "privacy")["version"], versions["privacy"])
            self.assertEqual(service.public_document("en", "terms")["version"], versions["terms"])
        finally:
            connection.close()

    def test_activation_updates_only_legal_version_configuration(self) -> None:
        fixture = CommercialFixture()
        try:
            manifest = load_manifest()
            before = json.loads(json.dumps(fixture.config))
            candidate = updated_config(before, manifest)
            self.assertTrue(config_preserved(before, candidate))
            self.assertEqual(candidate["billing"]["terms_version"], PACKAGE_VERSION)
            self.assertEqual(candidate["billing"]["privacy_version"], PACKAGE_VERSION)
            self.assertEqual(
                candidate["legal_operations"]["package_version"], PACKAGE_VERSION
            )
            self.assertEqual(
                len(candidate["legal_operations"]["document_versions"]), 15
            )
            self.assertTrue(candidate["legal_operations"]["reacceptance_required"])
            self.assertTrue(candidate["legal_operations"]["contract_notice_enabled"])
            self.assertEqual(
                candidate["legal_operations"]["immediate_performance_version"],
                "service-credit-immediate-2026-12-25",
            )
        finally:
            fixture.close()

    def test_previous_public_legal_source_is_preserved_in_archive(self) -> None:
        root = Path(__file__).resolve().parents[1]
        archive = root / "docs/legal/archive/commercial-2026-12-24"
        source = (archive / "LegalPages.tsx").read_text(encoding="utf-8")
        self.assertIn('const LEGAL_VERSION = "commercial-2026-12-24"', source)
        self.assertIn("commercial-2026-12-24", (archive / "README.md").read_text())


if __name__ == "__main__":
    unittest.main()
