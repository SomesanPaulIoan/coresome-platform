"""Constrained file operations rooted at the encrypted customer workspace.

The gateway executes this trusted helper over the workload's existing SSH
service. Requests and responses use one JSON header plus an optional raw file
stream; customer data is never staged on the control-plane VPS.
"""

from __future__ import annotations

import base64
import errno
import fcntl
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import sys
import time
from pathlib import Path
from typing import Any, BinaryIO


WORKSPACE = Path("/workspace")
TRANSFER_DIRECTORY = ".coresome-transfers"
MAX_PATH_BYTES = 4096
MAX_REQUEST_BYTES = 65_536
MAX_LIST_ENTRIES = 5_000
MAX_SEARCH_ENTRIES = 5_000
MAX_SEARCH_DEPTH = 8
MAX_SEARCH_SECONDS = 10.0
MAX_RECURSIVE_ENTRIES = 50_000
UPLOAD_ID_RE = re.compile(r"^[a-f0-9]{32}$")
COPY_CHUNK = 1024 * 1024


class BridgeError(RuntimeError):
    def __init__(self, code: str, message: str, **details: Any) -> None:
        super().__init__(message)
        self.code = code
        self.details = details


def _json_line(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=True, separators=(",", ":")) + "\n"
    ).encode("ascii")


def _send(value: object) -> None:
    sys.stdout.buffer.write(_json_line(value))
    sys.stdout.buffer.flush()


def _error(code: str, message: str, **details: Any) -> dict[str, Any]:
    return {"ok": False, "error": code, "message": message, "details": details}


def _parts(value: object) -> tuple[str, ...]:
    if not isinstance(value, str):
        raise BridgeError("INVALID_PATH", "A workspace path is required")
    if "\x00" in value:
        raise BridgeError("INVALID_PATH", "The path contains a null byte")
    try:
        encoded = value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise BridgeError("INVALID_PATH", "The path is not valid UTF-8") from error
    if len(encoded) > MAX_PATH_BYTES:
        raise BridgeError("INVALID_PATH", "The path is too long")
    if not value.startswith("/"):
        value = "/" + value
    parts: list[str] = []
    for part in value.split("/"):
        if part in {"", "."}:
            continue
        if part == "..":
            raise BridgeError(
                "PATH_ESCAPE", "Parent-directory traversal is not allowed"
            )
        if "\x00" in part:
            raise BridgeError("INVALID_PATH", "The path contains a null byte")
        parts.append(part)
    if parts and parts[0] == TRANSFER_DIRECTORY:
        raise BridgeError(
            "RESERVED_PATH",
            "The internal transfer directory is not accessible",
        )
    if len(parts) > 128:
        raise BridgeError("INVALID_PATH", "The path is too deeply nested")
    return tuple(parts)


def _display_path(parts: tuple[str, ...]) -> str:
    return "/" + "/".join(parts)


def _open_root() -> int:
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC
    try:
        root = os.open(WORKSPACE, flags | os.O_NOFOLLOW)
    except OSError as error:
        raise BridgeError(
            "WORKSPACE_UNAVAILABLE", "The encrypted workspace is unavailable"
        ) from error
    if os.fstat(root).st_uid not in {0, os.getuid()}:
        os.close(root)
        raise BridgeError("WORKSPACE_UNAVAILABLE", "Workspace ownership is invalid")
    return root


def _open_dir_at(parent_fd: int, name: str) -> int:
    flags = (
        os.O_RDONLY
        | os.O_DIRECTORY
        | os.O_NOFOLLOW
        | os.O_CLOEXEC
    )
    try:
        return os.open(name, flags, dir_fd=parent_fd)
    except OSError as error:
        if error.errno in {errno.ENOENT, errno.ENOTDIR, errno.ELOOP}:
            raise BridgeError(
                "NOT_FOUND", "The requested workspace folder does not exist"
            ) from error
        raise BridgeError(
            "PERMISSION_DENIED", "The workspace folder is not accessible"
        ) from error


