"""Private Director experiment. No filename or remote-service input to the visual model."""
from math import isfinite, log


def choose(scores, similarities, distinct_penalty=1.1):
    """Beam search on image/text logits. Preserve sequences without repeating a still by default."""
    n=len(similarities)
    if not 1<=n<=32 or not 1<=len(scores)<=24:
        raise ValueError("Check reference or scene count")
    for row in list(scores)+list(similarities):
        if len(row)!=n or not all(isfinite(x) for x in row):
            raise ValueError("Invalid similarity table")
    paths=[(0.,())]
    for row in scores:
        new=[]
        for value,path in paths:
            for index,score in enumerate(row):
                # Similar shots should preserve their subject. Explicit scene changes may override it.
                keep=0. if not path else .9*similarities[path[-1]][index]
                repeat=distinct_penalty*((path[-1:]==(index,))+.4*log(1+path.count(index)))
                new.append((value+score+keep-repeat,path+(index,)))
        paths=sorted(new,key=lambda p:(-p[0],p[1]))[:64]
    return list(paths[0][1])


def storyboard(images,scenes,model_dir):
    """Rank actual pixels against the proposed shots using only pinned offline SigLIP weights."""
    import torch
    from transformers import SiglipModel, SiglipTokenizer
    import numpy as np
    from PIL import Image,ImageOps
    if not 1<=len(images)<=32 or not 1<=len(scenes)<=24:
        raise ValueError("Unbounded storyboard")
    model=SiglipModel.from_pretrained(model_dir,local_files_only=True,use_safetensors=True,
                                      attn_implementation="eager").eval()
    tokens=SiglipTokenizer.from_pretrained(model_dir,local_files_only=True)
    pixels=[]
    for im in images:
        square=ImageOps.exif_transpose(im).convert("RGB").resize((224,224),Image.Resampling.BICUBIC)
        pixels.append(torch.from_numpy(np.array(square)).permute(2,0,1).float()/127.5-1.)
    queries=[(s["title"]+". "+s["visual_prompt"])[:600].lower() for s in scenes]
    inputs=tokens(queries,padding="max_length",max_length=64,truncation=True,return_tensors="pt")
    with torch.inference_mode():
        output=model(input_ids=inputs["input_ids"],pixel_values=torch.stack(pixels))
        vectors=torch.nn.functional.normalize(output.image_embeds,dim=-1)
        similarities=(vectors@vectors.T).tolist()
        scores=output.logits_per_text.tolist()
    selected=choose(scores,similarities)
    return dict(selected=selected,logits=scores,similarities=similarities)
