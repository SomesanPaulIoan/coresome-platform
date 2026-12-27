"""Recheck local voice bytes against approved release evidence without copying media."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "docs/evidence"
RECORDS = ROOT / "phase22-3"


def verify(folder):
    def require(ok):
        if not ok:
            raise ValueError("Voice assets or qualification evidence differ from the approved release.")

    def check(file, digest):
        path = folder / file
        require(not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == digest)

    approved = json.loads((ROOT / "commercial-activation/voice-weights.json").read_text())
    require(approved["artifact_repository_license"] == "MIT")
    check("nl_BE-rdh-medium-MODEL_CARD", approved["base_model_card_sha256"])
    names = {row["voice"] for row in approved["voices"]}
    require(len(names) == len(approved["voices"]) == 5)
    for row in approved["voices"]:
        require(row["dataset_license"] == "CC0" and row["training_base_license"] == "CC0-1.0")
        for suffix, key in ((".onnx","model"), (".onnx.json","config"), ("-MODEL_CARD","model_card")):
            check(row["voice"] + suffix, row[key+"_sha256"])
    chain = json.loads((RECORDS / "supply-chain.json").read_text())
    package = chain["narration_image"]
    require(package["signature_verified"] and package["sbom_verified"] and not package["publication_blockers"])
    require(set(chain["serving_hosts"]) == {"rig2","rig3"})
    for record in chain["serving_hosts"].values():
        require(record["signature_verified"] and record["spdx_attestation_verified"])
        require(record["registry_digest"] == package["registry_digest"])
    profiles = []
    for name in ("ti2v-4090", "t2v-4090-4", "t2v-5080-5", "t2v-5080-6", "i2v-5080-5"):
        data = json.loads((RECORDS / (name+".json")).read_text())
        result = data["workload"]
        require(data["voice_revision"] == approved["revision"])
        require({row["voice"] for row in result["voice_samples"]} == names)
        require(all(row["preview_ms"] > 0 and row["narration_ms"] > 0 for row in result["voice_samples"]))
        profiles.append({"archived_run":name, "av_drift_seconds":result["av_drift_seconds"]})
    return {"local_bytes_verified":True, "revision":approved["revision"], "voices":sorted(names),
            "archived_signature_and_sbom_records_checked":True, "narration_digest":package["registry_digest"],
            "prior_physical_results":profiles, "new_physical_runs":0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("approved_folder",type=Path)
    print(json.dumps(verify(parser.parse_args().approved_folder), indent=2))
