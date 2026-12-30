"""Private, offline founder delivery. Explicit file allowlist excludes authentication and dashboard captures."""
import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import shutil
from zipfile import ZipFile, ZIP_STORED

ROOT=Path(__file__).resolve().parents[2]


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def package(work,target,production,masters,retouch,first,second):
    target.mkdir(mode=0o700)
    def put(src,rel):
        assert src.is_file() and not src.is_symlink() and (target/rel).resolve().is_relative_to(target)
        path=target/rel
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        assert not path.exists()
        shutil.copyfile(src,path)
    def group(src,rel,files):
        for f in files:
            put(src/f,rel+"/"+f)
    before=work/"before-web"
    final=work/"final-web"
    group(before,"Before",["hardware.png","entry-dark-1600.png","entry-dark-390.png","review-dark-1600.png","review-dark-390.png"])
    group(final,"Rental",[f"{k}-{t}-{w}.png" for k in ("entry","review") for t in ("dark","light") for w in (1600,1024,390,320)]+["hardware.png","models.png","package.png"])
    for engine in ("firefox","webkit"):
        group(work/(engine+"-web"),"Rental/"+engine,
              ["entry-dark-1600.png","entry-light-390.png","review-light-1600.png","review-dark-390.png","package.png"])
    group(work/"baseline3","Before",["old-assets1.png","old-assets2.png","old-strip0.png","old-strip3.png","workspace-0.webm"]+[f"original-{i}.png" for i in range(4)])
    group(production,"Villa",[f"villa-{i}.png" for i in range(4)]+["left.png","right.png","night.png","drone.png","entrance.png"])
    group(production,"Editor",["models-in-rental.png","type-layer.png","villa-comparison.png","villa-slider.png","workspace-0.webm"]+
          [f"villa-{i}-view.png" for i in range(4)]+[f"library-{i}.png" for i in (1,4,8,11,15,19)]+[f"reference-{i}.png" for i in range(5)])
    group(production,"Exports",["active.png","active.jpeg","active.webp","active.tiff","selected.zip","all.zip"])
    if (production/"palm-house.csproject").exists():
        group(production,"QA project",["palm-house.csproject"])
    native=Path("/mnt/data/coresome-phase28-1/Masters/Villa-native.png")
    prior=json.loads((ROOT/"docs/evidence/phase28-1/browser/pilot2b.json").read_bytes())["files"]+json.loads((ROOT/"docs/evidence/phase28-1/browser/pilot4.json").read_bytes())["files"]
    assert any(f["name"]==native.name and digest(native)==f["sha256"] for f in prior)
    put(native,"Resolve/Villa-native.png")
    group(second,"Resolve",["master-actual.png","verified-8192.png"])
    group(masters,"Resolve",["master-4096.png","master-8192.png","export-8192.png","export-4096.png","enhance-4096.png","enhance-8192.png","workspace-0.webm"])
    group(retouch,"Retouch",["workspace-0.webm","cutout.png","removed.png","paint.png","expanded.png","retouch.png","inpaint-0.png","inpaint-1.png"])
    group(work/"fixtures","Retouch",["beach.png","perfume.png"])
    put(work/"navigation.mp4","Editor/navigation.mp4")
    navigation=json.loads((work/"navigation.json").read_bytes())
    assert digest(work/"navigation.mp4")==navigation["excerpt"]["video_sha256"]
    assert digest(retouch/"workspace-0.webm")==navigation["video_sha256"]
    assert len(navigation["excerpt"]["in_order"])==len(navigation["in_order"])==20
    for directory,num in ((first,5),(second,3)):
        group(directory,"Models-"+str(num),[f"model-{i}.png" for i in range(num)]+[f"switch-{i}.png" for i in range(num)]+["workspace-0.webm"])
    group(second,"Models-3",["recovered.png","workspace-1.webm"])
    group(work/"recovery","Recovery",["workspace-0.webm","workspace-1.webm"]+
          [f"{state}-{i}{suffix}" for state in ("canvas","restored") for i in (0,8) for suffix in (".png","-view.png")])
    angles=["left","right","drone","entrance","left-2","right-2"]
    group(first,"Angles",["angle-"+name+suffix for name in angles for suffix in (".png","-view.png")])
    group(retouch,"Editor",[f"portfolio-{i}.png" for i in (0,5,10,14,19)])
    for engine in ("chrome","firefox","webkit"):
        root=work/("webkit5/results" if engine=="webkit" else "latency")
        group(root,"Isolated",[engine+"-"+k+".png" for k in ("library","phone","edit")])
    for name in ("PHASE_28_2_GUIDE.md","PHASE_28_2_REPORT.md","IMAGE_STUDIO_HARDWARE_QUALIFICATION.md",
                 "IMAGE_STUDIO_MODEL_LICENSE_REGISTER.md","PHASE_28_MODELS.md"):
        put(ROOT/"docs"/name,"docs/"+name)
    evidence=ROOT/"docs/evidence/phase28-2"
    for f in evidence.rglob("*.json"):
        if f.name!="delivery.json":
            put(f,"docs/evidence/phase28-2/"+str(f.relative_to(evidence)))
    page=['''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Image Studio · Founder review</title>
<style>body{background:#101216;color:#e3e7ed;font:16px/1.55 system-ui;margin:auto;max-width:1180px;padding:4vw}a{color:#a5c9ff}small{color:#94baff}h1{font-size:clamp(28px,4vw,48px);letter-spacing:-.045em;margin:.2em 0}p{max-width:72ch}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:18px}h2{border-top:1px solid #353945;margin-top:2em;padding-top:1.2em}figure{margin:0}img,video{background:#1b1e24;width:100%;aspect-ratio:1.5;object-fit:contain;border-radius:10px}figcaption{padding:7px 0;font-size:14px}video{aspect-ratio:1440/950;max-height:70vh}a:focus-visible{outline:2px solid #8dbcff}</style>
<small>CORESOME &nbsp; / &nbsp; PRIVATE REVIEW &nbsp; / &nbsp; 28.2</small><h1>Image Studio</h1>
<p>Open any image at its original size. The recordings show production QA workspaces. The isolated browser checks have a separate folder. Open the WebM files in Chrome or Firefox if your system player needs another codec.</p>
<p><a href="docs/PHASE_28_2_REPORT.md">Report and verification</a> · <a href="docs/PHASE_28_2_GUIDE.md">Customer guide</a> · <a href="SHA256SUMS.txt">SHA-256</a></p>
<h2>Follow the selection</h2><video controls preload="metadata" poster="Editor/portfolio-10.png" src="Editor/navigation.mp4"></video>
<p>Watch 20 portfolio photographs open in sequence. This real-time excerpt comes from the <a href="Retouch/workspace-0.webm">full RTX 4080 session</a>. <a href="docs/evidence/phase28-2/navigation.json">Check the frame matches</a>.</p>
<p>Compare <a href="Before/workspace-0.webm">the original failure</a> with the <a href="Editor/workspace-0.webm">corrected 4090 session</a>. That session includes the villa batch, five reference edits, imports, browsing, downloads and layer changes. <a href="Exports/all.zip">Download its 20 stored assets</a>.</p>''']
    def section(heading,rows):
        page.append("<h2>"+heading+"</h2><section>")
        for path,title in rows:
            assert (target/path).is_file()
            page.append(f'<figure><a href="{path}"><img loading="lazy" src="{path}" alt="{escape(title)}"><figcaption>{escape(title)}</figcaption></a></figure>')
        page.append("</section>")
    section("Palm House · one reference, five interpretations",[
        ("Villa/villa-0.png","Pool elevation · original"),
        ("Angles/angle-left.png","Left request · garden path"),
        ("Angles/angle-right.png","Right request · pool terrace"),
        ("Angles/angle-entrance.png","Street entrance · imagined reverse side"),
        ("Angles/angle-drone.png","Overhead · imagined roof and plan"),
        ("Villa/night.png","Blue hour · pool elevation")])
    page.append("<p>The second study used more explicit camera and scene instructions. Compare the pool position, glazing and cedar screens. The model invents hidden geometry. Use these as concept views only.</p>")
    section("Additional angles and first attempts",[
        ("Angles/angle-left-2.png","Additional left request"),
        ("Angles/angle-right-2.png","Additional right request")]+[
        ("Villa/"+n+".png","First request · "+n) for n in ("left","right","entrance","drone")])
    page.append('<p><a href="Models-5/workspace-0.webm">Watch model changes and the second framing study</a>.</p>')
    section("Ice and light · one rental, one prompt",[("Models-5/model-"+str(i)+".png",title) for i,title in enumerate(["FLUX.2 Klein 4B","SDXL Base 1.0","Z-Image Turbo","FLUX.2 Klein Base 4B","Return to FLUX.2 Klein 4B"])])
    page.append('<p><a href="Models-3/workspace-0.webm">Watch the other 5080 package and full-size inspection</a> · <a href="Models-3/workspace-1.webm">Open the recovered project after Stop and Start</a>.</p>')
    section("Discover and rent",[(p+".png",t) for p,t in [("Before/entry-dark-1600","Earlier entry"),("Rental/entry-dark-1600","Current entry"),("Rental/entry-light-390","Phone viewport"),("Before/hardware","Earlier hardware"),("Rental/hardware","Current hardware"),("Rental/package","Package choice"),("Rental/models","Included models"),("Before/review-dark-1600","Earlier confirmation"),("Rental/review-light-1600","Signed review")]])
    section("Work in one project",[("Editor/"+f+".png",t) for f,t in [("models-in-rental","Model selector"),("library-11","Library"),("type-layer","Editable type"),("reference-1","Reference"),("villa-comparison","Two views"),("villa-slider","Slider")]])
    section("Stop and Start · two saved compositions",[
        (f"Recovery/{state}-{i}-view.png",title+" · "+label)
        for i,title in [(8,"Pool elevation"),(0,"Blue hour")]
        for state,label in [("canvas","Before Stop"),("restored","After Start")]])
    page.append('<p><a href="Recovery/workspace-0.webm">Signed import and layers</a> · <a href="Recovery/workspace-1.webm">Restored compositions and new exports</a>. The signed project can only be imported by its original QA owner.</p>')
    section("Local changes",[("Retouch/"+k+".png",t) for k,t in [("perfume","Original product"),("cutout","Transparent cutout"),("beach","Original cove"),("removed","Remove object"),("paint","Masked addition"),("expanded","Expanded frame")]])
    page.append('<p>These are targeting tests. Look for the hard edge around the sail and the repeated foliage on the right of the expansion. Review these areas before using a result in a campaign.</p>')
    page.append('<h2>Resolve · full PNG downloads</h2><p><a href="Resolve/Villa-native.png">Native source</a> · <a href="Resolve/master-4096.png">4096 × 4096</a> · <a href="Resolve/master-8192.png">8192 × 8192 on 4080 SUPER</a> · <a href="Resolve/verified-8192.png">8192 × 8192 on 5080</a> · <a href="Resolve/master-actual.png">100% inspection</a> · <a href="Resolve/workspace-0.webm">Recording</a>. These neural enlargements use the earlier authorized villa source, separate from the Palm House study.</p></html>')
    (target/"index.html").write_text("".join(page))
    files=sorted(p for p in target.rglob("*") if p.is_file())
    (target/"SHA256SUMS.txt").write_text("".join(f"{digest(p)}  {p.relative_to(target)}\n" for p in files))
    archive=target.with_suffix(".zip")
    with ZipFile(archive,"x",compression=ZIP_STORED) as z:
        for p in files+[target/"SHA256SUMS.txt"]:
            z.write(p,p.relative_to(target.parent))
    with ZipFile(archive) as z:
        assert z.testzip() is None
    h=digest(archive)
    archive.with_suffix(".zip.sha256").write_text(f"{h}  {archive.name}\n")
    print(h,archive.stat().st_size,len(files)+1)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("work","target","production","masters","retouch","first","second"):
        p.add_argument(key,type=Path)
    if not __debug__:
        p.error("Checks require assertions")
    package(**vars(p.parse_args()))
