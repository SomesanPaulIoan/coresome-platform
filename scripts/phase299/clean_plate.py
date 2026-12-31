"""Private, guided moving matte and water clean plate. Never apply after target loss."""
import json
from pathlib import Path
import sys
import av
import cv2
import numpy as np
from coresome import creator_media as media
from scripts.phase298.production import digest
from scripts.phase299.master import SIZE,verified
from scripts.phase299.persistence import observations,track


# One hand-shaped selection relative to the centre of the first hull.
# The separate polygons exclude water on either side of the mast.
SHAPES=(
    [(-54,-40),(-29,-32),(31,-5),(48,20),(29,54),(-31,53),(-54,23)],
    [(-51,-26),(1,-119),(12,-120),(34,4)],
    [(18,1),(82,24),(90,49),(25,32)],
)


def matte(shape,center):
    h,w=shape
    layer=np.zeros((h,w),np.uint8)
    for outline in SHAPES:
        poly=np.rint((np.asarray(outline)+center)*8).astype(np.int32)
        cv2.fillPoly(layer,[poly],255,shift=3)
    dilated=cv2.dilate(layer,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(23,23)))
    return cv2.GaussianBlur(dilated,(23,23),4)


def fill(rgb,trace,index):
    # The window follows the tracked centroid. Fit a smooth field from
    # uncontaminated ring samples, then add nearby ripple texture from
    # a fixed source displacement. Preserve the existing wave clock.
    x,y=trace[index]
    left,top=round(x)-128,round(y)-160
    if left<0 or top<0 or left+486>rgb.shape[1] or top+256>rgb.shape[0]:
        raise ValueError("Check clean-plate coverage")
    roi=rgb[top:top+256,left:left+256]
    alpha=matte(roi.shape[:2],(x-left,y-top))
    donor=rgb[top:top+256,left+230:left+486]
    # The adjacent patch must be open water. A bright obstruction or
    # another yacht makes high-frequency copying unsafe.
    if (cv2.cvtColor(donor,cv2.COLOR_RGB2GRAY)[alpha>0]>170).sum()>16:
        raise ValueError("Review clean-plate source")
    mask=(alpha>0).astype(np.uint8)
    # Harmonic interpolation from the changing boundary. Solve on a
    # pyramid, pinning every known sample after each relaxation step.
    coarse=None
    for scale in (16,8,4,2,1):
        dim=256//scale
        known=(1-mask).astype(np.float32)
        norm=cv2.resize(known,(dim,dim),interpolation=cv2.INTER_AREA)
        data=cv2.resize(roi*known[...,None],(dim,dim),interpolation=cv2.INTER_AREA)
        data/=np.maximum(norm[...,None],1e-6)
        if coarse is None:
            coarse=cv2.inpaint(np.uint8(data),(norm<.05).astype(np.uint8),2,cv2.INPAINT_NS).astype(np.float32)
        else:
            coarse=cv2.resize(coarse,(dim,dim),interpolation=cv2.INTER_LINEAR)
        holes=norm<.05
        coarse[~holes]=data[~holes]
        for _ in range(32 if scale>=8 else 8):
            values=cv2.blur(coarse,(3,3))
            coarse[holes]=values[holes]
    texture=donor.astype(np.float32)-cv2.GaussianBlur(donor.astype(np.float32),(19,19),3)
    restore=np.clip(coarse+texture,0,255)
    output=rgb.copy()
    result=np.rint(roi+(restore-roi)*(alpha[...,None]/255.)).astype(np.uint8)
    output[top:top+256,left:left+256]=result
    full=np.zeros(rgb.shape[:2],np.uint8)
    full[top:top+256,left:left+256]=alpha
    if not np.array_equal(output[full==0],rgb[full==0]):
        raise ValueError("Unselected colour changed")
    return output,full


def positions(records,seed,count):
    matches=track(records,(seed[0]/2,seed[1]/2))
    if len(matches)<count or count<12:
        raise ValueError("Stop before target loss")
    xy=np.array([[x*2,y*2] for x,y,*_ in matches[:count]],np.float32)
    return cv2.GaussianBlur(xy[:,None,:],(1,9),1.25,borderType=cv2.BORDER_REPLICATE)[:,0,:]


def render(root,dest):
    cv2.setNumThreads(1)
    src,shot,_=verified(root,"rig2-long/headland")
    seed=(1347,869)
    length=72
    trace=positions(observations(src),seed,length)
    dest.mkdir(mode=0o700,parents=True,exist_ok=False)
    report=dict(source=shot["sha256"],selection=seed,range=[0,length],positions=trace.round(2).tolist(),
        method="Authored hull, mast and mooring outlines. Tracked centre, harmonic fill and adjacent water texture.",
        changed_outside_feather_before_encoding=0,pixels=[])
    masks=[]
    def pictures(apply):
        with av.open(str(src)) as video:
            video.streams.video[0].codec_context.thread_count=2
            for i,f in enumerate(video.decode(video=0)):
                if i>=length:
                    break
                rgb=f.to_ndarray(format="rgb24")[4:-4]
                if apply:
                    rgb,mask=fill(rgb,trace,i)
                    ok,png=cv2.imencode(".png",mask)
                    assert ok
                    masks.append(png)
                    report["pixels"].append(int((mask>0).sum()))
                yield av.VideoFrame.from_ndarray(np.ascontiguousarray(rgb),format="rgb24").reformat(format="yuv420p")
    def mattes():
        for data in masks:
            y=cv2.imdecode(data,cv2.IMREAD_GRAYSCALE)
            yield av.VideoFrame.from_ndarray(y,format="gray").reformat(format="yuv420p")
    for title,seq in (("original",pictures(False)),("clean",pictures(True)),("matte",mattes())):
        destfile=dest/(title+".mp4")
        report[title]=media.encode_mp4([],destfile,SIZE,24,lambda:None,
            edit=dict(crf=14,max_mbps=35,provenance="Coresome | guided water plate | "+title),
            composition=(length,seq))
        report[title]["sha256"]=digest(destfile)
        print(title,length,flush=True)
    (dest/"selection.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    render(Path(sys.argv[1]),Path(sys.argv[2]))
