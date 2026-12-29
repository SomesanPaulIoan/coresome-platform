"""Reproduce every native handoff decision without generating or granting any model."""
import csv
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coresome import creator_capabilities as caps
from coresome.creator_queue import CreatorQueue, Conflict


def describe(model, preset, n, fps):
    return f"{model} / {preset['id']} / {n}f @ {fps}"


def profiles(scope):
    device = scope.gpu if scope in caps.ESSENTIAL_16 else None
    for model in (scope.renderer, *caps.SWITCHING_RELEASES.get(scope, ())):
        controls = caps.model_controls(scope.renderer, model, device=device)
        for preset in controls["presets"]:
            size, = (r for r in controls["native_sizes"] if r["size"] == preset["native"])
            for n in size["frames"]:
                settings = caps.studio_resolution(dict(aspect=preset["id"], length=n), model, device=device)
                yield describe(model, preset, n, controls["fps"]), settings, controls["image_conditioning"]


def check():
    for scope in caps.VIDEO_SCOPES:
        label = f"{scope.count} × {scope.gpu}"
        if scope not in (*caps.PRO_WORKSPACES, *caps.ESSENTIAL_16, caps.ESSENTIAL_4090):
            label += " (standalone)"
        choices = list(profiles(scope))
        targets = [(name, s) for name, s, conditioned in choices if conditioned]
        for name, s, _ in choices:
            source = dict(kind="video", state="completed", settings=s, output=dict(
                width=s["output_width"], height=s["output_height"], fps=s["fps"], frames=s["length"]))
            if not targets:
                yield label, name, "", "No conditioned model"
            for target, settings in targets:
                spec = dict(point="last", index=s["length"]-1)
                mismatch = any(s[k] != settings[k] for k in ("width","height","output_width","output_height"))
                candidate = dict(settings)
                try:
                    CreatorQueue._handoff(source, candidate, spec, None, None)
                except Conflict:
                    if not mismatch:
                        raise
                    CreatorQueue._handoff(source, candidate, dict(spec, convert=True), None, None)
                else:
                    if mismatch:
                        raise RuntimeError("Conversion succeeded without consent")
                if candidate["handoff"]["converted"] != mismatch:
                    raise RuntimeError("Incorrect handoff decision")
                yield label, name, target, "Fit after confirmation" if mismatch else "Same canvas"


if __name__ == "__main__":
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("Configuration", "Source", "Conditioned target", "Queue acceptance"))
    writer.writerows(check())
