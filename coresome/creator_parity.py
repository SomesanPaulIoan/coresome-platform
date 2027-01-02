"""Private release review for proposed Studio footprints. Grants no rental or entitlement.

Candidate catalogs belong to editions. Evidence belongs to one exact runtime on
one host. Callers must supply independently verified, server-side observations.
No customer input, live pricing, provisioning or production template registration.
"""
from dataclasses import asdict, dataclass
import hashlib
import json
import re
from typing import NamedTuple

from coresome import creator_capabilities as caps


class Shape(NamedTuple):
    tier: str
    host: str
    gpu: str
    boards: int
    local_image: str


SUPER = Shape("Essential", "rig1", "RTX 4080 SUPER", 1, caps.WAN_IMAGE)
SINGLE = Shape("Essential", "rig3", "RTX 5080", 1, caps.CLASSIC_CREATIVE_IMAGE)
ADA = Shape("Pro", "rig2", "RTX 4090", 2, caps.WAN_IMAGE)
PAIR = Shape("Pro", "rig3", "RTX 5080", 2, caps.CLASSIC_CREATIVE_IMAGE)
TRIO = PAIR._replace(boards=3)
CANDIDATES = SUPER, SINGLE, ADA, PAIR, TRIO
TINY = "Wan 2.2 TI2V-5B"
CAT = "LongCat-Video 13.6B"
TEXT = "Wan 2.2 T2V-A14B"
IMAGE = "Wan 2.2 I2V-A14B"
REVISIONS = {
    TINY: caps.WAN_REVISION,
    CAT: "03b55529b1d1d4045f5fbe14d65c8c6e8116b278",
    TEXT: "c8c270b13ee05bfa474194ac9fb07a5868a97cea",
    IMAGE: "206a9ee1b7bfaaf8f7e4d81335650533490646a3",
}


@dataclass(frozen=True)
class Profile:
    model: str
    preset: str
    input: str
    width: int
    height: int
    pictures: int
    fps: int
    steps: int
    delivery_frames: int
    delivery_fps: int


def _compact(dimensions):
    return tuple(Profile(TINY, "Fast", task, w, h, 49, 24, 20, 49, 24)
                 for w, h in dimensions for task in ("text", "image"))


# Qualification targets, not a list of supported production formats. Wan's
# official 16 fps recipe and our experimental playback clock are distinct.
ESSENTIAL = _compact(((832, 480), (480, 832)))
PRO = _compact(((832, 480),)) + (
    Profile(TEXT, "Quality", "text", 1920, 1088, 77, 15, 40, 150, 30),
    Profile(IMAGE, "Quality", "image", 1920, 1088, 77, 15, 40, 150, 30),
    Profile(CAT, "Masterpiece", "image", 1920, 1088, 77, 15, 50, 150, 30),
)


def profiles(shape):
    if not isinstance(shape, Shape) or shape not in CANDIDATES or type(shape.boards) is not int:
        raise ValueError("Unknown studio candidate")
    return ESSENTIAL if shape.tier == "Essential" else PRO


def fingerprint(shape, runtime):
    """Runtime is the reviewed digest of the complete engine, pins, driver and topology record."""
    if not isinstance(runtime, str) or not re.fullmatch(r"[a-f0-9]{64}", runtime):
        raise ValueError("Missing runtime evidence")
    spec = dict(shape=shape, runtime=runtime, manifest=caps.WAN_IMAGE,
                profiles=[dict(**asdict(p), revision=REVISIONS[p.model]) for p in profiles(shape)])
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Observation:
    scope: str
    profile: Profile
    precision: str
    receipt: str
    accepted: bool
    complete: bool
    cleaned: bool


@dataclass(frozen=True)
class Review:
    scope: str
    takes: tuple[Observation, ...]
    switch_receipt: str | None
    rotation_accepted: bool
    operational: bool
    rights: bool
    security: bool
    approved: bool


def issues(shape, runtime, review):
    scope = fingerprint(shape, runtime)
    if not isinstance(review, Review) or review.scope != scope:
        return ("Missing review for this runtime",)
    required = profiles(shape)
    missing = []
    observed = set()
    for trial in review.takes:
        if (trial.scope != scope or trial.profile not in required or
                not re.fullmatch(r"[a-f0-9]{64}", trial.receipt or "") or
                trial.complete is not True or trial.cleaned is not True or trial.accepted is not True):
            missing.append("Invalid or unaccepted take")
            continue
        if trial.precision not in {
            CAT: ("bf16",), TINY: ("fp16",),
            TEXT: ("bf16", "fp8", "mixed"), IMAGE: ("bf16", "fp8", "mixed")
        }[trial.profile.model]:
            missing.append("Unreviewed precision")
            continue
        observed.add(trial.profile)
    missing.extend(f"{p.model} {p.input} {p.width}×{p.height}" for p in required if p not in observed)
    if shape.tier == "Pro" and (review.rotation_accepted is not True or
                               not re.fullmatch(r"[a-f0-9]{64}", review.switch_receipt or "")):
        missing.append("Same-rental rotation")
    for field in ("operational", "rights", "security", "approved"):
        if getattr(review, field) is not True:
            missing.append(field)
    return tuple(missing)


def recommend(reviews):
    """Return fully reviewed pairs of peers. Never split the library to make one device fit."""
    passed = {s for s in CANDIDATES if s in reviews and not issues(s, *reviews[s])}
    result = {}
    if {SUPER, SINGLE} <= passed:
        result["Essential"] = (SUPER, SINGLE)
    if ADA in passed:
        for alt in (PAIR, TRIO):
            if alt in passed:
                result["Pro"] = (ADA, alt)
                break
    return result
