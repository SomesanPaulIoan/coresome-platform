"""Build the isolated A14B wave worker without editing the matched serial program."""
import hashlib
import json
from pathlib import Path

from scripts.phase29audit.cases import replace

HERE = Path(__file__).parent
CONTROL = HERE.parents[1] / "docs/evidence/phase30/wan-t2v-5080-trio.json"
PIN = "b0211a366ace34f7064b7e2c06b6dc01b4c2367dde04e37bf1ca9b03fa76276c"


def adapt(task):
    raw = CONTROL.read_bytes()
    if CONTROL.is_symlink() or hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError("Check the matched BF16 reference")
    control = json.loads(raw)
    if (task.params["shot"] != control["shot"] or task.params["boards"] != control["count"] or
            task.params["checkpoint"][:2] != control["model"] or task.params["task"] != "t2v"):
        raise ValueError("Different input or model")
    seed = 31100
    take = control["takes"][f"bf16-{seed}"]
    task.params.update(seeds=[seed], precisions=["bf16"], match=dict(
        initial=take["initial"], high=take["high"]["final"], low=take["low"]["final"],
        text=control["text_sha256"], receipt=control["receipt_sha256"]))
    task.add(HERE / "overlap.py")
    task.add(HERE / "wan_wave.py")
    src = task.files["transformer.py"].decode()
    src = replace(src, "    def predict(self,x,t,context,image,check):",
                  """    start_stage = staticmethod(lambda: None)

    def predict(self,x,t,context,image,check):
        self.start_stage()""")
    src = replace(src, "            device=torch.device(\"cuda\",slot)",
                  """            if slot:
                self.start_stage()
            device=torch.device("cuda",slot)""")
    task.files["transformer.py"] = src.encode()
    src = task.files["setup_case.py"].decode()
    src = replace(src, "one sharded expert, serial paired guidance", "one sharded expert, staggered paired guidance")
    src = replace(src, "        prev=model.calls.copy()", """        from wan_wave import Wave
        pair=Wave()
        entry["control"]=pair.control(model,self.x,solver.route[first],emb,image,check,digest)
        prev=model.calls.copy()
        entry["pre"]=memory(True)""")
    src = replace(src, 'pos,neg=(model.predict(self.x,route["t"],text,image,check) for text in emb)',
                  """pos,neg=pair.predict(model,self.x,route,emb,image,check)
                if i==first:
                    entry["predictions"]=[digest(pos),digest(neg)]
                    if entry["predictions"]!=entry["control"]["predictions"]:
                        raise ValueError("Changed CFG prediction")""")
    src = replace(src, "        entry[\"measure\"]=measure(loop)", """        try:
            entry["measure"]=measure(loop)
        finally:
            pair.close()""")
    src = replace(src, "    for stage in (\"high\",\"low\"):", """    match=report["match"]=params["match"]
    assert len(scenes)==1 and scenes[0].info["initial_sha256"]==match["initial"]
    assert report["text_sha256"]==match["text"]
    for stage in ("high","low"):""")
    src = replace(src, '                if stage=="low":', """                if digest(scene.x)!=match[stage]:
                    raise ValueError("Changed expert endpoint")
                if stage=="low":""")
    task.files["setup_case.py"] = src.encode()


