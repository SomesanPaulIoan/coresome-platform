"""Public projects use a reviewed media catalog, never URLs, uploads or workspace paths."""

from contextlib import closing
from datetime import datetime, timezone
from html import escape
import json
import re

from .discovery import text, choice
from .service import ServiceError

CATEGORIES = (
    "Video",
    "Image",
    "Audio",
    "AI development",
    "LLM inference",
    "Fine-tuning",
)
PRODUCTS = (
    "/apps/video",
    "/apps/image",
    "/apps/audio",
    "/apps/development",
    "/apps/llm",
    "/apps/training",
    "/gpus",
)
ROOT = "https://coresome.eu"
DOCS = "/docs/benchmarks/"
MEDIA = {
    "ridge": (
        "video",
        "/home/ridge-1120.webp",
        "/home/ridge.mp4",
        "Sunrise over a snowy mountain ridge",
    ),
    "coast": (
        "video",
        "/home/coast-832.webp",
        DOCS + "first-light.mp4",
        "Morning light along the palm-fringed coast",
    ),
    "lantern": (
        "video",
        DOCS + "wan-a14b-lantern.jpg",
        DOCS + "wan-a14b-managed.mp4",
        "A floating golden lantern under a bridge",
    ),
    "observatory": (
        "image",
        DOCS + "flux-klein-observatory.jpg",
        "",
        "A glass observatory in the Alps",
    ),
    "blue-hour": (
        "image",
        DOCS + "qwen-2512-blue-hour.jpg",
        "",
        "A cobalt perfume bottle in a night-time product study",
    ),
    "sound": (
        "audio",
        "/home/ridge-1120.webp",
        "/home/ridge.m4a",
        "Alpine sunrise from the scored film",
    ),
    "reel": (
        "video",
        "/home/tram-832.webp",
        "/home/reel.mp4",
        "An urban tram reflected in wet paving",
    ),
    "workflow": (
        "video",
        "/home/studio-1440.webp",
        "/home/workflow.mp4",
        "The multitrack Creator Studio timeline",
    ),
}
LIMITS = dict(
    title=80,
    description=600,
    models=160,
    hardware=140,
    native=120,
    export=120,
    duration=60,
    generation=80,
    rental=80,
    cost=100,
    prompt=700,
    settings=400,
    provenance=350,
)


def project(slug, media, title, description, models, hardware, native, **extra):
    category = MEDIA[media][0].title()
    return dict(
        slug=slug,
        title=title,
        description=description,
        media=media,
        category=category,
        product="/apps/image" if category == "Image" else "/apps/video",
        models=models,
        hardware=hardware,
        native=native,
        published="2026-12-29",
        **extra,
    )


FEATURES = [
    project(
        "light-over-the-ridge",
        "ridge",
        "Light over the Ridge",
        "A flight over snow and cloud at sunrise. One opening shot and five continuations follow the same ridge. Each new shot starts from the previous shot’s last frame.",
        "Wan 2.2 T2V-A14B FP8 and I2V-A14B FP8 · ACE-Step 1.5 Turbo",
        "4 × RTX 4090",
        "832 × 480 at 16 fps, cropped to 832 × 468",
        export="Upscaled to 1920 × 1080 at 24 fps · 720p preview",
        duration="18.25 seconds",
        generation="1,428.803 s across six video jobs",
        rental="42 min 35 s including editing and review",
        cost="$0.9934 rental equivalent",
        settings="49 frames per job, 20 steps. The score is mixed with synthesized mountain wind.",
        provenance="Creator Studio export and READY ledger. Verified frame handoffs across all five joins. Internal qualification credit.",
    ),
    project(
        "first-light",
        "coast",
        "First Light",
        "A silent coastal study from a single text-to-video take. The camera follows the tree line above the shallows.",
        "Wan 2.2 T2V-A14B FP8",
        "4 × RTX 4090",
        "832 × 480",
        export="832 × 468 at 16 fps",
        duration="6.375 seconds",
        provenance="Published benchmark excerpt, source frames 17 through 118.",
    ),
    project(
        "blue-hour",
        "blue-hour",
        "Blue Hour",
        "A product photography study in blue glass, gold and reflected light. Look closely at the lettering and window reflections.",
        "Qwen-Image-2512 FP8",
        "4 × RTX 5080",
        "1024 × 1024",
        generation="67.02 s",
        settings="28 denoising steps, warm cache.",
        provenance="Managed Creator Studio benchmark with the text encoder and VAE on separate GPUs.",
    ),
    project(
        "alpine-observatory",
        "observatory",
        "Alpine observatory",
        "A text-to-image architectural study that brings the surrounding mountains into a glass façade.",
        "FLUX.2 Klein 4B FP8",
        "1 × RTX 5080",
        "1024 × 1024",
        generation="6.03 s",
        settings="Four steps · PyTorch 2.10.0 and CUDA 12.8.",
        provenance="Guided image benchmark on the signed ComfyUI runtime.",
    ),
    project(
        "lantern",
        "lantern",
        "Under the arch",
        "A single light floats through a shadowed archway. Watch the reflection move across the water.",
        "Wan 2.2 T2V-A14B FP8",
        "4 × RTX 4090",
        "832 × 480 at 16 fps",
        duration="3.06 seconds",
        generation="226.27 s",
        settings="49 frames, two ten-step denoising stages.",
        provenance="Managed landscape benchmark, silent H.264 output.",
    ),
    project(
        "mountain-score",
        "sound",
        "The sound of the ridge",
        "An original instrumental score and a layer of synthesized wind. Listen to the finished mix from Light over the Ridge.",
        "ACE-Step 1.5 Turbo · Qwen3-directed procedural wind",
        "4 × RTX 4090",
        "",
        duration="18.25 seconds",
        provenance="Creator Studio soundtrack extracted from the published film preview. Part of the same production.",
    ),
]
DEFAULTS = {p["slug"]: p for p in FEATURES}


