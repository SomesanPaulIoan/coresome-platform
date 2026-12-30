"""Private founder delivery. No dashboard footage, account data, signed URLs or unreviewed sources."""
import argparse
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
from urllib.parse import unquote
import zipfile

from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
NAMES=("Perfume","Caribbean","Alpine","Villa","Portrait","Lucerne")
TITLES=("Ambre","Salt water","First light","Glass house","Window light","Lucerne")
CAPTIONS=(
    "A Klein packshot, BiRefNet cutout and Z-Image set. The two lines of type are editable layers.",
    "Clear shallows and a steep palm-covered island. The original also started the video below.",
    "A low sun catches the ridge. Compare the structure in the shaded rock and fine snow.",
    "Look at the glazing and stone edges. Distant planting stays soft at high magnification.",
    "A generated portrait. Portrait mode gently suppresses noise without replacing the face.",
    "An archival Swiss photochrom from the Library of Congress, LC-DIG-ppmsc-07206. Restoration stops at 4096 × 3100.")
SESSIONS={"pilot2b":"01-Product-and-models","pilot4":"02-Portfolio","pilot3":"03-Transfer-and-repair",
          "film281":"04-Image-to-video","pilot1":"05-Return-frame","retouch3":"06-Revised-repair","pilot1s":"07-Portrait"}
SCREENS={
"pilot2b":"Perfume-gallery Perfume-layers Perfume-switch Perfume-background Perfume-8192-split Perfume-8192-100 Model-comparison Klein-evening-compare Light-library Mobile-library Both-models",
"pilot4":"Mobile-assets Mobile-projects Alpine-8192-split Portrait-8192-split Villa-8192-split Caribbean-100 Caribbean-200 Caribbean-400 Caribbean-done Lucerne-compare Lucerne-library Recovered-projects",
"retouch3":"Boat-mask Boat-compare Extend-setup Island-comparison Landscape-compare",
"pilot3":"Reopened",
"film281":"video-open video-reference video-result",
"pilot1":"Lucerne-verified Video-return Frame-comparison Preserve-compare",
"pilot1s":"Portrait-compare Portrait-backdrop Portrait-inspect"}
REPORTS=("PHASE_28_1_FINAL_REPORT","PHASE_28_1_MASTER_CLOSURE","IMAGE_STUDIO_COMMERCIAL_CAPABILITIES",
         "IMAGE_STUDIO_HARDWARE_QUALIFICATION","IMAGE_STUDIO_MODEL_LICENSE_REGISTER","IMAGE_STUDIO_8K_QUALITY_REPORT")


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def put(src,dest):
    if not src.is_file() or src.is_symlink() or dest.exists():
        raise ValueError(f"Check file {src.name}")
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,dest)


def preview(src,dest):
    dest.parent.mkdir(parents=True,exist_ok=True)
    with Image.open(src) as im:
        im.thumbnail((1440,1440),Image.Resampling.LANCZOS)
        im.convert("RGB").save(dest,quality=94,optimize=True,subsampling=0)


