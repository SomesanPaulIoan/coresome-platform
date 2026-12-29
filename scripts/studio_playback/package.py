"""Rebuild the tested one-file backport without shipping the unreleased enhancement editor."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.studio_playback.release import EDITOR, PINNED, hashes, digest

PRODUCTION = "fc9403e470b4f977898e35f59bf37719ae49122d"
BEFORE = "38386061a343a472ae85d8965fd47851dc52a389"
PLAYBACK = "bd2bc0f148e80f9feb45c411f50caf0e149be256"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def package(destination, revision):
    commit = git("rev-parse", "--verify", revision + "^{commit}").decode().strip()
    if git("rev-parse", "HEAD").decode().strip() != commit:
        raise ValueError("Check out the reviewed revision before packaging.")
    tree = destination / "client"
    tree.mkdir(parents=True, mode=0o700)
    for name in git("ls-tree", "-r", "--name-only", PRODUCTION, "gateway/static").decode().splitlines():
        target = tree / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git("show", PRODUCTION + ":" + name))
    # Reconstruct the deployed backport before applying the ruler correction.
    backport = git("diff", BEFORE, PLAYBACK, "--", EDITOR)
    subprocess.run(["git", "apply", "--whitespace=error"], input=backport, cwd=tree, check=True)
    if hashes(tree) != PINNED:
        raise ValueError("The live baseline does not match the reviewed client.")
    patch = git("diff", PLAYBACK, commit, "--", EDITOR)
    subprocess.run(["git", "apply", "--whitespace=error"], input=patch, cwd=tree, check=True)
    subprocess.run(["node", "--check", str(tree / EDITOR)], check=True)
    # Include the imported release guards only. The gateway copies just EDITOR.
    modules = sorted({Path(m.__file__).resolve().relative_to(ROOT) for m in sys.modules.values()
                      if getattr(m, "__file__", None) and Path(m.__file__).resolve().is_relative_to(ROOT)
                      and m.__name__ != "__main__"})
    with tarfile.open(destination / "stage.tar.gz", "x:gz") as archive:
        archive.add(tree / EDITOR, arcname=EDITOR)
        for name in modules:
            path = ROOT / name
            if path.suffix != ".py" or path.read_bytes() != git("show", f"{commit}:{name}"):
                raise ValueError("Unexpected release dependency")
            archive.add(path, arcname=str(name))
    print(commit[:12], digest(tree / EDITOR))


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("revision")
    args = parser.parse_args()
    package(args.destination.resolve(), args.revision)
