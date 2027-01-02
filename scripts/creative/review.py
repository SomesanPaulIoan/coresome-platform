"""Reconcile private trial receipts and publish an offline founder review, without host or account details."""

import argparse
import hashlib
import json
import os
import re
import shutil
import statistics
import zipfile
from pathlib import Path

from scripts.creative.examples import digest

ROOT = Path(__file__).resolve().parents[2]
RATES = {
    r["gpu_model"]: r["hourly_usd"]
    for r in json.loads((ROOT / "docs/evidence/phase28-3/fixture.json").read_bytes())
}
NAMES = {
    "flux2-klein-4b": "Klein",
    "flux2-klein-base-4b": "Klein Base",
    "resolve": "Resolve",
}
QWEN_NAMES = {
    "fp8mixed": "FP8 Mixed",
    "fp8-studies": "FP8 Mixed",
    "fp8-rooms": "FP8 Mixed",
    "fp8-anchor": "FP8 Mixed · un singur cadru de ghidaj",
    "bf16": "BF16",
    "int8-convrot": "INT8 ConvRot",
}
PORTRAITS = {
    "Ref0x2": "Au apărut două persoane în loc de una. Respins.",
    "Ref0x3": "Modelul a produs un colaj cu patru portrete. Respins.",
    "Ref1x2": "Profil orientat spre stânga, în sens invers față de cerință.",
    "Ref1x3": "Unghiul și direcția privirii nu respectă cerința de profil spre dreapta.",
    "Ref2x1": "Coafura s-a schimbat, dar vârsta aparentă trebuie verificată.",
    "Ref2x2": "Două persoane, una cu păr negru și una cu păr platinat. Respins.",
    "Ref2x3": "Modelul a păstrat părul negru. Schimbarea cerută nu a fost aplicată.",
}
SINGLE_LAYOUT = {
    "Ref0x2": "A doua siluetă a rămas în cadru. Respins.",
    "Ref0x3": "Colaj cu patru portrete. Respins.",
    "Ref1x2": "Direcție corectată spre dreapta. Verifică bijuteria și umărul.",
    "Ref1x3": "Privire spre dreapta. Bijuteria pare să se continue pe umăr.",
    "Ref2x2": "Tunsoare platinată, dar vârsta aparentă s-a modificat mult.",
    "Ref2x3": "O singură persoană, dar coafura neagră a rămas neschimbată.",
}
QWEN_REVIEW = {
    "A06": "Buclele, privirea și poziția se potrivesc. Pielea are mai puțină textură decât în original.",
    "F00": "Mira și Leo apar la marginile cadrului. Vila lipsește. Respins pentru această campanie.",
    "F02": "Textul NARA și relieful sticlei s-au modificat. Chipul este defocalizat.",
    "C06": "Interior plauzibil. Deschiderea circulară din tavan nu demonstrează continuitatea cu exteriorul.",
    "A00": "Portul și rochia sunt vizibile. Chipul e prea mic pentru o evaluare sigură.",
}
ROOM_REVIEW = {
    "ViewKitchen0": "Camera a rămas în fața insulei. Cerința de unghi opus nu a fost îndeplinită.",
    "ViewSalon0": "Ferestrele și-au schimbat latura. Înălțimea și volumul livingului diferă de original.",
    "ViewSuite0": "Fereastra rotundă rămâne pe peretele din fund. Rezultatul seamănă cu o oglindire.",
    "ViewDining0": "Inversarea ferestrelor sugerează altă direcție. Numărul scaunelor și deschiderile necesită verificare.",
    "ViewKitchen1": "Podea din lemn și lumină de seară. Insula, dulapurile și poziția chiuvetei se păstrează.",
    "ViewSalon1": "Lumina și pardoseala s-au schimbat. Verifică lămpile și reflexiile de la etaj.",
    "ViewSuite1": "Podeaua este în mare parte în umbră. Iluminarea sub pat a fost adăugată.",
    "ViewDining1": "Masa și poziția camerei sunt plauzibile. A apărut o lampă suplimentară.",
}
NOTES = {
    **{
        f"Ref2x{i}": "Schimbarea coafurii și a expresiei a îmbătrânit vizibil personajul."
        for i in (1, 2, 3)
    },
    "AfterProduct": "Sticla pare prea mare față de masă. Verifică și textul etichetei.",
    "AfterRestore": "După restaurare, pistruii sunt mai accentuați în noul cadru.",
    "C02": "Camera a rămas lângă piscină. Fațada laterală nu este demonstrată.",
    "C03": "Schimbarea unghiului este prea mică.",
    "C04": "Comparați geometria acoperișului și volumul piscinei cu referința.",
    "D03": "Mașina apare și în fața habitaclului. Respins.",
    "D04": "Verificați janta și emblema. Nu folosiți sigle generate în publicitate.",
    "E00": "Eticheta se pierde în umbră.",
    "E05": "Expunere prea joasă pentru o fotografie de produs.",
    "E07": "Unghi aproape frontal. Controlați literele la rezoluție completă.",
    "RoomCinema": "Fereastra nu respectă cerința de sală închisă.",
    "RoomGarage": "Spațiul pare un coridor.",
    "F02": "Verificați degetele și dimensiunea sticlei.",
    **{
        f"C{i:02d}": "Camera a rămas afară. Studiul de interior nu poate fi aprobat."
        for i in range(8, 16)
    },
    **{
        f"F{i:02d}": "Scara relativă a mașinii, clădirii și personajului trebuie verificată."
        for i in range(3, 6)
    },
    **{
        f"View{x}0": "Mutarea la colțul opus nu este convingătoare."
        for x in ["Dining", "Kitchen", "Suite", "Salon"]
    },
}


