"""Publish measured ranges only for the exact jobs returned by signed probes."""

from pathlib import Path
import json
import sys

CASES = {
    "motion-30": (832, 468, 30, 150),
    "motion-60": (832, 468, 60, 300),
    "detail-1080": (1920, 1080, 16, 80),
    "detail-1440": (2560, 1440, 16, 80),
    "detail-2160": (3840, 2160, 16, 80),
    "restore": (832, 468, 16, 80),
    "combined-hd": (1920, 1080, 60, 300),
    "combined-uhd": (3840, 2160, 60, 120),
    "review": (3840, 2160, 60, 1095),
}


def summarize(data):
    assert data["state"] == "verified" and data["lanes"] == data["count"]
    assert (
        data["decoded_frames"] == 1095 and data["open_usage_usd"] == 0 and data["final_state"] == "TERMINATED"
    )
    assert 0 <= data["tile_delta_max"] <= 3 and 0 <= data["tile_delta_mean"] < 0.05
    assert len(data["trials"]) == 17
    jobs = {row["name"]: row for row in data["trials"]}
    assert len(jobs) == 17 and jobs["review"]["sha256"] == data["sha256"]
    result = {}
    for case, spec in CASES.items():
        rows = []
        for suffix in [""] if case == "review" else ["-1", "-2"]:
            trial = jobs[case + suffix]
            out = trial["output"]
            assert tuple(out[k] for k in ("width", "height", "fps", "frames")) == spec
            assert out["bytes"] > 0 and out["codec"] == "h264" and trial["seconds"] > 0
            stats = trial["metrics"]
            assert (stats["restored_frames"] > 0) == (case == "restore")
            assert (stats["upscaled_frames"] > 0) == case.startswith(("detail", "combined", "review"))
            assert (stats["intermediate_frames"] > 0) == case.startswith(("motion", "combined", "review"))
            assert (
                sum(
                    stats[k]
                    for k in (
                        "source_samples",
                        "endpoint_holds",
                        "duplicate_holds",
                        "cut_holds",
                        "intermediate_frames",
                    )
                )
                == spec[3]
            )
            assert (
                len(trial["peak_reserved_mib"]) == data["count"] and max(trial["peak_reserved_mib"]) <= 10240
            )
            rows.append(
                dict(
                    seconds=trial["seconds"],
                    frames_per_second=trial["throughput"],
                    equivalent_usd=round(trial["seconds"] * data["hourly_usd"] / 3600, 8),
                    process_cpu_cores=round(trial["cpu_seconds"] / trial["seconds"], 3),
                    bytes=out["bytes"],
                    peak_reserved_mib=max(trial["peak_reserved_mib"]),
                )
            )
        result[case] = dict(width=spec[0], height=spec[1], fps=spec[2], frames=spec[3], runs=rows)
    return dict(
        gpu=data["gpu"],
        count=data["count"],
        rate=data["hourly_usd"],
        kit=data["kit"],
        batch_peak_mib=max(data["peak_used_mib"]),
        process_peak_mib=data["peak_rss_mib"],
        samples=data["samples"],
        cases=result,
    )


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("Verification needs assertions.")
    rows = [summarize(json.loads(Path(arg).read_bytes())) for arg in sys.argv[1:]]
    if not rows or len(set(r["kit"] for r in rows)) != 1:
        raise ValueError("Provide one or more matching verified trials.")
    print(json.dumps(rows, indent=2))
