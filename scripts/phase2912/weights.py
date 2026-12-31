"""Private, bounded fetch. Resume only a validated byte range at an immutable revision."""
import hashlib
from pathlib import Path
import os
import time
import urllib.error
import urllib.request
from http.client import IncompleteRead
from upstream import PublicRedirect


def receive(model, check):
    repo, revision, files = model
    assert Path.cwd().is_relative_to("/workspace") and len(revision) == 40
    free = os.statvfs(".")
    assert free.f_bavail * free.f_frsize > sum(item[1] for item in files.values()) + 2*1024**3
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), PublicRedirect())
    for name, (path, size, expected) in files.items():
        url = f"https://huggingface.co/{repo}/resolve/{revision}/{path}?download=true"
        digest = hashlib.sha256()
        with open(name+".partial", "xb") as out:
            for attempt in range(6):
                check()
                offset = out.tell()
                if offset == size:
                    break
                headers = {"Range": f"bytes={offset}-"} if offset else {}
                try:
                    with client.open(urllib.request.Request(url, headers=headers), timeout=40) as reply:
                        if offset and (reply.status != 206 or reply.headers.get("Content-Range") != f"bytes {offset}-{size-1}/{size}"):
                            raise ValueError("Invalid byte range")
                        if not offset and reply.status != 200:
                            raise ValueError("Incomplete response")
                        while chunk := reply.read(1024**2):
                            check()
                            if out.tell()+len(chunk) > size:
                                raise ValueError("Oversized download")
                            out.write(chunk)
                            digest.update(chunk)
                except (urllib.error.URLError, TimeoutError, IncompleteRead, ConnectionError) as error:
                    if attempt == 5:
                        Path("network-class.txt").write_text(type(getattr(error, "reason", error)).__name__)
                        raise RuntimeError(type(getattr(error, "reason", error)).__name__) from None
                    time.sleep(2**attempt)
            if out.tell() != size or digest.hexdigest() != expected:
                raise ValueError("Invalid checkpoint")
        Path(name+".partial").rename(name)
