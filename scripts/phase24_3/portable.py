"""Physical same-owner transfer exercise. No customer flags, production gateway keys or shared media store."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from gateway.server import project_receipt
from scripts.phase22_3.qualify_studio import CLIENT, PROBE, SCOPES, VOICE_SCRIPTS
from scripts.phase24_2.first_light import interrupted, run
from tools.live_qualification import remote_script

OWNER = "customer:phase2b2-qualification"
LIMIT = 32 * 1024**2
SOURCE = SCOPES["t2v-4090-4"]
DEST = SCOPES["i2v-5080-5"]
# Use real Studio HTTP routes for generation, voices, audio, captions and assembly.
PRODUCE = (CLIENT + PROBE[:PROBE.index('advanced = request(')] + '''
assert request("api/creator/projects/"+project["id"])["version"] == project["version"]
emit(dict(project_id=project["id"],version=project["version"],voices=voices,
          clip_sha=checksum(request(clips[0]["output"]["url"])),delivery_sha=checksum(media),
          subtitle_sha=[checksum(request(url)) for url in subtitles],frames=frames,audio_samples=samples,
          av_drift=drift,seed=clips[0]["settings"]["seed"],seconds=round(time.monotonic()-started,3)))
''')
# The transfer helper is staged only under the test allocation. No other workspace is opened.
PRELUDE = CLIENT + '''
import base64, os, sys, tempfile, subprocess
from contextlib import closing
ids = subprocess.check_output(["nvidia-smi","--query-gpu=uuid","--format=csv,noheader"],text=True,timeout=10).split()
assert len(ids)==COUNT
assert request("api/meta")["selected_model_id"] == MODEL
assert all(j["state"] in {"completed","failed","cancelled"} for j in request("api/creator/queue")["jobs"])
work = tempfile.TemporaryDirectory(dir="/workspace",prefix="qa-archive-")
for name, data in SOURCES.items():
    (Path(work.name)/name).write_text(data)
sys.path.insert(0,work.name)
from creator_queue import CreatorQueue
import creator_portability as transfer
base=Path("/workspace/ComfyUI")
q=CreatorQueue(base,None,None,model=MODEL,start=False)
'''
PREPARE = '''
with closing(q):
    result=transfer.export(q,PROJECT,prepare=True)
    assert result["bytes"] <= LIMIT and result["files"] >= 8
    emit(result)
'''
ARCHIVE = '''
with closing(q):
    first=transfer.export(q,BODY)
    assert first==transfer.export(q,BODY)
    assert q.project(BODY["id"])["version"]==BODY["version"]
    file=base/"output"/first["filename"]
    assert file.stat().st_size <= LIMIT
    raw=file.read_bytes()
    emit(dict(visible_gpu_ids=ids,artifacts={},archive=base64.b64encode(raw).decode(),archive_bytes=len(raw),
              archive_sha256=checksum(raw),same_owner_scope=True,export_idempotent=True,original_intact=True))
'''
IMPORT = '''
raw=base64.b64decode(ARCHIVE,validate=True)
assert len(raw)<=LIMIT and checksum(raw)==EXPECTED["archive_sha256"]
file=base/"input"/BODY["file"]
with closing(q):
    q._workspace_space(len(raw),include_queue=True)
    with file.open("xb") as target:
        target.write(raw[:len(raw)//2])
    def reject(body):
        try:
            transfer.restore(q,body)
        except ValueError:
            assert q.snapshot()["projects"]==[]
        else:
            raise RuntimeError("Unexpected archive acceptance.")
    reject(BODY)
    with file.open("ab") as target:
        target.write(raw[len(raw)//2:])
    reject({**BODY,"seal":OTHER})
    reject({**BODY,"file":"../"+file.name})
    with file.open("r+b") as target:
        target.seek(-1,2)
        target.write(bytes([raw[-1]^1]))
    reject(BODY)
    with file.open("r+b") as target:
        target.seek(-1,2)
        target.write(raw[-1:])
    review=transfer.restore(q,BODY,inspect=True)
    assert review["notices"] and not review.get("existing")
    result=transfer.restore(q,BODY)
    assert not result["existing"] and transfer.restore(q,BODY)==dict(id=result["id"],existing=True)
    restored=q.project(result["id"])
    scene,=restored["scenes"]
    clip=scene["job"]
    assert clip["imported"] and clip["origin"]["model"]==EXPECTED["renderer"]
    assert clip["original_settings"]["seed"]==EXPECTED["seed"] and scene["caption"] and scene["narration_text"]
    assert len(restored["export_options"]["audio"])==2 and restored["assembly"]["imported"]
    def digest(identifier,kind):
        with q.open_media(identifier,kind)[0] as content:
            return checksum(content.read())
    assert digest(clip["id"],"video")==EXPECTED["clip_sha"]
    assert digest(restored["assembly_id"],"video")==EXPECTED["delivery_sha"]
    assert [digest(restored["assembly_id"],kind) for kind in ("srt","vtt")]==EXPECTED["subtitle_sha"]
    for part in ("start-frame","last-frame"):
        with q.open_media(clip["id"],part)[0] as image:
            assert Image.open(image).size==(832,480)
    emit(dict(visible_gpu_ids=ids,artifacts={},archive_sha256=checksum(raw),duplicate_reused=True,
              exact_clip_export_captions=True,restored_seed_and_origin=True,restored_audio_tracks=2,
              truncated_then_resumed=True,wrong_receipt_rejected=True,checksum_failure_rejected=True,
              invalid_path_rejected=True,notices=review["notices"],retained_original_assembly=True))
'''


def script(program, **values):
    prefix = "".join(f"{key}={value!r}\n" for key,value in values.items())
    compile(prefix + program, "<qualification>", "exec")
    return prefix + program


def main(folder):
    if folder.exists():
        raise ValueError("Choose a fresh private output folder.")
    folder.mkdir(mode=0o700)
    # Ephemeral per-exercise domain. Neither this key nor the archives go into evidence.
    secret = os.urandom(32)
    content = {}
    modules = {p.name:p.read_text() for p in (ROOT / "coresome").glob("creator_*.py")}
    def execute(key, deployment, task, known_hosts, *, timeout):
        scope = SOURCE if task=="source" else DEST
        if not (deployment["owner"] == OWNER and deployment["status"]=="READY" and
                deployment["name"].startswith("qual-phase243-portable-"+task+"-") and
                deployment["host_id"]==scope.host and deployment["gpu_count"]==scope.count):
            raise RuntimeError("Not a dedicated, authenticated qualification deployment.")
        deadline=time.monotonic()+timeout
        def call(program, **data):
            remaining = deadline-time.monotonic()
            if remaining<=0:
                raise TimeoutError("Transfer deadline exceeded.")
            return remote_script(key,deployment,script(program,**data),known_hosts,timeout=remaining)
        params=dict(SOURCES=modules,COUNT=scope.count,MODEL=scope.renderer,LIMIT=LIMIT)
        if task=="source":
            result=call(PRODUCE,FPS=16,VOICES=VOICE_SCRIPTS,REFERENCE=False,EXTEND=False)
            project=dict(id=result.pop("project_id"),version=result.pop("version"))
            manifest=call(PRELUDE+PREPARE,PROJECT=project,**params)
            seal=project_receipt(secret,OWNER,manifest["digest"])
            output=call(PRELUDE+ARCHIVE,BODY=dict(**project,digest=manifest["digest"],seal=seal),**params)
            raw=base64.b64decode(output.pop("archive"),validate=True)
            if len(raw)>LIMIT or hashlib.sha256(raw).hexdigest()!=output["archive_sha256"]:
                raise RuntimeError("Transfer integrity failure.")
            content.update(data=raw,digest=manifest["digest"],expected=dict(**result,renderer=scope.renderer,
                           archive_sha256=output["archive_sha256"]))
            return dict(**output,**result,file_count=manifest["files"])
        digest=content["digest"]
        body=dict(digest=digest,seal=project_receipt(secret,OWNER,digest),confirm=True,file="transfer.csproject")
        return call(PRELUDE+IMPORT,BODY=body,OTHER=project_receipt(secret,"different-test-domain",digest),
                    ARCHIVE=base64.b64encode(content["data"]).decode(),EXPECTED=content["expected"],**params)
    for task,scope,seconds in [("source",SOURCE,720),("target",DEST,180)]:
        run(scope,task,"portable-"+task,seconds,folder/task,workload_runner=execute,campaign="phase243")


if __name__=="__main__":
    signal.signal(signal.SIGTERM,interrupted)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    main(parser.parse_args().folder)
