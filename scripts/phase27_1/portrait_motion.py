"""Audit duplicate references separately, retaining the complete original result."""

from pathlib import Path
import json
import sys
import hashlib

import numpy as np
import torch

from coresome import creator_inference as inference
from scripts.phase27_1.portrait import raw, scores


def main(root, weights):
    torch.set_num_threads(2)
    model = inference.Engine({inference.RIFE: weights}, device="cpu", tile=320, check=lambda: None)
    base = json.loads(Path("docs/evidence/phase27-1/portraits.json").read_text())
    rows = []
    for name, metadata in base["measurements"].items():
        path = root / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != metadata["sha256"]:
            raise ValueError("Check original source bytes.")
        frames = list(raw(path))
        for i in range(1, 15, 2):
            a, x, b = frames[i - 1 : i + 2]
            duplicate = any(np.array_equal(np.asarray(x), np.asarray(f)) for f in (a, b))
            result = model.render(a, b, 0.5)
            rows.append(
                dict(
                    file=name,
                    index=i,
                    exact_repeat=duplicate,
                    hold_db=float(scores(x, a, {}, "hold")["psnr_db"]),
                    rife_db=float(scores(x, result, {}, "rife")["psnr_db"]),
                )
            )

    def stats(rr):
        return dict(
            n=len(rr),
            wins=sum(r["rife_db"] > r["hold_db"] for r in rr),
            hold_db=float(np.mean([r["hold_db"] for r in rr])),
            rife_db=float(np.mean([r["rife_db"] for r in rr])),
        )

    print(
        json.dumps(
            dict(all=stats(rows), distinct=stats([r for r in rows if not r["exact_repeat"]]), samples=rows),
            indent=2,
        )
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
