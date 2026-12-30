"""Write native-pixel comparisons, including both generations and independent crop verification."""
import argparse
import hashlib
from pathlib import Path
import json

from PIL import Image,ImageDraw,ImageChops


def crops(root, trial, out):
    out.mkdir(mode=0o700)
    ratings=[]
    records={r["label"]:r for r in json.loads((trial/"report.json").read_bytes())["runs"]}
    for name,i in [("alpine",2),("portrait",11),("caribbean",12),("villa",13)]:
        def center(image,n):
            x,y=image.width//2,image.height//2
            return image.crop((x-n//2,y-n//2,x+n//2,y+n//2))
        def read(suffix,n):
            with Image.open(root/"Detail"/(name+"-"+suffix+".png")) as image:
                return center(image,n).convert("RGB")
        src=read("2048",272)
        label=f"resolve-{i:02d}-8192"
        file=trial/(label+".png")
        assert hashlib.sha256(file.read_bytes()).hexdigest()==records[label]["sha256"]
        result=Image.open(file).convert("RGB")
        baseline=center(src.resize((1088,1088),Image.Resampling.LANCZOS),1024)
        prev=read("8k",1024)
        four=read("4k",512)
        native=center(src,256)
        row=[]
        for title,im in [("Native",native),("Lanczos",baseline),("Detail 4K",four),("Detail 8K",prev),("Resolve 8K",result)]:
            im.save(out/(name+"-"+title.replace(" ","-")+".png"))
            row.append((title,im.resize((1024,1024),Image.Resampling.NEAREST)))
        chart=Image.new("RGB",(5*240,3*240+28),"#181920")
        for j,(title,im) in enumerate(row):
            ImageDraw.Draw(chart).text((j*240+6,5),title,fill="white")
            for line,zoom in enumerate((1,2,4)):
                box=center(im,240//zoom).resize((240,240),Image.Resampling.NEAREST)
                chart.paste(box,(j*240,28+line*240))
        chart.save(out/(name+".png"))
        ratings.append(dict(name=name,trial_sha256=records[label]["full_sha256"],input_sha256=records[label]["source_sha256"]))
    (out/"crops.json").write_text(json.dumps(ratings,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("root","trial","out"):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    crops(a.root,a.trial,a.out)
