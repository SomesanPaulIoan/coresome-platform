"""Assemble a small offline portrait exercise from verified, fictional trial media."""

import argparse
import json
import os
import zipfile
from pathlib import Path

from scripts.creative.examples import digest
from scripts.creative.review import reconciled

SHOTS = (
    ("anchors", "mira0", "01-Mira.png"),
    ("campaign", "A03", "02-Profil-Klein.png"),
    ("campaign", "A08", "03-Paris-Klein.png"),
    ("campaign", "A06", "04-Bucle-Klein.png"),
    ("fp8mixed", "A06", "05-Bucle-Qwen-FP8.png"),
    ("qwen-bf16", "A06", "06-Bucle-Qwen-BF16.png"),
    ("qwen-int8", "A06", "07-Bucle-Qwen-INT8.png"),
    ("qwen-portraits", "Ref0x2", "08-Respins-dublura.png"),
)
GUIDE = """Mira · Primul tău personaj

În Image Studio disponibil acum

1. Dezarhivează acest pachet pe calculator. Deschide Image Studio și importă
   01-Mira.png prin Import images. Este portretul original al unui personaj
   fictiv adult. Poți începe și cu propria descriere în Generate, folosind
   modelul Klein, 1024 × 1024 și patru variante. Ai mai jos textul folosit
   pentru portretul original. Schimbă detaliile pe care le dorești.
2. Deschide portretul preferat în Edit with AI. Încearcă pe rând instrucțiunile
   de editare de mai jos. Pentru a limita variația feței, pornește de fiecare
   dată de la original. Verifică ochii, forma feței, pistruii și vârsta aparentă.
3. Păstrează portretul original și descarcă imaginile reușite înainte să termini
   închirierea. Dacă ai exportul de proiect activ, salvează și proiectul editabil.
   O generare nouă poate produce alți pixeli chiar cu același seed.

În ediția de test Image Studio Pro

În Coresome Assets, alege Import și selectează direct fișierul Mira.zip din
acest pachet, fără să îl dezarhivezi. Verifică previzualizarea, confirmă
drepturile și alege Open restored project. În Generate încearcă
„@Mira at an outdoor café in morning light”. Pentru un aspect permanent,
aprobă fotografia, deschide eticheta ei din References și alege Make primary.
Descarcă propriul ZIP la final. Acesta este legat de contul tău.

Mira.zip este un exemplu pentru versiunea de test Pro. Versiunea de producție
nu poate încă importa aceste arhive. Celelalte imagini sunt probe reale pe GPU
pentru comparație. În cadrul 08, Qwen a dublat personajul. Nu l-am aprobat.
Nu am folosit fotografii personale. Comparațiile nu garantează reproducerea
unei persoane reale. Folosește doar imagini pentru care ai drepturi și acord.

Portretul de pornire · Klein, seed 41000

{prompt}

Idei pentru Edit with AI

Change just her hair into long copper curls. Keep the same clothes, pose,
wall, freckles and eyes.

Turn her to face left in strict side profile against pale grey. Preserve her
facial features and give her a neutral expression.

Place the same woman on a rainy Paris street at night, wearing a red trench
coat and carrying a translucent umbrella. Neon bokeh, cinematic still.
"""


def build(root, dest):
    files = {}
    shots = []
    for folder, name, filename in SHOTS:
        receipt = reconciled(root / folder / "trial.json")
        row = next(r for r in receipt["renders"] if r["name"] == name)
        path = root / folder / (name + ".png")
        assert row["state"] == "complete" and receipt["mining_restored"]
        assert digest(path) == receipt["artifacts"][path.name]
        files[filename] = path
        shots.append(
            {
                "file": filename,
                "run": folder,
                "checkpoint": receipt.get("mode")
                if folder.startswith("qwen-")
                else row["model"],
                "seed": row["seed"],
                "prompt": row["prompt"],
                "sources": row.get("refs", []),
                "sha256": digest(path),
            }
        )
    sample = root / "Founder" / "Mira.zip"
    result = json.loads(sample.with_name("restore.json").read_bytes())[sample.name]
    assert result["exact_media"] and result["exact_document"]
    assert result["sha256"] == digest(sample)
    files[sample.name] = sample
    with zipfile.ZipFile(dest, "x", compression=zipfile.ZIP_STORED) as package:
        package.writestr("Start.txt", GUIDE.format(prompt=shots[0]["prompt"]))
        package.writestr("Probes.json", json.dumps(shots, indent=2))
        for name, path in files.items():
            package.write(path, name)
    with zipfile.ZipFile(dest) as package:
        assert package.testzip() is None
    print(dest.name, dest.stat().st_size, digest(dest))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    build(args.source, args.dest)
