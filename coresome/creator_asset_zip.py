"""Coresome Assets v1. A small, canonical ZIP subset with an account-bound comment.

Only read the exact sequence of regular STORE members named by the signed inventory.
Never extract a path or instantiate an archive-selected decoder or model.
"""

import hashlib
import hmac
import os
import re
import shutil
import stat
import struct
import uuid
import zipfile
import zlib

if __package__:
    from . import creator_assets as library
    from . import creator_media as media
    from . import creator_portability as portable
else:
    import creator_assets as library
    import creator_media as media
    import creator_portability as portable

FORMAT = "coresome-assets"
MAGIC = b"CORESA01"
COMMENT = 136
# Four fixed synthetic templates created on our rigs. These are distributable
# starter projects, never customer exports. Pin canonical, hash-complete
# manifests in the release. Each read still checks the entire media inventory.
SAMPLE_MAGIC = b"CORESX01"
SAMPLES = {
    "Mira.zip": "9966831f3d3f14e79e2b7068c6f3afda00e539885f33475f58a46b480888a43f",
    "CasaMarea.zip": "1c18b98a1e71542b17d5aa8e77fd8acfe8f657563195c62f0091f42222257aac",
    "Cast.zip": "677e7a67e6599d8eb5a5508f53f1180c6025c46d9b2ec094c0c46c8e181fd420",
    "Costa.zip": "1adb344d068f8a3e3ee5118a16d2549f5b2497ad45f89e70cb8d62edc038f9a6",
}
LIMIT = portable.LIMIT + 1024**2
LOCAL = struct.Struct("<4s5H3I2H")
CENTRAL = struct.Struct("<4s6H3I5H2I")
END = struct.Struct("<4s4H2IH")
check = library.check


def subset(studio, doc, selection):
    if selection is None:
        return doc
    keys = [studio.key(k) for k in library.sequence(selection, 64)]
    items = [i for i in doc["creative"]["items"] if i["id"] in keys]
    check(items and len(items) == len(set(keys)) == len(keys), "Select current assets.")
    library_data = {"schema": 1, "items": items}
    refs = library.validate(library_data)
    # A scoped archive cannot carry unrelated canvas state, gallery history or prompts.
    assets = []
    for a in doc["assets"]:
        if a["src"] in refs:
            row = {
                k: a[k]
                for k in (
                    "assetId",
                    "src",
                    "name",
                    "width",
                    "height",
                    "created",
                    "seconds",
                )
                if k in a
            }
            s = a.get("settings", {})
            if set(s.get("references", [])) <= refs and all(
                b.get("id") in keys for b in s.get("bindings", [])
            ):
                row["settings"] = {
                    k: s[k]
                    for k in (
                        "model",
                        "seed",
                        "prompt",
                        "steps",
                        "width",
                        "height",
                        "operation",
                        "bindings",
                        "references",
                    )
                    if k in s
                }
            assets.append(row)
    title = items[0]["name"] if len(items) == 1 else "Coresome Assets"
    return {
        "schema": 1,
        "id": doc["id"],
        "version": doc["version"],
        "title": title,
        "width": 1024,
        "height": 1024,
        "layers": [],
        "assets": assets,
        "creative": library_data,
        "settings": {},
    }


def prepare(studio, store, body):
    doc = store.project(body.get("id"))
    check(
        doc["version"] == body.get("version") and "creative" in doc,
        "Save this Coresome Assets project first.",
    )
    doc.pop("missing")
    check(
        "selection" not in body or isinstance(body["selection"], list),
        "Select current assets.",
    )
    project = subset(studio, doc, body.get("selection"))
    files = []
    for digest in sorted(studio.validate_project(project)):
        with media.open_owned(store.root, digest + ".png") as src:
            size = os.fstat(src.fileno()).st_size
            studio.scalar(size, 1, studio.MAX_MASTER, integer=True)
            files.append([digest, size])
    total = sum(size for _, size in files)
    data = {
        "format": FORMAT,
        "version": 1,
        "scope": "selection" if "selection" in body else "project",
        "project": project,
        "files": files,
    }
    raw = studio.encode(data)
    check(
        len(raw) <= portable.MANIFEST_LIMIT and total <= portable.LIMIT,
        "Select a smaller collection. Limit 512 MiB.",
    )
    return data, raw, total


def member(name):
    info = zipfile.ZipInfo(name)
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o600) << 16
    return info


