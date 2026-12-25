#!/usr/bin/env python3
"""Validate the published Coresome legal framework.

This is a repository consistency check, not a legal review. It validates the
owner-approved publication manifest, public routes, immutable version metadata
and the archived previous publication.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "docs" / "legal"
MANIFEST = PACKAGE / "manifest.json"
PUBLIC_LEGAL = ROOT / "web" / "src" / "LegalPages.tsx"

REQUIRED_FRONTMATTER = {
    "document_id",
    "package_version",
    "version",
    "language",
    "status",
    "publication_date",
    "effective_date",
    "public_route",
}

SECRET_PATTERNS = {
    "private key block": re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    "AWS access key": re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "OpenAI-style key": re.compile(r"\bsk-[A-Za-z0-9_-]{24,}\b"),
    "Slack token": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{16,}\b"),
}

US_ONLY_DISPUTE_PATTERNS = {
    "binding arbitration mandate": re.compile(
        r"(?:shall|must|will) be (?:resolved|settled) by binding arbitration", re.I
    ),
    "class-action waiver mandate": re.compile(
        r"(?:you|the customer) (?:expressly )?waive[s]? (?:the right to participate in )?class action",
        re.I,
    ),
    "jury-trial waiver mandate": re.compile(
        r"(?:you|the customer) (?:expressly )?waive[s]? (?:the right to )?jury trial", re.I
    ),
}

REQUIRED_IDENTITY = (
    "ZECE LA GRILE S.R.L.",
    "53193948",
    "J2025100876005",
    "Str. Împăratul Traian nr. 27",
)

REQUIRED_TOPICS = {
    "COR-TOS": {
        "en": ("consumer", "withdrawal", "liability", "force majeure"),
        "ro": ("consum", "retragere", "răspundere", "forță majoră"),
    },
    "COR-PAY": {
        "en": ("USD", "RON", "READY", "STOPPED", "TERMINATED"),
        "ro": ("USD", "RON", "READY", "STOPPED", "TERMINATED"),
    },
    "COR-REF": {
        "en": ("refund", "withdrawal", "duplic", "consumer"),
        "ro": ("ramburs", "retragere", "dubl", "consumator"),
    },
    "COR-AUP": {
        "en": ("malware", "research", "suspend", "proportion"),
        "ro": ("malware", "cercetare", "suspend", "proporțional"),
    },
    "COR-PRIV": {
        "en": ("controller", "processor", "GDPR", "ANSPDCP", "retention"),
        "ro": ("operator", "împuternicit", "GDPR", "ANSPDCP", "păstrare"),
    },
    "COR-COOK": {
        "en": ("cookie", "localStorage", "analytics", "advertising"),
        "ro": ("cookie", "localStorage", "analiz", "publicitate"),
    },
    "COR-DPA": {
        "en": ("Article 28", "subprocessor", "transfer", "Annex I", "Annex III"),
        "ro": ("art. 28", "subpersoane", "transfer", "Anexa I", "Anexa III"),
    },
    "COR-STOR": {
        "en": ("Stop", "Terminate", "backup", "sanitiz", "non-payment"),
        "ro": ("Stop", "Terminare", "backup", "sanitiz", "neplat"),
    },
    "COR-AVAIL": {
        "en": ("service-level", "maintenance", "support", "compensation"),
        "ro": ("nivel de serviciu", "mentenanță", "asistență", "compensație"),
    },
    "COR-SEC": {
        "en": ("kernel", "NVIDIA", "isolation", "gVisor", "sanitization"),
        "ro": ("nucleu", "NVIDIA", "izolare", "gVisor", "sanitizare"),
    },
    "COR-IP": {
        "en": ("property", "licence", "DSA", "export"),
        "ro": ("proprietate", "licenț", "DSA", "export"),
    },
    "COR-PROMO": {
        "en": ("promotional", "invitation", "expir", "cash"),
        "ro": ("promoțional", "invitație", "expir", "numerar"),
    },
    "COR-TERM": {
        "en": ("suspend", "termination", "recovery", "appeal"),
        "ro": ("suspend", "terminare", "recuperare", "contestație"),
    },
    "COR-VDP": {
        "en": ("vulnerability", "good-faith", "reward", "channel"),
        "ro": ("vulnerabilitate", "bună-credință", "recompensă", "canal"),
    },
    "COR-LEGAL": {
        "en": ("ZECE LA GRILE", "ANPC", "ANSPDCP", "20 July 2025"),
        "ro": ("ZECE LA GRILE", "ANPC", "ANSPDCP", "20 iulie 2025"),
    },
}


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def parse_frontmatter(text: str, path: Path) -> dict[str, str]:
    if not text.startswith("---\n"):
        raise ValueError(f"{path.relative_to(ROOT)}: missing front matter")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise ValueError(f"{path.relative_to(ROOT)}: unterminated front matter")
    result: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if not line.strip():
            continue
        if ":" not in line:
            raise ValueError(f"{path.relative_to(ROOT)}: malformed front matter line")
        key, value = line.split(":", 1)
        result[key.strip()] = value.strip()
    return result


def body(text: str) -> str:
    end = text.find("\n---\n", 4)
    return text[end + 5 :] if end >= 0 else text


def validate_manifest(errors: list[str]) -> dict[str, object]:
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except Exception as error:
        fail(errors, f"manifest cannot be loaded: {error}")
        return {}
    package_version = str(data.get("package_version") or "")
    if data.get("status") != "ACTIVE":
        fail(errors, "manifest status must be ACTIVE for the published package")
    if not re.fullmatch(r"commercial-\d{4}-\d{2}-\d{2}", package_version):
        fail(errors, "manifest package_version is invalid")
    if data.get("publication_date") != "2026-12-25":
        fail(errors, "manifest publication_date does not match the approved package")
    if data.get("effective_date") != "2026-12-25":
        fail(errors, "manifest effective_date does not match the approved package")
    documents = data.get("documents")
    if not isinstance(documents, list) or len(documents) != 15:
        fail(errors, "manifest must define exactly 15 legal documents")
        return data
    ids: set[str] = set()
    slugs: set[str] = set()
    routes: set[str] = set()
    for item in documents:
        if not isinstance(item, dict):
            fail(errors, "manifest contains a non-object document entry")
            continue
        doc_id = str(item.get("id") or "")
        if doc_id in ids:
            fail(errors, f"duplicate document id in manifest: {doc_id}")
        ids.add(doc_id)
        slug = str(item.get("slug") or "")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            fail(errors, f"{doc_id}: invalid public slug")
        if slug in slugs:
            fail(errors, f"duplicate document slug in manifest: {slug}")
        slugs.add(slug)
        if item.get("version") != package_version:
            fail(errors, f"{doc_id}: document version does not match the package")
        if item.get("publication") != "active":
            fail(errors, f"{doc_id}: publication state must be active")
        if bool(item.get("required_at_registration")) != (doc_id in {"COR-TOS", "COR-PRIV"}):
            fail(errors, f"{doc_id}: registration scope must cover only Terms and Privacy")
        if item.get("required_at_checkout") is not True:
            fail(errors, f"{doc_id}: every approved incorporated policy must apply at checkout")
        for field in ("en", "ro"):
            rel = item.get(field)
            if not isinstance(rel, str):
                fail(errors, f"{doc_id}: missing {field} path")
                continue
            path = PACKAGE / rel
            if not path.is_file():
                fail(errors, f"{doc_id}: missing {field} file {rel}")
            expected_route = f"/legal/{field}/{slug}"
            manifest_route = item.get(f"public_path_{field}")
            if manifest_route != expected_route:
                fail(errors, f"{doc_id}: {field} public path must be {expected_route}")
            if expected_route in routes:
                fail(errors, f"duplicate public route: {expected_route}")
            routes.add(expected_route)
    return data


def validate_document(item: dict[str, object], language: str, errors: list[str]) -> None:
    rel = item.get(language)
    if not isinstance(rel, str):
        return
    path = PACKAGE / rel
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    try:
        meta = parse_frontmatter(text, path)
    except ValueError as error:
        fail(errors, str(error))
        return
    missing = sorted(REQUIRED_FRONTMATTER - meta.keys())
    if missing:
        fail(errors, f"{rel}: missing front matter keys {', '.join(missing)}")
    expected = {
        "document_id": item.get("id"),
        "package_version": data_package_version(item),
        "version": item.get("version"),
        "language": language,
        "status": "ACTIVE",
        "publication_date": "2026-12-25",
        "effective_date": "2026-12-25",
        "public_route": item.get(f"public_path_{language}"),
    }
    for key, value in expected.items():
        if str(meta.get(key)) != str(value):
            fail(errors, f"{rel}: front matter {key} does not match manifest")
    if not re.fullmatch(r"/legal/(?:en|ro)/[a-z0-9-]+", meta.get("public_route", "")):
        fail(errors, f"{rel}: public route is invalid")
    document_body = body(text)
    if len(document_body.split()) < 500:
        fail(errors, f"{rel}: document body is unexpectedly short")
    normalized_body = re.sub(r"\s+", " ", document_body)
    for term in REQUIRED_IDENTITY:
        if language == "en" and item.get("id") in {"COR-TOS", "COR-PRIV", "COR-LEGAL"} and term not in normalized_body:
            fail(errors, f"{rel}: verified company identity is incomplete ({term})")
    if language == "ro" and item.get("id") in {"COR-TOS", "COR-PRIV", "COR-LEGAL"}:
        if "ZECE LA GRILE S.R.L." not in document_body:
            fail(errors, f"{rel}: verified company name is missing")
        if item.get("id") in {"COR-TOS", "COR-LEGAL"} and "53193948" not in document_body:
            fail(errors, f"{rel}: verified tax identifier is missing")
    lowered = document_body.casefold()
    topic_map = REQUIRED_TOPICS.get(str(item.get("id")), {})
    for topic in topic_map.get(language, ()):
        if re.sub(r"\s+", " ", topic).casefold() not in normalized_body.casefold():
            fail(errors, f"{rel}: required topic marker is missing: {topic}")
    for label, pattern in SECRET_PATTERNS.items():
        if pattern.search(text):
            fail(errors, f"{rel}: possible secret material ({label})")
    for label, pattern in US_ONLY_DISPUTE_PATTERNS.items():
        if pattern.search(document_body):
            fail(errors, f"{rel}: prohibited US-only dispute clause ({label})")


def validate_markdown_links(errors: list[str]) -> None:
    link_pattern = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    for path in sorted(PACKAGE.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        for target in link_pattern.findall(text):
            value = target.strip().split()[0].strip("<>")
            if value.startswith(("https://", "http://", "mailto:", "#")):
                continue
            local = value.split("#", 1)[0]
            if not local:
                continue
            resolved = (path.parent / local).resolve()
            try:
                resolved.relative_to(ROOT.resolve())
            except ValueError:
                fail(errors, f"{path.relative_to(ROOT)}: link escapes repository: {target}")
                continue
            if not resolved.exists():
                fail(errors, f"{path.relative_to(ROOT)}: broken internal link: {target}")


def validate_public_isolation(errors: list[str]) -> None:
    if not PUBLIC_LEGAL.is_file():
        fail(errors, "public legal page source is missing")
        return
    source = PUBLIC_LEGAL.read_text(encoding="utf-8")
    if 'source={body}' not in source or 'legalBundle.generated.json' not in source:
        fail(errors, "public legal pages must render the approved versioned content")
    if "commercial-2026-12-24" in source or "1.0-counsel-draft" in source:
        fail(errors, "obsolete or draft legal copy must not remain in current public pages")


def data_package_version(item: dict[str, object]) -> str:
    return str(item.get("version") or "")


def validate_historical_archive(errors: list[str]) -> None:
    archive = PACKAGE / "archive" / "commercial-2026-12-24"
    if not (archive / "README.md").is_file() or not (archive / "LegalPages.tsx").is_file():
        fail(errors, "previous legal publication archive is incomplete")
    if not any((PACKAGE / "versions" / "commercial-2026-12-25").rglob("*.md")):
        fail(errors, "approved legal version directory is empty")


def main() -> int:
    errors: list[str] = []
    data = validate_manifest(errors)
    documents = data.get("documents", [])
    if isinstance(documents, list):
        for item in documents:
            if isinstance(item, dict):
                validate_document(item, "en", errors)
                validate_document(item, "ro", errors)
    validate_markdown_links(errors)
    validate_public_isolation(errors)
    validate_historical_archive(errors)
    if errors:
        print("LEGAL PACKAGE VALIDATION FAILED", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(
        "LEGAL PACKAGE VALIDATION PASSED: "
        "15 approved document pairs, 30 active language versions, publication/"
        "company/consumer-safeguard/internal-link/archive/public-isolation checks"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
