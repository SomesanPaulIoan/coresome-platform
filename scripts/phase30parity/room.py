"""Private, network-free inspection. Separate short evidence and actual release requirements."""
import argparse
import json
import os
from pathlib import Path
import time

from scripts.phase30.aperture import crop
from scripts.phase30.playout import encode, inspect, model
from scripts.phase30.safepoint import digest, json_bytes, write_new
from scripts.phase30.sync import pair
from scripts.phase30.verify import verify_video
from scripts.phase30parity.matrix import HD, targets, trials, essential, legacy, reports
from scripts.phase30profile.blind import package
from scripts.phase30profile.receipts import require
from scripts.phase30profile.stride import REFERENCE

PINS = "43f5929fc567ffbd1c9f4256e4af79e98af356499fa95145d49eab6e045bc2e5"
HERE = Path(__file__).parent


def render(folder, out, weights, ffmpeg):
    from scripts.phase30parity.verify import audit
    result = audit(folder)
    out.mkdir(mode=0o700)
    write_new(out / "receipt.json", json_bytes(result))
    engine = model(weights)
    files = []
    for r in result["runs"]:
        name = r["name"]
        source = folder / (name+".mp4")
        native = out / (name+"-native.mp4")
        play = out / (name+"-play.mp4")
        report = crop(source, native, ffmpeg, r["media"]["frames"], 15)
        require(report["source_sha256"] == r["media"]["sha256"], "Source changed after verification")
        start = time.monotonic()
        encode(native, play, 30, None, engine, "symmetric")
        wall = time.monotonic()-start
        check = inspect(native, play, 30, None)
        write_new(out / (name+".json"), json_bytes(dict(native=report, playback=check, seconds=wall,
                  interpolation="RIFE 4.26 symmetric FP32 CPU", spatial_scale=1)))
        files.append(play)
    pair(files[0], files[2], out/"return.mp4", ["LongCat 1", "LongCat 2"], 30, 60)
    pair(files[0], files[3], out/"image.mp4", ["LongCat", "Wan I2V"], 30, 60)
    pair(files[1], files[3], out/"wan.mp4", ["Wan T2V", "Wan I2V"], 30, 60)
    return result


def build(root, dest, folders=(), weights=None, ffmpeg=None):
    if dest.exists() or dest.is_symlink() or dest.with_suffix(".zip").exists():
        raise FileExistsError(dest)
    dest.mkdir(mode=0o700)
    reference = root / "rig2-opening"
    data = dict(targets=list(targets()), observed=[*essential(), *legacy(), *trials()], films=[], sessions=[])
    for filename, text in reports().items():
        require(text == (HD/filename).read_text(), "Stale measurements")
        write_new(dest/filename, text.encode())
    for fps, (filename, sha) in REFERENCE.items():
        path = reference / filename
        source = path.read_bytes()
        require(digest(source) == sha and not path.is_symlink(), "Frozen take changed")
        verify_video(path, 150 if fps == 30 else 76, fps, [1920,1080])
        write_new(dest/f"ref-{fps}.mp4", source)
    films = data["films"]
    films.append(["Masterpiece · 5 s · 30 fps", "ref-30.mp4", "4 × RTX 4090 · secvența aprobată, cu interpolare"])
    films.append(["Masterpiece · 76 cadre · 15 fps", "ref-15.mp4", "Sursa nativă, inclusiv cadrul de control"])
    for folder in folders:
        require(folder.parent == root/"Parity" and not folder.is_symlink() and
                folder.name in ("rig2-2-rotation", "rig3-2-rotation"), "Use a signed rotation only")
        out = dest / folder.name[:4]
        result = render(folder, out, weights, ffmpeg)
        group = "2 × RTX 4090" if result["rig"] == "rig2" else "2 × RTX 5080"
        data["sessions"].append(dict(name=group, rig=result["rig"], match=result["comparison"],
                                     seconds=result["ready_s"], usd=result["equivalent_usd"],
                                     rows=[{k:r[k] for k in ("name", "worker_s", "denoise_s",
                                                            "before_mib", "after_mib")} for r in result["runs"]]))
        primary = out/(result["runs"][0]["name"]+"-play.mp4")
        pair(dest/"ref-30.mp4", primary, out/"reference.mp4", ["Masterpiece 4 x 4090", group], 30, 60)
        for key, label in (("reference", "Deschidere aprobată / probă scurtă"), ("return", "LongCat înainte / după Wan"),
                           ("image", "LongCat / Wan I2V"), ("wan", "Wan text / Wan imagine")):
            films.append([group+" · "+label, out.name+"/"+key+".mp4", "2 s sincronizate. Numai testul de revenire repetă exact latentul inițial."])
        for i,run in enumerate(result["runs"],1):
            for cut, caption in (("play", "30 fps · 2 s"), ("native","15 fps · inclusiv cadre de control")):
                films.append([group+f' · {i} · '+run["family"].upper()+" · "+caption,
                              out.name+"/"+run["name"]+"-"+cut+".mp4", "Full HD · Fără redimensionare spațială"])
    previous = root / "Profile" / "Premiere"
    manifest = (previous/"SHA256SUMS").read_bytes()
    require(digest(manifest) == PINS, "Wrong prior room")
    source_hash = dict(line.split("  ",1)[::-1] for line in manifest.decode().splitlines())
    for study, label, count in (("01","LongCat · precizie · 2 × 4090",3),("02","LongCat Dual · 2 × 4090",2),
                                ("03","LongCat Dual · 2 × 5080",2),("04b","Wan text · 3 × 5080 · arhivă Rig 4",3),
                                ("05","Wan imagine · 3 × 5080",3),("06","Wan imagine · 2 × 4090",3)):
        for take in ("01","02"):
            name = f"{study}/{take}/"+("ABC" if count == 3 else "AB")+".mp4"
            movie = previous/name
            raw = movie.read_bytes()
            require(digest(raw) == source_hash[name] and not movie.is_symlink(), "Changed prior comparison")
            verify_video(movie, 30, 30, [count*960,540])
            out = f"blind-{study}-{take}.mp4"
            write_new(dest/out,raw)
            films.append([label+" · "+take, out, "1 s · variante anonime · "+
                         ("BF16, FP8 și precizie mixtă" if count == 3 else "BF16 cu două ramuri și adaptor de 16 pași")])
    page = (HERE/"room.html").read_text()
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<",r"\u003c")
    require(page.count("__DATA__") == 1, "Missing offline template")
    write_new(dest/"index.html", page.replace("__DATA__",encoded).encode())
    lines = [digest(p.read_bytes())+"  "+p.relative_to(dest).as_posix()+"\n"
             for p in sorted(dest.rglob("*")) if p.is_file()]
    write_new(dest/"SHA256SUMS", "".join(lines).encode())
    package(dest, dest.with_suffix(".zip"))
    return len(films)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("dest",type=Path)
    p.add_argument("--rotation",type=Path,action="append",default=[])
    p.add_argument("--weights",type=Path)
    p.add_argument("--ffmpeg",type=Path)
    a = p.parse_args()
    if a.rotation and not (a.weights and a.ffmpeg):
        p.error("Supply approved interpolation weights and FFmpeg")
    os.umask(0o077)
    print(build(a.root,a.dest,a.rotation,a.weights,a.ffmpeg),"screenings")