def write(store, stream, raw, files, digest, seal):
    with zipfile.ZipFile(
        stream, "w", compression=zipfile.ZIP_STORED, allowZip64=False
    ) as archive:
        archive.comment = MAGIC + digest.encode() + seal.encode()
        archive.writestr(member("manifest.json"), raw)
        for sha, size in files:
            with (
                media.open_owned(store.root, sha + ".png") as src,
                archive.open(member("media/" + sha + ".png"), "w") as out,
            ):
                check(
                    portable._copy(src, size, out) == sha and not src.read(1),
                    "Project media changed during export.",
                )


def export(studio, store, body, plan):
    data, raw, total = prepare(studio, store, body)
    digest = hashlib.sha256(raw).hexdigest()
    if plan:
        return {"digest": digest, "bytes": total, "files": len(data["files"])}
    expected, seal = portable._envelope(body)
    check(expected == digest, "Project changed. Review it again.")
    items = data["project"]["creative"]["items"]
    title = (
        items[0]["name"]
        if len(items) == 1 and data["scope"] == "selection"
        else "Project"
    )
    name = (
        (re.sub("[^A-Za-z0-9]", "", title) or "Collection")
        + "-"
        + digest
        + ".coresome-assets.zip"
    )
    with portable._directory(store.base, "output") as output:
        try:
            with media.open_owned(store.base, "output", name) as prior:
                inspect(studio, store, prior, body, False)
        except FileNotFoundError:
            check(
                shutil.disk_usage(store.root).free > total + 2**24,
                "Free space before exporting.",
            )
            fd = os.open(".", os.O_TMPFILE | os.O_RDWR, 0o600, dir_fd=output)
            with os.fdopen(fd, "w+b") as target:
                write(store, target, raw, data["files"], digest, seal)
                target.flush()
                os.fsync(fd)
                os.link(
                    f"/proc/self/fd/{fd}", name, dst_dir_fd=output, follow_symlinks=True
                )
    return {"filename": name}


def read_exact(stream, n):
    raw = stream.read(n)
    check(len(raw) == n, "Incomplete Coresome Assets archive.")
    return raw


def inspect(studio, store, stream, body, restore):
    expected, seal = portable._envelope(body)
    length = os.fstat(stream.fileno()).st_size
    check(
        END.size + COMMENT < length <= LIMIT,
        "Incomplete or oversized Coresome Assets archive.",
    )
    stream.seek(-COMMENT, 2)
    footer = read_exact(stream, COMMENT)
    if footer.startswith(SAMPLE_MAGIC):
        check(
            expected in SAMPLES.values()
            and footer == SAMPLE_MAGIC + expected.encode() * 2,
            "Unrecognized Coresome starter project.",
        )
    else:
        check(
            hmac.compare_digest(footer, MAGIC + expected.encode() + seal.encode()),
            "This archive belongs to another account or is damaged.",
        )
    stream.seek(0)
    directory = []

    def read(name, limit, exact=None):
        offset = stream.tell()
        magic, version, flags, method, clock, date, crc, packed, size, n, extra = (
            LOCAL.unpack(read_exact(stream, LOCAL.size))
        )
        check(
            (magic, version, flags, method, clock, date, extra)
            == (b"PK\x03\x04", 20, 0, 0, 0, 33, 0)
            and 0 < size == packed <= limit
            and (exact is None or size == exact)
            and n == len(name)
            and read_exact(stream, n) == name.encode(),
            "Unexpected archive member.",
        )
        raw = read_exact(stream, size)
        check(zlib.crc32(raw) == crc, "Archive checksum mismatch.")
        directory.append(
            CENTRAL.pack(
                b"PK\x01\x02",
                788,
                20,
                0,
                0,
                0,
                33,
                crc,
                size,
                size,
                n,
                0,
                0,
                0,
                0,
                (stat.S_IFREG | 0o600) << 16,
                offset,
            )
            + name.encode()
        )
        return raw

    raw = read("manifest.json", portable.MANIFEST_LIMIT)
    check(hashlib.sha256(raw).hexdigest() == expected, "Project manifest changed.")
    data = studio.parse(raw)
    library.exact(data, "format version scope project files")
    check(
        data["format"] == FORMAT
        and type(data["version"]) is int
        and data["version"] == 1
        and data["scope"] in ("project", "selection"),
        "Unsupported Coresome Assets version.",
    )
    doc = data["project"]
    refs = sorted(studio.validate_project(doc))
    check("creative" in doc)
    files = library.sequence(data["files"], 512)
    check(
        all(isinstance(x, list) and len(x) == 2 for x in files)
        and [x[0] for x in files] == refs,
        "The project inventory is incomplete.",
    )
    sizes = {}
    for asset in doc["assets"]:
        dims = asset["width"], asset["height"]
        check(
            sizes.setdefault(asset["src"], dims) == dims,
            "Conflicting image dimensions.",
        )
    masters = {k: v for k, v in sizes.items() if max(v) > 4096}
    size = sum(
        studio.scalar(
            n, 1, studio.MAX_MASTER if d in masters else studio.MAX_ASSET, integer=True
        )
        for d, n in files
    )
    check(size <= portable.LIMIT)
    if restore:
        check(
            shutil.disk_usage(store.root).free > size + 2**26,
            "Free space before importing.",
        )
    for sha, n in files:
        raw = read("media/" + sha + ".png", n, n)
        check(hashlib.sha256(raw).hexdigest() == sha, "Image integrity check failed.")
        image = studio.decode(raw, master=sha in masters)
        check(sha not in sizes or image.size == sizes[sha], "Invalid image dimensions.")
        if restore:
            store.store_png(sha, raw, image)
        del image, raw
    start = stream.tell()
    for entry in directory:
        check(
            read_exact(stream, len(entry)) == entry,
            "Unsafe or unexpected ZIP directory.",
        )
    count = len(directory)
    end = END.pack(
        b"PK\x05\x06", 0, 0, count, count, stream.tell() - start, start, COMMENT
    )
    check(read_exact(stream, len(end)) == end and stream.tell() + COMMENT == length)
    return doc


