"""Portable creative profiles. No model or path comes from a profile."""

import re

KINDS = ("Character", "Property", "Interior", "Vehicle", "Product", "Environment")
FIELDS = {
    "Character": (
        "Face",
        "Adult age",
        "Eyes",
        "Hair",
        "Build",
        "Distinguishing marks",
        "Wardrobe",
        "Accessories",
    ),
    "Property": (
        "Floors",
        "Style",
        "Materials",
        "Palette",
        "Windows and doors",
        "Landscaping",
        "Geometry",
    ),
    "Interior": ("Style", "Palette", "Materials", "Furniture", "Lighting", "Openings"),
    "Vehicle": ("Body", "Colour", "Trim", "Wheels", "Cabin", "Lights"),
    "Product": ("Shape", "Materials", "Palette", "Brand and lettering", "Finish"),
    "Environment": ("Location", "Palette", "Lighting", "Landmarks", "Camera"),
}
ROOM_FIELDS = ("Palette", "Materials", "Furniture", "Openings", "Camera")
TAG = re.compile(r"(?<![\w@])@([\w-]+)")
LIMIT = 4


def check(ok, message="Invalid Coresome Assets data."):
    if not ok:
        raise ValueError(message)


def text(value, limit=240):
    check(isinstance(value, str) and len(value) <= limit and "\0" not in value)
    return value


def ident(value, length=32):
    check(re.fullmatch(rf"[a-f0-9]{{{length}}}", text(value, length)))
    return value


def sequence(items, limit):
    check(isinstance(items, list) and len(items) <= limit)
    return items


def fields(obj, names):
    check(isinstance(obj, dict) and set(obj) <= set(names))
    for value in obj.values():
        text(value)


def exact(obj, names):
    check(isinstance(obj, dict) and set(obj) == set(names.split()))


def validate(library):
    exact(library, "schema items")
    check(
        type(library["schema"]) is int and library["schema"] == 1,
        "Unsupported creative profile version.",
    )
    ids, names, files = set(), set(), set()
    for item in sequence(library["items"], 64):
        exact(item, "kind id name versions cursor")
        kind, name = item["kind"], text(item["name"], 48)
        check(
            kind in KINDS
            and re.fullmatch(r"[\w-]+", name)
            and name.casefold() not in names,
            "Use a unique @name with letters, numbers, underscores or hyphens.",
        )
        names.add(name.casefold())
        check(ident(item["id"]) not in ids)
        ids.add(item["id"])
        versions = sequence(item["versions"], 64)
        check(type(item["cursor"]) is int and 0 <= item["cursor"] < len(versions))
        revisions = set()
        for v in versions:
            check(isinstance(v, dict))
            if "parent" in v:
                # Only earlier revisions may be parents. Legacy linear histories
                # use the previous entry without changing their signed bytes.
                exact(v, "id label brief fields rooms media parent")
                check(ident(v["parent"]) in revisions, "Missing parent revision.")
            else:
                exact(v, "id label brief fields rooms media")
            check(ident(v["id"]) not in revisions)
            revisions.add(v["id"])
            text(v["label"], 100)
            text(v["brief"], 1600)
            fields(v["fields"], FIELDS[kind])
            rooms = set()
            for room in sequence(v["rooms"], 64 if kind == "Property" else 0):
                exact(room, "id name floor brief fields connects")
                check(ident(room["id"]) not in rooms and text(room["name"], 72).strip())
                rooms.add(room["id"])
                text(room["floor"], 32)
                text(room["brief"], 1000)
                fields(room["fields"], ROOM_FIELDS)
            for room in v["rooms"]:
                links = sequence(room["connects"], 63)
                check(
                    all(ident(k) in rooms and k != room["id"] for k in links)
                    and len(set(links)) == len(links),
                    "A room links to a missing space.",
                )
            seen = set()
            primary = set()
            for m in sequence(v["media"], 96):
                check(isinstance(m, dict))
                if "primary" in m:
                    exact(m, "src role view room approved primary")
                    check(
                        m["primary"] is True
                        and m["approved"] is True
                        and m["role"] != "plan"
                    )
                else:
                    exact(m, "src role view room approved")
                src = ident(m["src"], 64)
                check(m["room"] == "" or ident(m["room"]) in rooms)
                if m.get("primary"):
                    check(m["room"] not in primary, "Choose one primary view per area.")
                    primary.add(m["room"])
                check(
                    m["role"] in ("original", "proposal", "plan")
                    and type(m["approved"]) is bool
                )
                check(
                    (src, m["room"]) not in seen, "This view is already in the profile."
                )
                text(m["view"], 120)
                seen.add((src, m["room"]))
                files.add(src)
    return files


def describe(obj):
    return ". ".join(
        filter(
            None, [obj["brief"], *(f"{k}: {v}" for k, v in obj["fields"].items() if v)]
        )
    )


