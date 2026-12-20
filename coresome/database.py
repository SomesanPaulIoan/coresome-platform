from __future__ import annotations

import contextlib
import os
import queue
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterator

try:  # PostgreSQL is optional for SQLite-only development installations.
    import psycopg
    from psycopg import errors as pg_errors
except ImportError:  # pragma: no cover - exercised only without the driver
    psycopg = None  # type: ignore[assignment]
    pg_errors = None  # type: ignore[assignment]


class CompatRow(dict[str, Any]):
    """Mapping row compatible with both sqlite3.Row and dict access patterns."""

    def __init__(self, keys: tuple[str, ...], values: tuple[Any, ...]) -> None:
        super().__init__(zip(keys, values))
        self._values = values

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return self._values[key]
        if isinstance(key, slice):
            return self._values[key]
        return super().__getitem__(key)


def _compat_row_factory(cursor: Any):
    names = tuple(
        str(getattr(column, "name", column[0]))
        for column in (cursor.description or ())
    )

    def make_row(values: tuple[Any, ...]) -> CompatRow:
        return CompatRow(names, values)

    return make_row


def _translate_placeholders(sql: str) -> str:
    result: list[str] = []
    quote = ""
    index = 0
    while index < len(sql):
        character = sql[index]
        if quote:
            result.append(character)
            if character == quote:
                if index + 1 < len(sql) and sql[index + 1] == quote:
                    result.append(sql[index + 1])
                    index += 2
                    continue
                quote = ""
        elif character in {"'", '"'}:
            quote = character
            result.append(character)
        elif character == "?":
            result.append("%s")
        else:
            result.append(character)
        index += 1
    return "".join(result)


