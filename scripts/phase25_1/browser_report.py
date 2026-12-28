"""Reconcile local, authenticated QA downloads with the read-only interval report."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_capabilities as caps
from scripts.phase25_1.verify_delivery import verify


def load(path):
    return json.loads(path.read_bytes())


def report(directory, ledger, *, films=False):
    # Two accounts may reach READY in the opposite order to browser startup.
    # Require the correct hardware, ledger debit and actual generation window.
    summaries = []
    remaining = list(ledger)
    for folder in sorted(directory.iterdir() if films else directory.glob("demo[0-9]*")):
        if films and not (folder/"receipt.json").is_file():
            continue
        if not folder.is_dir() or not films and not folder.name.removeprefix("demo").isdigit():
            continue
        data = load(folder/"receipt.json")
        if data.get("launches") != 1:
            continue
        if data.get("final_state") != "TERMINATED" or data.get("open_usage_usd") != 0 or not data.get("logout"):
            raise ValueError("Reconcile open browser sessions or usage first.")
        jobs = data["jobs"]
        count = data.get("count", 4 if data["rate"] == 1.4 else 5)
        matches = [r for r in remaining if r["gpu_count"] == count and r["model_id"] == data["model"]
                   and Decimal(str(r["internal_credit_usd"])) == Decimal(str(data["internal_credit_delta_usd"]))
                   and all(any(i["kind"] == "COMPUTE_RUNNING" and i["start"] <= j["started"] <= j["finished"] <= i["stop"]
                               for i in r["intervals"]) for j in jobs)]
        if len(matches) != 1:
            raise ValueError("Ambiguous QA meter or a job outside READY time.")
        row = matches[0]
        remaining.remove(row)
        if (row["status"] != "TERMINATED" or row["open_intervals"] or row["editor"] != caps.EDITOR_RELEASE
                or any(not i["billed"] for i in row["intervals"])):
            raise ValueError("Verify the final usage snapshots.")
        decoded = verify(folder) if data.get("final_export") else {}
        output = decoded.get("Film.mp4" if films else "First-Light.mp4", {})
        recovered = data.get("project_and_media_restored", False)
        restoration = folder/"restored-timeline.json"
        if restoration.exists():
            saved = load(restoration)
            recovered = (saved["output_sha256"] == jobs[-1]["sha256"] and len(saved["timeline"]["clips"]) == 20
                         and len(saved["sources"]) == 15 and (folder/"verified-recovery.webm").is_file())
        models = [caps.WAN] if count == 1 else [
            caps.A14B if count == 4 else caps.A14B_BLACKWELL[count], caps.creator_wan_i2v.MODEL, caps.WAN]
        engines = {j.get("renderer") for j in jobs}
        validated = (data.get("models") == models and set(models).issubset(engines)
                     and {"ace-step-1.5-turbo", "coresome-foley-qwen3-v1"}.issubset(engines)
                     and any(j["conditioned"] for j in jobs) and data.get("edited") and data.get("previewed"))
        summaries.append(dict(
            **(dict(gpu=data["gpu"], archive=data.get("archive"), transfer=data.get("transfer"),
                    additional_transfer=data.get("additional_transfer"),
                    foreign_receipt_mismatch=data.get("foreign_receipt_mismatch"), foreign_denied=data.get("rejected_foreign"), storage_and_compute=row["intervals"]) if films else {}),
            trial=row["trial"], mode=data.get("mode", "founder"), count=count, rate=data["rate"], editor=row["editor"],
            signed=data["signed"], launches=data["launches"], final_state=data["final_state"], open_usage_usd=0,
            ready_seconds=row["ready_seconds"], ready_intervals=row["ready_intervals"],
            internal_credit_usd=row["internal_credit_usd"], models=data.get("models"), validated_library=bool(validated),
            cancellation=data.get("cancelled"), voices=data.get("voices", []), narration_with_captions=bool(data.get("voice")),
            media_drop_and_clip_edits=bool(data.get("mediaDrop")), mixer_controls=bool(data.get("mixer")),
            verified_1080p=bool(output and output["stereo"] and
                                (output["identical_pairs"] == 0 or output.get("audio_only_tail_verified"))),
            duration=output.get("seconds"), decoded=output, recovered_identical=bool(recovered),
            dashboard_retries=data.get("dashboard_retries", 0), failed_stage=data.get("failed_stage"),
            browser_retries=data["errors"], jobs=[{k:j[k] for k in ("file", "renderer", "conditioned", "elapsed_seconds",
                "output_fps", "output_frames", "phases", "sha256") if k in j} for j in jobs]))
    if remaining:
        raise ValueError("Unmatched entries in QA ledger.")
    return sorted(summaries, key=lambda x:x["trial"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--films",action="store_true")
    args = parser.parse_args()
    print(json.dumps(report(args.directory, load(args.directory/"meter.json"),films=args.films), indent=2))
