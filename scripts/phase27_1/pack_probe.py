"""Build a private one-use experiment for a fresh approved Studio QA allocation."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from zipfile import ZipFile

from scripts.phase27.ridge import ROOT, project, timeline, inference


def build(args):
    with tempfile.TemporaryDirectory() as workdir:
        work = Path(workdir)
        p, assets = project(work, args.source)
        plan = timeline.render_settings(
            p,
            assets.__getitem__,
            "Ridge research",
            dict(resolution=2160, fps=60, quality="high", preset="project", burn=True),
            enhanced=True,
        )
        for pin in (inference.RIFE,):
            inference.verified(args.weights, pin)
        with ZipFile(args.target, "x") as z:
            z.write(Path(__file__).with_name("cuda_probe.py"), "__main__.py")
            for part in ("inference", "coefficients", "media", "timeline"):
                name = f"creator_{part}.py"
                z.write(ROOT / "coresome" / name, name)
            z.writestr("settings.json", json.dumps(plan))
            for path in work.rglob("*"):
                if path.is_file():
                    z.write(path, str(path.relative_to(work)))
            for pin in (inference.RIFE,):
                z.write(args.weights / pin[2], pin[2])
            for file in ("Practical-RIFE-MIT.txt",):
                z.write(ROOT / "docs/licenses" / file, file)
            z.write(ROOT / "docs/PHASE_27_MODELS.md", "attribution.md")
        print(hashlib.sha256(args.target.read_bytes()).hexdigest())


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "weights", "target"):
        parser.add_argument(name, type=Path)
    if not __debug__:
        parser.error("Verification requires assertions")
    build(parser.parse_args())
