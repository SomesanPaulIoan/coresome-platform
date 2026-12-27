#!/usr/bin/env python3
"""Validate local instruction and chat datasets without importing training libraries."""

import argparse
import csv
import hashlib
import io
import json
import os
import stat
from pathlib import Path


MAX_BYTES = 16 * 1024**2
MAX_RECORDS = 10000
MAX_CHARS = 10000


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field.")
        result[key] = value
    return result


def _load_json(content):
    return json.loads(content, object_pairs_hook=_json_object)


def _rows(content, suffix):
    if suffix == ".json":
        rows = _load_json(content)
        if not isinstance(rows, list):
            raise ValueError("JSON datasets must contain a top-level array of records.")
        return enumerate(rows, 1)
    if suffix == ".jsonl":
        def lines():
            for number, line in enumerate(io.StringIO(content), 1):
                if not line.strip():
                    continue
                try:
                    yield number, _load_json(line)
                except (ValueError, RecursionError):
                    yield number, None
        return lines()
    if suffix == ".csv":
        reader = csv.DictReader(io.StringIO(content, newline=""), strict=True)
        names = reader.fieldnames or []
        if not 1 <= len(names) <= 64 or not all(names) or len(names) != len(set(names)):
            raise ValueError("CSV needs unique, non-empty column names.")
        return ((reader.line_num, row if None not in row else None) for row in reader)
    raise ValueError("Choose a JSON, JSONL or CSV file.")


def _text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_CHARS:
        raise ValueError("Required text is empty or over its length limit.")
    if "\x00" in value or any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        raise ValueError("Text contains an invalid Unicode character.")
    return value.strip()


def _messages(row, columns):
    if not isinstance(row, dict):
        raise ValueError("Invalid record structure.")
    if "messages" in row:
        if columns:
            raise ValueError("Column mapping applies to instruction records.")
        messages = row["messages"]
    else:
        instruction, response = columns or ("instruction", "output")
        prompt = _text(row.get(instruction))
        if not columns and row.get("input"):
            prompt = _text(prompt + "\n\n" + _text(row["input"]))
        messages = [{"role": "user", "content": prompt}, {"role": "assistant", "content": row.get(response)}]
    if not isinstance(messages, list) or not 2 <= len(messages) <= 20:
        raise ValueError("A chat record requires two to 20 text messages.")
    normalized = []
    for message in messages:
        if not isinstance(message, dict) or set(message) != {"role", "content"}:
            raise ValueError("Messages may contain only a role and content.")
        normalized.append({"role": message["role"], "content": _text(message["content"])})
    roles = [message["role"] for message in normalized]
    turns = roles[1:] if roles[0] == "system" else roles
    if not turns or turns != ["user", "assistant"] * (len(turns) // 2):
        raise ValueError("Use alternating user and assistant messages ending with an assistant answer.")
    if sum(len(message["content"]) for message in normalized) > MAX_CHARS:
        raise ValueError("A record is limited to 10,000 characters.")
    return normalized


def load_dataset(path, *, columns=None, validation_percent=10, seed=42):
    path = Path(path)
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("Choose a regular local dataset file.")
        raw = source.read(MAX_BYTES + 1)
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("Choose a non-empty dataset up to 16 MiB.")
    if type(validation_percent) is not int or not 0 <= validation_percent <= 40:
        raise ValueError("Validation percentage must be between zero and 40.")
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("Seed must be an integer between 0 and 2147483647.")
    unique = {}
    invalid = []
    invalid_count = duplicates = records = 0
    try:
        for line, row in _rows(raw.decode("utf-8-sig"), path.suffix.lower()):
            records += 1
            if records > MAX_RECORDS:
                raise ValueError("Use a dataset with up to 10,000 records.")
            try:
                messages = _messages(row, columns)
                serialized = json.dumps(messages, sort_keys=True, ensure_ascii=False).encode("utf-8")
            except ValueError as error:
                invalid_count += 1
                if len(invalid) < 20:
                    invalid.append({"record_or_line": line, "reason": str(error)})
                continue
            identity = hashlib.sha256(serialized).hexdigest()
            if identity in unique:
                duplicates += 1
            else:
                unique[identity] = messages
    except (csv.Error, RecursionError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("The dataset cannot be decoded as valid UTF-8 JSON, JSONL or CSV.") from error
    order = sorted(unique, key=lambda digest: hashlib.sha256(f"{seed}:{digest}".encode()).digest())
    evaluation_count = min(len(order) - 1, max(1, round(len(order) * validation_percent / 100))) if validation_percent and len(order) > 1 else 0
    validation = [unique[key] for key in order[:evaluation_count]]
    training = [unique[key] for key in order[evaluation_count:]]
    return training, validation, {
        "sha256": hashlib.sha256(raw).hexdigest(), "records": records, "unique_valid": len(unique),
        "duplicates": duplicates, "invalid": invalid_count, "invalid_examples": invalid,
        "training_rows": len(training), "validation_rows": len(validation),
    }


def rendered_chat_rows(tokenizer, chats):
    """Render the training template and measure untruncated tokens in bounded batches."""
    rows = [{"text": tokenizer.apply_chat_template(chat, tokenize=False, enable_thinking=False)}
            for chat in chats]
    lengths = []
    for offset in range(0, len(rows), 128):
        batch = rows[offset:offset + 128]
        encoded = tokenizer([row["text"] for row in batch], add_special_tokens=False)["input_ids"]
        lengths.extend(map(len, encoded))
    return rows, lengths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--columns", nargs=2, metavar=("INSTRUCTION", "RESPONSE"))
    parser.add_argument("--validation-percent", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--preview", type=int, choices=range(6), default=0)
    args = parser.parse_args()
    try:
        train, _, report = load_dataset(args.dataset, columns=args.columns,
                                        validation_percent=args.validation_percent, seed=args.seed)
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    if args.preview:
        report["preview"] = train[:args.preview]
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report["invalid"]) or not train)


if __name__ == "__main__":
    raise SystemExit(main())
