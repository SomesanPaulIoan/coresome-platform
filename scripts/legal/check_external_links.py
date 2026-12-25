#!/usr/bin/env python3
"""Check public links cited by the staged Coresome legal package."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "docs" / "legal"
URL = re.compile(r"https?://[^\s)>`]+")


def check(url: str) -> dict[str, object]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 CoresomeLegalLinkCheck/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            response.read(1024)
            return {"url": url, "status": response.status, "result": "ok"}
    except urllib.error.HTTPError as error:
        result = "bot_or_rate_limited" if error.code in {403, 429} else "failed"
        return {"url": url, "status": error.code, "result": result}
    except Exception as error:  # network failures are recorded, not hidden
        return {"url": url, "status": None, "result": type(error).__name__}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    urls = {
        value.rstrip(".,;:")
        for path in PACKAGE.rglob("*.md")
        for value in URL.findall(path.read_text(encoding="utf-8"))
    }
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
        results = sorted(executor.map(check, urls), key=lambda item: str(item["url"]))
    failures = [item for item in results if item["result"] in {"failed", "URLError"}]
    report = {
        "checked_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "external_links": len(results),
        "ok": sum(item["result"] == "ok" for item in results),
        "bot_or_rate_limited": [
            item for item in results if item["result"] == "bot_or_rate_limited"
        ],
        "failures": failures,
        "results": results,
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"checked {len(results)} external links: "
        f"{report['ok']} ok, {len(report['bot_or_rate_limited'])} anti-bot/rate-limited, "
        f"{len(failures)} failed"
    )
    if failures:
        for item in failures:
            print(f"FAILED {item['status']} {item['url']}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
