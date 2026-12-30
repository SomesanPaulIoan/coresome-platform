"""Offline cross-checks for the Phase 28 receipts, with optional private download verification."""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import zipfile


def check_evidence(folder):
    def read(name):
        return json.loads((folder / (name + ".json")).read_bytes())

    operations = read("operations")
    sessions = read("acceptance")
    probes = read("engineering")["trials"] + read("quality")
    summary = operations["summary"]
    rows = operations["usage"]
    assert len(probes) == 17 and len(rows) == 23 and len(sessions) == 5
    assert len({r["started_at"] for r in rows}) == len(rows)
    states = Counter(j["state"] for p in probes for j in p["runs"])
    assert states == {"complete": 202, "failed": 2}
    for r in rows:
        assert r["instance_status"] == "TERMINATED" and r["stopped_at"] > r["started_at"]
        assert abs(r["stopped_at"] - r["started_at"] - r["billable_seconds"]) < .0001
        assert ("trial" in r) != ("browser" in r)
    assert Counter(r["trial"] for r in rows if "trial" in r) == Counter(p["trial"] for p in probes)
    for probe in probes:
        assert probe["exact_gpu"] and probe["mining_restored"] and probe["storage_released"]
        assert probe["intervals_closed"] == 1
        row, = [r for r in rows if r.get("trial") == probe["trial"]]
        assert row["gpu_models"] == ["NVIDIA GeForce " + probe["gpu"]]
        assert abs(row["billable_seconds"] - probe["ready_seconds"]) < .001
        assert abs(probe["rate_usd"] * probe["ready_seconds"] / 3600 - probe["ready_equivalent_usd"]) < 1e-8
    spent = Decimal(0)
    for name, run in sessions.items():
        assert run["signed"] and run["production"] and run["logout"] and not run["unexpected"]
        assert run["launches"] == 1 and run["final_state"] == "TERMINATED" and run["open_usage_usd"] == 0
        intervals = [r for r in rows if r.get("browser") == name]
        assert len(intervals) == (2 if name == "pilot1" else 1)
        assert all(r["gpu_models"] == ["NVIDIA GeForce RTX " + run["gpu"]] for r in intervals)
        ready = sum(r["billable_seconds"] for r in intervals)
        assert abs(ready * run["rate"] / 3600 - run["internal_credit_delta_usd"]) < 1e-6
        spent += Decimal(str(run["internal_credit_delta_usd"]))
    assert spent == Decimal(summary["qa_credit_usd"])
    assert Decimal(summary["allowance_before_qa"]) - spent == Decimal(summary["allowance_after_qa"])
    for key, field in (("qa_ready_seconds", "browser"), ("engineering_ready_seconds", "trial"),
                       ("ready_seconds_total", "started_at")):
        assert abs(summary[key] - sum(r["billable_seconds"] for r in rows if field in r)) < .001
    assert abs(sum(p["ready_equivalent_usd"] for p in probes) - summary["engineering_equivalent_usd"]) < 1e-7
    assert sessions["pilot1"]["recovered"] and sessions["pilot2"]["verified_cross_rig_export"]
    assert sessions["film2"]["first_frame_verified"] and sessions["film2"]["decode"]["distinct_y_planes"] == 49
    assert sessions["film1"]["failed_stage"] == "open video"
    deployments = operations["deployments"]
    scope = deployments["access-final"]
    assert scope["temporary_accounts"] == 0 and scope["denied_qa"] == 2 and scope["approved_owners"] == 1
    assert scope["owner_mfa_verified"] and scope["digests_match"] and scope["signed_projects"]
    assert set(scope["features"]) == {"enhance", "photo", "large", "inpaint"}
    for name in ("service-deploy", "service-deploy2", "founder"):
        action = deployments[name]
        assert action["protected_unchanged"] and action["public_checks"] and action["migrations"] == 0
        assert action["backup"]["restore_verified"] and action["backup"]["replica_verified"]
    snapshots = operations["snapshots"]
    boards = snapshots["final"]["boards"]
    assert len(boards) == 20 and boards.keys() == snapshots["pre"]["boards"].keys()
    assert not any(b["claimed"] or b["orphan"] for b in boards.values())
    assert sum(bool(b["miner"]) and b["eligible"] and b["hashrate"] > 0 for b in boards.values()) == 19
    held, = [b for b in boards.values() if not b["miner"]]
    assert held["host"] == "rig1" and held["thermal"] == "inspection" and not held["eligible"]
    assert all(boards[k]["miner"] == b["miner"] for k, b in snapshots["before-founder"]["boards"].items())
    return sessions, read("media")


