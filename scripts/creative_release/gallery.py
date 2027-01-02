"""Offline screening copies of the approved synthetic QA run. No customer archives or browser state."""

import argparse
import hashlib
import json
import os
import shutil
import zipfile
from html import escape
from pathlib import Path

from coresome.creator_asset_zip import SAMPLES

ROOT = Path(__file__).resolve().parents[2]
LABELS = [
    "Portretul ales",
    "Studiu 2",
    "Studiu 3",
    "Studiu 4",
    "Pistrui și cercei de argint",
    "Corp întreg · față",
    "Spate",
    "Profil stâng",
    "Profil drept",
    "Costum de baie",
    "Sacou și jeanși",
    "Ari la CasaMarea",
    "Schimbarea bluzei",
]
HTML = """<!doctype html><html lang="ro"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Coresome Assets · Ari</title>
<style>
*{box-sizing:border-box}body{background:#f6f5f2;color:#182130;margin:0 auto;padding:24px clamp(18px,4vw,60px);max-width:1480px;font:16px/1.5 system-ui,sans-serif}
header,nav,footer{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{border-bottom:1px solid #c9cacf;padding-bottom:18px}header b{font-weight:770;letter-spacing:-.4px}small,figcaption{font-size:14px;color:#555d70}h1{font:normal clamp(38px,6vw,78px)/1.08 Georgia,serif;letter-spacing:-.04em;margin:28px 0 10px}
p{max-width:78ch;margin:12px 0 22px}button,a{font:inherit;color:#134ec3}button{border:1px solid #c5cbda;border-radius:22px;padding:8px 18px;cursor:pointer;background:transparent}
[aria-pressed=true]{background:#193257;color:white;border-color:#193257}nav{justify-content:flex-start;margin:22px 0}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,295px),1fr));gap:22px 14px}
figure{margin:0;min-width:0}figure img{display:block;width:100%;height:auto;border-radius:12px;background:#e8e7e4}figcaption{padding:9px 3px}figcaption b{display:block;color:#182130;font-size:16px}footer{margin-top:42px;padding:24px 0;border-top:1px solid #c9cacf}
</style>
<header><b>Coresome &nbsp; / &nbsp; Image Studio Pro</b><small>Producție · 1 × RTX 4090 · 1024 × 1024</small></header>
<h1>Ari, de la portret la ținută</h1>
<p>Toate cele 13 imagini provin din aceeași închiriere. Comparați ținutele cu silueta aprobată și observați unde se schimbă detaliile. Selectați o imagine pentru fișierul original. Timpii includ execuția jobului, fără timpul petrecut de operator în editor.</p>
<nav aria-label="Comparații"></nav><main>FIGURES</main>
<footer><span>Proiecte demonstrative pentru Import în Coresome Assets</span>
<a href="Mira.zip" download>Mira.zip</a><a href="CasaMarea.zip" download>CasaMarea.zip</a><a href="Guide.md">Ghid în engleză</a></footer>
<p>Arhivele demonstrative sunt pentru import direct. Galeria Ari conține originale PNG, inclusiv propunerile neaprobate. Pentru a crea un profil propriu, importați portretul ales și aprobați-l. Arhivele personale rămân legate de contul proprietarului.</p>
<script>
const groups=[["Ținute",[6,10,11]],["Corp",[6,7,8,9]],["Portret",[1,5,6]],["Scenă",[5,12,13]],["Toate",[]]];
for(const [name,ids] of groups){const b=document.createElement("button");b.textContent=name;document.querySelector("nav").append(b);
b.onclick=()=>{for(const t of document.querySelectorAll("button"))t.setAttribute("aria-pressed",String(t===b));
document.querySelectorAll("figure").forEach((el,i)=>el.hidden=ids.length&&!ids.includes(i+1))}}
document.querySelector("button").click();
</script></html>"""


def gallery(create, templates, out):
    report = json.loads((create / "receipt.json").read_bytes())
    assert report["completed"] and report["finalState"] == "TERMINATED"
    assert (
        report["mode"] == "create"
        and report["profile"] == "mc-image281-pro-rig2-4090-1g"
    )
    out.mkdir(mode=0o700)
    chunks = []
    for i, (op, name) in enumerate(zip(report["operations"], LABELS, strict=True), 1):
        p = create / f"frame-{i}.png"
        assert (
            not p.is_symlink()
            and hashlib.sha256(p.read_bytes()).hexdigest() == op["sha256"]
        )
        assert op["width"] == op["height"] == 1024
        file = f"Ari-{i:02}.png"
        shutil.copyfile(p, out / file)
        model = "Klein 4B" if i <= 4 else "Qwen Edit 2511"
        seconds = f"{op['seconds']:.1f}".replace(".", ",")
        chunks.append(
            f'<figure><a href="{file}"><img width="1024" height="1024" src="{file}" alt="{escape(name)}"></a><figcaption><b>{escape(name)}</b>{model} · {seconds} s</figcaption></figure>'
        )
    for item in ("Mira.zip", "CasaMarea.zip"):
        path = templates / item
        with zipfile.ZipFile(path) as z:
            assert (
                hashlib.sha256(z.read("manifest.json")).hexdigest() == SAMPLES[item]
                and z.testzip() is None
            )
        shutil.copyfile(path, out / item)
    shutil.copyfile(ROOT / "docs/CORESOME_ASSETS_CHARACTER.md", out / "Guide.md")
    (out / "index.html").write_text(HTML.replace("FIGURES", "".join(chunks)))
    with zipfile.ZipFile(out.with_suffix(".zip"), "x") as z:
        for path in sorted(out.iterdir()):
            z.write(path, path.name)
    with zipfile.ZipFile(out.with_suffix(".zip")) as z:
        assert z.testzip() is None and len(z.namelist()) == 17


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("create", "templates", "out"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    if not __debug__:
        p.error("Assertions required")
    os.umask(0o077)
    gallery(a.create, a.templates, a.out)
