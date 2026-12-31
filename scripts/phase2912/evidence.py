"""Recompute the nonfinancial screening evidence from verified local outputs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from scripts.phase2912.quality import digest
from scripts.phase2912.review import jread, DOCS
from scripts.phase2912.closeout import save

EXTRA = ["region","package","isolation","camera","trials","story","screening"]


def regression(root, log):
    names = jread(DOCS/"evidence/phase299/tests.json")["suite"]["modules"] + ["test_phase2912_"+s for s in EXTRA]
    match = re.search(r"Ran ([0-9]+) tests in ([0-9.]+)s\s+OK\s+VERIFIED\s*\Z",log.read_text())
    assert match
    checks = []
    for engine in ("chrome","firefox","webkit"):
        for width in (1440,390):
            path = root/"Browser"/f"{engine}-{width}"
            d = jread(path/"browser.json")
            assert (d["engine"],d["width"],d["range"],d["errors"]) == (engine,width,[0,72],[])
            assert all(d[k] is True for k in ("restored","undo","redo","zip","editable","beatGuide"))
            checks.append(dict(d,recording=digest(path/"session.mp4"),tracking=jread(path/"tracking.json")))
    retime = jread(root/"Retiming/results.json")
    browser = {}
    for case in ("retime","legacy"):
        path = root/"Browser"/case
        r = jread(path/"readback.json")
        for sample in (r,retime["speed-0.5"]):
            assert [sample[k] for k in ("seconds","frames","fps","first","last","pitch_hz","av_end_delta_ms")] == [20,480,24,0,239,440,0]
            assert abs(sample["cue_s"]-10)<.05
        browser[case] = dict(readback=r,preview=jread(path/"browser.json"),recording=digest(path/"session.mp4"))
    return dict(suite=dict(modules=names,tests=int(match[1]),seconds=float(match[2]),passed=True),
                scope="Loopback fixture, local media queue, no customer release or screen reader certification.",
                browsers=checks,retime=retime,preview=browser,
                earlier_attempts=["First capture timed out on submission. See Browser/ux1.",
                    "Second outline leaked colour onto skin despite tracking support. See Browser/ux2.",
                    "Final outline has 13 corners. Some source colour remains at the edge."],
                holds=["Independent access and accessibility review", "Full cold, warm, cancellation and fault matrix",
                       "Staged deployment, rollback, signed runtime and founder approval"])


def movement(frames):
    """Three visible head paths in screen order. A common moving camera can raise correlation."""
    import numpy as np
    if len(frames)!=360 or any(len(f["faces"])!=3 for f in frames):
        return {"available":False}
    tracks = np.array([[[face[1],face[2]] for face in f["faces"]] for f in frames])
    y = tracks[:,:,0]
    # Remove slow framing changes. Exclude both ends of the centred one-second filter.
    centred = y[12:-12]-np.lib.stride_tricks.sliding_window_view(y,25,axis=0).mean(axis=-1)
    if np.any(centred.std(axis=0)<.01):
        return {"available":False}
    corr = np.corrcoef(centred.T)
    return dict(available=True,frames=len(frames),screen_order=["left","centre","right"],
        median_face_height_px=np.round(np.median(tracks[:,:,1],axis=0),2).tolist(),
        vertical_residual_rms_px=np.round(np.sqrt((centred**2).mean(axis=0)),3).tolist(),
        pairwise_zero_lag_correlation=np.round(corr,3).tolist())


def counts(root):
    results = {}
    for file in sorted(root.glob("rig*/cast.json")):
        data = jread(file)
        rows = {}
        for take, check in data["checks"].items():
            assert check["sha256"] == digest(file.parent/(take+".mp4"))
            rows[take] = {k:v for k,v in check.items() if k != "observations"}
        results[file.parent.name] = rows
    return results


def highlights(path):
    # Post-hoc exposure review. The original per-shot scores and selection stay frozen.
    import av
    from coresome.creator_media import ShotReview
    review=ShotReview()
    with av.open(str(path)) as clip:
        clip.streams.video[0].codec_context.thread_count=2
        for f in clip.decode(video=0):
            review.observe(f)
    assert review.frames==720
    return dict(longest_run=review.longest_highlight_run,
                start=review.highlight_start if review.longest_highlight_run else None,
                warning=any("bright areas" in m for m in review.warnings(24)))


def chains(root):
    comparisons = {}
    for path in sorted((root/"Chains").glob("*.json")):
        report = jread(path)
        assert report["frames"]==720 and report["sha256"]==digest(path.with_suffix(".mp4"))
        folder = root/path.stem.rsplit("-",1)[0]
        cast = jread(folder/"cast.json")["checks"]
        qa = jread(folder/"quality.json")
        frames, flags, joins = [], [], []
        for row in report["windows"]:
            name = Path(row["source"])
            check = cast[name.stem]
            assert check["sha256"] == row["sha256"] and row["start"]==len(frames)
            flags.extend(i-row["first"]+len(frames) for i in check["garment_flags"])
            if frames:
                joins.append(qa[name.name]["junction"]["join_multiple"])
            frames.extend(check["observations"])
        assert len(frames)==720
        numbers = [len(f["faces"]) for f in frames]
        runs = []
        for i,k in enumerate(numbers):
            if not runs or runs[-1]["visible"]!=k:
                runs.append(dict(first=i,visible=k))
        last = max((i for i,n in enumerate(numbers) if n),default=-1)
        comparisons[path.stem] = dict(guide_windows=report["guided_windows"],approach_counts=dict(Counter(numbers[:360])),
            four_or_more=[i for i,k in enumerate(numbers) if k>=4],garment_flags=flags,
            final_clear_frames=719-last, changes=runs, exposure=highlights(path.with_suffix(".mp4")), approach_motion=movement(frames[:360]), join_ratios=joins, sha256=report["sha256"])
    assert len(comparisons)==9
    return comparisons


def creative(root):
    details = {}
    for path in sorted(root.glob("rig*/quality.json")):
        data = jread(path)
        checked = [x for x in data.values() if "checked" in x]
        details[path.parent.name] = dict(checked=len(checked),errors=len(data)-len(checked),
            frames=sum(d["checked"] for d in checked),with_warnings=sum(bool(d["warnings"]) for d in checked),
            black_frames=sum(len(d["black"]) for d in checked),equal_thumbnail_pairs=sum(len(d["exact_small_repeats"]) for d in checked))
    summary = {k:sum(v[k] for v in details.values()) for k in next(iter(details.values()))}
    films = {}
    for path in sorted(root.glob("*.mp4")):
        data = jread(path.with_suffix(".json"))
        assert digest(path)==data["sha256"]
        films[path.name] = {k:v for k,v in data.items() if k in ("width","height","frames","fps","duration_seconds",
            "bytes","sha256","human_selection","audio_peak","audio_rms","sync","encode_seconds")}
    editing = {file:{k:{a:b for a,b in v.items() if a!="series"} for k,v in jread(root/"Edits"/(file+".json")).items()}
               for file in ("bernini","vace")}
    controls={}
    for folder in ("rig2-coverage","rig4-second"):
        raw=jread(root/folder/"cast.json")["checks"]
        controls[folder]=movement([frame for i in range(3) for frame in raw[f"silk{i}"]["observations"]])
    return dict(automatic_screen_only=True,release=False,video_checks=summary,runs=details,
        scope="Raw Wan windows include pre-roll in frame totals. Black and duplicate screens exclude context. A warning is a review pointer. No two-reviewer passes awarded.",
        exposure_note="Post-hoc on conformed chains. Warn when at least half the 96 by 54 luma sample is 248 or above for at least 0.5 s. Snow, clouds and white backgrounds may be intentional.",
        movement_note="First 15 seconds only. Vertical face centres after subtraction of a centred 25-frame mean at 832 by 480. Common camera movement and detector jitter can both affect these correlations. No inference about stride, identity or foot contact.",
        approach_controls=controls,films=films,chains=chains(root),face_checks=counts(root),composite=jread(root/"PanoramaB/detections.json")["runs"],
        caution="Visible face counts can merge, duplicate and miss people. Garment colours use a small torso patch. Neither metric establishes identity.",
        edits=editing,placement=jread(root/"Edits/placement.json"),preflight_rejection="rig3-vace-2, no scheduler allocation or interval",
        finishing_failure="Road first UHD export exceeded the output limit. A lower bitrate retry retained all frames and audio.",
        essential_intervention="The original Rime plan contradicted the exclusion. Both bounded alternatives were invalid. No affected shots were replaced.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--regression-log",type=Path)
    p.add_argument("--creative",action="store_true")
    args = p.parse_args()
    if not __debug__:
        p.error("Enabled assertions required")
    out = DOCS/"evidence/phase2912"
    out.mkdir(exist_ok=True)
    if args.regression_log:
        d=regression(args.root,args.regression_log)
        save(out/"regression.json",d)
        print(d["suite"]["tests"],len(d["browsers"]))
    if args.creative:
        d=creative(args.root)
        save(out/"creative.json",d)
        print(d["video_checks"],len(d["films"]))
