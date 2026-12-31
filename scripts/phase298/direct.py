"""Private six-shot experiment. Only the signed probe supplies prompts, budgets and source media."""
from pathlib import Path
import time

if __package__:
    from coresome.creator_media import ShotReview
else:
    from creator_media import ShotReview


def inspect(path):
    import av
    with av.open(str(path)) as clip:
        v = clip.streams.video[0]
        v.codec_context.thread_count = 2
        review = ShotReview()
        for frame in clip.decode(video=0):
            review.observe(frame)
        assert v.average_rate == 24 and review.frames == v.frames
    return dict(warnings=review.warnings(24), peak_delta=round(review.peak, 3),
                mean_delta=round(review.change/(review.frames-1), 3),
                flicker_run=review.unstable, static_run=review.longest)


def select(jobs, run, remaining, cap):
    """Retry flagged takes once, spend at most cap extra attempts across the film."""
    if len(jobs) != 6 or not 0 <= cap <= 2:
        raise ValueError("Invalid production allowance")
    selected = []
    attempts = []
    used = 0
    for i, original in enumerate(jobs):
        pick = None
        for take in range(2):
            if take:
                if used >= cap or remaining() < (len(jobs)-i)*145 + 50:
                    break
                used += 1
            job = dict(original, seed=298700+i*5+take, steps=18, shift=5)
            if take:
                job.update(output=original["output"].replace(".mp4", "-retake.mp4"))
            if i % 2:
                # The nine visible context samples never appear twice in the cut.
                job.update(source=selected[-1]["file"], overlap=9, target=[832, 480, 129])
            row = run(job)
            attempts.append(row)
            if row.get("error"):
                continue
            if pick is None or len(row["warnings"]) < len(pick["warnings"]):
                pick = row
            if not row["warnings"]:
                break
        if not pick:
            raise RuntimeError("No complete take for this shot")
        selected.append(dict(file=pick["file"], start=9 if i % 2 else 1, frames=120,
                             review=pick["warnings"]))
    return dict(cuts=selected, attempts=attempts, retries=used, cap=cap)


def prepare(params, batches, report, artifact, check):
    import __main__ as probe
    from creator_storyboard_cpu import propose
    from creator_reference import choose
    import score

    brief = params["brief"]
    visual = brief.partition(" Music:")[0]
    cache = params["vision"]
    assert not batches and cache["brief"] == visual
    plan = propose(visual, 3, False) or propose(visual, 3, True)
    check()
    # A model version or text change invalidates all precomputed image logits.
    if plan != cache["plan"]:
        raise ValueError("Vision cache does not match the live plan")
    pair = cache["pairing"]
    indices = choose(pair["logits"], pair["similarities"])
    assert list(indices) == pair["selected"]
    report.update(brief=brief, plan=plan, pairing=pair, cached_vision=True)
    jobs = []
    for i, scene in enumerate(plan):
        for suffix in ("a", "b"):
            prompt = (scene["visual_prompt"]+". "+scene["camera"]+
                      ". One fluid continuous shot. Keep the same subject and materials. "
                      "Subtle natural motion, soft reflections. No titles.")
            jobs.append(dict(source=f"input-{indices[i]}.png", output=f"take-{i+1}{suffix}.mp4",
                             prompt=prompt, target=[832, 480, 121]))
    if "music" in brief.lower():
        params["cues"] = [("film", "Elegant instrumental advertising score, golden light, soft mallet keys, "
                          "warm bass, airy synth chords and brushed percussion. "+brief[:270], 298751, 32, 96)]
        score.prepare(params, [], report, artifact, check)
        if not Path("film.wav").is_file():
            raise RuntimeError("No usable score")

    def render(job):
        check()
        batch = probe.measure(lambda: probe.batch([job]))
        report["batches"].append(batch)
        shot = batch["shots"][0]
        if "error" in shot:
            return dict(file=job["output"], error=shot["error"])
        return dict(file=job["output"], **inspect(job["output"]))

    report["assembly"] = select(jobs, render,
                                lambda: probe.deadline-time.monotonic(), params["retry_cap"])
    return dict(shots=6, retries=report["assembly"]["retries"])
