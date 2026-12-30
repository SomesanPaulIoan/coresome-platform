"""Private, bounded benchmark inside the signed customer-equivalent runtime."""
import base64
import hashlib
import io
import os
import time

from PIL import Image, ImageStat


def run(app, studio, q, archive, measure, board, deadline):
    import creator_resolve as sr
    import creator_subject as seg
    import torch

    q.unload({})
    root=app.MODEL_CACHE_ROOT / seg.CACHE
    path=root / seg.FILE
    assert path.is_file() and os.statvfs(path).f_flag & os.ST_RDONLY and path.resolve()==path
    def read(name):
        return Image.open(io.BytesIO(base64.b64decode(archive[name]))).convert("RGBA")
    def segment(check,row):
        nonlocal weights
        check()
        if weights is None:
            weights=seg.load(path,"cuda")
        matte=seg.subject(source,weights,lambda _:check())
        row["coverage"]=round(ImageStat.Stat(matte).mean[0]/255,5)
        assert .001<row["coverage"]<.99
        output=source.copy()
        output.putalpha(matte)
        return output
    weights=None
    for name in ("perfume","portrait","wildlife","automotive"):
        source=read(name)
        measure("subject-"+name,"segment",segment,model=seg.CACHE,source_size=source.size,
                source_sha256=hashlib.sha256(studio.png(source)).hexdigest())
    del weights
    torch.cuda.empty_cache()
    square=read("alpine")
    wide=square.crop((64,484,1984,1564))
    vertical=wide.transpose(Image.Transpose.ROTATE_90)
    cases=[("preserve",2048,read("perfume")),("preserve",4096,square),
           ("preserve",8192,square),("preserve",8192,square),
           ("preserve",7680,wide),("preserve",7680,vertical),
           ("portrait",8192,read("head")),("product",8192,read("perfume")),
           ("landscape",8192,read("water")),("restore",8192,read("photo")),
           ("detail",8192,read("building")),("preserve",8192,read("head")),
           ("preserve",8192,read("water")),("preserve",8192,read("building")),
           ("preserve",8192,read("perfume")),("preserve",8192,read("photo"))]
    four,_=sr.resolve(square,4096,"preserve",90)
    cases.extend([("preserve",8192,four),("landscape",7680,four.crop((128,968,3968,3128))),
                  ("preserve",5632,four.crop((0,0,3912,3224)))])
    for i,(profile,edge,source) in enumerate(cases):
        if time.monotonic()>deadline-42:
            break
        def enhance(check,row):
            result,stats=sr.resolve(source,edge,profile,90,check=check)
            row.update(stats)
            assert result.size==tuple(round(n*edge/max(source.size)) for n in source.size)
            return result
        label=f"resolve-{i:02d}-{edge}"
        result=measure(label,"resolve",enhance,profile=profile,source_size=source.size,
                       source_sha256=hashlib.sha256(studio.png(source)).hexdigest(),strength=90,edge=edge)
        if result is None:
            break
        del result
