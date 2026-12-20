#!/usr/bin/env python3
"""Generate PostgreSQL baseline migrations from the validated SQLite schema.

The generated SQL is static and checked in. Production must never derive DDL
from a live SQLite database at service startup.
"""

from __future__ import annotations

import hashlib
import importlib.util
import re
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[2]


def _load_rehearsal():
    path = ROOT / "scripts" / "phase4" / "postgres_rehearsal.py"
    spec = importlib.util.spec_from_file_location("coresome_postgres_rehearsal", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load PostgreSQL rehearsal converter")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REHEARSAL = _load_rehearsal()


def split_top_level(value: str) -> list[str]:
    parts: list[str] = []
    start = 0
    depth = 0
    quote = ""
    index = 0
    while index < len(value):
        character = value[index]
        if quote:
            if character == quote:
                if index + 1 < len(value) and value[index + 1] == quote:
                    index += 2
                    continue
                quote = ""
        elif character in {"'", '"'}:
            quote = character
        elif character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
        elif character == "," and depth == 0:
            parts.append(value[start:index])
            start = index + 1
        index += 1
    parts.append(value[start:])
    return parts


def table_body(create_sql: str) -> str:
    opening = create_sql.find("(")
    closing = create_sql.rfind(")")
    if opening < 0 or closing <= opening:
        raise RuntimeError("unexpected SQLite CREATE TABLE statement")
    return create_sql[opening + 1 : closing]


def extract_checks(create_sql: str) -> list[str]:
    text = table_body(create_sql)
    expressions: list[str] = []
    for match in re.finditer(r"\bCHECK\s*\(", text, flags=re.IGNORECASE):
        opening = text.find("(", match.start())
        depth = 0
        quote = ""
        index = opening
        while index < len(text):
            character = text[index]
            if quote:
                if character == quote:
                    if index + 1 < len(text) and text[index + 1] == quote:
                        index += 2
                        continue
                    quote = ""
            elif character in {"'", '"'}:
                quote = character
            elif character == "(":
                depth += 1
            elif character == ")":
                depth -= 1
                if depth == 0:
                    expression = text[opening + 1 : index].strip()
                    if expression and expression not in expressions:
                        expressions.append(expression)
                    break
            index += 1
    return expressions


def postgres_triggers(service: str) -> str:
    if service == "control":
        return r'''
CREATE OR REPLACE FUNCTION coresome_append_only()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% is append-only', TG_TABLE_NAME USING ERRCODE = '55000';
END;
$$;

CREATE TRIGGER gpu_sanitization_evidence_append_only
BEFORE UPDATE OR DELETE ON gpu_sanitization_evidence
FOR EACH ROW EXECUTE FUNCTION coresome_append_only();
'''.strip()
    if service != "commercial":
        return ""
    return r'''
CREATE OR REPLACE FUNCTION coresome_append_only()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION '% is append-only', TG_TABLE_NAME USING ERRCODE = '55000';
END;
$$;

CREATE OR REPLACE FUNCTION coresome_payment_quote_immutable()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.user_id IS DISTINCT FROM OLD.user_id
     OR NEW.billing_profile_id IS DISTINCT FROM OLD.billing_profile_id
     OR NEW.merchant_reference IS DISTINCT FROM OLD.merchant_reference
     OR NEW.requested_credit_minor IS DISTINCT FROM OLD.requested_credit_minor
     OR NEW.credit_amount_units IS DISTINCT FROM OLD.credit_amount_units
     OR NEW.checkout_currency IS DISTINCT FROM OLD.checkout_currency
     OR NEW.checkout_subtotal_minor IS DISTINCT FROM OLD.checkout_subtotal_minor
     OR NEW.checkout_tax_minor IS DISTINCT FROM OLD.checkout_tax_minor
     OR NEW.checkout_total_minor IS DISTINCT FROM OLD.checkout_total_minor
     OR NEW.tax_policy_id IS DISTINCT FROM OLD.tax_policy_id
     OR NEW.tax_treatment IS DISTINCT FROM OLD.tax_treatment
     OR NEW.tax_rate_basis_points IS DISTINCT FROM OLD.tax_rate_basis_points
     OR NEW.tax_inclusive IS DISTINCT FROM OLD.tax_inclusive
     OR NEW.reverse_charge IS DISTINCT FROM OLD.reverse_charge
     OR NEW.fx_rate_units IS DISTINCT FROM OLD.fx_rate_units
     OR NEW.fx_rate_decimal IS DISTINCT FROM OLD.fx_rate_decimal
     OR NEW.fx_publication_date IS DISTINCT FROM OLD.fx_publication_date
     OR NEW.fx_retrieved_at IS DISTINCT FROM OLD.fx_retrieved_at
     OR NEW.fx_source_url IS DISTINCT FROM OLD.fx_source_url
     OR NEW.quote_expires_at IS DISTINCT FROM OLD.quote_expires_at
     OR NEW.billing_snapshot_json IS DISTINCT FROM OLD.billing_snapshot_json
     OR NEW.terms_version IS DISTINCT FROM OLD.terms_version
     OR NEW.terms_accepted_at IS DISTINCT FROM OLD.terms_accepted_at
     OR NEW.privacy_version IS DISTINCT FROM OLD.privacy_version
     OR NEW.privacy_acknowledged_at IS DISTINCT FROM OLD.privacy_acknowledged_at
  THEN
    RAISE EXCEPTION 'payment order quote is immutable' USING ERRCODE = '55000';
  END IF;
  RETURN NEW;
END;
$$;

CREATE TRIGGER payment_orders_quote_immutable
BEFORE UPDATE ON payment_orders
FOR EACH ROW EXECUTE FUNCTION coresome_payment_quote_immutable();
CREATE TRIGGER payment_orders_no_delete
BEFORE DELETE ON payment_orders
FOR EACH ROW EXECUTE FUNCTION coresome_append_only();
CREATE TRIGGER payment_order_events_append_only
BEFORE UPDATE OR DELETE ON payment_order_events
FOR EACH ROW EXECUTE FUNCTION coresome_append_only();
CREATE TRIGGER real_credit_ledger_append_only
BEFORE UPDATE OR DELETE ON real_credit_ledger
FOR EACH ROW EXECUTE FUNCTION coresome_append_only();
CREATE TRIGGER invoice_events_append_only
BEFORE UPDATE OR DELETE ON invoice_events
FOR EACH ROW EXECUTE FUNCTION coresome_append_only();
'''.strip()


def sql_value(value: object, column: str) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bytes):
        return "decode('" + value.hex() + "','hex')"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        if column.endswith("_at") and abs(value - int(time.time())) < 370 * 86400:
            return "FLOOR(EXTRACT(EPOCH FROM NOW()))::BIGINT"
        return str(value)
    if isinstance(value, float):
        if column.endswith("_at") and abs(value - time.time()) < 370 * 86400:
            return "FLOOR(EXTRACT(EPOCH FROM NOW()))::BIGINT"
        return repr(value)
    text = str(value)
    return "'" + text.replace("'", "''") + "'"


