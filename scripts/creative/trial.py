"""One private signed Image Studio rental. Share the existing per-rig campaign fence."""

import argparse
import fcntl
import hashlib
import math
import os
import signal
import tempfile
from pathlib import Path

from coresome import image_studio as studio
from scripts.creative.briefs import (
    PICKS,
    ROOM_PICKS,
    anchors,
    campaign,
    controls,
    interiors,
    room_edits,
)
from scripts.phase29 import qualify as q
from scripts.phase297 import trials as base
from scripts.phase298.trials import Bridge

HERE = Path(__file__).resolve().parent


class Trial(base.Trial):
    prefix = "creative-v1-"
    scope = "comfyui-image-" + studio.FLUX
    mode = "stills"

    def __init__(self, args):
        self.pins = dict([studio.PINS[studio.FLUX]])
        self.files, self.batches = {}, []
        self.params = {
            "models": [studio.FLUX],
            "features": ["large", "creative", "portable"],
            "cases": anchors(),
        }
        self.limit = 330
        if args.mode in ("recovery", "collection"):
            import json
            import zipfile

            full = args.mode == "collection"
            folder = args.output.parent / "Founder"
            summary = json.loads((folder / "restore.json").read_bytes())
            self.params["recovery"] = {}
            names = ("Costa.zip", "Cast.zip") if full else ("Mira.zip", "CasaMarea.zip")
            files = []
            for name in names:
                path = folder / name
                assert (
                    path.resolve() == path
                    and path.stat().st_size <= (190 if full else 40) * 1024**2
                )
                with path.open("rb") as f:
                    sha = hashlib.file_digest(f, "sha256").hexdigest()
                assert sha == summary[name]["sha256"]
                if full:
                    files.append(
                        {"path": name, "sha256": sha, "size_bytes": path.stat().st_size}
                    )
                else:
                    self.files[name] = path.read_bytes()
                with zipfile.ZipFile(path) as archive:
                    comment = archive.comment
                    manifest = archive.read("manifest.json")
                    assert (
                        len(comment) == 136
                        and comment[:8] == b"CORESX01"
                        and comment[8:72].decode()
                        == studio.creator_asset_zip.SAMPLES[name]
                        and hashlib.sha256(manifest).hexdigest()
                        == comment[8:72].decode()
                    )
                    self.params["recovery"][name] = {
                        "digest": comment[8:72].decode(),
                        "seal": os.urandom(32).hex(),
                    }
            assert len(self.params["recovery"]) == 2
            self.params["cases"] = [
                {
                    "name": "AfterRestore",
                    "seed": 47000,
                    "prompt": "@Mira standing in a sunlit olive grove in a yellow dress, editorial portrait.",
                }
            ]
            if full:
                args.weights = folder
                self.params["staging"] = {
                    "samples": True,
                    "files": files,
                    "total_bytes": sum(x["size_bytes"] for x in files),
                }
                self.params["cases"] = [
                    {
                        "name": "AfterCollection",
                        "seed": 47001,
                        "prompt": "@Mira and @Leo at the terrace of @CasaMarea at golden hour, editorial portrait.",
                    },
                    {
                        "name": "AfterProduct",
                        "seed": 47002,
                        "prompt": "@Nara perfume bottle on a travertine pedestal at the beachfront restaurant @Costa, soft morning light.",
                    },
                ]
        elif args.mode == "interiors":
            self.params["cases"] = interiors()
        elif args.mode != "anchors":
            rooms = args.mode in ("rooms", "fp8-rooms")
            self.params["picks"] = ROOM_PICKS if rooms else PICKS
            for _, name, digest in self.params["picks"].values():
                self.add(
                    args.output.parent
                    / ("interiors" if rooms else "anchors")
                    / (name + ".png")
                )
                assert hashlib.sha256(self.files[name + ".png"]).hexdigest() == digest
            self.params["cases"] = campaign() if args.mode == "campaign" else controls()
            self.limit = 750
            if rooms:
                self.params["cases"] = room_edits()
            if args.mode in ("studies", "fp8-studies", "fp8-anchor"):
                from scripts.creative.briefs import MIRA_PROFILES, studies

                self.params["angles"] = MIRA_PROFILES
                for name, digest in MIRA_PROFILES.items():
                    self.add(args.output.parent / "campaign" / (name + ".png"))
                    assert (
                        hashlib.sha256(self.files[name + ".png"]).hexdigest() == digest
                    )
                self.params["cases"] = studies()
            if args.mode in ("base", "base-private", "base-rest"):
                from coresome import creator_image_models as extra

                self.params["features"].append("creative-base")
                if args.rig in ("rig1", "rig3", "rig4"):
                    self.params["features"].append("compact")
                if args.mode == "base":
                    self.pins[extra.BASE] = extra.PINS[extra.BASE]
                self.params["models"].append(extra.BASE)
                self.params["cases"] = [dict(x, model=extra.BASE) for x in controls()]
                if args.mode == "base-rest":
                    self.params["cases"] = self.params["cases"][7:]
                else:
                    self.limit = 1650
            if args.mode in (
                "base-private",
                "base-rest",
                "fp8-studies",
                "fp8-anchor",
                "fp8-rooms",
                "fp8mixed",
                "bf16",
                "int8-convrot",
            ):
                from scripts.creative.stage import manifest

                self.params["staging"] = manifest(
                    "base"
                    if args.mode.startswith("base-")
                    else "fp8mixed"
                    if args.mode in ("fp8-studies", "fp8-anchor", "fp8-rooms")
                    else args.mode
                )
                if not args.mode.startswith("base-"):
                    self.params["features"].append("qwen-edit")
                    self.params["models"].append(studio.qwen_edit.MODEL)
                    self.params["variant"] = args.mode.replace("-", "_")
                    self.params["cases"] = [
                        dict(controls()[i], model=studio.qwen_edit.MODEL)
                        for i in (1, 6, 5, 2, 7, 8, 4, 0, 3)
                    ]
                    if args.mode in ("fp8-studies", "fp8-anchor"):
                        self.params["variant"] = "fp8mixed"
                        self.params["cases"] = [
                            dict(x, model=studio.qwen_edit.MODEL) for x in studies()[3:]
                        ]
                    if args.mode == "fp8-rooms":
                        self.params["variant"] = "fp8mixed"
                        self.params["cases"] = [
                            dict(x, model=studio.qwen_edit.MODEL) for x in room_edits()
                        ]
                    self.limit = 3200
            if args.mode == "fp8-anchor":
                self.params["portrait_anchor"] = True
                self.params["cases"] = [
                    c for c in self.params["cases"] if c["views"] > 1
                ]
            if args.mode in ("matrix", "matrix-resolve"):
                self.params["cases"] += [dict(controls()[2], name="large", edge=2048)]
            if args.mode == "matrix-resolve":
                # The portrait is a completed synthetic Qwen output from the
                # matched panel. Preserve the exact bytes and keep generated
                # resolution distinct from the subsequent Resolve output.
                self.add(args.output.parent / "fp8mixed" / "A06.png", "portrait.png")
                sha = hashlib.sha256(self.files["portrait.png"]).hexdigest()
                assert (
                    sha
                    == "762f8f708266131f1f239c7aed85769fc37bbfd8d60e4e6343a879ed66c27202"
                )
                self.params["resolve_portrait"] = sha
                self.params["features"].extend(("enhance", "resolve", "photo", "ultra"))
        for path in (base.ROOT / "coresome").glob("creator_*.py"):
            self.add(path)
        for name in ("application_server.py", "image_studio.py"):
            self.add(base.ROOT / "coresome" / name)
        if args.count == 2:
            assert args.rig in ("rig3", "rig4") and args.mode == "fp8mixed"
            self.params["dual"] = True
            self.params["cases"] = [self.params["cases"][i] for i in (0, 4, 1)]
            self.add(HERE / "dual.py")
        self.add(HERE / "worker.py", "setup_case.py")
        self.probe = (base.HERE / "probe.py").read_text()
        self.digest = hashlib.sha256(self.probe.encode()).hexdigest()

    def reserve(self, rows, rig, count, limit):
        prior = [r for r in rows if r["name"].startswith(self.prefix + rig + "-")]
        assert all(r["stopped_at"] and r["gpu_count"] in (1, 2) for r in prior)
        seconds = sum(
            r["gpu_count"] * math.ceil(float(r["billable_seconds"])) for r in prior
        )
        assert count in (1, 2) and 0 < limit <= 3200
        assert seconds + count * (limit + 180) <= 43200
        return seconds


