"""Storage commitments for host model artifacts coordinated by the scheduler."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .model_cache import CACHE_ID_RE, ModelCacheError, manifest_identity, validate_manifest

STAGING_HEADROOM_BYTES = 64 * 1024**2


def approved_cache_manifest(directory: str, cache_id: str) -> dict[str, Any]:
    if not directory or not CACHE_ID_RE.fullmatch(cache_id):
        raise ModelCacheError("artifact has no approved model cache manifest")
    root = Path(directory)
    source = root / (cache_id + ".json")
    if not root.is_absolute() or source.is_symlink() or not source.is_file():
        raise ModelCacheError("artifact has no approved model cache manifest")
    try:
        manifest = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ModelCacheError("approved model cache manifest could not be read") from error
    if not isinstance(manifest, dict) or manifest.get("cache_id") != cache_id:
        raise ModelCacheError("model cache manifest does not match the requested artifact")
    checked = validate_manifest(manifest, budget_bytes=512 * 1024**3)
    if checked["total_bytes"] <= 0:
        raise ModelCacheError("a model cache lease requires a nonempty artifact")
    return {
        "cache_id": cache_id,
        "revision": checked["revision"],
        "manifest_sha256": manifest_identity(manifest),
        "artifact_bytes": checked["total_bytes"],
        # The downloader writes directly into staging and publishes by rename.
        # It never extracts archives or creates a second complete copy.
        "reserved_bytes": checked["total_bytes"] + max(
            STAGING_HEADROOM_BYTES, checked["files"] * 8 * 1024,
        ),
    }


def outstanding_cache_bytes(connection, host_id: str) -> int:
    return int(connection.execute(
        """
        SELECT COALESCE(SUM(reserved_bytes), 0)
        FROM model_cache_storage_reservations
        WHERE host_id = ? AND released_at IS NULL
        """,
        (host_id,),
    ).fetchone()[0])


def pending_model_evictions(connection, host_id: str) -> set[str]:
    rows = connection.execute(
        """
        SELECT payload_json FROM commands
        WHERE host_id = ? AND kind = 'model_cache_cleanup'
          AND state IN ('pending', 'inflight')
        """,
        (host_id,),
    ).fetchall()
    return {cache_id for row in rows for cache_id in json.loads(row["payload_json"]).get("cache_ids", [])}


def release_finished_cache_jobs(connection, host_id: str, finished: list[str], now: float) -> None:
    for command_id in set(finished):
        connection.execute(
            """
            UPDATE model_cache_storage_reservations SET released_at = ?
            WHERE host_id = ? AND command_id = ? AND released_at IS NULL
              AND EXISTS (
                SELECT 1 FROM commands
                WHERE id = ? AND state IN ('completed', 'failed')
              )
            """,
            (now, host_id, command_id, command_id),
        )


def expire_unclaimed_cache_jobs(connection, now: float, host_id: str | None = None) -> None:
    # An inflight command may have written, even when its transport timed out.
    # Only a fresh paired filesystem sample can release those reservations.
    scope = " AND r.host_id = ?" if host_id is not None else ""
    params = (now, host_id) if host_id is not None else (now,)
    rows = connection.execute(
        """
        SELECT r.command_id FROM model_cache_storage_reservations r
        JOIN commands c ON c.id = r.command_id
        WHERE r.released_at IS NULL AND r.expires_at <= ?
          AND c.state = 'pending' AND c.attempts = 0 AND c.claimed_at IS NULL
        """ + scope,
        params,
    ).fetchall()
    for row in rows:
        command_id = row["command_id"]
        connection.execute(
            """
            UPDATE commands SET state = 'cancelled', completed_at = ?, error = ?
            WHERE id = ?
            """,
            (now, "Model cache reservation expired before the host claimed it", command_id),
        )
        connection.execute(
            "UPDATE model_cache_storage_reservations SET released_at = ? WHERE command_id = ?",
            (now, command_id),
        )
