"""Measure ACE-Step on an isolated, automatically terminated, signed Studio allocation."""
import argparse
import hashlib
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_music as music
from scripts.phase24_2.first_light import CLIENT, SCOPES, interrupted, run
from tools.live_qualification import remote_script, ssh_base

PROBE = r'''
import subprocess, base64, tempfile, os
import wave
assert meta()["fps"] == 24
with tempfile.TemporaryDirectory(dir="/workspace",prefix="score-") as work:
    root = Path(work)
    code = root / "creator_music.py"
    code.write_text(implementation)
    sys.path.insert(0,work)
    import creator_music
    weights = Path("/workspace/qualification-ace.safetensors")
    target = root / "music.wav"
    values = creator_music.settings(dict(prompt="Peaceful cinematic tropical dawn, warm sustained strings, sparse soft piano, slow gentle instrumental development, ocean sunrise",seed=42573,seconds=30))
    start = time.monotonic()
    report = creator_music.render(values,target,weights)
    with wave.open(str(target),"rb") as audio:
        assert audio.getnchannels()==2 and audio.getnframes()==1440000 and audio.getframerate()==48000
    ids = subprocess.check_output(["nvidia-smi","--query-gpu=uuid","--format=csv,noheader"],text=True).splitlines()
    data=target.read_bytes()
    emit(dict(visible_gpu_ids=ids,metrics=report,elapsed=round(time.monotonic()-start,3),settings=values,
         peak_bytes=int(Path("/sys/fs/cgroup/memory.peak").read_text()),artifacts={"music.wav":[checksum(data),base64.b64encode(data).decode()]}))
'''


def staged_checkpoint(checkpoint):
    with checkpoint.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != music.SHA256:
            raise ValueError("Check the exact AIO checkpoint.")

    def evaluate(key, deployment, script, known, *, timeout):
        start = time.monotonic()
        ssh = deployment["ssh"]
        destination = ssh_base(key, ssh["user"], ssh["host"], int(ssh["port"]), known)
        with checkpoint.open("rb") as stream:
            subprocess.run(destination + ["umask 077; set -C; cat > /workspace/qualification-ace.safetensors"],
                           stdin=stream, timeout=360, check=True)
        sent = time.monotonic()-start
        result = remote_script(key, deployment, script, known, timeout=timeout-sent)
        result["transfer_seconds"] = round(sent, 3)
        return result

    return evaluate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    script = CLIENT + "\nimport sys\nimplementation=" + repr((ROOT / "coresome/creator_music.py").read_text()) + "\n" + PROBE
    compile(script, "<soundtrack>", "exec")
    run(SCOPES["ti2v-4090"], script, "music", 980, args.output, campaign="phase25", workload_runner=staged_checkpoint(args.checkpoint))


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
