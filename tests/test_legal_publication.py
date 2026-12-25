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
        bundle = build_bundle()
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
