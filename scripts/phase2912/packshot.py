"""Generate three physical camera paths around one 3D product with separate editable lettering."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont


def branding(word):
    im = Image.new("L", (1024,1024))
    draw = ImageDraw.Draw(im)
    serif = "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"
    draw.text((512,464),word,font=ImageFont.truetype(serif,130),fill=255,anchor="mm")
    draw.line((468,568,556,568),fill=255,width=3)
    draw.text((512,645),"E A U   D E   P A R F U M",font=ImageFont.truetype("DejaVuSans.ttf",29),fill=255,anchor="mm")
    return im


def render(folder, shot, ffmpeg):
    folder.mkdir(exist_ok=True)
    label = branding("N É R I")
    with tempfile.TemporaryDirectory() as work:
        binary = Path(work)/"product"
        subprocess.run(["g++", "-Wall", "-fopenmp", "-O3", "-march=native", str(Path(__file__).with_name("glass.cpp")),
                        "-o", str(binary)], check=True)
        with subprocess.Popen([str(binary),"1920","0","120","3",str(shot)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              env=dict(os.environ, OMP_NUM_THREADS="6")) as proc:
            proc.stdin.write(label.tobytes())
            proc.stdin.close()
            subprocess.run([str(ffmpeg), "-n","-v","error","-f","rawvideo","-pixel_format","rgb24","-video_size",
                            "1920x1080","-framerate","24","-i","pipe:0","-c:v","libx264","-threads","2","-preset",
                            "fast","-crf","13","-pix_fmt","yuv420p","-movflags","+faststart",str(folder/f"angle{shot}.mp4")],
                           stdin=proc.stdout,check=True)
            assert proc.wait() == 0
    if shot == 0:
        label.save(folder/"lettering.png")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("shot",type=int,choices=(0,1,2))
    p.add_argument("--ffmpeg",type=Path,required=True)
    render(**vars(p.parse_args()))