def _open_parent(root_fd: int, parts: tuple[str, ...]) -> tuple[int, str]:
    if not parts:
        raise BridgeError(
            "INVALID_OPERATION", "The workspace root cannot be modified"
        )
    current = os.dup(root_fd)
    try:
        for component in parts[:-1]:
            following = _open_dir_at(current, component)
            os.close(current)
            current = following
    except BaseException:
        os.close(current)
        raise
    return current, parts[-1]


def _open_directory(root_fd: int, parts: tuple[str, ...]) -> int:
    current = os.dup(root_fd)
    try:
        for component in parts:
            following = _open_dir_at(current, component)
            os.close(current)
            current = following
        return current
    except BaseException:
        os.close(current)
        raise


def _entry_for(name: str, info: os.stat_result) -> dict[str, Any]:
    mode = info.st_mode
    if stat.S_ISREG(mode):
        kind = "file"
    elif stat.S_ISDIR(mode):
        kind = "directory"
    elif stat.S_ISLNK(mode):
        kind = "symlink"
    else:
        kind = "other"
    try:
        display = name.encode("utf-8", "strict").decode("utf-8")
        direct_name = display
        unavailable = False
    except UnicodeEncodeError:
        display = name.encode("utf-8", "replace").decode("utf-8")
        direct_name = ""
        unavailable = True
    return {
        "name": direct_name,
        "display_name": display,
        "path": direct_name,
        "type": kind,
        "size": int(info.st_size),
        "modified_at": float(info.st_mtime),
        "created_at": float(info.st_ctime),
        "mode": stat.S_IMODE(mode),
        "unavailable": unavailable,
    }


def _usage(root_fd: int) -> dict[str, Any]:
    filesystem = os.fstatvfs(root_fd)
    total = int(filesystem.f_blocks * filesystem.f_frsize)
    free = int(filesystem.f_bavail * filesystem.f_frsize)
    used_by_customer = max(0, int((filesystem.f_blocks - filesystem.f_bfree) * filesystem.f_frsize))
    return {
        "total_bytes": total,
        "free_bytes": free,
        "used_bytes": used_by_customer,
        "reserved_bytes": max(0, used_by_customer - (total - free)),
        "block_size": int(filesystem.f_frsize),
    }


