"""Withheld Coresome image crops. Compare identical inputs against known original pixels."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np
from PIL import Image, ImageFilter
import torch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from coresome import creator_resolve, image_studio


def measure(truth, result):
    def rgb(x):
        return np.asarray(x.convert("RGB"),np.float32)
    a,b=rgb(truth),rgb(result)
    mae=float(np.abs(a-b).mean())
    err=float(np.square(a-b).mean())
    gradients=[float(np.abs(np.diff(a,axis=j)-np.diff(b,axis=j)).mean()) for j in (0,1)]
    return dict(mae=round(mae,4),psnr=round(float(10*np.log10(255**2/max(err,1e-8))),4),
                gradient_mae=round(sum(gradients)/2,4))


def evaluate(root,out):
    torch.set_num_threads(2)
    rows=[]
    for name in ("portrait","fashion","automotive","beach","architecture","wildlife","typography",
                 "packaging","alps","night","perfume"):
        file=root/"Qualification/Corpus"/(name+".png")
        with Image.open(file) as im:
            im.load()
            truth=im.crop((256,256,768,768)).convert("RGB")
        for scale in (2,4):
            src=truth.resize((512//scale,)*2,Image.Resampling.LANCZOS)
            sheet=Image.new("RGB",(256*4,256))
            row=dict(name=name,scale=scale,source_sha256=hashlib.sha256(file.read_bytes()).hexdigest())
            results={"truth":truth,"lanczos":src.resize(truth.size,Image.Resampling.LANCZOS),
                     "detail":image_studio.tiled_enhance(src,512,strength=45,device="cpu")[0],
                     "resolve":creator_resolve.resolve(src,512,"preserve",90,device="cpu")[0]}
            for i,(label,result) in enumerate(results.items()):
                if label!="truth":
                    row[label]=measure(truth,result)
                sheet.paste(result.crop((128,128,384,384)),(i*256,0))
            sheet.save(out/f"{name}-{scale}.png")
            rows.append(row)
    for scale in (2,4):
        for metric in ("mae","psnr","gradient_mae"):
            print(scale,metric,{method:round(float(np.mean([r[method][metric] for r in rows if r["scale"]==scale])),4)
                               for method in ("lanczos","detail","resolve")})
    (out/"scores.json").write_text(json.dumps(rows,indent=2)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    args.out.mkdir(mode=0o700)
    evaluate(args.root,args.out)
