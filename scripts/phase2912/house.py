"""One fixed-set path for each angle in the architectural model film. CPU-only."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
from scripts.phase2912.quality import digest
import json


def render(root,ffmpeg):
    folder = root/"Maquette"
    folder.mkdir()
    with tempfile.TemporaryDirectory() as work:
        binary = Path(work)/"house"
        source = Path(__file__).with_suffix(".cpp")
        subprocess.run(["g++","-ffast-math","-O3","-march=native","-Wall","-fopenmp",str(source),"-o",str(binary)],check=True)
        proof = dict(source=digest(source),frames=120,rate=24,model="Original scale study",angles={})
        for i in range(7):
            dest = folder/f"view{i}.mp4"
            with subprocess.Popen([str(binary),"1920",str(i),"0","120","4"],stdout=subprocess.PIPE,
                                  env=dict(os.environ,OMP_NUM_THREADS="10")) as proc:
                subprocess.run([str(ffmpeg),"-n","-v","error","-f","rawvideo","-pixel_format","rgb24","-video_size",
                    "1920x1080","-framerate","24","-i","pipe:0","-c:v","libx264","-threads","2","-preset","fast",
                    "-crf","14","-pix_fmt","yuv420p","-movflags","+faststart",str(dest)],stdin=proc.stdout,check=True)
                assert proc.wait()==0
            proof["angles"][dest.name] = digest(dest)
            print(dest.name,flush=True)
        (folder/"geometry.json").write_text(json.dumps(proof,indent=2)+"\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("ffmpeg",type=Path)
    render(**vars(p.parse_args()))