def assemble(w,out,previous):
    out.mkdir(mode=0o700)
    summary=[]
    for i,name in enumerate(NAMES):
        r=json.loads((w/"proof"/(name+".json")).read_bytes())
        src=w/("pilot2b" if i==0 else "pilot4")
        rate=.35 if not i else .27
        for f in r["images"]:
            path=src/f["file"]
            assert digest(path)==f["sha256"]
            put(path,out/"Masters"/path.name)
        archive=src/(name+("-final" if name=="Caribbean" else "")+".csproject")
        assert digest(archive)==r["archive_sha256"]
        put(archive,out/"Projects"/archive.name)
        preview(src/r["images"][1]["file"],out/"Previews"/(name+".jpg"))
        for j in r["jobs"]:
            j["processing_equivalent_usd"]=round(j["seconds"]*rate/3600,8)
        r.update(rate_usd=rate,job_seconds=round(sum(j["seconds"] for j in r["jobs"]),3))
        (out/"Provenance").mkdir(exist_ok=True)
        (out/"Provenance"/(name+".json")).write_text(json.dumps(r,indent=2)+"\n")
        summary.append(r)
    for p in (w/"proof").glob("*.png"):
        put(p,out/("Compare" if p.name.endswith("-review.png") else "Crops")/p.name)
    put(w/"proof/Additional.json",out/"Provenance/Additional.json")
    for folder,names in {
        "pilot2b":"Perfume-native.png Perfume-cutout.png Perfume-set.png Klein-base.png Klein-evening.png SDXL.png Evening.tiff",
        "pilot1s":"Portrait-cutout.png Portrait-studio-8k.png",
        "pilot1":"Preserve-8k.png Frame-1920.png",
        "retouch3":"Boat-removal.png Island-extended.png Wide-4k.png"}.items():
        for name in names.split():
            put(w/folder/name,out/"Masters"/name)
    for folder,name in [("pilot1s","Window"),("pilot1","Frame"),("pilot1","Preserve"),("pilot2b","Evening"),("retouch3","Coastal-wide")]:
        put(w/folder/(name+".csproject"),out/"Projects"/(name+".csproject"))
    for name in ("Port-after.png","Port-before.png"):
        put(w/"retouch3"/name,out/"Crops"/name)
    for k,names in SCREENS.items():
        for name in names.split():
            put(w/k/(name+".png"),out/"Studio"/(name+".png"))
    for k,name in SESSIONS.items():
        put(w/k/"workspace-0.webm",out/"Recordings"/(name+".webm"))
        put(w/k/"receipt.json",out/"Evidence"/"Browser"/(k+".json"))
    put(w/"pilot4/workspace-1.webm",out/"Recordings/02b-Reopened.webm")
    for name in ["caribbean.mp4","frame-0.png","frame-24.png","frame-48.png","decode.json"]:
        put(w/"film281"/name,out/"Video"/name)
    for key in ["inspect","matched"]:
        for p in (w/key).iterdir():
            if p.suffix in (".png",".json"):
                put(p,out/"Technical"/key/p.name)
    for k in ("pilot2","review3","retouch"):
        put(w/k/"receipt.json",out/"Evidence/Browser"/(k+".json"))
    for name in ["Boat-removal.png","Boat-removal-soft.png","Boat-inpaint.png","Island-extended.png"]:
        put(w/"pilot2b"/name,out/"Technical"/"Rejected"/name)
    for p in (previous/"Qualification/Corpus").glob("*.png"):
        put(p,out/"Technical"/"Previous-corpus"/p.name)
    for p in w.glob("*/report.json"):
        for f in [p,*p.parent.glob("*.png")]:
            put(f,out/"Technical"/"Physical"/p.parent.name/f.name)
    for name in ("corpus.json","probe.py","quality_probe.py"):
        put(ROOT/"scripts/phase28"/name,out/"Technical"/name)
    for name in ("inputs.json","physical.py","compare.py","inspection.py"):
        put(ROOT/"scripts/phase28_1"/name,out/"Technical"/name)
    overview(out,summary,False)


def overview(out,summary,light):
    cards=[]
    for i,r in enumerate(summary):
        n=NAMES[i]
        buttons=[f'<a href="Compare/{n}-{k}-review.png">Crop {k}</a>' for k in (1,2,3)]
        buttons.append(f'<a href="Provenance/{n}.json">Settings</a>')
        if not light:
            for img in r["images"]:
                buttons.append(f'<a href="Masters/{img["file"]}">{img["pixels"][0]} px</a>')
        seconds=r["job_seconds"]
        cost=seconds*r["rate_usd"]/3600
        cards.append(f'''<article><a href="Previews/{n}.jpg"><img src="Previews/{n}.jpg" alt="{TITLES[i]}" loading="lazy"></a>
          <div class="info"><small>0{i+1} &nbsp; / &nbsp; {html.escape(n.upper())}</small>
          <h2>{TITLES[i]}</h2><p>{CAPTIONS[i]}</p><b>{seconds:.1f} s of processing · ${cost:.5f} equivalent</b>
          <nav>{' '.join(buttons)}</nav></div></article>''')
    page=Path(__file__).with_name("review.html").read_text()
    (out/"index.html").write_text(page.replace("<!--gallery-->","".join(cards)))


class GalleryCheck(HTMLParser):
    """Check links in the actual archive, even on a case-insensitive client."""
    def __init__(self, names):
        super().__init__()
        self.names = set(names)
        self.projects = 0

    def handle_starttag(self, tag, attrs):
        if tag == "article":
            self.projects += 1
        for key, value in attrs:
            if key in {"href", "src", "poster"} and unquote(value) not in self.names:
                raise ValueError(f"Unpackaged gallery file {value!r}")


