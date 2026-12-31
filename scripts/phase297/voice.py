"""Private English narration cues for the three engineering cuts."""
import argparse
import hashlib
from pathlib import Path
import wave
import json

LINES={
    "water":[(2.4,"The first thing you hear is water."),
        (11.8,"Out here, the day has room to stretch."),
        (21.5,"Stay until the lights come on.")],
    "honey":[(4.3,"Bitter orange."),(10.2,"A breath of jasmine."),(19.2,"And on your skin, the last warmth of the sun.")],
    "earth":[(2.3,"When I was little, my mother made a blue bowl."),
        (8.5,"Every morning, she set it in the light by the window."),
        (15.0,"I remember the ridge where her thumb slipped."),
        (21.4,"She could have smoothed it out."),
        (26.0,"She left it there."),
        (31.7,"Today I sat at her wheel for the first time in years."),
        (39.0,"The clay pulled to one side. I almost started over."),
        (47.4,"Then I felt that little ridge."),
        (54.0,"Tomorrow, I'll put it by the window.")],
}


def main():
    from piper import PiperVoice, SynthesisConfig
    parser=argparse.ArgumentParser()
    parser.add_argument("model",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    for path,sha in ((args.model,"abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2"),
                     (Path(str(args.model)+".json"),"7b5f0293c0bf5bda8e377be1696da84af798befeef31038e43beefc01fe858da")):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
            raise ValueError("Unreviewed voice or config")
    args.output.mkdir(exist_ok=True)
    speaker=PiperVoice.load(args.model,use_cuda=False)
    for film,lines in LINES.items():
        result=[]
        for i,(start,text) in enumerate(lines):
            name=film+str(i)+".wav"
            with wave.open(str(args.output/name),"wb") as writer:
                speaker.synthesize_wav(text,writer,syn_config=SynthesisConfig(length_scale=1.09,noise_scale=.47,noise_w_scale=.56))
            with wave.open(str(args.output/name)) as reader:
                duration=reader.getnframes()/reader.getframerate()
            assert not result or result[-1]["end"]<=start
            result.append(dict(file=name,start=start,end=round(start+duration,3),text=text))
        (args.output/(film+".json")).write_text(json.dumps(result,indent=2)+"\n")
        print(film,[(line["start"],line["end"]) for line in result])


if __name__=="__main__":
    main()