def seed_statements(connection: sqlite3.Connection, tables: list[str]) -> list[str]:
    statements: list[str] = []
    for table in tables:
        columns = [str(row[1]) for row in REHEARSAL.table_columns(connection, table)]
        if not columns:
            continue
        rows = connection.execute(
            "SELECT "
            + ", ".join('"' + column.replace('"', '""') + '"' for column in columns)
            + ' FROM "'
            + table.replace('"', '""')
            + '"'
        ).fetchall()
        for row in rows:
            values = ", ".join(
                sql_value(row[index], columns[index])
                for index in range(len(columns))
            )
            statements.append(
                'INSERT INTO "'
                + table.replace('"', '""')
                + '" ('
                + ", ".join('"' + column.replace('"', '""') + '"' for column in columns)
                + ") VALUES ("
                + values
                + ") ON CONFLICT DO NOTHING"
            )
    return statements


def generate(service: str, migrations_dir: Path) -> str:
    temporary = tempfile.TemporaryDirectory()
    try:
        connection = sqlite3.connect(Path(temporary.name) / f"{service}.db")
        connection.row_factory = sqlite3.Row
        for migration in sorted(migrations_dir.glob("*.sql")):
            connection.executescript(migration.read_text(encoding="utf-8"))
        tables = [
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' AND name <> 'schema_migrations' ORDER BY name"
            ).fetchall()
        ]
        parts = [
            f"-- PostgreSQL baseline generated from the validated {service} SQLite schema.",
            "-- Generated by scripts/phase5/generate_postgres_baselines.py.",
        ]
        identities: list[tuple[str, str]] = []
        seeds: list[str] = []
        constraints: list[str] = []
        indexes: list[str] = []
        for table in tables:
            create_sql, identity = REHEARSAL.create_table_sql(connection, table)
            parts.append(create_sql + ";")
            if identity:
                identities.append((table, identity))
            original_sql = str(
                connection.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)
                ).fetchone()[0]
            )
            for index, expression in enumerate(extract_checks(original_sql)):
                name = "chk_" + hashlib.sha256(
                    f"{table}:{index}:{expression}".encode("utf-8")
                ).hexdigest()[:16]
                constraints.append(
                    f'ALTER TABLE "{table}" ADD CONSTRAINT "{name}" CHECK ({expression})'
                )
            constraints.extend(REHEARSAL.foreign_key_statements(connection, table))
            indexes.extend(REHEARSAL.index_statements(connection, table))
        parts.extend(statement + ";" for statement in seed_statements(connection, tables))
        parts.extend(statement + ";" for statement in constraints)
        parts.extend(statement + ";" for statement in indexes)
        for table, identity in identities:
            parts.append(
                "SELECT setval(pg_get_serial_sequence('public."
                + table
                + "', '"
                + identity
                + "'), COALESCE(MAX(\""
                + identity
                + "\"), 1), COUNT(*) > 0) FROM "
                + table
                + ";"
            )
        triggers = postgres_triggers(service)
        if triggers:
            parts.append(triggers)
        connection.close()
        return "\n".join(parts).rstrip() + "\n"
    finally:
        temporary.cleanup()


def main() -> int:
    targets = {
        "control": ROOT / "migrations",
        "commercial": ROOT / "commercial" / "migrations",
        "gateway": ROOT / "gateway" / "migrations",
    }
    for service, migrations_dir in targets.items():
        output_dir = migrations_dir / "postgres"
        output_dir.mkdir(parents=True, exist_ok=True)
        output = output_dir / "001_baseline.sql"
        output.write_text(generate(service, migrations_dir), encoding="utf-8")
        print(f"generated {output.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