def expand(data):
    kind, poster, src, alt = MEDIA[data["media"]]
    return dict(data, kind=kind, poster=poster, src=src, alt=alt)


def projects(db):
    result = DEFAULTS.copy()
    for row in db.execute(
        "SELECT slug,published FROM showcase_projects ORDER BY updated_at DESC"
    ).fetchall():
        if row["published"]:
            result[row["slug"]] = json.loads(row["published"])
        else:
            result.pop(row["slug"], None)
    return result


def public(service, slug=""):
    with closing(service.app._connection()) as db:
        records = projects(db)
    if not slug:
        return {"projects": [expand(p) for p in records.values()]}
    if slug not in records:
        raise ServiceError(404, "NOT_FOUND", "Project not found.")
    return expand(records[slug])


def validate(body):
    slug = text(body, "slug", 64, True)
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ServiceError(
            400, "INVALID_SLUG", "Use lower-case words separated by hyphens."
        )
    if set(body) - {*LIMITS, "slug", "category", "media", "product", "published"}:
        raise ServiceError(400, "INVALID_PROJECT", "Unknown field or unapproved media.")
    data = {
        k: text(
            body,
            k,
            v,
            k in ("title", "description", "models", "hardware", "provenance"),
        )
        for k, v in LIMITS.items()
    }
    for value in data.values():
        if re.search(
            r"https?://|@|[<>]|GPU-[a-f0-9]{8}|(?:\d{1,3}\.){3}\d{1,3}|\bLTX\b",
            value,
            re.I,
        ):
            raise ServiceError(
                400,
                "PRIVATE_FIELD",
                "Use public plain text without identifiers or links.",
            )
    return dict(
        data,
        slug=slug,
        media=choice(body, "media", tuple(MEDIA)),
        category=choice(body, "category", CATEGORIES),
        product=choice(body, "product", PRODUCTS),
    )


def manage(service, auth, body=None):
    actor = service.owner(auth)
    with service.transaction() as db:
        if body is not None:
            action = choice(body, "action", ("save", "publish", "unpublish"))
            slug = text(body, "slug", 64, True)
            # Serialize even overlapping first writes to a new slug.
            db.execute(
                "SELECT singleton FROM discovery_owner WHERE singleton=1" + service.lock
            ).fetchone()
            row = db.execute(
                "SELECT * FROM showcase_projects WHERE slug=?" + service.lock, (slug,)
            ).fetchone()
            revision = row["revision"] if row else 0
            if body.get("revision") != revision:
                raise ServiceError(409, "STALE", "Refresh the project before editing.")
            draft = json.loads(row["draft"]) if row else DEFAULTS.get(slug)
            visible = (
                row["published"] if row else (json.dumps(draft) if draft else None)
            )
            if action == "save":
                if (
                    not isinstance(body.get("project"), dict)
                    or body["project"].get("slug") != slug
                ):
                    raise ServiceError(
                        400, "INVALID_PROJECT", "Check the project slug."
                    )
                draft = validate(body["project"])
            elif not draft:
                raise ServiceError(404, "NOT_FOUND", "Save the draft first.")
            elif action == "publish":
                if body.get("rights_confirmed") is not True:
                    raise ServiceError(
                        400,
                        "REVIEW_REQUIRED",
                        "Confirm provenance and publication rights.",
                    )
                date = (
                    datetime.fromtimestamp(service.app._now(), timezone.utc)
                    .date()
                    .isoformat()
                )
                visible = json.dumps(dict(validate(draft), published=date))
            else:
                visible = None
            db.execute(
                """INSERT INTO showcase_projects(slug,draft,published,revision,updated_at)
                VALUES (?,?,?,?,?) ON CONFLICT(slug) DO UPDATE SET draft=excluded.draft,
                published=excluded.published,revision=excluded.revision,updated_at=excluded.updated_at""",
                (slug, json.dumps(draft), visible, revision + 1, service.app._now()),
            )
            service.app._audit(
                db,
                "showcase." + action,
                actor_user_id=actor,
                actor_role="admin",
                target_type="showcase",
                target_id=slug,
                detail={"revision": revision + 1},
            )
        items = {
            slug: dict(project=p, live=True, revision=0) for slug, p in DEFAULTS.items()
        }
        for row in db.execute(
            "SELECT * FROM showcase_projects ORDER BY updated_at DESC"
        ).fetchall():
            items[row["slug"]] = dict(
                project=json.loads(row["draft"]),
                live=bool(row["published"]),
                revision=row["revision"],
            )
        return dict(
            projects=list(items.values()),
            media={k: expand({"media": k}) for k in MEDIA},
            categories=CATEGORIES,
            products=PRODUCTS,
            limits=LIMITS,
        )


