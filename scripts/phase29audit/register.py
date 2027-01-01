"""One row per raw take, including conditioning windows, error receipts and shared guidance roles."""
import argparse
import csv
from pathlib import Path
from scripts.phase29audit.cases import read
from scripts.phase29audit.audit import negative
from scripts.phase29audit.meter import summarize


def describe(path):
    d=read(path)
    m=summarize(path)
    mode=d["mode"]
    shared=mode in ("longcat","expert","aperture","horizon","retake")
    if mode in ("longcat","horizon","retake"):
        model="LongCat-Video 13.6B BF16 + FP32"
        text="UMT5 BF16"
    elif mode in ("optics","framing","pickup"):
        model="Wan2.2-Fun-5B-Control-Camera BF16"
        text="UMT5 FP16"
    elif shared:
        model="Wan2.2 I2V A14B FP16"
        text="UMT5 FP16"
    else:
        model="Wan2.2 TI2V 5B FP16"
        text="UMT5 scaled FP8"
    jobs=d.get("requests") or ([d["request"]] if "request" in d else [j for b in d.get("batches",[]) for j in b["shots"]])
    for index,s in enumerate(jobs or [{}]):
        out=s.get("output")
        joined="branch" in s
        sample=s.get("sample_s",d.get("sample_s"))
        if mode in ("longcat","horizon","retake") and index<len(d.get("segments",[])):
            sample=sum(d["segments"][index]["step_s"])
        grid=s.get("target",[])
        recipe=s.get("sampling",[None]*3)
        seen=out in d.get("artifacts",{})
        camera=s.get("worker")=="optical.py"
        inherited=mode=="retake" and index<2 and out in d["input_sha256"]
        group="single scene" if mode in ("horizon","retake") else "paired CFG" if joined else ("lane "+str(s.get("lane")) if mode=="memory" else out)
        yield dict(rental=path.parent.name,mode=mode,board=d["models"][0] if d.get("models") else None,
            reserved=d["count"],devices_for_output=(d["count"] if shared else 2 if joined else 1) if seen else None,
            sample_group=group,role=s.get("branch"),file=out,sha256=d["input_sha256"][out] if inherited else d.get("artifacts",{}).get(out),
            outcome="protected parent" if inherited else "returned" if seen else "missing",error=s.get("error",d.get("fault")),
            model="Wan2.2-Fun-5B-Control-Camera BF16" if camera else model+(" cast to BF16" if s.get("bf16") else ""),
            encoder="UMT5 FP16" if s.get("full_text") else text,
            grid=" x ".join(map(str,grid)),fps=s.get("fps",s.get("native_fps")),conditioning=s.get("source"),
            condition_sha=d["input_sha256"].get(s.get("source"),d.get("artifacts",{}).get(s.get("source"))),
            reference_prefix=s.get("fixed_prefix",s.get("pose_control",{}).get("fixed_prefix")),
            anchor=s.get("anchor"),anchor_sha=d["input_sha256"].get(s.get("anchor")),
            overlap=s.get("overlap"),camera=s.get("camera"),
            refinement=s.get("refine"),refinement_sha=d["input_sha256"].get(s.get("refine"),d.get("artifacts",{}).get(s.get("refine"))),
            refinement_method=(s.get("enhancement") or {}).get("method"),
            denoise=s.get("denoise"),seed=s.get("seed"),steps=s.get("steps"),
            solver=s.get("sampler",recipe[0]),schedule=s.get("scheduler",recipe[1]),
            guidance=s.get("guidance",recipe[2]),shift=s.get("shift_used",s.get("shift")),
            sample_seconds=sample,worker_seconds=s.get("seconds"),
            rental_seconds_once=m["ready_s"] if not index else None,
            internal_USD_once=m["equivalent_usd"] if not index else None,
            prompt=s.get("prompt"),negative=s.get("negative_prompt",negative(s.get("worker"))) if s else None)


def write(root,output):
    rows=[row for path in sorted(root.glob("rig*/trial.json")) for row in describe(path)]
    with output.open("w",encoding="utf-8",newline="") as file:
        writer=csv.DictWriter(file,fieldnames=rows[0].keys(),lineterminator="\n")
        writer.writeheader()
        for row in rows:
            if any(isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) for v in row.values()):
                raise ValueError("Unexpected spreadsheet control character")
            writer.writerow(row)
    print("Raw entries",len(rows),"internal equivalent",sum(r["internal_USD_once"] or 0 for r in rows))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    write(a.root,a.output)
