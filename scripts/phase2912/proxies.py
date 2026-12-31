"""Generate small local proxies and copy allowlisted, account-free browser fixtures."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import av
from scripts.phase2912.quality import digest


def transcode(exe,src,target,small=False):
    target.parent.mkdir(exist_ok=True,parents=True)
    receipt=target.with_suffix(".source.json")
    if target.exists():
        r=json.loads(receipt.read_bytes())
        assert digest(src)==r["source"] and digest(target)==r["sha256"]
        return
    assert src.is_file() and not src.is_symlink() and not receipt.exists()
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        draft=Path(tmp)/"proxy.mp4"
        args=["-vf","scale=960:540:flags=lanczos"] if small else []
        subprocess.run([str(exe),"-nostdin","-v","error","-n","-threads","2","-i",str(src),
            "-map","0:v:0","-map","0:a?","-map_metadata","-1","-c:v","libx264","-pix_fmt","yuv420p",
            "-filter_threads","2",*args,"-threads","3","-preset","veryfast","-crf","23" if small else "19",
            "-c:a","aac","-b:a","128k","-movflags","+faststart",str(draft)],check=True)
        with av.open(str(src)) as orig,av.open(str(draft)) as result:
            old,=orig.streams.video
            new,=result.streams.video
            assert len(orig.streams.audio)==len(result.streams.audio)
            if small:
                assert old.frames==new.frames and old.average_rate==new.average_rate
                assert (new.width,new.height)==(960,540)
            assert new.duration*new.time_base>0 and new.frames>0
        record=dict(source=digest(src),sha256=digest(draft),treatment="540p proxy" if small else "screen recording transcode")
        draft.rename(target)
        receipt.write_text(json.dumps(record,indent=2)+"\n")
    print(target.name,flush=True)


def browser(exe,root,lab):
    for name in [f"suite3-{engine}-{w}" for engine in ("chrome","firefox","webkit") for w in (1440,390)]+[
            "retime","legacy","ux1","ux2"]:
        src=lab/name
        dst=root/"Browser"/name.removeprefix("suite3-")
        transcode(exe,src/"session.webm",dst/"session.mp4")
        for key in ("browser.json","tracking.json","readback.json","changed.mp4","selection.png","compare.png",
                    "restored.png","package.png","beat.png","speed.png","direction.png","diagnostic.png"):
            file=src/key
            if file.is_file() and not file.is_symlink():
                if key.endswith(".json"):
                    json.loads(file.read_bytes())
                if (dst/key).exists():
                    assert digest(dst/key)==digest(file)
                else:
                    shutil.copyfile(file,dst/key)
    transcode(exe,root.parent/"phase299/HD/stride.mp4",root/"Browser/reference.mp4")
    # Keep the original five seconds and a matching excerpt of the selected three seconds.
    original=root.parent/"phase299/HD/stride.mp4"
    raw=root/"Browser/stride.mp4"
    if not raw.exists():
        shutil.copyfile(original,raw)
    assert digest(raw)==digest(original)
    excerpt=root/"Browser/first-three.mp4"
    if not excerpt.exists():
        from scripts.phase2912.edits import read, write
        frames=read(original)
        assert len(frames)==120
        write(excerpt,frames[:72])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("exe",type=Path)
    p.add_argument("--lab",type=Path)
    p.add_argument("--small",nargs="*")
    a=p.parse_args()
    if a.lab:
        browser(a.exe,a.root,a.lab)
    for name in a.small or ():
        assert name.isascii() and name.replace("-","").isalnum()
        transcode(a.exe,a.root/(name+".mp4"),a.root/"Small"/(name+".mp4"),small=True)
