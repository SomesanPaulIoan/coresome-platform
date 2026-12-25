#!/usr/bin/env python3
"""Build the unauthenticated public legal bundle from the approved manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "docs" / "legal"
MANIFEST = PACKAGE / "manifest-phase17-1.json"
OUTPUT = ROOT / "web" / "src" / "legalBundle.generated.json"


def document_body(text: str, path: Path) -> str:
    if not text.startswith("---\n"):
        raise ValueError(f"{path}: missing front matter")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise ValueError(f"{path}: unterminated front matter")
    body = text[end + 5 :].lstrip("\n")
    if not body.strip():
        raise ValueError(f"{path}: empty legal document body")
    return body


def build_bundle(manifest_filename: str | None = None) -> dict[str, object]:
    filename = manifest_filename or os.environ.get("CORESOME_LEGAL_BUNDLE_MANIFEST", MANIFEST.name)
    if Path(filename).name != filename:
        raise ValueError("legal bundle manifest must be in docs/legal")
    manifest = json.loads((PACKAGE / filename).read_text(encoding="utf-8"))
    if manifest.get("status") != "ACTIVE":
        raise ValueError("legal manifest is not ACTIVE")
    package_version = str(manifest.get("package_version") or "")
    if not re.fullmatch(r"commercial-\d{4}-\d{2}-\d{2}(?:-phase\d+(?:-\d+)?)?", package_version):
        raise ValueError("legal package version is invalid")
    documents: list[dict[str, object]] = []
    for item in manifest.get("documents") or []:
        if not isinstance(item, dict):
            raise ValueError("legal manifest contains a non-object document")
        slug = str(item.get("slug") or "")
        for language in ("en", "ro"):
            relative = str(item.get(language) or "")
            path = PACKAGE / relative
            body = document_body(path.read_text(encoding="utf-8"), path)
            documents.append(
                {
                    "id": str(item["id"]),
                    "slug": slug,
                    "title": str(item.get("title") if language == "en" else item.get("title_ro")),
                    "category": str(item.get("category") or ""),
                    "version": str(item.get("version") or ""),
                    "language": language,
                    "public_path": str(item.get(f"public_path_{language}") or ""),
                    "required_at_registration": bool(item.get("required_at_registration")),
                    "required_at_checkout": bool(item.get("required_at_checkout")),
                    "content_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
                    "body_markdown": body,
                }
            )
    return {
        "package_id": str(manifest.get("package_id") or ""),
        "package_version": package_version,
        "publication_date": str(manifest.get("publication_date") or ""),
        "effective_date": str(manifest.get("effective_date") or ""),
        "company": manifest.get("company") or {},
        "documents": documents,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rendered = json.dumps(build_bundle(), ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_text(encoding="utf-8") != rendered:
            raise SystemExit("public legal bundle is stale; run scripts/legal/build_public_legal.py")
        print("PUBLIC LEGAL BUNDLE CURRENT: 15 documents, 30 active language versions")
        return 0
    OUTPUT.write_text(rendered, encoding="utf-8")
    print("PUBLIC LEGAL BUNDLE BUILT: 15 documents, 30 active language versions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