def check_private(root, sessions, media):
    # These are reviewed local exports. Authorization of signed projects is
    # exclusively the server's responsibility. The local reader checks hashes.
    from PIL import Image, ImageChops
    from founder import verified

    for item in media["recordings"]:
        path = (root / item["path"]).resolve(strict=True)
        assert path.is_relative_to(root.resolve()) and item["decoded"] > 0
        with path.open("rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"]
    p = root / "Presets"
    for item in sessions["pilot3"]["files"]:
        assert Path(item["name"]).name == item["name"]
        with (p / item["name"]).open("rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"]
    project, _ = verified(p / "presets.csproject")
    assets = project["assets"]
    assert [a["settings"]["steps"] for a in assets] == [4, 12, 25, 32, 40]
    assert {a["settings"]["seed"] for a in assets} == {28041}
    assert len({a["settings"]["prompt"] for a in assets}) == 1
    with zipfile.ZipFile(p / "presets.zip") as bundle:
        assert bundle.testzip() is None and len(bundle.namelist()) == 5
        assert {hashlib.sha256(bundle.read(k)).hexdigest() for k in bundle.namelist()} == {a["src"] for a in assets}

    for archive, image in (("spot", "spot.png"), ("campaign", "spot2.png")):
        project, objects = verified(p / (archive + ".csproject"))
        edit = [a for a in project["assets"] if a.get("settings", {}).get("operation") == "inpaint"][-1]
        assert objects[edit["src"]] == (p / image).read_bytes()
        source, mask, result = [Image.open(io.BytesIO(objects[edit[k]])).convert("RGBA")
                                for k in ("source", "mask", "src")]
        with Image.open(root / "Originals/perfume-before.png") as original:
            assert not any(x.getbbox() for x in ImageChops.difference(original.convert("RGBA"), source).split())
        outside = mask.getchannel("A").point(lambda x: 0 if x else 255)
        assert 0 < outside.histogram()[0] < 28000
        channels = ImageChops.difference(source, result).split()
        assert any(c.getbbox() for c in channels)
        assert all(not ImageChops.multiply(ch, outside).getbbox() for ch in channels)
        if archive == "campaign":
            last = project["assets"][-1]
            assert last["source"] == edit["src"] and last["settings"]["factor"] == 4
            assert objects[last["src"]] == (p / "spot-4k.png").read_bytes()
            assert (last["width"], last["height"]) == (4096, 4096)

    frame, objects = verified(p / "frame.csproject")
    assert len(frame["assets"]) == 2
    for asset, path, side in zip(frame["assets"], [root / "Video/last-frame.png", p / "frame-4x.png"],
                                 [480, 1920], strict=True):
        with Image.open(io.BytesIO(objects[asset["src"]])) as member, Image.open(path) as output:
            assert member.size == output.size == (side, side)
            diff = ImageChops.difference(member.convert("RGBA"), output.convert("RGBA"))
            assert not any(ch.getbbox() for ch in diff.split())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private", type=Path, help="Extracted, trusted founder review directory")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Verification requires assertions")
    receipts, recordings = check_evidence(Path(__file__).resolve().parents[2] / "docs/evidence/phase28")
    print("Release, fleet, credit and interval records reconciled")
    if args.private:
        check_private(args.private, receipts, recordings)
        print("Verified recordings, presets, local edits, enlargement and video return")
