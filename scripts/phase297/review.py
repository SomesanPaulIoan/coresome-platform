"""Package only receipts and selected generated media, never a workspace or runtime payload."""
from pathlib import Path
import argparse
import hashlib
import html
import json
import re
import zipfile

import av


def build(root,summary,folder,archive):
    root=root.resolve(strict=True)
    payload={}

    def include(src,as_name=None):
        if not src.is_file() or src.is_symlink() or src.resolve()!=src:
            raise ValueError(f"Missing review asset {src.name}")
        name=as_name or str(src.relative_to(root))
        if name.startswith("/") or ".." in Path(name).parts or name in payload and payload[name]!=src:
            raise ValueError("Invalid archive entry")
        payload[name]=src
        return name

    posters={}
    cards=[]
    def section(title,caption):
        cards.append('<h2>'+html.escape(title)+'</h2><p>'+html.escape(caption)+'</p>')

    def player(title,caption,*clips):
        paths=[include(root/name) for name in clips]
        panels=[]
        for path in paths:
            safe=html.escape(path,quote=True)
            cover=f' poster="{html.escape(posters[path],quote=True)}"' if path in posters else ''
            panels.append(f'<figure><video playsinline controls preload="metadata" src="{safe}"{cover}></video>'
                          f'<figcaption><a href="{safe}" download>{html.escape(Path(path).name)} ↓</a></figcaption></figure>')
        sync='<button type="button">Play together</button>' if len(paths)>1 else ''
        cards.append('<article><h3>'+html.escape(title)+'</h3><p>'+html.escape(caption)+'</p><div class="row">'+
                     ''.join(panels)+'</div>'+sync+'</article>')

    section("Screening room","Private engineering cuts. Use headphones for the three original scores and narration. Select fullscreen to judge fine detail.")
    for path in folder["films"]:
        if not re.fullmatch(r"[a-z0-9-]+",path):
            raise ValueError("Invalid master name")
        data=json.loads((root/(path+".json")).read_bytes())
        recipe=data["recipe"]
        width,height=recipe["size"]
        if hashlib.sha256((root/(path+".mp4")).read_bytes()).hexdigest()!=data["sha256"]:
            raise ValueError("Master mismatch")
        include(root/(path+".json"))
        # Pull the poster from the verified master, avoiding black fade frames.
        with av.open(str(root/(path+".mp4"))) as video:
            video.streams.video[0].codec_context.thread_count=2
            at=folder["poster_frame"][path]
            cover=next(frame.to_image() for i,frame in enumerate(video.decode(video=0)) if i==at)
            cover.thumbnail((1360,1000))
            target=root/(path+"-poster.jpg")
            if target.is_symlink():
                raise ValueError("Invalid poster path")
            cover.save(target,quality=91)
            posters[path+".mp4"]=include(target)
        player(recipe["title"],f'{width} × {height}   /   {recipe["duration"]} seconds   /   {recipe["fps"]} fps   ·   '+folder["films"][path],path+".mp4")
    for title,items in folder["sections"].items():
        section(title,items["description"])
        for label,note,*takes in items["items"]:
            player(label,note,*takes)
    section("Rental ledger","USD equivalents use recorded Ready intervals at the existing GPU rates. Every interrupted attempt is included. No customer account was charged.")
    table="<table><tr><th>Rental</th><th>GPUs</th><th>Ready s</th><th>USD</th><th>Peak MiB / GPU¹</th></tr>"
    for name,row in summary["runs"].items():
        data=row["receipt"]
        stats=row["summary"]
        table+=f'<tr><td>{html.escape(name)}</td><td>{data["count"]}</td><td>{data["ready_seconds"]:.2f}</td><td>{stats["ready_estimate"]:.5f}</td><td>{stats.get("peak_board_mib","—")}</td></tr>'
        for file in data.get("artifacts",{}):
            if Path(file).suffix in (".mp4",".wav",".png"):
                include(root/name/file)
    cards.append('<div class="scroll">'+table+'</table></div><p>¹ Highest sampled individual board. A dash means no sampling receipt was recovered. Complete trial data and measurements are in runs.json.</p>')
    for path in (root/"narration").iterdir():
        if re.fullmatch(r"(honey|water|earth)([0-9]+\.wav|\.json)",path.name):
            include(path)
    for file in folder["also"]:
        include(root/file)
    for path in (root/"browser").glob("night-*.png"):
        include(path)
    document=(Path(__file__).with_name("review.html")).read_text().replace("<!-- SCREENINGS -->","\n".join(cards))
    (root/"index.html").write_text(document)
    include(root/"index.html")
    for file in ("runs.json","fleet.json","tests.json","Report.pdf","Models.md","Report.md"):
        include(root/file)
    hashes={}
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_STORED) as out:
        for name,path in sorted(payload.items()):
            hashes[name]=hashlib.sha256(path.read_bytes()).hexdigest()
            out.write(path,name)
        out.writestr("SHA256SUMS.txt","".join(f"{digest}  {name}\n" for name,digest in hashes.items()))
    with zipfile.ZipFile(archive) as check:
        if check.testzip() is not None or len(check.namelist())!=len(payload)+1:
            raise ValueError("Review archive validation failed")
    with archive.open("rb") as stream:
        digest=hashlib.file_digest(stream,"sha256").hexdigest()
    archive.with_suffix(".zip.sha256").write_text(digest+"  "+archive.name+"\n")
    print(len(payload),archive.stat().st_size,digest)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("listing",type=Path)
    parser.add_argument("archive",type=Path)
    args=parser.parse_args()
    build(args.root,json.loads((args.root/"runs.json").read_bytes()),json.loads(args.listing.read_bytes()),args.archive)
