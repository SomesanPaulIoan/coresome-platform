#!/usr/bin/env python3
"""Build and validate the public Coresome documentation portal.

The manifest and Markdown files are the source of truth. This script validates
the inventory and public-content boundary, derives stable heading anchors,
generates browser search data, and writes the sitemap used by the production
frontend. It intentionally uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "web/src/docs/manifest.json"
CONTENT_DIR = ROOT / "web/src/docs/content"
GENERATED = ROOT / "web/src/docs/generated.json"
SEARCH_INDEX = ROOT / "web/src/docs/search-index.json"
SITEMAP = ROOT / "web/public/sitemap.xml"
ROBOTS = ROOT / "web/public/robots.txt"
LEGAL_MANIFEST = ROOT / "docs/legal/manifest.json"

FORBIDDEN_PUBLIC_PATTERNS = (
    (re.compile(r"\bsimulated\b", re.I), "retired simulated-funding terminology"),
    (re.compile(r"\bdemo wallet\b", re.I), "demo-wallet terminology"),
    (re.compile(r"\bmock payments?\b", re.I), "mock-payment terminology"),
    (re.compile(r"\btest funding mode\b", re.I), "test-funding terminology"),
    (re.compile(r"\bPhase \d", re.I), "internal phase terminology"),
    (re.compile(r"\b(?:Tailscale|Hostinger|zle-prod|private-internal-testing)\b", re.I), "internal operational name"),
    (re.compile(r"\b(?:launch blocker|launch gate|public_launch_blocked)\b", re.I), "internal readiness terminology"),
    (re.compile(r"\b(?:10\.\d+\.\d+\.\d+|100\.\d+\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+\.\d+|192\.168\.\d+\.\d+|127\.0\.0\.[2-9])\b"), "private network address"),
    (re.compile(r"paul\.somesan02@gmail\.com", re.I), "customer email address"),
    (re.compile(r"zecelainfo\.ro|zecelaexamene\.ro", re.I), "unrelated service name"),
    (re.compile(r"/api/v1/admin|/api/v1/payments|/api/v1/scheduler"), "private API path"),
    (re.compile(r"\b(?:BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY|re_[A-Za-z0-9_]{12,})\b"), "secret-like token"),
)

PUBLIC_PAGES = (
    ("/", "1.0"),
    ("/apps", "0.7"),
    ("/apps/image", "0.7"),
    ("/apps/image/comfyui-image-flux2-klein-4b", "0.7"),
    ("/apps/video", "0.7"),
    ("/apps/llm", "0.7"),
    ("/apps/training", "0.7"),
    ("/gpus", "0.9"),
    ("/pricing", "0.9"),
    ("/docs", "0.9"),
    ("/about", "0.5"),
    ("/faq", "0.6"),
    ("/contact", "0.5"),
    ("/status", "0.5"),
    ("/legal-center", "0.3"),
    ("/withdraw", "0.3"),
)


def legal_routes() -> list[tuple[str, str]]:
    manifest = json.loads(LEGAL_MANIFEST.read_text(encoding="utf-8"))
    return [
        (str(item[f"public_path_{language}"]), "0.3")
        for item in manifest.get("documents") or []
        for language in ("en", "ro")
    ]


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^a-zA-Z0-9\s-]", "", normalized).strip().lower()
    return re.sub(r"[-\s]+", "-", value).strip("-")


def strip_markdown(value: str) -> str:
    value = re.sub(r"```[\s\S]*?```|~~~[\s\S]*?~~~", " ", value)
    value = re.sub(r"^:::[^\n]*$", " ", value, flags=re.MULTILINE)
    value = re.sub(r"^::[^\n]*$", " ", value, flags=re.MULTILINE)
    value = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", value)
    value = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", value)
    value = re.sub(r"[`*_>#|]", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def parse_headings(markdown: str) -> list[dict[str, Any]]:
    headings: list[dict[str, Any]] = []
    used: dict[str, int] = {}
    in_fence = False
    fence = ""
    for line in markdown.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            marker = stripped[:3]
            if not in_fence:
                in_fence = True
                fence = marker
            elif marker == fence:
                in_fence = False
            continue
        if in_fence:
            continue
        match = re.match(r"^(#{1,3})\s+(.+?)\s*#*$", line)
        if not match:
            continue
        text = re.sub(r"[`*_]", "", match.group(2)).strip()
        level = len(match.group(1))
        base = slugify(text)
        count = used.get(base, 0)
        used[base] = count + 1
        anchor = base if count == 0 else f"{base}-{count + 1}"
        headings.append({"level": level, "id": anchor, "text": text})
    return headings


def extract_links(markdown: str) -> list[str]:
    links = re.findall(r"(?<!!)\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", markdown)
    return [link for link in links if link.startswith("/")]


def validate_manifest(manifest: dict[str, Any]) -> list[dict[str, Any]]:
    errors: list[str] = []
    categories = manifest.get("categories")
    if not isinstance(categories, list) or not categories:
        raise SystemExit("manifest.json: categories must be a non-empty list")
    seen_slugs: set[str] = set()
    seen_categories: set[str] = set()
    ordered: list[dict[str, Any]] = []
    for category in categories:
        category_id = str(category.get("id", ""))
        if not re.fullmatch(r"[a-z0-9-]+", category_id) or category_id in seen_categories:
            errors.append(f"invalid or duplicate category id: {category_id!r}")
        seen_categories.add(category_id)
        for article in category.get("articles", []):
            slug = str(article.get("slug", ""))
            if not re.fullmatch(r"[a-z0-9-]+", slug) or slug in seen_slugs:
                errors.append(f"invalid or duplicate article slug: {slug!r}")
            seen_slugs.add(slug)
            required = ("title", "description", "read_minutes", "keywords")
            for field in required:
                if not article.get(field):
                    errors.append(f"{slug}: missing manifest field {field}")
            ordered.append({**article, "category_id": category_id, "category_title": category.get("title", "")})
    default = manifest.get("default_article")
    if default not in seen_slugs:
        errors.append(f"default_article {default!r} is not in the manifest")
    if errors:
        raise SystemExit("\n".join(f"ERROR: {error}" for error in errors))
    return ordered


def build(validate_external: bool = False) -> dict[str, Any]:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    entries = validate_manifest(manifest)
    errors: list[str] = []
    article_records: list[dict[str, Any]] = []
    all_headings: dict[str, set[str]] = {}
    links_by_slug: dict[str, list[str]] = {}
    external_links: set[str] = set()

    for entry in entries:
        slug = entry["slug"]
        source = CONTENT_DIR / f"{slug}.md"
        if not source.exists():
            errors.append(f"{slug}: missing {source.relative_to(ROOT)}")
            continue
        markdown = source.read_text(encoding="utf-8").strip() + "\n"
        first = next((line for line in markdown.splitlines() if line.strip()), "")
        if first != f"# {entry['title']}":
            errors.append(f"{slug}: first heading must be '# {entry['title']}'")
        for pattern, description in FORBIDDEN_PUBLIC_PATTERNS:
            match = pattern.search(markdown)
            if match:
                errors.append(f"{slug}: contains {description}: {match.group(0)!r}")
        headings = parse_headings(markdown)
        all_headings[slug] = {item["id"] for item in headings}
        if len(markdown.split()) < 250:
            errors.append(f"{slug}: article is shorter than the 250-word minimum")
        links = extract_links(markdown)
        links_by_slug[slug] = links
        for link in re.findall(
            r"(?<!!)\[[^\]]+\]\((https?://[^)\s]+)(?:\s+\"[^\"]*\")?\)",
            markdown,
        ):
            external_links.add(link.rstrip(".,;:"))
        article_records.append({
            "slug": slug,
            "title": entry["title"],
            "description": entry["description"],
            "category_id": entry["category_id"],
            "category_title": entry["category_title"],
            "read_minutes": int(entry["read_minutes"]),
            "keywords": entry["keywords"],
            "content": markdown,
            "headings": [item for item in headings if item["level"] in (2, 3)],
        })

    for slug, links in links_by_slug.items():
        for link in links:
            path, _, anchor = link.partition("#")
            target = path.removeprefix("/docs/").strip("/") if path.startswith("/docs/") else ("introduction" if path == "/docs" else "")
            if target:
                if target not in all_headings:
                    errors.append(f"{slug}: broken documentation link {link}")
                elif anchor and anchor not in all_headings[target]:
                    errors.append(f"{slug}: broken heading link {link}")
            elif path.startswith("/"):
                known = {item[0] for item in PUBLIC_PAGES}
                known.update(item[0] for item in legal_routes())
                if path not in known:
                    errors.append(f"{slug}: unknown site route in link {link}")

    if errors:
        raise SystemExit("\n".join(f"ERROR: {error}" for error in errors))

    if validate_external and external_links:
        import urllib.error
        import urllib.request
        for url in sorted(external_links):
            request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "CoresomeDocsLinkCheck/1.0"})
            try:
                with urllib.request.urlopen(request, timeout=12) as response:
                    if response.status >= 400:
                        errors.append(f"external link returned {response.status}: {url}")
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as error:
                errors.append(f"external link check failed for {url}: {error}")
        if errors:
            raise SystemExit("\n".join(f"ERROR: {error}" for error in errors))

    previous_next: dict[str, tuple[str | None, str | None]] = {}
    for index, record in enumerate(article_records):
        prev = article_records[index - 1]["slug"] if index > 0 else None
        nxt = article_records[index + 1]["slug"] if index + 1 < len(article_records) else None
        previous_next[record["slug"]] = (prev, nxt)
    for record in article_records:
        prev, nxt = previous_next[record["slug"]]
        record["previous"] = prev
        record["next"] = nxt

    categories = []
    for category in manifest["categories"]:
        categories.append({
            "id": category["id"],
            "title": category["title"],
            "description": category.get("description", ""),
            "articles": [
                {"slug": item["slug"], "title": item["title"]}
                for item in manifest_articles(manifest, category["id"])
            ],
        })

    generated = {
        "version": manifest.get("version", 1),
        "default_article": manifest["default_article"],
        "categories": categories,
        "articles": article_records,
    }
    search_records = []
    for record in article_records:
        search_records.append({
            "slug": record["slug"],
            "title": record["title"],
            "description": record["description"],
            "category": record["category_title"],
            "keywords": record["keywords"],
            "headings": [item["text"] for item in record["headings"]],
            "text": strip_markdown(record["content"]),
        })

    GENERATED.write_text(json.dumps(generated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    SEARCH_INDEX.write_text(json.dumps(search_records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_sitemap(article_records)
    ROBOTS.write_text("User-agent: *\nAllow: /\nSitemap: https://coresome.eu/sitemap.xml\n", encoding="utf-8")
    print(f"Built {len(article_records)} public documentation articles in {len(categories)} categories.")
    return generated


def manifest_articles(manifest: dict[str, Any], category_id: str) -> list[dict[str, Any]]:
    for category in manifest["categories"]:
        if category["id"] == category_id:
            return category["articles"]
    return []


def xml_escape(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def write_sitemap(articles: list[dict[str, Any]]) -> None:
    urls: list[tuple[str, str]] = list(PUBLIC_PAGES)
    urls.extend(legal_routes())
    urls.extend(
        (f"/docs/{article['slug']}", "0.7" if article["slug"] != "quickstart" else "0.9")
        for article in articles
        if article["slug"] != "introduction"
    )
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for path, priority in urls:
        loc = "https://coresome.eu" if path == "/" else f"https://coresome.eu{path}"
        lines.extend([
            "  <url>",
            f"    <loc>{xml_escape(loc)}</loc>",
            f"    <priority>{priority}</priority>",
            "  </url>",
        ])
    lines.append("</urlset>")
    SITEMAP.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-external", action="store_true", help="also verify external documentation links")
    args = parser.parse_args()
    build(validate_external=args.check_external)


if __name__ == "__main__":
    main()