PAGES = {
    "/": (
        "European GPU Cloud & AI Applications",
        "Rent dedicated NVIDIA GPUs in Europe for CUDA development, AI training and LLM inference. Create films and original soundtracks in Creator Studio.",
        "home",
    ),
    "/gpus": (
        "Dedicated GPU rental in Europe",
        "Configure RTX 4090 and RTX 5080 cloud rentals, single or multi-GPU servers and PyTorch or CUDA environments in Romania.",
        "gpu",
    ),
    "/gpu-cloud": (
        "European GPU cloud for developers",
        "Explore dedicated NVIDIA compute, JupyterLab, SSH, vLLM inference hosting and fine-tuning on European infrastructure.",
        "gpu",
    ),
    "/apps/video": (
        "Creator Studio · AI video generation",
        "Generate video, continue shots, compose a soundtrack and edit your film in a single workspace.",
        "studio",
    ),
    "/showcase": (
        "Made on Coresome",
        "Watch original films, explore image studies and listen to music made on Coresome GPUs. See the models, hardware and measured results.",
        "gallery",
    ),
    "/early-access": (
        "Founding Beta · Your first $10 are on us.",
        "Join the Coresome Founding Beta. Eligible new customers receive $10 in complimentary compute credits when they activate an approved account.",
        "home",
    ),
    "/about": (
        "About our European infrastructure",
        "How Coresome builds creative tools and developer workspaces on its own NVIDIA GPU servers in Romania.",
        "gpu",
    ),
    "/apps/llm": (
        "LLM inference hosting",
        "Run qualified models in Playground and use supported inference APIs.",
        "gpu",
    ),
    "/apps/training": (
        "AI training infrastructure",
        "Train and evaluate LoRA and QLoRA adapters with Training Studio.",
        "gpu",
    ),
    "/apps/development": (
        "PyTorch GPU cloud and CUDA development",
        "Build with Python, PyTorch, JupyterLab and CUDA on dedicated NVIDIA GPUs.",
        "gpu",
    ),
    "/pricing": (
        "GPU Cloud pricing",
        "Compare hourly rental rates and included compute resources.",
        "gpu",
    ),
}


def document(service, path, body):
    path = path.rstrip("/") or "/"
    if path == "/sitemap.xml":
        pages = ["/showcase", "/gpu-cloud", "/early-access"]
        pages.extend("/showcase/" + p["slug"] for p in public(service)["projects"])
        extra = "".join(
            f"  <url><loc>{ROOT}{p}</loc></url>\n"
            for p in pages
            if (ROOT + p + "<").encode() not in body
        )
        return 200, body.replace(b"</urlset>", extra.encode() + b"</urlset>")
    meta = PAGES.get(path)
    if path.startswith("/showcase/"):
        try:
            p = public(service, path[len("/showcase/") :])
        except ServiceError:
            return (
                404,
                b'<!doctype html><meta name="robots" content="noindex"><title>Project not found</title><a href="/showcase">Made on Coresome</a>',
            )
        meta = (p["title"], p["description"], p["media"])
    if not meta:
        return 200, body
    title, description, artwork = meta
    title = "Coresome — " + title
    markup = body.decode("utf-8")
    markup = re.sub(
        r"<title>.*?</title>", lambda _: "<title>" + escape(title) + "</title>", markup
    )
    markup = re.sub(
        r'<link rel="canonical" [^>]+>',
        '<link rel="canonical" href="' + ROOT + path + '" />',
        markup,
    )
    for name, value in [
        ("description", description),
        ("og:title", title),
        ("og:url", ROOT + path),
        ("og:description", description),
        (
            "og:image:alt",
            title + " · " + MEDIA.get(artwork, ("", "", "", "European GPU cloud"))[3],
        ),
        ("twitter:title", title),
        ("twitter:description", description),
        ("og:image", ROOT + "/social/" + artwork + ".jpg"),
        ("twitter:image", ROOT + "/social/" + artwork + ".jpg"),
    ]:
        markup = re.sub(
            r'(<meta\s+(?:name|property)="' + re.escape(name) + r'"\s+content=")[^"]*',
            lambda m: m[1] + escape(value, quote=True),
            markup,
        )
    if service.app.config.get("public_measurement") is True:
        markup = markup.replace(
            "</head>", '<meta name="optional-measurement" content="ask"></head>'
        )
    return 200, markup.encode()