def merge_profiles(studio, store, destination, doc):
    """Import only profiles into a named revision. Never replace an active canvas or version."""
    library.exact(destination, "id version")
    with store.lock:
        current = store.project(studio.key(destination["id"]))
        check(
            type(destination["version"]) is int
            and current["version"] == destination["version"],
            "The destination changed. Review it before merging.",
        )
        items = current.setdefault("creative", {"schema": 1, "items": []})["items"]
        names = {i["name"].casefold() for i in items}
        for item in doc["creative"]["items"]:
            name = item["name"]
            index = 2
            while item["name"].casefold() in names:
                item["name"] = name[:44] + "-" + str(index)
                index += 1
            item["id"] = uuid.uuid4().hex
            names.add(item["name"].casefold())
            items.append(item)
        return store.save(current)


def archive(studio, store, body, operation):
    check(
        "creative" in store.features and "portable" in store.features,
        "Coresome Assets requires Pro with transfer.",
    )
    if operation in ("prepare", "export"):
        return export(studio, store, body, operation == "prepare")
    name = studio.string(body.get("file"), 180)
    check(
        operation in ("inspect", "import")
        and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9. _()-]*\.zip", name)
    )
    restore = operation == "import"
    check(not restore or body.get("confirm") is True)
    with media.open_owned(store.base, "input", name) as stream:
        doc = inspect(studio, store, stream, body, False)
        if not restore:
            models = {a.get("settings", {}).get("model") for a in doc["assets"]}
            return {
                "title": doc["title"],
                "profiles": [
                    {
                        "name": i["name"],
                        "kind": i["kind"],
                        "versions": len(i["versions"]),
                    }
                    for i in doc["creative"]["items"]
                ],
                "images": len(studio.validate_project(doc)),
                "unavailable": sorted(
                    x for x in models if isinstance(x, str) and x not in store.models
                ),
            }
        # Verify the full container before publishing any media. Recheck hashes on the write pass.
        inspect(studio, store, stream, body, True)
    if "merge" in body:
        return merge_profiles(studio, store, body["merge"], doc)
    uid = hashlib.sha256(b"assets-v1:" + body["digest"].encode()).hexdigest()[:32]
    with store.lock:
        try:
            current = store.project(uid)
        except FileNotFoundError:
            titles = {p["title"] for p in store.list_projects()}
            title = doc["title"]
            for i in range(2, 132):
                if doc["title"] not in titles:
                    break
                doc["title"] = title[:110] + f" ({i})"
            doc.update(id=uid, version=0, imported_from=body["digest"])
            return store.save(doc)
        check(current.get("imported_from") == body["digest"], "Project conflict.")
        return {k: current[k] for k in ("id", "version", "saved")}
