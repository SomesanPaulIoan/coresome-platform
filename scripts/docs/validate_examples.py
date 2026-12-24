#!/usr/bin/env python3
"""Syntax-check common fenced code examples in public documentation.

This validates local syntax only. It does not execute commands, call providers,
launch workloads or treat an untested production workflow as verified.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CONTENT_DIR = ROOT / "web/src/docs/content"
FENCE = re.compile(r"^(~~~|```)\s*([\w+-]*)\s*$\n([\s\S]*?)^\1\s*$", re.MULTILINE)


def validate_json(source: str) -> None:
    try:
        json.loads(source)
        return
    except json.JSONDecodeError:
        pass
    lines = [line for line in source.splitlines() if line.strip()]
    if len(lines) > 1:
        for line in lines:
            json.loads(line)
        return
    json.loads(source)


def validate_bash(source: str) -> None:
    executable = shutil.which("bash")
    if not executable:
        return
    with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False, encoding="utf-8") as handle:
        handle.write(source)
        name = handle.name
    try:
        result = subprocess.run([executable, "-n", name], text=True, capture_output=True, check=False)
        if result.returncode:
            raise ValueError(result.stderr.strip() or "bash syntax error")
    finally:
        Path(name).unlink(missing_ok=True)


def validate_javascript(source: str) -> None:
    executable = shutil.which("node")
    if not executable:
        return
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False, encoding="utf-8") as handle:
        handle.write(source)
        name = handle.name
    try:
        result = subprocess.run([executable, "--check", name], text=True, capture_output=True, check=False)
        if result.returncode:
            raise ValueError(result.stderr.strip() or "JavaScript syntax error")
    finally:
        Path(name).unlink(missing_ok=True)


def main() -> None:
    checked: Counter[str] = Counter()
    errors: list[str] = []
    for source_path in sorted(CONTENT_DIR.glob("*.md")):
        text = source_path.read_text(encoding="utf-8")
        for index, match in enumerate(FENCE.finditer(text), start=1):
            language = match.group(2).strip().lower() or "text"
            example = match.group(3)
            try:
                if language in {"python", "py"}:
                    ast.parse(example)
                    checked["python"] += 1
                elif language in {"json"}:
                    validate_json(example)
                    checked["json"] += 1
                elif language in {"bash", "sh", "shell"}:
                    validate_bash(example)
                    checked["bash"] += 1
                elif language in {"javascript", "js"}:
                    validate_javascript(example)
                    checked["javascript"] += 1
                elif language in {"powershell", "sshconfig", "text"}:
                    checked["display-only"] += 1
                else:
                    checked["unclassified"] += 1
            except Exception as error:  # report source and parser message safely
                errors.append(f"{source_path.name}: block {index} ({language}): {error}")
    if errors:
        print("\n".join(f"ERROR: {error}" for error in errors), file=sys.stderr)
        raise SystemExit(1)
    summary = ", ".join(f"{key}={value}" for key, value in sorted(checked.items()))
    print(f"Validated documentation code examples: {sum(checked.values())} blocks ({summary}).")


if __name__ == "__main__":
    main()