def _list(root_fd: int, path: str) -> dict[str, Any]:
    parts = _parts(path)
    directory = _open_directory(root_fd, parts)
    try:
        names: list[str] = []
        truncated = False
        with os.scandir(directory) as iterator:
            for entry in iterator:
                if entry.name == TRANSFER_DIRECTORY:
                    continue
                if len(names) >= MAX_LIST_ENTRIES:
                    truncated = True
                    break
                names.append(entry.name)
        entries: list[dict[str, Any]] = []
        for name in names:
            try:
                info = os.stat(name, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                continue
            item = _entry_for(name, info)
            if item["name"]:
                item["path"] = _display_path(parts + (item["name"],))
            entries.append(item)
        entries.sort(
            key=lambda item: (
                item["type"] != "directory",
                item["display_name"].casefold(),
            )
        )
        return {
            "path": _display_path(parts),
            "entries": entries,
            "truncated": truncated,
            "storage": _usage(root_fd),
        }
    finally:
        os.close(directory)


def _stat(root_fd: int, path: str) -> dict[str, Any]:
    parts = _parts(path)
    if not parts:
        usage = _usage(root_fd)
        return {
            "path": "/",
            "entry": {
                "name": "",
                "display_name": "/",
                "path": "/",
                "type": "directory",
                "size": 0,
                "modified_at": time.time(),
                "created_at": time.time(),
                "mode": 0o755,
                "unavailable": False,
            },
            "storage": usage,
        }
    parent, name = _open_parent(root_fd, parts)
    try:
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError as error:
        raise BridgeError("NOT_FOUND", "The requested item does not exist") from error
    finally:
        os.close(parent)
    entry = _entry_for(name, info)
    if entry["name"]:
        entry["path"] = _display_path(parts)
    return {"path": _display_path(parts), "entry": entry, "storage": _usage(root_fd)}


def _mkdir(root_fd: int, path: str) -> dict[str, Any]:
    parts = _parts(path)
    parent, name = _open_parent(root_fd, parts)
    try:
        try:
            os.mkdir(name, 0o755, dir_fd=parent)
        except FileExistsError as error:
            raise BridgeError("ALREADY_EXISTS", "That folder already exists") from error
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
        entry = _entry_for(name, info)
        entry["path"] = _display_path(parts)
        return {"entry": entry, "storage": _usage(root_fd)}
    finally:
        os.close(parent)


def _rename(root_fd: int, source: str, destination: str) -> dict[str, Any]:
    source_parts = _parts(source)
    destination_parts = _parts(destination)
    if not source_parts or not destination_parts:
        raise BridgeError(
            "INVALID_OPERATION", "The workspace root cannot be moved"
        )
    source_parent, source_name = _open_parent(root_fd, source_parts)
    destination_parent, destination_name = _open_parent(
        root_fd, destination_parts
    )
    try:
        os.stat(source_name, dir_fd=source_parent, follow_symlinks=False)
        try:
            os.rename(
                source_name,
                destination_name,
                src_dir_fd=source_parent,
                dst_dir_fd=destination_parent,
            )
        except FileExistsError as error:
            raise BridgeError(
                "ALREADY_EXISTS", "The destination already exists"
            ) from error
        except OSError as error:
            if error.errno in {errno.EINVAL, errno.ENOTEMPTY, errno.EEXIST}:
                raise BridgeError(
                    "ALREADY_EXISTS", "The destination already exists"
                ) from error
            raise BridgeError(
                "MOVE_FAILED", "The item could not be moved"
            ) from error
        return {
            "source": _display_path(source_parts),
            "destination": _display_path(destination_parts),
        }
    finally:
        os.close(source_parent)
        os.close(destination_parent)


def _copy_existing(source_fd: int, destination_fd: int) -> None:
    os.fchmod(destination_fd, stat.S_IMODE(os.fstat(source_fd).st_mode))
    while True:
        chunk = os.read(source_fd, COPY_CHUNK)
        if not chunk:
            break
        view = memoryview(chunk)
        while view:
            written = os.write(destination_fd, view)
            view = view[written:]
    os.fsync(destination_fd)


def _copy_directory(
    source_dir: int,
    destination_root: int,
    destination_name: str,
    *,
    budget: list[int],
) -> None:
    try:
        os.mkdir(destination_name, 0o755, dir_fd=destination_root)
    except FileExistsError as error:
        raise BridgeError(
            "ALREADY_EXISTS", "The copy destination already exists"
        ) from error
    destination = _open_dir_at(destination_root, destination_name)
    try:
        with os.scandir(source_dir) as iterator:
            for entry in iterator:
                budget[0] -= 1
                if budget[0] < 0:
                    raise BridgeError(
                        "COPY_LIMIT", "The folder contains too many entries to copy"
                    )
                info = os.stat(
                    entry.name, dir_fd=source_dir, follow_symlinks=False
                )
                if stat.S_ISDIR(info.st_mode):
                    source_child = _open_dir_at(source_dir, entry.name)
                    try:
                        _copy_directory(
                            source_child,
                            destination,
                            entry.name,
                            budget=budget,
                        )
                    finally:
                        os.close(source_child)
                elif stat.S_ISREG(info.st_mode):
                    source = os.open(
                        entry.name,
                        os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                        dir_fd=source_dir,
                    )
                    target = os.open(
                        entry.name,
                        os.O_WRONLY
                        | os.O_CREAT
                        | os.O_EXCL
                        | os.O_NOFOLLOW
                        | os.O_CLOEXEC,
                        0o600,
                        dir_fd=destination,
                    )
                    try:
                        _copy_existing(source, target)
                    finally:
                        os.close(source)
                        os.close(target)
                else:
                    raise BridgeError(
                        "COPY_UNSUPPORTED",
                        "Symbolic links and special files cannot be copied",
                    )
    finally:
        os.close(destination)


def _copy(root_fd: int, source: str, destination: str) -> dict[str, Any]:
    source_parts = _parts(source)
    destination_parts = _parts(destination)
    if not source_parts or not destination_parts:
        raise BridgeError(
            "INVALID_OPERATION", "The workspace root cannot be copied"
        )
    if destination_parts[: len(source_parts)] == source_parts:
        raise BridgeError(
            "INVALID_DESTINATION",
            "A folder cannot be copied into itself",
        )
    source_parent, source_name = _open_parent(root_fd, source_parts)
    destination_parent, destination_name = _open_parent(
        root_fd, destination_parts
    )
    try:
        info = os.stat(
            source_name, dir_fd=source_parent, follow_symlinks=False
        )
        if stat.S_ISDIR(info.st_mode):
            source_dir = _open_dir_at(source_parent, source_name)
            try:
                try:
                    _copy_directory(
                        source_dir,
                        destination_parent,
                        destination_name,
                        budget=[MAX_RECURSIVE_ENTRIES],
                    )
                except BaseException:
                    try:
                        partial = _open_dir_at(
                            destination_parent, destination_name
                        )
                    except BridgeError:
                        partial = None
                    if partial is not None:
                        try:
                            _delete_tree(
                                partial,
                                [MAX_RECURSIVE_ENTRIES],
                            )
                        finally:
                            os.close(partial)
                        try:
                            os.rmdir(
                                destination_name,
                                dir_fd=destination_parent,
                            )
                        except OSError:
                            pass
                    raise
            finally:
                os.close(source_dir)
        elif stat.S_ISREG(info.st_mode):
            source_file = os.open(
                source_name,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=source_parent,
            )
            target_file = os.open(
                destination_name,
                os.O_WRONLY
                | os.O_CREAT
                | os.O_EXCL
                | os.O_NOFOLLOW
                | os.O_CLOEXEC,
                0o600,
                dir_fd=destination_parent,
            )
            try:
                _copy_existing(source_file, target_file)
            finally:
                os.close(source_file)
                os.close(target_file)
        else:
            raise BridgeError(
                "COPY_UNSUPPORTED",
                "Symbolic links and special files cannot be copied",
            )
        return {
            "source": _display_path(source_parts),
            "destination": _display_path(destination_parts),
            "storage": _usage(root_fd),
        }
    finally:
        os.close(source_parent)
        os.close(destination_parent)


def _delete_tree(directory: int, budget: list[int]) -> None:
    with os.scandir(directory) as iterator:
        entries = list(iterator)
    for entry in entries:
        budget[0] -= 1
        if budget[0] < 0:
            raise BridgeError(
                "DELETE_LIMIT", "The folder contains too many entries to delete"
            )
        info = os.stat(entry.name, dir_fd=directory, follow_symlinks=False)
        if stat.S_ISDIR(info.st_mode):
            child = _open_dir_at(directory, entry.name)
            try:
                _delete_tree(child, budget)
            finally:
                os.close(child)
            os.rmdir(entry.name, dir_fd=directory)
        else:
            os.unlink(entry.name, dir_fd=directory)


def _delete(root_fd: int, path: str) -> dict[str, Any]:
    parts = _parts(path)
    parent, name = _open_parent(root_fd, parts)
    try:
        info = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if stat.S_ISDIR(info.st_mode):
            directory = _open_dir_at(parent, name)
            try:
                with os.scandir(directory) as iterator:
                    nonempty = any(True for _ in iterator)
                if nonempty:
                    _delete_tree(directory, [MAX_RECURSIVE_ENTRIES])
            finally:
                os.close(directory)
            os.rmdir(name, dir_fd=parent)
        else:
            os.unlink(name, dir_fd=parent)
        return {"deleted": _display_path(parts), "storage": _usage(root_fd)}
    except FileNotFoundError as error:
        raise BridgeError("NOT_FOUND", "The requested item does not exist") from error
    finally:
        os.close(parent)


def _search(root_fd: int, path: str, query: str) -> dict[str, Any]:
    query = query.strip().casefold()
    if len(query) < 1 or len(query) > 200:
        raise BridgeError(
            "INVALID_QUERY", "Search text must be between 1 and 200 characters"
        )
    start = _directory_parts(path)
    deadline = time.monotonic() + MAX_SEARCH_SECONDS
    results: list[dict[str, Any]] = []
    scanned = 0
    truncated = False

    def walk(directory: int, base_parts: tuple[str, ...], depth: int) -> None:
        nonlocal scanned, truncated
        if depth > MAX_SEARCH_DEPTH:
            truncated = True
            return
        try:
            entries = list(os.scandir(directory))
        except OSError:
            return
        for entry in entries:
            if (
                len(results) >= 200
                or scanned >= MAX_SEARCH_ENTRIES
                or time.monotonic() >= deadline
            ):
                truncated = True
                return
            if entry.name == TRANSFER_DIRECTORY:
                continue
            if query in entry.name.casefold():
                try:
                    info = os.stat(
                        entry.name,
                        dir_fd=directory,
                        follow_symlinks=False,
                    )
                except FileNotFoundError:
                    continue
                item = _entry_for(entry.name, info)
                if item["name"]:
                    item["path"] = _display_path(base_parts + (item["name"],))
                results.append(item)
            try:
                info = os.stat(
                    entry.name,
                    dir_fd=directory,
                    follow_symlinks=False,
                )
            except FileNotFoundError:
                continue
            scanned += 1
            if stat.S_ISDIR(info.st_mode):
                child = _open_dir_at(directory, entry.name)
                try:
                    walk(child, base_parts + (entry.name,), depth + 1)
                finally:
                    os.close(child)
            if time.monotonic() >= deadline:
                truncated = True
                return

    directory = _open_directory(root_fd, start)
    try:
        walk(directory, start, 0)
    finally:
        os.close(directory)
    return {
        "path": _display_path(start),
        "query": query,
        "results": results,
        "truncated": truncated,
        "scanned": scanned,
        "storage": _usage(root_fd),
    }


def _directory_parts(path: str) -> tuple[str, ...]:
    return _parts(path)


def _transfer_directory(root_fd: int) -> int:
    try:
        os.mkdir(TRANSFER_DIRECTORY, 0o700, dir_fd=root_fd)
    except FileExistsError:
        pass
    try:
        return os.open(
            TRANSFER_DIRECTORY,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=root_fd,
        )
    except OSError as error:
        raise BridgeError(
            "TRANSFER_UNAVAILABLE",
            "The upload area is not a safe directory",
        ) from error


def _upload_id(value: object) -> str:
    upload_id = str(value or "")
    if not UPLOAD_ID_RE.fullmatch(upload_id):
        raise BridgeError("INVALID_UPLOAD", "The upload identifier is invalid")
    return upload_id


def _upload_name(upload_id: str) -> str:
    return f"u-{upload_id}"


def _receipt_name(upload_id: str) -> str:
    return f"u-{upload_id}.done"


def _upload_status(root_fd: int, upload_id: str) -> dict[str, Any]:
    transfers = _transfer_directory(root_fd)
    try:
        name = _upload_name(upload_id)
        try:
            fd = os.open(
                name,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=transfers,
            )
        except FileNotFoundError:
            try:
                receipt_fd = os.open(
                    _receipt_name(upload_id),
                    os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=transfers,
                )
            except OSError:
                return {
                    "upload_id": upload_id,
                    "offset": 0,
                    "exists": False,
                    "completed": False,
                }
            try:
                receipt_info = os.fstat(receipt_fd)
                if (
                    not stat.S_ISREG(receipt_info.st_mode)
                    or receipt_info.st_size > 16_384
                ):
                    raise BridgeError(
                        "INVALID_UPLOAD", "The upload receipt is invalid"
                    )
                receipt = json.loads(
                    os.read(receipt_fd, 16_384).decode("utf-8")
                )
                if (
                    receipt.get("upload_id") != upload_id
                    or int(receipt.get("size", -1)) < 0
                    or not str(receipt.get("path") or "").startswith("/")
                ):
                    raise BridgeError(
                        "INVALID_UPLOAD", "The upload receipt is invalid"
                    )
                return {
                    "upload_id": upload_id,
                    "offset": int(receipt["size"]),
                    "exists": False,
                    "completed": True,
                    "size": int(receipt["size"]),
                    "path": str(receipt["path"]),
                    "storage": _usage(root_fd),
                }
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
                raise BridgeError(
                    "INVALID_UPLOAD", "The upload receipt is invalid"
                ) from error
            finally:
                os.close(receipt_fd)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise BridgeError(
                    "INVALID_UPLOAD", "The upload temporary file is invalid"
                )
            return {
                "upload_id": upload_id,
                "offset": int(info.st_size),
                "exists": True,
                "storage": _usage(root_fd),
            }
        finally:
            os.close(fd)
    finally:
        os.close(transfers)


def _discard_upload(root_fd: int, upload_id: str) -> dict[str, Any]:
    transfers = _transfer_directory(root_fd)
    try:
        try:
            os.unlink(_upload_name(upload_id), dir_fd=transfers)
        except FileNotFoundError:
            pass
        try:
            os.unlink(_receipt_name(upload_id), dir_fd=transfers)
        except FileNotFoundError:
            pass
        return {"discarded": True, "storage": _usage(root_fd)}
    finally:
        os.close(transfers)


def _cleanup_transfers(root_fd: int, max_age_s: float = 86_400) -> dict[str, Any]:
    transfers = _transfer_directory(root_fd)
    removed = 0
    now = time.time()
    try:
        for entry in os.scandir(transfers):
            try:
                info = os.stat(
                    entry.name,
                    dir_fd=transfers,
                    follow_symlinks=False,
                )
            except FileNotFoundError:
                continue
            if (
                stat.S_ISREG(info.st_mode)
                and entry.name.startswith("u-")
                and now - info.st_mtime > max_age_s
            ):
                try:
                    os.unlink(entry.name, dir_fd=transfers)
                    removed += 1
                except FileNotFoundError:
                    pass
        return {"removed": removed, "storage": _usage(root_fd)}
    finally:
        os.close(transfers)


def _upload(
    root_fd: int,
    request: dict[str, Any],
    source: BinaryIO,
) -> dict[str, Any]:
    upload_id = _upload_id(request.get("upload_id"))
    destination = _parts(request.get("path"))
    if not destination:
        raise BridgeError("INVALID_PATH", "Choose a file destination")
    try:
        offset = int(request.get("offset", 0))
        length = int(request.get("length", 0))
        expected_size = int(request.get("expected_size", 0))
    except (TypeError, ValueError) as error:
        raise BridgeError("INVALID_UPLOAD", "Upload offsets must be integers") from error
    if offset < 0 or length < 0 or length > 64 * 1024 * 1024:
        raise BridgeError("INVALID_UPLOAD", "Invalid upload range")
    if expected_size < 0:
        raise BridgeError("INVALID_UPLOAD", "Invalid expected file size")
    final = bool(request.get("final", False))
    checksum = str(request.get("sha256") or "").lower()
    if checksum and not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise BridgeError("INVALID_CHECKSUM", "Invalid SHA-256 verification value")

    transfers = _transfer_directory(root_fd)
    try:
        temp_name = _upload_name(upload_id)
        fd = os.open(
            temp_name,
            os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=transfers,
        )
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise BridgeError(
                    "INVALID_UPLOAD", "The upload target is not a regular file"
                )
            size = int(info.st_size)
            if offset > size:
                raise BridgeError(
                    "OFFSET_MISMATCH",
                    "The upload resume offset is ahead of the stored data",
                    offset=size,
                )
            if offset < size:
                os.ftruncate(fd, offset)
                os.fsync(fd)
            os.lseek(fd, offset, os.SEEK_SET)
            remaining = length
            while remaining:
                chunk = source.read(min(COPY_CHUNK, remaining))
                if not chunk:
                    raise BridgeError(
                        "UPLOAD_INCOMPLETE",
                        "The upload connection ended before the chunk completed",
                        offset=offset + length - remaining,
                    )
                _write_all(fd, chunk)
                remaining -= len(chunk)
            new_size = offset + length
            if new_size > expected_size:
                raise BridgeError(
                    "UPLOAD_TOO_LARGE",
                    "The upload exceeds its declared size",
                    offset=size,
                )
            if not final:
                os.fsync(fd)
                return {
                    "upload_id": upload_id,
                    "offset": new_size,
                    "finalized": False,
                    "storage": _usage(root_fd),
                }
            os.ftruncate(fd, new_size)
            os.fsync(fd)
            if new_size != expected_size:
                raise BridgeError(
                    "SIZE_MISMATCH",
                    "The complete file size does not match the declared size",
                    offset=new_size,
                    expected_size=expected_size,
                )
            verified_checksum = _sha256_fd(fd)
            if checksum and verified_checksum != checksum:
                raise BridgeError(
                    "CHECKSUM_MISMATCH",
                    "The uploaded file did not match its SHA-256 checksum",
                    offset=new_size,
                    sha256=verified_checksum,
                )
            os.lseek(fd, 0, os.SEEK_SET)
            destination_parent, destination_name = _open_parent(
                root_fd, destination
            )
            try:
                try:
                    destination_info = os.stat(
                        destination_name,
                        dir_fd=destination_parent,
                        follow_symlinks=False,
                    )
                except FileNotFoundError:
                    destination_info = None
                if destination_info and stat.S_ISDIR(destination_info.st_mode):
                    raise BridgeError(
                        "DESTINATION_IS_DIRECTORY",
                        "A file cannot replace a folder",
                    )
                os.rename(
                    temp_name,
                    destination_name,
                    src_dir_fd=transfers,
                    dst_dir_fd=destination_parent,
                )
                receipt = _json_line(
                    {
                        "upload_id": upload_id,
                        "path": _display_path(destination),
                        "size": new_size,
                        "sha256": verified_checksum,
                        "finalized_at": time.time(),
                    }
                )
                receipt_fd = os.open(
                    _receipt_name(upload_id),
                    os.O_WRONLY
                    | os.O_CREAT
                    | os.O_TRUNC
                    | os.O_NOFOLLOW
                    | os.O_CLOEXEC,
                    0o600,
                    dir_fd=transfers,
                )
                try:
                    _write_all(receipt_fd, receipt)
                    os.fsync(receipt_fd)
                finally:
                    os.close(receipt_fd)
                final_info = os.stat(
                    destination_name,
                    dir_fd=destination_parent,
                    follow_symlinks=False,
                )
                entry = _entry_for(destination_name, final_info)
                entry["path"] = _display_path(destination)
                return {
                    "upload_id": upload_id,
                    "offset": new_size,
                    "finalized": True,
                    "sha256": verified_checksum,
                    "entry": entry,
                    "storage": _usage(root_fd),
                }
            finally:
                os.close(destination_parent)
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            os.close(fd)
    finally:
        os.close(transfers)


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        view = view[written:]


def _sha256_fd(fd: int) -> str:
    os.lseek(fd, 0, os.SEEK_SET)
    digest = hashlib.sha256()
    while True:
        chunk = os.read(fd, COPY_CHUNK)
        if not chunk:
            break
        digest.update(chunk)
    return digest.hexdigest()


def _download(
    root_fd: int, request: dict[str, Any]
) -> tuple[dict[str, Any], int, int]:
    parts = _parts(request.get("path"))
    if not parts:
        raise BridgeError("INVALID_PATH", "Choose a file to download")
    parent, name = _open_parent(root_fd, parts)
    try:
        fd = os.open(
            name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=parent,
        )
    except OSError as error:
        if error.errno in {errno.ENOENT, errno.ELOOP}:
            raise BridgeError("NOT_FOUND", "The requested file does not exist") from error
        raise BridgeError("PERMISSION_DENIED", "The file cannot be opened") from error
    finally:
        os.close(parent)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise BridgeError("NOT_A_FILE", "Only regular files can be downloaded")
        size = int(info.st_size)
        try:
            offset = int(request.get("offset", 0))
            length = int(request.get("length", size - offset))
        except (TypeError, ValueError) as error:
            raise BridgeError("INVALID_RANGE", "Download range must be numeric") from error
        if offset < 0 or length < 0 or offset > size:
            raise BridgeError("INVALID_RANGE", "Invalid download range")
        length = min(length, size - offset)
        os.lseek(fd, offset, os.SEEK_SET)
        entry = _entry_for(name, info)
        entry["path"] = _display_path(parts)
        return (
            {
                "ok": True,
                "entry": entry,
                "offset": offset,
                "length": length,
                "size": size,
                "sha256_ok": True,
            },
            fd,
            length,
        )
    except BaseException:
        os.close(fd)
        raise


def _dispatch(root_fd: int, request: dict[str, Any]) -> dict[str, Any] | None:
    operation = str(request.get("op") or "")
    if operation == "list":
        return _list(root_fd, str(request.get("path") or "/"))
    if operation == "stat":
        return _stat(root_fd, str(request.get("path") or "/"))
    if operation == "mkdir":
        return _mkdir(root_fd, str(request.get("path") or ""))
    if operation in {"rename", "move"}:
        return _rename(
            root_fd,
            str(request.get("source") or ""),
            str(request.get("destination") or ""),
        )
    if operation == "copy":
        return _copy(
            root_fd,
            str(request.get("source") or ""),
            str(request.get("destination") or ""),
        )
    if operation == "delete":
        return _delete(root_fd, str(request.get("path") or ""))
    if operation == "search":
        return _search(
            root_fd,
            str(request.get("path") or "/"),
            str(request.get("query") or ""),
        )
    if operation == "usage":
        return _usage(root_fd)
    if operation == "upload-status":
        return _upload_status(root_fd, _upload_id(request.get("upload_id")))
    if operation == "discard-upload":
        return _discard_upload(root_fd, _upload_id(request.get("upload_id")))
    if operation == "cleanup":
        return _cleanup_transfers(root_fd)
    if operation == "download":
        return None
    raise BridgeError("UNKNOWN_OPERATION", "Unsupported workspace operation")


def serve() -> int:
    root_fd: int | None = None
    try:
        root_fd = _open_root()
        line = sys.stdin.buffer.readline(MAX_REQUEST_BYTES)
        if not line:
            return 0
        if len(line) >= MAX_REQUEST_BYTES:
            _send(_error("REQUEST_TOO_LARGE", "The request is too large"))
            return 1
        try:
            request = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            _send(_error("INVALID_JSON", "The workspace request is invalid"))
            return 1
        if not isinstance(request, dict):
            _send(_error("INVALID_JSON", "The workspace request must be an object"))
            return 1
        if request.get("op") == "download":
            header, fd, length = _download(root_fd, request)
            try:
                _send(header)
                remaining = length
                while remaining:
                    chunk = os.read(fd, min(COPY_CHUNK, remaining))
                    if not chunk:
                        break
                    sys.stdout.buffer.write(chunk)
                    remaining -= len(chunk)
                sys.stdout.buffer.flush()
                return 0 if remaining == 0 else 1
            finally:
                os.close(fd)
        if request.get("op") == "upload":
            result = _upload(root_fd, request, sys.stdin.buffer)
            _send({"ok": True, **result})
            return 0
        result = _dispatch(root_fd, request)
        _send({"ok": True, **(result or {})})
        return 0
    except BridgeError as error:
        _send(_error(error.code, str(error), **error.details))
        return 1
    except OSError as error:
        code = "STORAGE_FULL" if error.errno == errno.ENOSPC else "WORKSPACE_ERROR"
        message = (
            "The encrypted workspace is full"
            if error.errno == errno.ENOSPC
            else "The workspace operation could not be completed"
        )
        _send(_error(code, message))
        return 1
    except Exception:
        _send(
            _error(
                "WORKSPACE_ERROR",
                "The workspace operation could not be completed",
            )
        )
        return 1
    finally:
        if root_fd is not None:
            os.close(root_fd)


if __name__ == "__main__":
    raise SystemExit(serve())