def category(name):
    for prefix, title in (
        ("Print", "Resolve"),
        ("After", "Restaurare"),
        ("Ref", "1–3 referințe"),
        ("Set", "Decoruri"),
        ("Room", "Camere"),
        ("View", "Camere"),
        ("A", "Mira"),
        ("C", "Casa Marea"),
        ("D", "Sol"),
        ("E", "Nara"),
        ("F", "Compoziții"),
    ):
        if name.startswith(prefix):
            return title
    return "Selecția inițială"


def reconciled(path):
    """Report a known failed handback without turning it into an acceptance pass."""
    trial = json.loads(path.read_bytes())
    incident = path.with_name("reconciliation.json")
    if incident.exists():
        record = json.loads(incident.read_bytes())
        assert record["source_sha256"] == digest(path)
        assert not trial.get("mining_restored") and record["mining_restored"] is False
        assert record["reconciliation"] and record["closed_intervals"] == 1
        assert (
            record["storage_released"] is True
            and record["stopped_at"] > record["started_at"]
        )
        assert (
            abs(record["stopped_at"] - record["started_at"] - record["ready_seconds"])
            < 0.01
        )
        trial.update(
            {
                k: record[k]
                for k in (
                    "storage_released",
                    "closed_intervals",
                    "ready_seconds",
                    "mining_restored",
                    "reconciliation",
                )
            }
        )
    else:
        assert trial.get("mining_restored") is True, path.parent.name
    assert trial.get("storage_released") is True and trial["closed_intervals"] == 1, (
        path.parent.name
    )
    return trial


