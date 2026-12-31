"""Private guided ink insertion on a front-facing glass bottle. Hold on occlusion or lost tracking."""
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from coresome import creator_media as media
from scripts.phase298.production import digest
from scripts.phase299.master import SIZE, verified


def mark():
    """Author a scale-independent dark copper transfer. Keep fractional coverage through placement."""
    scale = 4
    image = Image.new("L", (360*scale, 220*scale))
    draw = ImageDraw.Draw(image)
    def line(word, face, size, gap, y):
        font = ImageFont.truetype(face, size*scale)
        width = [font.getlength(c) for c in word]
        x = (image.width-sum(width)-(len(word)-1)*gap*scale)/2
        for c, w in zip(word, width):
            draw.text((x, y*scale), c, anchor="lm", fill=255, font=font)
            x += w+gap*scale
    line("VERRE", "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf", 65, 8, 109)
    line("EAU DE PARFUM", "DejaVuSans.ttf", 15, 5, 166)
    draw.polygon([(174*scale,43*scale),(180*scale,29*scale),(186*scale,43*scale),
                  (180*scale,57*scale)], fill=255)
    return cv2.GaussianBlur(np.asarray(image),(13,13),2.1)


def locate(rgb, point):
    """Measure the silhouette in the liquid. Use many rows so reflections cannot move the ink."""
    x,y = np.rint(point).astype(int)
    if not (0 <= x < rgb.shape[1] and 0 <= y < rgb.shape[0]):
        raise ValueError("Selection left the picture")
    h,s,v = cv2.split(cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV))
    selected = (h > 4) & (h < 30) & (s > 180) & (v > 140)
    mask = cv2.morphologyEx(selected.astype("uint8"), cv2.MORPH_CLOSE, np.ones((7,7), np.uint8))
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    k = labels[y,x]
    if not k or not 120000 < stats[k,4] < 260000:
        raise ValueError("Uncertain liquid region")
    inside = labels == k
    rows = np.flatnonzero(inside.sum(axis=1)>270)
    # A thin copper reflection on the shoulder can join the same colour
    # component. Only the continuous body supports a printed mark.
    rows = max(np.split(rows, np.flatnonzero(np.diff(rows)>12)+1), key=len)
    if len(rows) < 350:
        raise ValueError("Occlusion or interrupted selection")
    band = inside[rows[0]+130:rows[0]+330]
    low = np.argmax(band,axis=1)
    high = rgb.shape[1]-1-np.argmax(band[:,::-1],axis=1)
    width = np.median(high-low)
    cx = np.median((low+high)*.5)
    if not 385 <= width <= 475 or np.percentile(abs((low+high)*.5-cx),95)>6:
        raise ValueError("Review bottle angle or occlusion")
    return np.array([cx, rows[0]+width*.576, width],np.float64)


def smooth(raw):
    a = np.array(raw,dtype=np.float64)
    if not (a.ndim == 2 and a.shape[0]>=9 and a.shape[1]==3 and np.isfinite(a).all()):
        raise ValueError("Incomplete trajectory")
    if np.max(np.linalg.norm(np.diff(a,axis=0),axis=1))>14:
        raise ValueError("Unverified jump")
    # Leave sustained velocity untouched. Smooth only the subpixel landmark noise.
    pad = np.concatenate((2*a[0]-a[1:5][::-1], a, 2*a[-1]-a[-5:-1][::-1]))
    centers = cv2.GaussianBlur(pad[:,None,:],(1,9),1.6)[4:-4,0,:]
    if np.max(abs(a-centers))>5:
        raise ValueError("Inspect selection changes")
    return centers


def print_ink(rgb, artwork, anchor):
    x,y,width = anchor
    scale = width/430/4
    a,b = int(x)-220,int(y)-150
    if a<0 or b<0 or a+440>rgb.shape[1] or b+300>rgb.shape[0]:
        raise ValueError("Incomplete printable area")
    transform = np.array([[scale,0,x-a-scale*artwork.shape[1]/2],
                          [0,scale,y-b-scale*artwork.shape[0]/2]])
    mask = cv2.warpAffine(artwork,transform,(440,300),flags=cv2.INTER_LINEAR)
    out = rgb.copy()
    patch = out[b:b+300,a:a+440]
    opacity = mask[...,None].astype(np.float32)/255
    # Subtractive transfer with a small reflected component from the glass.
    # Preserve the source highlight movement through the pigment.
    pigment = np.array([29,15,12]) + patch*np.array([.055,.065,.09])
    patch[:] = np.rint(patch + opacity*(pigment-patch)).clip(0,255).astype(np.uint8)
    changed = np.any(out!=rgb,axis=2)
    if not (2000 < changed.sum() < 13000) or changed.sum()!=changed[b:b+300,a:a+440][mask>0].sum():
        raise ValueError("Review print boundary")
    return out, int(changed.sum())


def render(root, rig, dest):
    cv2.setNumThreads(1)
    source, shot, (first, last) = verified(root,rig+"-first/glass")
    def read():
        with av.open(str(source)) as movie:
            movie.streams.video[0].codec_context.thread_count=2
            for i,f in enumerate(movie.decode(video=0)):
                if first<=i<last:
                    yield f.to_ndarray(format="rgb24")[4:-4]
    point=(1040,825)
    raw=[]
    for frame in read():
        loc=locate(frame,point)
        raw.append(loc)
        point=loc[:2]+[80,0]
    anchors=smooth(raw)
    art=mark()
    changes=[]
    def pictures():
        for frame,anchor in zip(read(),anchors,strict=True):
            rgb,n=print_ink(frame,art,anchor)
            changes.append(n)
            yield av.VideoFrame.from_ndarray(rgb,format="rgb24").reformat(format="yuv420p")
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() or dest.with_suffix(".json").exists():
        raise ValueError("Choose a fresh output")
    result=media.encode_mp4([],dest,SIZE,24,lambda:None,
        edit=dict(crf=14,max_mbps=35,provenance="Coresome | guided label transfer | private"),
        composition=(last-first,pictures()))
    with av.open(str(dest)) as output:
        for i,pic in enumerate(output.decode(video=0)):
            if pic.pts*pic.time_base*24!=i or (pic.width,pic.height)!=SIZE:
                raise ValueError("Inspect delivery clock")
        if i+1!=len(anchors) or len(anchors)!=last-first:
            raise ValueError("Incomplete shot")
    result.update(source=shot["sha256"],sha256=digest(dest),selection=[1040,825],
        anchors=anchors.round(3).tolist(),raw=np.round(raw,3).tolist(),
        method="Authored transfer. Colour segmentation, adaptive width and subpixel placement.",
        changed_pixels=changes,changed_outside_ink_before_encode=0)
    dest.with_suffix(".json").write_text(json.dumps(result,indent=2)+"\n")
    print(dest.name,len(anchors),anchors[[0,-1]].round(2).tolist(),min(changes),max(changes))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("rig",choices=["rig2","rig4"])
    p.add_argument("output",type=Path)
    a=p.parse_args()
    render(a.root,a.rig,a.output)
