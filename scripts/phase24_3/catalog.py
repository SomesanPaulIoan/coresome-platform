"""Generate priced capability and measured scope tables from public responses."""
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase24_2.catalog import render


def measurement(row):
    """Condense published data without extrapolating across templates or untested runs."""
    perf = row["verified_performance"]
    if not perf:
        return "No result published"
    parts = []
    if "width" in perf and "height" in perf:
        parts.append(f'{perf["width"]}×{perf["height"]}')
    for key, unit in (("frames", "frames"), ("steps", "steps"), ("generation_seconds", "s"),
                      ("warm_generation_seconds", "s warm"), ("tested_context_tokens", "context tokens"),
                      ("time_to_first_token_s", "s to first token"), ("tokens_per_second", "tokens/s"),
                      ("decode_tokens_per_second", "decode tokens/s"), ("sequence_length", "sequence length"),
                      ("training_tokens_per_second", "training tokens/s"), ("english_auto_detect_seconds", "s EN auto"),
                      ("romanian_inference_seconds", "s RO"), ("peak_gpu_memory_mib","MiB GPU peak")):
        if perf.get(key) is not None:
            parts.append(f"{round(perf[key], 3)} {unit}")
    if perf.get("generation_seconds") is not None:
        cost = Decimal(str(row["hourly_usd"])) * Decimal(str(perf["generation_seconds"])) / 3600
        parts.append(f"USD {cost:.6f} generation")
    return " · ".join(parts) or "See raw measurements"


def report(catalog, audit):
    if (catalog["generated_at"] != audit["catalog_at"] or len(catalog["models"]) != audit["models"] or
            audit["choices"] != len(audit["configurations"])):
        raise ValueError("Catalog and quote results must use the same snapshot.")
    lines = [render(catalog).rstrip().replace("# Coresome capabilities and rental rates",
            "# Coresome final commercial capabilities", 1), "",
            "## Public packages and performance evidence", "",
            "The table above gives the feature scope. This table records the CPU, system RAM and encrypted SSD "
            "package in the same response, in vCPU and GiB. Separate GPU memories do not form one allocation. "
            "A dash for storage on a busy offer means the quote must be refreshed when capacity returns. "
            "The signed quote is authoritative. A successful signature check here means the HTTPS response contained "
            "an unexpired signature and matched the row. Only the server can authorize its use at deployment.", "",
            "Rates apply to the entire READY rental. Job equivalents multiply measured job seconds by hourly USD "
            "and divide by 3,600. Loading, editing and idle time can extend the actual interval. "
            "Results from different models, seeds, steps, sizes or context limits do not establish a cost ranking.", "",
            "| Model and version | Hardware | vCPU / RAM / SSD | VRAM per GPU / total GB | USD/h | At capture | Published measurement |",
            "|---|---|---|---|---:|---|---|"]
    for row in audit["configurations"]:
        package = " / ".join(str(row[key] or "—") for key in ("included_vcpus","included_memory_gib","included_storage_gib"))
        gpu = row["gpu_model"].removeprefix("NVIDIA GeForce ")
        status = "Unavailable" if not row["available"] else ("Quote matched" if row["signed_quote"] else
                 "Recheck " + ", ".join(row["mismatch"]))
        memory = f'{row["vram_per_gpu_gb"]} / {row["aggregate_vram_gb"]}'
        measure = measurement(row)
        lines.append(f'| {row["model"]} · {row["version"]} | {row["gpu_count"]} × {gpu} · '
                     f'{row["location"].split(",")[0]} | {package} | {memory} | {Decimal(str(row["hourly_usd"])):.2f} | {status} | {measure} |')
    lines.extend(["", "## Workspace destinations", "",
        "Qwen3 0.6B opens guided Training Studio on its two PyTorch profiles. The JupyterLab entry is separate. Qwen3 4B and Qwen2.5 7B use "
        "terminal training. Ollama Playground and managed vLLM have separate entry points. The reviewed Founding Beta cohort can "
        "use the four marked API configurations. [Project transfers](PRODUCT_QUALIFICATION.md#portability-boundaries) require a separate "
        "[account grant](evidence/phase24-3/paid/post-release.json) and compatible 4 × RTX 4090 T2V-A14B and 5 × RTX 5080 I2V-A14B "
        "workspaces. See the [quote checks](evidence/phase24-3/paid/quotes.json), "
        "[job measurements](PHASE_24_3_FINAL_COMMERCIAL_ACTIVATION_REPORT.md) and "
        "[customer acceptance record](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md)."])
    return "\n".join(lines)+"\n"


if __name__ == "__main__":
    catalog, audit = (json.loads(Path(arg).read_bytes()) for arg in sys.argv[1:])
    print(report(catalog, audit), end="")