def ready_window(args, bridge, campaign):
    """Wait for a complete capacity sample after a release. Never take a busy host."""

    def available():
        code, view = bridge.request("GET", "/api/v1/overview")
        if code != 200:
            raise RuntimeError("Unavailable scheduler snapshot")
        host = next(r for r in view["hosts"] if r["host_id"] == args.rig)
        boards = [g for g in view["gpus"] if g["host_id"] == args.rig]
        if not boards or any(
            g["state"] != "MINING"
            or g.get("instance_id")
            or g.get("orphaned_local_claim")
            for g in boards
        ):
            raise RuntimeError("Another workload owns this host window")
        pins = {
            e["cache_id"]: e["revision"]
            for e in host["model_cache"]["entries"]
            if e["state"] == "ready"
        }
        if not campaign.pins.items() <= pins.items():
            raise RuntimeError("Required verified cache is absent")
        if host["storage"]["included_workspace_gib_per_gpu"] < 5:
            return False
        return any(
            (args.rig, g["model"]) in q.caps.IMAGE_DEVICES
            and g["commercial_qualified"]
            and (not args.base4080 or g["model"].endswith("4080"))
            and not q.reason(host, g)
            for g in boards
        )

    return q.wait_for(available, timeout=185, interval=10, label="qualified capacity")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", choices=q.TARGETS)
    parser.add_argument(
        "mode",
        choices=[
            "anchors",
            "campaign",
            "matrix",
            "matrix-resolve",
            "base",
            "interiors",
            "rooms",
            "studies",
            "recovery",
            "collection",
            "base-private",
            "base-rest",
            "fp8-studies",
            "fp8-anchor",
            "fp8-rooms",
            "fp8mixed",
            "bf16",
            "int8-convrot",
        ],
    )
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--weights", type=Path, default=Path.home() / "image-assets-qualification"
    )
    parser.add_argument("--wait-for-window", action="store_true")
    parser.add_argument("--base4080", action="store_true")
    parser.add_argument("--attended-internal-trial", action="store_true", required=True)
    parser.add_argument(
        "--dual5080",
        action="store_true",
        help="Private FP8 capacity comparison after single-device testing",
    )
    args = parser.parse_args()
    args.count = 2 if args.dual5080 else 1
    if args.dual5080 and (
        args.mode != "fp8mixed" or args.rig not in ("rig3", "rig4") or args.base4080
    ):
        parser.error("Dual trial requires FP8 Mixed on a 5080 host.")
    if not __debug__:
        parser.error("Assertions required")
    os.umask(0o077)
    campaign = Trial(args)
    campaign.script(["test"])

    def interrupt(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGINT, interrupt)
    with (Path.home() / f".coresome-video29-{args.rig}.lock").open("a") as fence:
        fcntl.flock(
            fence, fcntl.LOCK_EX | (0 if args.wait_for_window else fcntl.LOCK_NB)
        )
        bridge = Bridge()
        try:
            args.output.mkdir(mode=0o700)
            with tempfile.TemporaryDirectory() as work:
                if "staging" in campaign.params:
                    from scripts.creative import rental

                    rental.run(args, bridge, Path(work), campaign)
                else:
                    ready_window(args, bridge, campaign)
                    q.run(args, bridge, Path(work), campaign)
        finally:
            bridge.close()


if __name__ == "__main__":
    main()
