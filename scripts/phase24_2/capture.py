"""Receive reviewed test footage incrementally over the existing pinned instance SSH channel."""
import asyncio
import base64
import hashlib
import json
from pathlib import Path

from tools.live_qualification import ssh_base


def save(directory: Path, name: str, checksum: str, payload: str):
    data = base64.b64decode(payload, validate=True)
    if not data or hashlib.sha256(data).hexdigest() != checksum:
        raise ValueError("Invalid media checksum.")
    with (directory / name).open("xb") as target:
        target.write(data)


async def receive(stream, directory, count):
    received = 0
    result = None
    while line := await stream.readline():
        if line.startswith(b"STUDIO_TAKE="):
            take = json.loads(line[len(b"STUDIO_TAKE="):])
            if received >= count or take["number"] != received + 1 or result is not None:
                raise ValueError("Unexpected shot order.")
            received += 1
            save(directory, f"clip-{received:02d}.mp4", take["sha256"], take["payload"])
        elif line.startswith(b"CORESOME_QUALIFICATION_JSON="):
            if received != count or result is not None:
                raise ValueError("Unexpected manifest.")
            result = json.loads(line[len(b"CORESOME_QUALIFICATION_JSON="):])
            checksum, data = result["artifacts"]["master.mp4"]
            save(directory, "review-copy.mp4", checksum, data)
    if not result:
        raise ValueError("No complete project was delivered.")
    return result


async def capture(command, script, directory, count):
    child = await asyncio.create_subprocess_exec(*command, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=64 * 1024**2)
    try:
        child.stdin.write(script.encode())
        await child.stdin.drain()
        child.stdin.close()
        result = await receive(child.stdout, directory, count)
        if await child.wait():
            raise RuntimeError("The monitored Studio export failed.")
        return result
    finally:
        if child.returncode is None:
            child.kill()
            await child.communicate()


def runner(directory, count):
    def execute(key, deployment, script, known_hosts, *, timeout):
        ssh = deployment["ssh"]
        command = ssh_base(key, ssh["user"], ssh["host"], int(ssh["port"]), known_hosts)
        command[-1:-1] = ["-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=4"]
        command.append("python3 -")
        return asyncio.run(asyncio.wait_for(capture(command, script, directory, count), timeout))
    return execute
