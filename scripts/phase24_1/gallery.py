"""Generate the standalone review from the captured browser filenames."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2] / "screenshots/phase24-1"
GROUPS = {
    "Production": "production-apps production-video production-quote production-guide production-home production-login",
    "Discover and deploy": "apps models image llm tuning speech development compare review gpus deploy catalog benchmarks pricing",
    "Creator Studio": "simple continuous studio planning scene timeline queue voices export library insights",
    "Instances": "overview first instances instance provision monitor activity connect files terminal",
    "AI workspaces": "images audio playground api training",
    "Account": "register login reset billing checkout keys security support",
    "Operations": "admin customers cache operations feedback",
    "Public site": "home about contact guide docs faq status legal terms missing",
}
LABELS = {
    "models":"Video generation", "image":"Image generation", "llm":"Inference models", "tuning":"Fine-tuning",
    "speech":"Audio and transcription models", "compare":"Compare qualified hardware", "review":"Signed review",
    "gpus":"GPU Cloud", "deploy":"Hardware-first deployment", "simple":"Simple generation", "continuous":"Continuous shot",
    "planning":"Storyboard planning", "scene":"Scene inspector", "timeline":"Long timeline", "queue":"Generation queue",
    "voices":"Narration", "export":"Audio and export", "library":"Media library", "insights":"Project insights",
    "first":"First visit", "provision":"Provisioning", "monitor":"Monitoring", "connect":"Connection",
    "files":"File Manager", "images":"Image Studio", "audio":"Transcription workspace", "api":"API access",
    "training":"Training Studio", "keys":"SSH keys", "cache":"Model cache", "missing":"Page not found",
    "production-video":"Video configuration", "production-quote":"Quote preview", "production-guide":"Creator guide",
}
PAIRS = {"continuous":"simple", "library":"studio", "insights":"studio"}
EXTRAS = {
    "studio-ambient-dialog":"Long-form loop", "studio-export-mobile":"Mobile export", "studio-extend-dialog":"Extend video",
    "studio-i2v":"Image-conditioned workspace", "studio-ios-webkit":"Mobile WebKit", "studio-mobile-light":"Mobile project",
    "studio-premium":"A14B preview", "studio-project-light":"Active project", "studio-simple-dark":"Clip preview",
    "studio-storyboard":"Storyboard editor", "training-studio-desktop":"Training metrics", "training-studio-mobile":"Mobile training",
}
SECTIONS = {slug:name for name,items in GROUPS.items() for slug in items.split()}
rows = []
for path in sorted((ROOT / "after").iterdir()):
    if path.suffix not in (".jpg", ".png"):
        continue
    match = re.fullmatch(r"(.+)-(\d+)-(dark|light)",path.stem)
    key, width, theme = match.groups() if match else (path.stem, "", "")
    before = ROOT / "before" / path.name.replace(key, PAIRS.get(key,key),1)
    if not before.exists() and key not in EXTRAS:
        raise ValueError(f"Unpaired capture {path}")
    if key not in EXTRAS and key not in SECTIONS:
        raise ValueError(key)
    rows.append([SECTIONS.get(key,"Additional workspace checks"), LABELS.get(key, EXTRAS.get(key,key.removeprefix("production-").capitalize())),
                 width,theme,str(before.relative_to(ROOT)) if before.exists() else "",str(path.relative_to(ROOT)),key in PAIRS])
rows.sort(key=lambda row:(list(SECTIONS).index(Path(row[5]).stem.split("-"+row[2]+"-")[0])
                          if row[0] in GROUPS else 1000, row[3]!="light", row[2]!="1440",row[2]))
template = Path(__file__).with_name("gallery.html").read_text()
(ROOT/"index.html").write_text(template.replace("/*DATA*/[]",json.dumps(rows,ensure_ascii=False,separators=(",",":"))))
print(len(rows),"review entries")