def aggregate(root, dest):
    evidence = {}
    table = []
    images = []
    for path in sorted(root.glob("*/trial.json")):
        folder = path.parent.name
        trial = reconciled(path)
        gpu = trial["models"][0]
        device = gpu.removeprefix("NVIDIA GeForce ")
        count = trial.get("count", 1)
        assert count in (1, 2)
        if count > 1:
            device = f"{count} × {device}"
        rate = RATES[gpu] * count
        ready = trial["ready_seconds"]
        runs = trial.get("renders", [])
        if count == 2:
            for job in runs:
                # The split worker records allocator peaks per request, but
                # device temperature and watts only for the whole run.
                if "allocator_peak_mib" in job:
                    job["peaks"][1:3] = [None, None]
        done = [job for job in runs if job["state"] == "complete"]
        warm = [job["seconds"] for job in done if not job["cold"]]
        peak = trial.get("setup", {})
        boards = peak.get("boards", [{}])
        vram = max(
            [b.get("peak_mib", 0) for b in boards] + [r["peaks"][0] for r in runs]
        )
        ram = (
            max([peak.get("peak_cgroup_bytes", 0)] + [r["peaks"][3] for r in runs])
            / 2**30
        )
        first = next((round(r["seconds"], 2) for r in done if r["cold"]), None)
        typical = round(statistics.median(warm), 2) if warm else None
        table.append(
            [
                folder,
                device,
                len(done),
                f"{first} s" if first else "—",
                f"{typical} s" if typical else "—",
                " / ".join(f"{b['peak_mib']:.0f} MiB" for b in boards)
                if count == 2 and len(boards) == count
                else f"{vram:.0f} MiB"
                if vram
                else "—",
                f"{ram:.2f} GiB" if ram else "—",
                f"{ready:.2f} s",
                f"{ready * rate / 3600:.5f}",
                "Miner nerepornit"
                if not trial["mining_restored"]
                else "Mining confirmat",
            ]
        )
        evidence[folder] = {
            k: trial[k]
            for k in (
                "rig",
                "mode",
                "count",
                "models",
                "ram_mib",
                "cpu",
                "ssd_gib",
                "probe_sha256",
                "input_sha256",
                "transfer_seconds",
                "ready_seconds",
                "closed_intervals",
                "storage_released",
                "mining_restored",
                "unaffected_miners",
                "reconciliation",
                "adaptive_changes",
                "setup",
                "guard",
                "fault",
                "frames",
                "recovery",
                "resolve_roundtrip",
                "reexport_exact",
                "wrong_receipt_rejected",
                "rejected_partial",
                "engine_error",
                "engine_alive",
                "memory_start",
                "memory_end",
                "rejected_nodes",
                "http_status",
                "renders",
                "artifacts",
                "pins",
            )
            if k in trial
        }
        evidence[folder].update(
            interrupted=not bool(runs) or "fault" in trial or len(done) != len(runs),
            rate=rate,
            ready_equivalent_usd=ready * rate / 3600,
            cold_s=first,
            median_warm_s=typical,
            peak_mib=vram or None,
            cgroup_gib=ram or None,
            completed=len(done),
        )
        output = dest / "images" / folder
        output.mkdir(parents=True)
        for row in done:
            name = row["name"]
            src = path.parent / (name + ".png")
            assert digest(src) == trial["artifacts"][src.name]
            shutil.copyfile(src, output / src.name)
            row.setdefault("refs", [])
            pair = hashlib.sha256(
                json.dumps(
                    [row[k] for k in ("prompt", "seed", "edge", "refs")]
                ).encode()
            ).hexdigest()
            model = NAMES.get(row["model"])
            if not model:
                assert row["model"] == "qwen-image-edit-2511-fp8mixed"
                model = "Qwen Edit 2511 · " + QWEN_NAMES[trial["mode"]]
            images.append(
                dict(
                    row,
                    model=model,
                    device=device,
                    group=category(name),
                    compute_equivalent=row["seconds"] * rate / 3600,
                    pair=pair,
                    sha=digest(src),
                    note=NOTES.get(name, "")
                    if model == "Klein"
                    else (
                        {
                            "C06": "Vedere exterioară în locul livingului.",
                            "F02": "Verifică literele de pe sticlă și degetele.",
                            "F05": "Mașina pare o miniatură pe terasă, iar flaconul e prea mare față de Mira. Respins."
                            if folder == "base4090"
                            else "Mașina arată ca o miniatură pe suprafața piscinei. Respins.",
                        }.get(name, "")
                        if model == "Klein Base"
                        else QWEN_REVIEW.get(name, "")
                        if folder in ("fp8mixed", "single5080", "qwen-int8")
                        else {
                            "A06": "Buclele și privirea s-au păstrat. Inspectează textura pielii.",
                            "F01": "Leo în stânga, Mira în dreapta. Culorile hainelor corespund cerinței.",
                            "F00": "Vila lipsește, iar personajele sunt tăiate de marginile cadrului. Respins.",
                        }.get(name, "")
                        if folder == "dual5080"
                        else "Portret apropiat de FP8, cu mici diferențe la pistrui și reflexii. A doua probă a depășit limita de timp."
                        if folder == "qwen-bf16"
                        else ROOM_REVIEW[name]
                        if folder == "qwen-rooms"
                        else SINGLE_LAYOUT[name]
                        if folder == "qwen-anchor"
                        else PORTRAITS.get(name, "")
                        if folder == "qwen-portraits"
                        else ""
                    ),
                    file=f"images/{folder}/{src.name}",
                )
            )
    for entry in images:
        if (
            len(
                {
                    (x["model"], x["device"])
                    for x in images
                    if x["pair"] == entry["pair"]
                }
            )
            < 2
        ):
            entry["pair"] = None
    images.sort(
        key=lambda i: (i["file"].split("/")[1] != "campaign", i["name"], i["model"])
    )
    (dest / "receipts.json").write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False)
    )
    return {
        "images": images,
        "table": table,
        "totals": {
            "leases": len(evidence),
            "mining": sum(r["mining_restored"] for r in evidence.values()),
            "seconds": sum(r["ready_seconds"] for r in evidence.values()),
            "equivalent": sum(r["ready_equivalent_usd"] for r in evidence.values()),
        },
    }