def resolve(doc, request, prompt):
    """Resolve the current saved revision, even if a browser sends stale or forged references."""
    items = doc.get("creative", {}).get("items", [])
    by_name = {i["name"].casefold(): i for i in items}
    by_id = {i["id"]: i for i in items}
    explicit = {}
    for pick in sequence(request.get("bindings", []), LIMIT):
        exact(pick, "id version room refs")
        key = ident(pick["id"])
        check(key in by_id and key not in explicit, "Reopen the selected profile.")
        explicit[key] = pick
    # Reordering tags must reorder the image slots even when the editor has
    # preselected specific views for one of the subjects.
    selected = {}
    for name in TAG.findall(prompt):
        item = by_name.get(name.casefold())
        check(item, "Unknown @name. Select an asset saved in this project.")
        selected.setdefault(item["id"], explicit.get(item["id"]))
    selected.update(explicit)
    if not selected:
        return {}
    check(
        request.get("operation") == "generate"
        and request.get("model")
        in ("flux2-klein-4b", "flux2-klein-base-4b", "qwen-image-edit-2511-fp8mixed"),
        "Select a compatible reference model in Generate.",
    )
    check(
        request.get("revision") == doc["version"],
        "Project changed. Review the current references.",
    )
    refs, descriptions, bindings = [], [], []
    for key, pick in selected.items():
        item = by_id[key]
        v = item["versions"][item["cursor"]]
        room = None
        if pick is not None:
            check(pick["version"] == v["id"], "The selected profile changed.")
            if pick["room"]:
                room = next((r for r in v["rooms"] if r["id"] == pick["room"]), None)
                check(room, "Select a current room.")
        area = room["id"] if room else ""
        allowed = [m for m in v["media"] if m["approved"] and m["room"] in ("", area)]
        allowed.sort(
            key=lambda m: (
                m["room"] != area,
                not m.get("primary", False),
                m["role"] != "original",
                m["role"] == "plan",
            )
        )
        choices = sequence(pick["refs"], LIMIT) if pick is not None else []
        if not choices:
            # A facade must never silently become the reference for an empty
            # room. Floor plans are opt-in guides, not approved photographs.
            local = [m for m in allowed if m["room"] == area and m["role"] != "plan"]
            if room:
                check(local, "Approve a study in this room or choose a guide first.")
            choices = [m["src"] for m in local[:1]]
        check(choices, "Approve a reference for @" + item["name"] + " first.")
        for src in choices:
            check(
                ident(src, 64) in {m["src"] for m in allowed} and src not in refs,
                "Choose distinct approved references from the selected area.",
            )
            refs.append(src)
            check(
                len(refs) <= LIMIT,
                "Klein supports up to four references here. Remove a view or asset.",
            )
            view = next(m["view"] for m in allowed if m["src"] == src)
            descriptions.append(
                f"Image {len(refs)} is {item['name']} ({item['kind']}, {view})."
            )
        if room:
            neighbors = [r["name"] for r in v["rooms"] if r["id"] in room["connects"]]
            descriptions.append(
                f"{room['name']}, floor {room['floor']}. {describe(room)}. Adjacent to {', '.join(neighbors)}."
            )
        details = describe(v)
        if details:
            descriptions.append(details + ".")
        bindings.append({"id": key, "version": v["id"], "room": area, "refs": choices})
    check(
        request.get("rights") is True,
        "Confirm rights and consent before using these references.",
    )
    resolved = " ".join(descriptions + [TAG.sub(r"\1", prompt)])
    check(
        len(resolved) <= 2000,
        "Shorten the prompt or profile details for these references.",
    )
    return {
        "references": refs,
        "bindings": bindings,
        "conditioning": resolved,
        "rights": True,
        "revision": doc["version"],
    }


def condition(graph, filenames):
    """Append each independently VAE-encoded view to both Klein conditioning streams."""
    check(1 <= len(filenames) <= LIMIT)
    guide = graph["63"]["inputs"]
    for i, name in enumerate(filenames):
        load, encode, pos, neg = (str(300 + 4 * i + j) for j in range(4))
        graph[load] = {"class_type": "LoadImage", "inputs": {"image": name}}
        graph[encode] = {
            "class_type": "VAEEncode",
            "inputs": {"pixels": [load, 0], "vae": ["72", 0]},
        }
        for side, node in (("positive", pos), ("negative", neg)):
            graph[node] = {
                "class_type": "ReferenceLatent",
                "inputs": {"conditioning": guide[side], "latent": [encode, 0]},
            }
            guide[side] = [node, 0]


def fit(image, count):
    from PIL import Image

    # Limit total reference tokens without center-cropping away faces or architectural features.
    edge = (1024, 832, 704, 640)[count - 1]
    scale = min(1.0, edge / max(image.size))
    size = tuple(max(16, round(x * scale / 16) * 16) for x in image.size)
    return image.convert("RGB").resize(size, Image.Resampling.LANCZOS)


def quality(image):
    """Warn about low information. Never identify people or infer consent from pixels."""
    from PIL import ImageFilter, ImageStat

    warnings = []
    if min(image.size) < 512:
        warnings.append("Short edge below 512 px")
    plane = image.convert("L")
    plane.thumbnail((384, 384))
    if ImageStat.Stat(plane).stddev[0] < 20:
        warnings.append("Low contrast")
    detail = plane.filter(ImageFilter.FIND_EDGES)
    if (
        min(detail.size) > 8
        and ImageStat.Stat(
            detail.crop((2, 2, detail.width - 2, detail.height - 2))
        ).mean[0]
        < 4
    ):
        warnings.append("Little fine detail")
    return " · ".join(warnings)
