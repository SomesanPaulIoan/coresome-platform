"""Build the founder's offline review. Only verified campaign files can enter the ZIP."""
import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT/"docs/evidence/phase29"


def page(summary):
    videos = [
        ("rig2-film/daylight-30.mp4","Daylight, Bottled · 30 s","Four 4090s · six shots"),
        ("rig3-film/daylight-30.mp4","Daylight, Bottled · 30 s","Five 5080s · same six shots"),
        ("rig2-film/daylight-60.mp4","The extended cut · 60 s","Four 4090s · six frame-guided continuations"),
        ("rig3-film/daylight-60.mp4","The extended cut · 60 s","Five 5080s · six frame-guided continuations"),
    ]
    if any("arrival-30.mp4" in r.get("films",{}) for r in summary["runs"]):
        videos.insert(0,("rig1-arrival/arrival-30.mp4","Arrival · 30 s","One 4080 SUPER · Qwen3 planning and Wan rendering"))
    compare = [
        ("rig2-film/04-a.mp4","Villa · original","Original 121-frame take"),
        ("rig2-edit/retaken.mp4","Pool · alternate ending","The final 49 frames begin from source frame 72"),
        ("rig2-edit/dusk-cut.mp4","Rejected · dusk","The camera moves, but the scene stays in daylight"),
        ("rig1-duration/villa-5.mp4","Rejected · compact canvas","The facade breaks apart halfway through the shot"),
        ("inputs/source.mp4","Detail · original","832 × 480 at 16 fps"),
        ("rig4-native-clock/detail-4x.mp4","Detail · neural enlargement","3328 × 1920 at 16 fps · Coresome Detail 1"),
        ("interface/workspace.webm","Edit and export","Local Chrome session · imported GPU footage"),
        ("interface/timeline-export.mp4","Editor output","Exported from the saved three-clip timeline"),
    ]
    def gallery(items):
        return '<div class="grid">'+''.join(
            f'<article><video controls preload="metadata" playsinline src="{file}"></video><h3>{title}</h3>'
            f'<p>{note}</p><a download href="{file}">Download original file ↓</a></article>' for file,title,note in items)+'</div>'
    shots = [
        ("before-1440-market-original","Previous listing"),("after-1440-market-essential","Essential"),
        ("after-1440-market-pro","Pro"),("after-390-market-pro","Phone layout"),
        ("before-1440-dark-generate","Previous workspace"),("after-1440-dark-generate","Generate"),
        ("after-1440-dark-director","AI Director"),("after-1440-dark-comparison","Compare takes"),
        ("after-1440-dark-edit","Timeline"),("after-390-light-export","Export on mobile"),
    ]
    images = ''.join(f'<a href="interface/{k}.png"><img loading="lazy" src="interface/{k}.png">{title}</a>' for k,title in shots)
    rows = []
    for r in summary["runs"]:
        boards = ", ".join(str(r["boards"].count(model))+" × "+model[4:] for model in dict.fromkeys(r["boards"]))
        render = str(round(r["render_s"],2)) if "render_s" in r else "—"
        name = escape(r["name"])
        if r["status"] != "measured":
            name += " · " + escape(r["status"])
        rows.append(f'<tr><td>{name}</td><td>{boards}</td><td>{r.get("decoded","—")}</td><td>{render}</td>'
                    f'<td>{r["ready_s"]:.1f}</td><td>${r["cost_usd"]:.5f}</td></tr>')
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Video Studio · Founder review</title>
<style>
*{{box-sizing:border-box}}body{{margin:0 auto;padding:32px 5vw 100px;max-width:1250px;background:#0d1016;color:#f6f7fa;font:16px/1.5 system-ui,sans-serif}}
small,a{{color:#8fb9ff}}h1{{font-size:clamp(34px,6vw,67px);line-height:1;letter-spacing:-.05em}}h2{{margin:54px 0 16px;font-size:26px}}
h3{{margin:12px 0 0}}p{{color:#b4bdce;max-width:76ch}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,395px),1fr));gap:20px}}
article{{background:#171c25;border:1px solid #2d3648;padding:14px;border-radius:16px}}video,img{{width:100%;display:block;border-radius:8px;background:#080b0f;aspect-ratio:16/9;object-fit:contain}}
img{{object-fit:cover;object-position:top;margin-bottom:8px}}article p{{margin:3px 0 11px}}a{{text-decoration:none}}a:hover{{text-decoration:underline}}
table{{width:100%;white-space:nowrap;border-collapse:collapse;font-variant-numeric:tabular-nums}}td,th{{text-align:right;padding:10px;border-bottom:1px solid #29313e}}td:first-child,th:first-child{{text-align:left}}.scroll{{overflow:auto}}
</style><main><small>CORESOME &nbsp; / &nbsp; 29 &nbsp; / &nbsp; INTERNAL REVIEW</small>
<h1>Video Studio</h1>
<p>Essential and Pro share an editor. The first matched film ran faster on four 4090s. Five 5080s finished the independent five-shot set first. Each result is one run. All films here are silent engineering trials.</p>
<a href="PHASE_29_REPORT.md">Read the release decision ↗</a> &nbsp; <a href="PHASE_29_RESEARCH.md">Model and license review ↗</a>
<h2>Films</h2>{gallery(videos)}
<h2>Retakes, failed examples and enhancement</h2>{gallery(compare)}
<h2>Workspace and marketplace</h2><div class="grid">{images}</div>
<h2>Physical runs</h2><p>Render time sums the generation batches. Ready time includes preparation inside the rental, checks and all deliveries. The last column estimates that full interval at reference GPU rates. No customer was charged.</p>
<div class="scroll"><table><thead><tr><th>Trial</th><th>RTX boards</th><th>Takes</th><th>Render s</th><th>Ready s</th><th>Estimate</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p><a href="evidence/phase29/measurements.json">Metrics</a> · <a href="evidence/phase29/runs.json">Shot receipts</a> · <a href="evidence/phase29/fleet.json">Fleet reconciliation</a> · <a href="SHA256SUMS">Checksums</a></p></main></html>"""


def archive(root, refs, target, pdf=None):
    summary=json.loads((EVIDENCE/"measurements.json").read_bytes())
    receipts=json.loads((EVIDENCE/"runs.json").read_bytes())
    inputs={k:v for r in receipts.values() for k,v in r["input_sha256"].items()}
    detail = next(r for r in summary["runs"] if r["name"]=="rig4-native-clock")
    assert detail["source_clock_matched"]
    output=page(summary)
    if pdf:
        output=output.replace('href="PHASE_29_REPORT.md"','href="Phase29-Report.pdf"')
    items={"index.html":output.encode()}
    def add(key,source,digest=None):
        assert key not in items and ".." not in Path(key).parts and not Path(key).is_absolute()
        assert source.is_file() and not source.is_symlink()
        data=source.read_bytes()
        if digest:
            assert hashlib.sha256(data).hexdigest()==digest
        items[key]=data
    if pdf:
        add("Phase29-Report.pdf",pdf)
    for name in ("PHASE_29_REPORT.md","PHASE_29_RESEARCH.md"):
        # The offline copy links only to materials explicitly included or public primary sources.
        items[name]=re.sub(r"\[([^\]]+)\]\((?!https://|evidence/phase29/|PHASE_29_)[^)]+\)",r"\1",
                           (ROOT/"docs"/name).read_text()).encode()
    for name in ("measurements.json","runs.json","fleet.json","tests.json"):
        add("evidence/phase29/"+name,EVIDENCE/name)
    for sample,run in receipts.items():
        for batch in run.get("batches",[]):
            for job in batch["shots"]:
                if job.get("sha256"):
                    file=job["output"]
                    add(sample+"/"+file,root/sample/file,job["sha256"])
        for name, movie in run.get("films",{}).items():
            slot="rejected-clock/"+sample if sample=="rig4-detail" else sample
            add(slot+"/"+name, root/sample/name,movie["sha256"])
    for name,digest in inputs.items():
        if name.endswith(".webp"):
            add("inputs/"+name,ROOT/"web/public/studio282"/(name[:-5]+"-680.webp"),digest)
        elif name.endswith(".png"):
            add("inputs/"+name,refs/name,digest)
        elif name=="source.mp4":
            add("inputs/"+name,ROOT/"docs/evidence/phase21-2/wan-a14b-managed.mp4",digest)
    for file in (root/"interface").iterdir():
        if (file.name in ("workspace.webm","timeline-export.mp4") or
                re.fullmatch(r"(before|after)-(390|1440)-(market|dark|light)-[a-z-]+\.png",file.name)):
            add("interface/"+file.name,file)
    for link in re.findall(r'(?:href|src)="([^"]+)"',output):
        assert link in items or link=="SHA256SUMS",link
    items["SHA256SUMS"]="".join(hashlib.sha256(data).hexdigest()+"  "+name+"\n" for name,data in sorted(items.items())).encode()
    with zipfile.ZipFile(target,"w") as archive:
        for name,data in items.items():
            archive.writestr(name,data,compress_type=zipfile.ZIP_DEFLATED if name.endswith((".json",".html",".md")) else zipfile.ZIP_STORED)
    with zipfile.ZipFile(target) as archive:
        assert archive.testzip() is None
        print(len(archive.namelist()),"files,",target.stat().st_size,"bytes")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("root","refs","target"):
        parser.add_argument(key,type=Path)
    parser.add_argument("--pdf", type=Path)
    if not __debug__:
        parser.error("Assertions required")
    archive(**vars(parser.parse_args()))
