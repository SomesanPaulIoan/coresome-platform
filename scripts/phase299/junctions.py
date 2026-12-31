"""Re-evaluate every junction, including the first untouched interval after the repair."""
import json
from pathlib import Path
import sys
from scripts.phase299.bridge import assessment,digest


def compare(root):
    results={}
    for tag in ("4090","5080"):
        for stem in ("pace","slow","amber"):
            key=stem+"-"+tag
            before=digest(root/"HD"/(key+".mp4"))
            results[key]={}
            for method in ("bridges","cadence","supported"):
                file=root/method/(key+".mp4")
                row=json.loads(file.with_suffix(".json").read_bytes())
                if (before!=row["input_sha256"] or digest(file)!=row["sha256"] or row["frames"]!=240
                     or row["fps"]!=24 or row["native"] or len(row["after"])!=1):
                    raise ValueError(f"Check file {key} {method}")
                outcome=assessment(row["before"]["120"],row["after"]["120"])
                if 120 not in row["interpolated_pictures"]:
                    outcome["passed"]=False
                results[key][method]=dict(outcome,output=row["sha256"],source=before,
                    replaced=row["interpolated_pictures"],source_positions=row.get("source_positions",{}))
    return results


if __name__=="__main__":
    data=compare(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(data,indent=2)+"\n")
    for name,row in data.items():
        print(name,row["bridges"]["direct"],*(t["revised"] for t in row.values()),
              [t["passed"] for t in row.values()])