def portable_report(name, body, kind):
    """Keep live links to files in the package. Identify other sources by repo path."""
    def rewrite(match):
        label, target = match.groups()
        if target.startswith("https://") or target in {x+".md" for x in REPORTS}:
            return match.group()
        if target.startswith("/"):
            return f"[{label}](https://coresome.eu{target})"
        if target == "../web/src/docs/content/comfyui.md":
            return f"[{label}](Customer%20guide.md)"
        if target.startswith("evidence/phase28-1/") and kind=="complete":
            rel = target.removeprefix("evidence/phase28-1/").replace("browser/","Browser/")
            return f"[{label}](../Evidence/{rel})"
        ref = target[3:] if target.startswith("../") else "docs/"+target
        return f"{label} (repository `{ref}`)"

    if name == "Customer guide.md":
        body = "# Coresome Image Studio"+body.split("## Coresome Image Studio",1)[1].split("## Step-by-step instructions",1)[0].rstrip()+"\n"
    return re.sub(r"\[([^\]\n]+)\]\(([^)\n]+)\)",rewrite,body)


def finalize(out):
    for name in REPORTS:
        put(ROOT/"docs"/(name+".md"),out/"Reports"/(name+".md"))
    put(ROOT/"web/src/docs/content/comfyui.md",out/"Reports/Customer guide.md")
    for f in (ROOT/"docs/evidence/phase28-1").rglob("*.json"):
        rel=f.relative_to(ROOT/"docs/evidence/phase28-1")
        if rel.parts[0]=="browser":
            assert digest(f)==digest(out/"Evidence/Browser"/f.name)
            continue
        put(f,out/"Evidence"/rel)
    for kind in ("highlights","marketing","complete"):
        archive=out.parent/(out.name+"-"+kind+".zip")
        small=kind=="highlights"
        summary=[json.loads((out/"Provenance"/(n+".json")).read_bytes()) for n in NAMES]
        overview(out,summary,small)
        if kind=="marketing":
            page=out/"index.html"
            page.write_text(page.read_text().replace('href="Reports/PHASE_28_1_FINAL_REPORT.md">Report',
                                                     'href="Reports/Customer%20guide.md">Guide'))
        entries=[]
        for src in sorted(out.rglob("*")):
            if not src.is_file():
                continue
            assert not src.is_symlink()
            rel=src.relative_to(out)
            section=rel.parts[0]
            if kind!="complete" and section in ("Evidence","Technical","Projects"):
                continue
            if kind=="marketing" and section=="Reports" and src.name not in (
                    "IMAGE_STUDIO_COMMERCIAL_CAPABILITIES.md","Customer guide.md"):
                continue
            if kind=="marketing" and src.name=="RELEASE.txt":
                continue
            if small and (section in ("Masters","Crops","Recordings") or
                    section=="Studio" and src.stem not in ("Perfume-layers","Portrait-backdrop","Mobile-library","Boat-compare","Lucerne-compare","Caribbean-done")):
                continue
            if section=="Reports":
                body=portable_report(src.name,src.read_text(),kind)
                if kind=="marketing":
                    body=body.split("[Hardware measurements]",1)[0].rstrip()+"\n"
                src=body.encode()
            entries.append((src,rel.as_posix()))
        checks="".join(f"{hashlib.sha256(p).hexdigest() if isinstance(p,bytes) else digest(p)}  {key}\n" for p,key in entries)
        with zipfile.ZipFile(archive,"x",allowZip64=True) as z:
            for path,key in entries:
                if isinstance(path,bytes):
                    z.writestr(key,path)
                else:
                    z.write(path,key)
            z.writestr("SHA256SUMS.txt",checks)
        with zipfile.ZipFile(archive) as z:
            assert len(z.namelist())==len({n.casefold() for n in z.namelist()}) and z.testzip() is None
            gallery=GalleryCheck(z.namelist())
            gallery.feed(z.read("index.html").decode())
            gallery.close()
            assert gallery.projects == len(NAMES)
            for line in z.read("SHA256SUMS.txt").decode().splitlines():
                sha,name=line.split("  ",1)
                with z.open(name) as f:
                    assert hashlib.file_digest(f,"sha256").hexdigest()==sha
        print(digest(archive),archive.name,archive.stat().st_size,flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("work",type=Path)
    ap.add_argument("out",type=Path)
    ap.add_argument("--previous",type=Path)
    ap.add_argument("--finalize",action="store_true")
    args=ap.parse_args()
    if not __debug__:
        ap.error("Enable assertions")
    if args.finalize:
        finalize(args.out)
    else:
        assemble(args.work,args.out,args.previous)