def reports(dest):
    """Keep local citations usable offline without exporting the source tree."""
    documents = (
        "CORESOME_ASSETS_MODELS.md",
        "CORESOME_ASSETS.md",
        "IMAGE_STUDIO_MODEL_LICENSE_REGISTER.md",
        "IMAGE_STUDIO_HARDWARE_QUALIFICATION.md",
    )
    public = (
        "models/candidates/flux2-klein-base-4b.json",
        "models/candidates/qwen-image-edit-2511-fp8mixed.json",
        "models/candidates/qwen-image-edit-2511-bf16.json",
        "models/candidates/qwen-image-edit-2511-int8-convrot.json",
        "models/candidates/qwen-image-2512-fp8.json",
        "models/candidates/BiRefNet-LICENSE.txt",
        "web/public/licenses/sdxl-base-1.0.txt",
    )
    for path in public:
        (dest / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, dest / path)
    evidence = Path("evidence/coresome-assets")
    (dest / evidence).mkdir(parents=True)
    for file in sorted((ROOT / "docs" / evidence).glob("*.json")):
        shutil.copyfile(file, dest / evidence / file.name)

    def offline(match):
        label, target = match.groups()
        if target.startswith("https://") or target in documents:
            return match.group()
        if target.startswith("../") and target[3:] in public:
            return f"[{label}]({target[3:]})"
        if target.startswith("evidence/coresome-assets/"):
            assert (dest / target).is_file(), target
            return match.group()
        return f"{label} (repository `{target}`)"

    for doc in documents:
        markdown = (ROOT / "docs" / doc).read_text()
        (dest / doc).write_text(
            re.sub(r"\[([^\]\n]+)\]\(([^)\n]+)\)", offline, markdown)
        )


def build(root, dest, status):
    dest.mkdir(mode=0o700)
    data = aggregate(root, dest)
    screens = dest / "screens"
    screens.mkdir()
    for name in (
        "essential",
        "sheet",
        "example-Mira",
        "example-CasaMarea",
        "library",
        "portrait",
        "light",
        "mobile",
        "room",
        "restored",
        "merged",
        "preview",
        "create",
        "details",
    ):
        shutil.copyfile(
            root / "chromeSwatches" / (name + ".png"), screens / (name + ".png")
        )
    for name in ("listing-light-1600", "listing-dark-390", "pro-fixture"):
        shutil.copyfile(root / "listing3" / (name + ".png"), screens / (name + ".png"))
    for browser, src in (
        ("Chrome", "chromeSwatches"),
        ("Firefox", "firefoxSwatches"),
        ("WebKit", "webkitSwatches/results"),
    ):
        report = json.loads((root / src / "browser.json").read_bytes())
        assert (
            report["templates"]
            and report["guidedDrafts"] == 4
            and report["resumeOffsets"][:3] == [0, 1048576, 1048576]
            and report["restored"]
            and report["merged"]
            and report["essential"]
            and not report["errors"]
        )
        shutil.copyfile(root / src / "walkthrough.webm", screens / (browser + ".webm"))
        shutil.copyfile(root / src / "browser.json", screens / (browser + ".json"))
    shutil.copyfile(root / "listing3/result.json", screens / "catalog.json")
    projects = root / "Founder"
    results = json.loads((projects / "restore.json").read_bytes())
    (dest / "projects").mkdir()
    for name, r in results.items():
        assert name in {
            "Mira.zip",
            "CasaMarea.zip",
            "Cast.zip",
            "Costa.zip",
            "Gallery.csproject",
        }
        assert (
            r["exact_media"]
            and r["exact_document"]
            and digest(projects / name) == r["sha256"]
        )
        shutil.copyfile(projects / name, dest / "projects" / name)
    shutil.copyfile(projects / "restore.json", dest / "projects/restore.json")
    data.update(
        files=list(results),
        status=status,
        owner=(root / "README.txt").read_text().splitlines()[0],
    )
    shutil.copyfile(root / "README.txt", dest / "README.txt")
    reports(dest)
    template = Path(__file__).with_name("screening.html").read_text()
    (dest / "index.html").write_text(
        template.replace(
            "__EVIDENCE__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        )
    )
    inventory = sorted(p for p in dest.rglob("*") if p.is_file())
    (dest / "SHA256SUMS").write_text(
        "".join(f"{digest(p)}  {p.relative_to(dest)}\n" for p in inventory)
    )
    archive = dest.with_suffix(".zip")
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_STORED) as z:
        for p in [*inventory, dest / "SHA256SUMS"]:
            z.write(p, p.relative_to(dest))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
    print(len(data["images"]), archive.stat().st_size, digest(archive))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument("status")
    args = p.parse_args()
    os.umask(0o077)
    build(args.source, args.dest, args.status)