def audit(folder):
    """Match both solver boundaries, every input and the complete native decode."""
    import av
    import numpy as np
    from scripts.phase30profile.receipts import trace, require, measure_steps, sha
    from scripts.phase30profile.flow import schedule
    from scripts.phase30profile.launch import RATE
    from scripts.phase30profile.wan_clock import check

    trial, job, fingerprint = trace(folder)
    require(job.mode == "t2v-wave" and trial["setup"]["complete_samples"] == 1, "Incomplete wave")
    control = folder.parent / "rig4-3-t2v-pair"
    serial, _, base = trace(control)
    match = job.params["match"]
    require(base == match["receipt"] and trial["match"] == match and
            trial["shot"] == serial["shot"] == job.params["shot"] and
            trial["text_sha256"] == serial["text_sha256"] == match["text"], "Wrong reference")
    run, = trial["runs"]
    require((run["precision"], run["seed"], run["initial_sha256"]) == ("bf16", 31100, match["initial"]),
            "Wrong initial condition")
    old, = [r for r in serial["runs"] if r["seed"] == 31100 and r["precision"] == "bf16"]
    parts = run["stages"]
    stats = measure_steps(parts, 3, "wan")
    previous = measure_steps(old["stages"], 3, "wan")
    _, route = schedule("t2v")
    require([{k: row[k] for k in ("expert", "t", "cfg")} for stage in parts for row in stage["steps"]] == route,
            "Changed expert, guidance or timestamps")
    require([c["after"] for c in trial["release_checks"]] and
            [c["before"] for c in trial["release_checks"]] == ["high", "low"] and
            all(len(c["after"]) == 3 and max(r["allocated"] for r in c["after"]) <= 2**30
                for c in trial["release_checks"]), "Check expert release")
    require([(r["expert"], r["precision"], r["weights"]) for r in trial["conversions"]] ==
            [(r["expert"], r["precision"], r["weights"]) for r in serial["conversions"] if r["precision"] == "bf16"],
            "Weight census changed")
    first = match["initial"]
    checks = []
    for m, ref, name in zip(parts, old["stages"], ("high", "low"), strict=True):
        require(m["expert"] == name and m["first"] == ref["first"] and m["blocks"] == ref["blocks"] and
                m["initial_sha256"] == ref["initial_sha256"] == m["control"]["initial"] == first and
                m["latent_sha256"] == ref["latent_sha256"] == match[name] and
                m["predictions"] == m["control"]["predictions"] and len(set(m["predictions"])) == 2,
                "Unverified branch or solver output")
        require(all([(h["src"], h["dst"]) for h in row["hops"]] == [(0,1), (1,2)] * 2
                    for row in [m["control"], *m["steps"]]), "Check complete paths")
        checks.append(dict(expert=name, predictions=m["predictions"], end=match[name],
                           serial_first_probe_s=m["control"]["seconds"], steps=len(m["steps"]),
                           serial_s=ref["measure"]["wall_s"], wave_s=m["measure"]["wall_s"]))
        first = match[name]

    stem = "bf16-31100"
    require(set(trial["artifacts"]) == {stem + ".mp4", stem + ".npz"}, "Check unexpected outputs")
    videos = []
    for path in (control, folder):
        with np.load(path / (stem + ".npz"), allow_pickle=False) as archive:
            x = archive["samples"]
            require(x.dtype == np.float32 and x.shape == (1,16,5,136,240) and np.isfinite(x).all()
                    and sha(x.tobytes()) == first, "Changed latent")
        videos.append(check(path / (stem + ".mp4")))
    with av.open(str(control / (stem + ".mp4"))) as a, av.open(str(folder / (stem + ".mp4"))) as b:
        for clip in (a, b):
            clip.streams.video[0].codec_context.thread_count = 2
        for f, g in zip(a.decode(video=0), b.decode(video=0), strict=True):
            require(np.array_equal(f.to_ndarray(), g.to_ndarray()), "Decoded pixels differ")
    return dict(receipt_sha256=fingerprint, control_sha256=base, stages=checks, exact_decoded_pictures=17,
                original_video_sha256=[v["sha256"] for v in videos], setup=trial["setup"],
                ready_s=trial["ready_seconds"], equivalent_usd=trial["ready_seconds"] * 3 * float(RATE["rig4"]) / 3600,
                serial_s=previous["wall_s"], wave_s=stats["wall_s"], ratio=previous["wall_s"]/stats["wall_s"],
                precision="bf16", seed=31100, gpu_count=3, thermal_changes=trial["adaptive_changes"],
                unaffected_miners=trial["unaffected_miners"], closed_intervals=trial["closed_intervals"],
                mining_restored=trial["mining_restored"], storage_released=trial["storage_released"],
                decoder_s=run["decode_s"], encoder_s=run["video"]["encode_s"], profile=stats,
                note="Probe calls are included in Ready time only. No new creative candidate.")


if __name__ == "__main__":
    import argparse
    from scripts.phase30.safepoint import json_bytes, write_new
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    result = audit(folder)
    write_new(folder / "wave-audit.json", json_bytes(result))
    print(result["serial_s"], result["wave_s"], result["ratio"], result["equivalent_usd"])
