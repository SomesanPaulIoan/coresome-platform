"""One optional directional correction to the 4090 walk after both full scenes close."""
from decimal import Decimal
import hashlib
import math
from pathlib import Path

from scripts.phase29audit.cases import read
from scripts.phase29audit.trials import PREFIX, PRO


PARENT = "580297fe0d2ca691d81abef737280b49fe793d7451d67ce5a214140aee8d2e2d"
MAX_READY = 14000  # Includes 180 seconds for termination. Charge against the unused scene balance.
MOVES = (
    "Wide full-length view with clear sky above all three heads. The dolly draws back faster so "
    "the three women get smaller as their walking pace eases. They walk straight on down the sand. "
    "The wide lens pans smoothly right towards the sea. The palm trees and all three walkers slide "
    "together towards the left edge. More turquoise ocean enters from the right, the horizon stays level.",
    "One continuous wide shot. The camera pans away from the walkers to the right, out to sea. "
    "The entire tree line sweeps left and leaves the picture. The three women walk on along the sand, "
    "passing out through the far left edge one after the other, green first, white second, burgundy last. "
    "Their figures stay small against the expanse of wet sand. The moving foam fills the foreground.",
    "The smooth rightward panorama carries on across empty wet sand towards turquoise ocean. "
    "The last strip of distant beach moves off the far left. A wave breaks from right to left "
    "across the foreground, the foam curving towards the camera. Level horizon. Deep focus.",
)


def plan(t, root):
    from scripts.phase29audit.horizon import verify
    parent = root/"rig2-horizon"
    prior = read(parent/"trial.json")
    if (verify(parent)["sha256"] != PARENT or prior["requests"] != t.params["shots"]
            or any(t.params[k] != prior[k] for k in ("checkpoint", "vae"))
            or prior["input_sha256"]["cast0.png"] != hashlib.sha256(t.files["cast0.png"]).hexdigest()):
        raise ValueError("Wrong parent or settings")
    for i, prompt in enumerate(MOVES, 2):
        t.params["shots"][i]["prompt"] = prompt
    locked = {}
    for i in range(2):
        name = f"latent{i}.npz"
        t.add(parent/name)
        locked[name] = prior["artifacts"][name]
        if hashlib.sha256(t.files[name]).hexdigest() != locked[name]:
            raise ValueError("Changed protected latent")
    t.params["retake"] = dict(parent=PARENT, locked=locked, anchor=prior["anchor_sha256"])
    t.limit = MAX_READY - 180
    t.root = root


def admit(rows, root, rig, count, limit):
    """Reconcile both ledgers before admitting any work. No repeat or use of the diagnostic balance."""
    if (rig, count, limit) != ("rig2", 4, MAX_READY-180):
        raise ValueError("One four-board repair only")
    expected = []
    scene_cost = diagnostic = Decimal(0)
    boards = 0
    paired = set()
    for path in sorted(Path(root).glob("rig*/trial.json")):
        d = read(path)
        host, n = d["rig"], d["count"]
        if (d["billing_group"] != PREFIX or host not in PRO or n not in (1, PRO[host])
                or path.parent.name != host+"-"+d["mode"] or d["mode"] == "retake"
                or d["closed_intervals"] != 1 or len(d["intervals"]) != 1 or d["guard"]
                or not all(d[k] for k in ("storage_released", "mining_restored", "exact_devices"))):
            raise ValueError("Unreconciled parent trial")
        x, = d["intervals"]
        seconds = x["seconds"]
        if (n != x["count"] or seconds != d["ready_seconds"] or not 0 < seconds
                or not math.isclose(x["stopped_at"]-x["started_at"], seconds, abs_tol=.001)):
            raise ValueError("Unexpected Ready interval")
        expected.append((host, n, x["started_at"], x["stopped_at"], seconds))
        charge = Decimal(str(seconds))*n*Decimal("0.35" if host == "rig2" else "0.27")/3600
        if host == rig:
            boards += n*math.ceil(seconds)
        if d["mode"] == "horizon":
            if d["phase"] != "returned" or n != PRO[host]:
                raise ValueError("Missing complete pair")
            paired.add(host)
            scene_cost += charge
        else:
            diagnostic += charge
    actual = [(r["name"][len(PREFIX):].split("-")[0], r["gpu_count"], r["started_at"],
               r["stopped_at"], r["billable_seconds"]) for r in rows if r["name"].startswith(PREFIX)]
    if len(expected) != 20 or paired != set(PRO) or sorted(expected) != sorted(actual):
        raise ValueError("Control ledger mismatch or open trial")
    if diagnostic > 22 or scene_cost + Decimal("1.40")*MAX_READY/3600 > 22:
        raise ValueError("Insufficient unspent scene allowance")
    return boards