def _translate_postgres_sql(sql: str) -> str:
    stripped = sql.strip()
    lowered = stripped.lower()
    if lowered in {"pragma quick_check", "pragma integrity_check"}:
        return "SELECT 'ok' AS quick_check"
    if lowered == "pragma foreign_key_check":
        return "SELECT NULL AS table_name WHERE false"
    if re.match(r"^insert\s+or\s+replace\s+into\b", stripped, flags=re.IGNORECASE):
        raise RuntimeError(
            "PostgreSQL adapter does not accept ambiguous INSERT OR REPLACE statements"
        )
    ignore = re.match(
        r"^(\s*)insert\s+or\s+ignore\s+into\s+",
        stripped,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if ignore:
        body = stripped[ignore.end() :]
        semicolon = body.rstrip().endswith(";")
        if semicolon:
            body = body.rstrip()[:-1].rstrip()
        if not re.search(r"\bon\s+conflict\b", body, flags=re.IGNORECASE):
            body += " ON CONFLICT DO NOTHING"
        if semicolon:
            body += ";"
        sql = "INSERT INTO " + body
    sql = re.sub(
        r"strftime\s*\(\s*'%s'\s*,\s*'now'\s*\)",
        "FLOOR(EXTRACT(EPOCH FROM NOW()))::BIGINT",
        sql,
        flags=re.IGNORECASE,
    )
    sql = re.sub(r"\s+collate\s+nocase\b", "", sql, flags=re.IGNORECASE)
    return _translate_placeholders(sql)


def _split_postgres_script(sql: str) -> list[str]:
    """Split a PostgreSQL script while preserving $$ function bodies and quotes."""
    statements: list[str] = []
    buffer: list[str] = []
    quote = ""
    dollar_tag = ""
    line_comment = False
    block_comment = 0
    index = 0
    while index < len(sql):
        character = sql[index]
        following = sql[index + 1] if index + 1 < len(sql) else ""
        if line_comment:
            buffer.append(character)
            if character == "\n":
                line_comment = False
            index += 1
            continue
        if block_comment:
            buffer.append(character)
            if character == "/" and following == "*":
                buffer.append(following)
                block_comment += 1
                index += 2
                continue
            if character == "*" and following == "/":
                buffer.append(following)
                block_comment -= 1
                index += 2
                continue
            index += 1
            continue
        if dollar_tag:
            buffer.append(character)
            if sql.startswith(dollar_tag, index):
                tail = dollar_tag[1:]
                buffer.extend(tail)
                index += len(dollar_tag)
                dollar_tag = ""
                continue
            index += 1
            continue
        if quote:
            buffer.append(character)
            if character == quote:
                if following == quote:
                    buffer.append(following)
                    index += 2
                    continue
                quote = ""
            index += 1
            continue
        if character == "-" and following == "-":
            buffer.extend((character, following))
            line_comment = True
            index += 2
            continue
        if character == "/" and following == "*":
            buffer.extend((character, following))
            block_comment = 1
            index += 2
            continue
        if character in {"'", '"'}:
            quote = character
            buffer.append(character)
            index += 1
            continue
        if character == "$":
            match = re.match(r"\$[A-Za-z_0-9]*\$", sql[index:])
            if match:
                dollar_tag = match.group(0)
                buffer.append(dollar_tag)
                index += len(dollar_tag)
                continue
        if character == ";":
            statement = "".join(buffer).strip()
            if statement:
                statements.append(statement)
            buffer = []
            index += 1
            continue
        buffer.append(character)
        index += 1
    tail = "".join(buffer).strip()
    if tail:
        statements.append(tail)
    return statements


class PostgresPool:
    def __init__(self, dsn: str, *, maximum: int = 32) -> None:
        if psycopg is None:
            raise RuntimeError(
                "PostgreSQL support requires the psycopg package (psycopg[binary,pool])"
            )
        self.dsn = dsn
        self.maximum = max(1, int(maximum))
        self._idle: queue.LifoQueue[Any] = queue.LifoQueue(maxsize=self.maximum)
        self._lock = threading.Lock()
        self._created = 0

    def _new_connection(self) -> Any:
        return psycopg.connect(
            self.dsn,
            autocommit=True,
            row_factory=_compat_row_factory,
            connect_timeout=10,
        )

    def acquire(self) -> Any:
        while True:
            try:
                raw = self._idle.get_nowait()
            except queue.Empty:
                raw = None
                with self._lock:
                    if self._created < self.maximum:
                        self._created += 1
                        create = True
                    else:
                        create = False
                if create:
                    try:
                        return self._new_connection()
                    except BaseException:
                        with self._lock:
                            self._created -= 1
                        raise
                try:
                    raw = self._idle.get(timeout=120)
                except queue.Empty as error:
                    raise sqlite3.OperationalError(
                        "PostgreSQL connection pool exhausted"
                    ) from error
            if raw.closed or getattr(raw, "broken", False):
                with self._lock:
                    self._created -= 1
                continue
            return raw

    def release(self, raw: Any) -> None:
        if raw.closed or getattr(raw, "broken", False):
            with self._lock:
                self._created -= 1
            return
        if int(raw.info.transaction_status) != 0:
            try:
                raw.execute("ROLLBACK")
            except Exception:
                try:
                    raw.close()
                except Exception:
                    pass
                with self._lock:
                    self._created -= 1
                return
        try:
            self._idle.put_nowait(raw)
        except queue.Full:
            raw.close()
            with self._lock:
                self._created -= 1

    def close(self) -> None:
        while True:
            try:
                raw = self._idle.get_nowait()
            except queue.Empty:
                return
            raw.close()
            with self._lock:
                self._created -= 1


class PostgresConnection:
    def __init__(self, raw: Any, pool: PostgresPool) -> None:
        self.raw = raw
        self._pool = pool
        self._closed = False

    @property
    def in_transaction(self) -> bool:
        return int(self.raw.info.transaction_status) != 0

    def execute(self, sql: str, parameters: Any = ()) -> Any:
        if self._closed:
            raise sqlite3.ProgrammingError("PostgreSQL connection is closed")
        translated = _translate_postgres_sql(sql)
        # psycopg only performs placeholder interpolation when a parameter
        # object is supplied. Passing None preserves literal percent signs in
        # DDL and CHECK constraints during migrations.
        values: Any = None
        if parameters is not None:
            try:
                has_parameters = len(parameters) > 0
            except TypeError:
                has_parameters = True
            if has_parameters:
                values = parameters
        try:
            return self.raw.execute(translated, values)
        except Exception as error:
            if pg_errors is not None and isinstance(error, pg_errors.IntegrityError):
                raise sqlite3.IntegrityError(str(error)) from error
            if pg_errors is not None and isinstance(
                error, (pg_errors.UndefinedTable, pg_errors.UndefinedColumn)
            ):
                raise sqlite3.OperationalError(str(error)) from error
            raise

    def begin(self, *, immediate: bool) -> None:
        self.execute("BEGIN")
        if immediate:
            # PostgreSQL has no BEGIN IMMEDIATE. A database-scoped advisory
            # transaction lock preserves SQLite's serialized writer contract
            # while allowing multiple read transactions concurrently.
            self.execute(
                "SELECT pg_advisory_xact_lock(hashtext(current_database())::bigint)"
            )

    def commit(self) -> None:
        if self.in_transaction:
            self.execute("COMMIT")

    def rollback(self) -> None:
        if self.in_transaction:
            self.execute("ROLLBACK")

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._pool.release(self.raw)


class Database:
    def __init__(
        self,
        path: str | Path,
        migrations_dir: str | Path,
        *,
        postgres_migrations_dir: str | Path | None = None,
        postgres_pool_max: int | None = None,
    ) -> None:
        direct_dsn = str(path) if str(path).startswith(("postgresql://", "postgres://")) else ""
        env_dsn = os.environ.get("CORESOME_DATABASE_URL", "").strip()
        dsn_file = os.environ.get("CORESOME_DATABASE_URL_FILE", "").strip()
        file_dsn = ""
        if not direct_dsn and not env_dsn and dsn_file:
            secret_path = Path(dsn_file)
            try:
                info = secret_path.stat()
            except OSError as error:
                raise RuntimeError("CORESOME_DATABASE_URL_FILE is unavailable") from error
            if info.st_mode & 0o007:
                raise RuntimeError(
                    "CORESOME_DATABASE_URL_FILE must not be accessible to other users"
                )
            file_dsn = secret_path.read_text(encoding="utf-8").strip()
        self.postgres_dsn = direct_dsn or env_dsn or file_dsn
        self.backend = "postgresql" if self.postgres_dsn else "sqlite"
        self.path = Path(path) if self.backend == "sqlite" else Path(".")
        self.migrations_dir = Path(migrations_dir)
        default_pg_dir = self.migrations_dir / "postgres"
        self.postgres_migrations_dir = Path(
            postgres_migrations_dir
            or os.environ.get("CORESOME_POSTGRES_MIGRATIONS_DIR")
            or default_pg_dir
        )
        self._postgres_pool: PostgresPool | None = None
        self._postgres_pool_lock = threading.Lock()
        self._postgres_pool_max = int(
            postgres_pool_max
            or os.environ.get("CORESOME_POSTGRES_POOL_MAX", "32")
        )
        if self.backend == "sqlite":
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def _pool(self) -> PostgresPool:
        if self._postgres_pool is None:
            with self._postgres_pool_lock:
                if self._postgres_pool is None:
                    self._postgres_pool = PostgresPool(
                        self.postgres_dsn, maximum=self._postgres_pool_max
                    )
        return self._postgres_pool

    def connect(self) -> Any:
        if self.backend == "postgresql":
            pool = self._pool()
            return PostgresConnection(pool.acquire(), pool)
        connection = sqlite3.connect(
            self.path,
            timeout=10,
            isolation_level=None,
            check_same_thread=False,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA synchronous = FULL")
        connection.execute("PRAGMA wal_autocheckpoint = 1000")
        return connection

    def close(self) -> None:
        if self._postgres_pool is not None:
            self._postgres_pool.close()

    @contextlib.contextmanager
    def transaction(
        self, connection: Any, *, immediate: bool = True
    ) -> Iterator[Any]:
        if self.backend == "postgresql":
            postgres = connection
            assert isinstance(postgres, PostgresConnection)
            postgres.begin(immediate=immediate)
            try:
                yield postgres
            except BaseException:
                postgres.rollback()
                raise
            else:
                postgres.commit()
            return
        connection.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        try:
            yield connection
        except BaseException:
            connection.execute("ROLLBACK")
            raise
        else:
            connection.execute("COMMIT")

    def _migrate_sqlite(self) -> list[str]:
        applied: list[str] = []
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at REAL NOT NULL
                )
                """
            )
            versions = {
                row["version"]
                for row in connection.execute(
                    "SELECT version FROM schema_migrations"
                ).fetchall()
            }
            for migration in sorted(self.migrations_dir.glob("*.sql")):
                version = migration.stem
                if version in versions:
                    continue
                sql = migration.read_text(encoding="utf-8")
                escaped = version.replace("'", "''")
                try:
                    connection.executescript(
                        "BEGIN IMMEDIATE;\n"
                        + sql
                        + "\nINSERT INTO schema_migrations(version, applied_at) "
                        + f"VALUES ('{escaped}', strftime('%s','now'));\nCOMMIT;"
                    )
                except BaseException:
                    if connection.in_transaction:
                        connection.execute("ROLLBACK")
                    raise
                applied.append(version)
        return applied

    def _migrate_postgresql(self) -> list[str]:
        migration_dir = self.postgres_migrations_dir
        baseline = migration_dir / "001_baseline.sql"
        if not baseline.is_file():
            raise RuntimeError(
                f"PostgreSQL baseline migration is missing: {baseline}"
            )
        applied: list[str] = []
        connection = self.connect()
        try:
            migration_table = connection.execute(
                """
                SELECT table_name FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name = 'schema_migrations'
                """
            ).fetchone()
            if migration_table is None:
                # PostgreSQL checks CREATE privilege even for IF NOT EXISTS.
                # Controlled cutovers grant the application role DML only, so
                # probe first and avoid requiring schema ownership at startup.
                connection.execute(
                    """
                    CREATE TABLE schema_migrations (
                        version TEXT PRIMARY KEY,
                        applied_at DOUBLE PRECISION NOT NULL
                    )
                    """
                )
            versions = {
                str(row["version"])
                for row in connection.execute(
                    "SELECT version FROM schema_migrations"
                ).fetchall()
            }
            baseline_version = "postgres:" + baseline.stem
            if baseline_version not in versions:
                baseline_sql = baseline.read_text(encoding="utf-8")
                expected_tables = set(
                    re.findall(
                        r'CREATE\s+TABLE\s+"([^"]+)"',
                        baseline_sql,
                        flags=re.IGNORECASE,
                    )
                )
                existing_tables = {
                    str(row["table_name"])
                    for row in connection.execute(
                        """
                        SELECT table_name FROM information_schema.tables
                        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                          AND table_name <> 'schema_migrations'
                        """
                    ).fetchall()
                }
                if existing_tables and expected_tables.issubset(existing_tables):
                    # The controlled cutover importer creates and validates the
                    # complete schema before the service starts. Record the
                    # baseline only after proving every expected table exists.
                    with self.transaction(connection):
                        connection.execute(
                            "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                            (baseline_version, time.time()),
                        )
                    versions.add(baseline_version)
                elif existing_tables:
                    missing = sorted(expected_tables - existing_tables)
                    raise RuntimeError(
                        "PostgreSQL schema is incomplete; missing baseline tables: "
                        + ", ".join(missing[:12])
                    )
                else:
                    with self.transaction(connection):
                        for statement in _split_postgres_script(baseline_sql):
                            connection.execute(statement)
                        connection.execute(
                            "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                            (baseline_version, time.time()),
                        )
                    versions.add(baseline_version)
                    applied.append(baseline_version)
            for migration in sorted(migration_dir.glob("*.sql")):
                if migration.name == baseline.name:
                    continue
                version = "postgres:" + migration.stem
                if version in versions:
                    continue
                script = migration.read_text(encoding="utf-8")
                with self.transaction(connection):
                    for statement in _split_postgres_script(script):
                        connection.execute(statement)
                    connection.execute(
                        "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                        (version, time.time()),
                    )
                applied.append(version)
        finally:
            connection.close()
        return applied

    def migrate(self) -> list[str]:
        if self.backend == "postgresql":
            return self._migrate_postgresql()
        return self._migrate_sqlite()
