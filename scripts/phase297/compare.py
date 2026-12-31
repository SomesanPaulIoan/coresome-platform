"""Synchronize actual source, edit and optional mask in an annotated review master."""
from pathlib import Path
import av
from PIL import Image,ImageDraw,ImageFont


def render(pairs,path):
    with av.open(str(path),"w",options={"movflags":"+faststart"}) as out:
        track=out.add_stream("libx264",rate=24)
        track.width,track.height,track.pix_fmt=1664,566,"yuv420p"
        track.options={"crf":"15","preset":"fast","threads":"3"}
        n=0
        for original,result,title,tag in pairs:
            with av.open(str(original)) as a,av.open(str(result)) as b:
                one,two=a.streams.video[0],b.streams.video[0]
                assert (one.frames,one.average_rate,one.width,one.height)==(two.frames,two.average_rate,two.width,two.height)
                assert one.average_rate==24
                bg=Image.new("RGB",(1664,566),"#0d1218")
                d=ImageDraw.Draw(bg)
                for x,text,color,size in [(24,"SOURCE","#a4b7c9",18),(856,title,"#eef3fa",23),(1316,tag,"#9ebaf5",17)]:
                    d.text((x,40),text,font=ImageFont.truetype("DejaVuSans.ttf",size),fill=color,anchor="lm")
                for f,g in zip(a.decode(video=0),b.decode(video=0),strict=True):
                    assert f.pts*f.time_base==g.pts*g.time_base
                    for x,frame in [(0,f),(832,g)]:
                        pic=frame.to_image()
                        if pic.size!=(832,480):
                            pic.thumbnail((832,480))
                        bg.paste(pic,(x+(832-pic.width)//2,86+(480-pic.height)//2))
                    frame=av.VideoFrame.from_image(bg)
                    frame.pts=n
                    out.mux(track.encode(frame))
                    n+=1
        out.mux(track.encode())
    return n


def reel(root):
    pairs=[]
    for group,edits in [
        ("rig4-bernini",[("nightfall","Day into night"),("garden","Garden background"),("emerald","Emerald perfume"),("empty","Remove both sailboats")]),
        ("rig4-objects2",[("air","Add a yellow seaplane"),("balloon","Add a red balloon"),("palm","Replace the tree"),("roses","Bottle to porcelain vase"),("cap","Crystal stopper")])]:
        for shot,label in edits:
            pairs.append((root/group/(shot+"-input.mp4"),root/group/(shot+".mp4"),label,"Bernini-R   /   544 × 320"))
    pairs.append((root/"originals/caribbean.mp4",root/"rig4-vace/remove.mp4","Remove one tracked boat","Wan VACE   /   832 × 480"))
    return render(pairs,root/"editing.mp4")


if __name__=="__main__":
    import sys
    print(reel(Path(sys.argv[1])))
