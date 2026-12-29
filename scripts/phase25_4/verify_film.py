"""Verify the downloaded Studio chain and edit without producing or modifying video."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import av
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase25_1.verify_delivery import decode, mix, score


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def inspect(path):
    with path.open("rb") as f:
        header = f.read(140)
        assert header[:8] == b"CORESP01"
        size = int.from_bytes(header[-4:], "big")
        assert 0 < size <= 4 * 1024**2
        manifest = f.read(size)
        assert digest(manifest).encode() == header[8:72]
        model = json.loads(manifest)
        assert model["version"] == 2
        for item in model["files"]:
            assert 0 < item["size"] <= 512 * 1024**2
            data = f.read(item["size"])
            assert len(data) == item["size"] and digest(data) == item["sha256"]
        assert not f.read(1)
    return model


def verify(source, revision):
    run = json.loads((source / "receipt.json").read_bytes())
    cut = json.loads((revision / "receipt.json").read_bytes())
    assert run["signed"] and run["production"] and run["launches"] == 1 and run["mode"] == "snow"
    assert cut["same_workspace"] and cut["source"] == digest((source / "Edit.csproject").read_bytes())
    assert cut.get("project_and_media_restored") or cut.get("first_cut_already_checked")
    project = revision / "Edit.csproject"
    assert cut["archive"]["sha256"] == digest(project.read_bytes())
    model = inspect(project)
    sources = model["project"]["composition"]
    edit = sources["edit"]
    assert edit["fps"] == 16
    video = sorted((x for x in edit["clips"] if x["track"] == "video"), key=lambda x:x["at"])
    assert len(video) == 7 and len(sources["videos"]) == 6 and video[0]["at"] == 0
    assert all(a["at"] + a["duration"] == b["at"] for a, b in zip(video, video[1:]))
    assert video[0]["media_index"] == video[1]["media_index"]
    assert video[0]["offset"] + video[0]["duration"] == video[1]["offset"]
    assert [v["fadeOut"] for v in video] == [0]*6 + [9]
    assert video[-1]["at"] + video[-1]["duration"] == 292
    assert {x["track"] for x in edit["clips"]} == {"video","music","ambience"}
    jobs = run["jobs"][:-1]
    measured, last = {}, None
    ids = {x["sha256"] for x in model["files"]}
    assert len(jobs) == 8
    for i, job in enumerate(jobs):
        name = job["file"]
        assert name == (f"scene-{i+1:02d}.mp4" if i < 6 else ("score.wav" if i == 6 else "surf.wav"))
        p = source / name
        assert digest(p.read_bytes()) == job["sha256"] and job["sha256"] in ids
        if i >= 6:
            track = score(p)
            measured[name] = dict(seconds=len(track)/48000, rms=float(np.sqrt((track**2).mean())))
            continue
        info, first, end = decode(p, False)
        assert job["conditioned"] == bool(i)
        assert job["renderer"] == ("wan22-i2v-a14b-fp8" if i else "wan22-t2v-a14b-fp8")
        assert model["files"][video[i+1]["media_index"]]["sha256"] == job["sha256"]
        if i:
            assert job["prepared"] == digest((source / f"condition-{i}.png").read_bytes())
            assert job["prepared"] == job["source"] == digest((source / f"end-{i}.png").read_bytes())
            assert job["handoff"]["index"] == 48 and not job["handoff"]["converted"]
            assert job["source_seed"] == jobs[i-1]["seed"]
            info.update(reference_matches_native=True, handoff_mean_luma_delta=float(np.abs(first-last).mean()))
        measured[name], last = info, end
    film = revision / "Film.mp4"
    assert digest(film.read_bytes()) == cut["archive"]["delivery"] == cut["final_export"]["sha256"]
    info, _, _ = decode(film, True)
    audio, _ = mix(film, info)
    assert info["frames"] == 438 and not info["trailing_black_frames"]
    with av.open(str(film)) as c:
        light = [float(f.reformat(width=160,height=90,format="gray").to_ndarray().mean()) for f in c.decode(video=0)]
    assert min(light[:-15]) > 5
    measured[film.name] = dict(**info, **audio, interior_black_frames=sum(n <= 5 for n in light[:-15]))
    return dict(project=model["project"]["title"], measured=measured, archive=cut["archive"],
                edit=[{k:v for k,v in c.items() if k != "id"} for c in edit["clips"]],
                jobs=jobs+[cut["final_export"]], initial_export=run["jobs"][-1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("revision", type=Path)
    if not __debug__:
        parser.error("Verification needs Python assertions enabled")
    args = parser.parse_args()
    print(json.dumps(verify(args.source,args.revision), indent=2))
