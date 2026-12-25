#!/usr/bin/env python3
"""Validate repository-facing documentation without changing production state.

The public portal has a separate generator and browser suite. This validator
covers repository Markdown that GitHub renders directly:

- relative links in tracked Markdown files;
- balanced fences and required content boundaries;
- private addresses, internal names, phase/gate labels and secret patterns in
  repository-facing public documents;
- Mermaid blocks, optionally rendered with Mermaid CLI;
- external links when explicitly requested.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PUBLIC_FILES = (
    ROOT / "README.md",
    ROOT / "ARCHITECTURE.md",
    ROOT / "SECURITY.md",
    ROOT / "CONTRIBUTING.md",
)
CURRENT_REFERENCE_FILES = (
    ROOT / "docs/DOCUMENTATION_INDEX.md",
    ROOT / "docs/PRODUCTION_ACCEPTANCE.md",
    ROOT / "docs/PRODUCTION_READINESS.md",
    ROOT / "docs/ARCHITECTURE.md",
    ROOT / "docs/SECURITY.md",
    ROOT / "docs/SECURITY_ARCHITECTURE.md",
    ROOT / "docs/THREAT_MODEL.md",
    ROOT / "docs/PAYMENT_ARCHITECTURE.md",
    ROOT / "docs/COMMERCIAL_PLATFORM.md",
    ROOT / "docs/CUSTOMER_API.md",
)
LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^\s)#]+)(?:\s+\"[^\"]*\")?\)")
EXTERNAL = re.compile(r"https?://[^\s)>]+")
FENCE = re.compile(r"^(?P<marker>```|~~~)(?P<language>[^\s]*)\s*$")
SECRET = re.compile(
    r"(?:BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY|"
    r"(?:sk|rk)_live_[A-Za-z0-9]{12,}|"
    r"re_[A-Za-z0-9_]{20,}|"
    r"gh[pousr]_[A-Za-z0-9]{20,}|"
    r"AKIA[0-9A-Z]{16})"
)
PRIVATE_OR_INTERNAL = (
    (re.compile(r"\b(?:10\.(?:\d{1,3}\.){2}\d{1,3}|192\.168\.(?:\d{1,3}\.){2}\d{1,3}|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.(?:\d{1,3}\.)\d{1,3}|127\.0\.0\.[2-9])\b"), "private network address"),
    (re.compile(r"\b(?:Tailscale|zle-prod|zecelaexamene\.ro|zecelainfo\.ro)\b", re.I), "internal operational name"),
    (re.compile(r"\b(?:private-internal-testing|public_launch_blocked|launch blocker|launch gate)\b", re.I), "internal launch terminology"),
    (re.compile(r"\bpaul\.somesan02@gmail\.com\b", re.I), "operational contact address"),
)


def tracked_markdown() -> list[Path]:
    try:
        raw = subprocess.check_output(
            ["git", "ls-files", "*.md"], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        )
        tracked = {ROOT / line for line in raw.splitlines() if line}
    except (OSError, subprocess.CalledProcessError):
        tracked = set()
    candidates = set(ROOT.glob("*.md"))
    candidates.update(Path("docs").rglob("*.md"))
    candidates.update(Path("web/src/docs/content").glob("*.md"))
    normalized = {path.resolve() for path in candidates}
    legal = (ROOT / "docs" / "legal").resolve()
    for path in list(normalized):
        if legal in path.parents and path not in {item.resolve() for item in tracked}:
            normalized.discard(path)
    return sorted(path.resolve() for path in normalized)


def parse_source(path: Path) -> tuple[list[tuple[int, str]], list[str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    outside: list[tuple[int, str]] = []
    mermaid: list[str] = []
    marker = ""
    in_fence = False
    language = ""
    block: list[str] = []
    for number, line in enumerate(lines, start=1):
        stripped = line.lstrip()
        if in_fence:
            if stripped.startswith(marker) and not stripped[len(marker):].strip():
                if language == "mermaid":
                    mermaid.append("\n".join(block) + "\n")
                in_fence = False
                language = ""
                marker = ""
                block = []
            else:
                block.append(line)
            continue
        match = FENCE.match(stripped)
        if match:
            in_fence = True
            marker = match.group("marker")[:3]
            language = match.group("language").lower()
            block = []
            continue
        outside.append((number, line))
    if in_fence:
        raise ValueError(f"{path}: unclosed fenced block")
    return outside, mermaid


def validate_relative_links(files: list[Path]) -> tuple[int, set[str]]:
    errors: list[str] = []
    checked = 0
    external: set[str] = set()
    for path in files:
        if not path.exists():
            continue
        outside, _ = parse_source(path)
        for line_number, line in outside:
            for match in LINK.finditer(line):
                target = match.group(1).strip("<>")
                if target.startswith(("#", "mailto:")):
                    continue
                if target.startswith(("http://", "https://")):
                    external.add(target.rstrip(".,;:"))
                    continue
                if target.startswith("/"):
                    continue
                local = target.split("#", 1)[0]
                if not local:
                    continue
                checked += 1
                resolved = (path.parent / local).resolve()
                if not resolved.exists():
                    errors.append(f"{path.relative_to(ROOT)}:{line_number}: missing link target {local}")
    if errors:
        raise SystemExit("\n".join(f"ERROR: {item}" for item in errors))
    return checked, external


def validate_public_boundary() -> int:
    errors: list[str] = []
    checked = 0
    files = list(PUBLIC_FILES) + sorted((ROOT / "web/src/docs/content").glob("*.md"))
    for path in files:
        if not path.exists():
            errors.append(f"missing public document {path.relative_to(ROOT)}")
            continue
        text = path.read_text(encoding="utf-8")
        parse_source(path)
        checked += 1
        for pattern, description in PRIVATE_OR_INTERNAL:
            for match in pattern.finditer(text):
                errors.append(f"{path.relative_to(ROOT)}: contains {description}: {match.group(0)!r}")
        for match in SECRET.finditer(text):
            errors.append(f"{path.relative_to(ROOT)}: contains secret-like value: {match.group(0)[:24]!r}")
        match = re.search(r"\bPHASE[_ ]\d+[A-Za-z0-9._ -]*", text, re.I)
        if match:
            errors.append(f"{path.relative_to(ROOT)}: contains internal phase label {match.group(0)!r}")
    if errors:
        raise SystemExit("\n".join(f"ERROR: {item}" for item in errors))
    return checked


def check_external(urls: set[str]) -> None:
    errors: list[str] = []
    for url in sorted(urls):
        request = urllib.request.Request(
            url,
            method="HEAD",
            headers={"User-Agent": "CoresomeRepositoryDocs/1.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                if response.status >= 400:
                    errors.append(f"{url}: HTTP {response.status}")
        except urllib.error.HTTPError as error:
            if error.code in {405, 501}:
                request = urllib.request.Request(
                    url,
                    method="GET",
                    headers={"User-Agent": "CoresomeRepositoryDocs/1.0"},
                )
                try:
                    with urllib.request.urlopen(request, timeout=15) as response:
                        if response.status >= 400:
                            errors.append(f"{url}: HTTP {response.status}")
                except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as nested:
                    errors.append(f"{url}: {nested}")
            else:
                errors.append(f"{url}: HTTP {error.code}")
        except (urllib.error.URLError, TimeoutError) as error:
            errors.append(f"{url}: {error}")
    if errors:
        raise SystemExit("\n".join(f"ERROR: {item}" for item in errors))


def validate_mermaid(blocks: list[str]) -> None:
    executable = shutil.which("mmdc")
    if not executable:
        raise SystemExit("ERROR: --check-mermaid requires the mmdc executable in PATH")
    with tempfile.TemporaryDirectory(prefix="coresome-mermaid-") as directory:
        temp = Path(directory)
        puppeteer_config = temp / "puppeteer.json"
        puppeteer_config.write_text('{"args": ["--no-sandbox"]}\n', encoding="utf-8")
        for index, source in enumerate(blocks, start=1):
            input_path = temp / f"diagram-{index}.mmd"
            output_path = temp / f"diagram-{index}.svg"
            input_path.write_text(source, encoding="utf-8")
            result = subprocess.run(
                [executable, "--quiet", "--puppeteerConfigFile", str(puppeteer_config), "--input", str(input_path), "--output", str(output_path)],
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            if result.returncode or not output_path.is_file():
                detail = (result.stderr or result.stdout).strip().splitlines()[-1:] or ["no output"]
                raise SystemExit(f"ERROR: Mermaid diagram {index} failed: {detail[0]}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-external", action="store_true")
    parser.add_argument("--check-mermaid", action="store_true")
    args = parser.parse_args()

    files = tracked_markdown()
    link_count, _ = validate_relative_links(files)
    external_files = list(PUBLIC_FILES) + list(CURRENT_REFERENCE_FILES)
    external_files.extend(sorted((ROOT / "web/src/docs/content").glob("*.md")))
    _, external = validate_relative_links(external_files)
    public_count = validate_public_boundary()
    mermaid: list[str] = []
    for path in PUBLIC_FILES:
        if path.exists():
            _, blocks = parse_source(path)
            mermaid.extend(blocks)
    if args.check_external:
        check_external(external)
    if args.check_mermaid:
        validate_mermaid(mermaid)
    print(
        f"Validated {len(files)} repository Markdown files, {link_count} relative links, "
        f"{public_count} public-boundary documents and {len(mermaid)} Mermaid diagrams"
        + (" with mmdc" if args.check_mermaid else "")
        + "."
    )


if __name__ == "__main__":
    main()

