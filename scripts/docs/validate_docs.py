#!/usr/bin/env python3
"""Validate generated documentation navigation, anchors, search data and routes."""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GENERATED = ROOT / "web/src/docs/generated.json"
SEARCH = ROOT / "web/src/docs/search-index.json"
SITEMAP = ROOT / "web/public/sitemap.xml"
PUBLIC_ROOT = ROOT / "web/public"
MANIFEST = ROOT / "web/src/docs/manifest.json"
LEGAL_MANIFEST = ROOT / "docs/legal/manifest.json"


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> None:
    if not GENERATED.exists() or not SEARCH.exists() or not SITEMAP.exists():
        fail("documentation artifacts are missing; run scripts/docs/build_docs.py")
    generated = json.loads(GENERATED.read_text(encoding="utf-8"))
    search = json.loads(SEARCH.read_text(encoding="utf-8"))
    articles = generated.get("articles", [])
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    expected_slugs = {
        article["slug"]
        for category in manifest["categories"]
        for article in category["articles"]
    }
    slugs = [article["slug"] for article in articles]
    if set(slugs) != expected_slugs:
        fail("generated articles and documentation manifest differ")
    if len(set(slugs)) != len(slugs):
        fail("duplicate article slugs")
    if len(search) != len(articles):
        fail("search index and article inventory differ")
    for article in articles:
        anchor_ids = [item["id"] for item in article.get("headings", [])]
        if len(anchor_ids) != len(set(anchor_ids)):
            fail(f"duplicate heading id in {article['slug']}")
        if not article.get("description") or not article.get("content"):
            fail(f"incomplete article {article['slug']}")
        for target in re.findall(r"!\[[^\]]*\]\((/[^)\s]+)\)", article["content"]):
            if not (PUBLIC_ROOT / target.lstrip("/")).exists():
                fail(f"missing documentation asset {target} referenced by {article['slug']}")
    for record in search:
        if not record.get("text") or not record.get("title"):
            fail("empty search record")
    tree = ET.parse(SITEMAP)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locations = [item.text or "" for item in tree.findall("sm:url/sm:loc", ns)]
    for slug in slugs:
        url = "https://coresome.eu/docs" if slug == "introduction" else f"https://coresome.eu/docs/{slug}"
        if url not in locations:
            fail(f"sitemap misses {url}")
    legal = json.loads(LEGAL_MANIFEST.read_text(encoding="utf-8"))
    for item in legal.get("documents") or []:
        for language in ("en", "ro"):
            url = f"https://coresome.eu{item[f'public_path_{language}']}"
            if url not in locations:
                fail(f"sitemap misses {url}")
    if len(locations) != len(set(locations)):
        fail("sitemap contains duplicate URLs")
    print(f"Validated {len(articles)} articles, {sum(len(a['headings']) for a in articles)} headed sections, {len(search)} search records and {len(locations)} sitemap URLs.")


if __name__ == "__main__":
    main()
