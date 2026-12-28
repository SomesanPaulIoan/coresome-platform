"""Test the installed HTTP implementation with isolated scheduler workloads and ephemeral test receipts.

No customer credentials, real gateway signing keys, helper injection or public flags.
"""
import argparse
import base64
import hashlib
import os
from pathlib import Path
import signal
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase24_3.portable import (CLIENT, DEST, LIMIT, OWNER, PRODUCE, SOURCE, VOICE_SCRIPTS,
    interrupted, project_receipt, remote_script, run, script)

COMMON = CLIENT + r'''
import base64, subprocess
ids = subprocess.check_output(["nvidia-smi","--query-gpu=uuid","--format=csv,noheader"],text=True,timeout=10).split()
assert len(ids)==COUNT
assert request("api/meta")["selected_model_id"] == MODEL
assert meta()["project_portability"] is True
base=Path("/workspace/ComfyUI")
def transfer(action, data, receipt=None, *, reject=False):
    headers={"Content-Type":"application/json"}
    if receipt is not None:
        headers["X-Project-Receipt"]=receipt
    message=urllib.request.Request("http://127.0.0.1:8899/api/creator/portable/"+action,
                                   json.dumps(data).encode(),headers)
    try:
        with urllib.request.urlopen(message,timeout=75) as response:
            assert not reject
            return json.load(response)
    except urllib.error.HTTPError as error:
        if not reject or error.code not in (400,404,409):
            raise RuntimeError(f"Transfer {action} returned {error.code}") from None
        return error.code
'''
PREPARE = COMMON + '''
controls=meta()
choices={str(x["size"]):x["frames"] for x in controls["native_sizes"]}
assert choices["[832, 480]"] == [49,81,121] and choices["[1280, 720]"] == [49]
result=transfer("prepare",PROJECT)
assert result["bytes"]<=LIMIT and result["files"]>=8
emit(dict(**result,live_frame_choices=choices))
'''
EXPORT = COMMON + '''
transfer("export",BODY,reject=True)
saved=transfer("export",BODY,SEAL)
assert saved==transfer("export",BODY,SEAL)
assert request("api/creator/projects/"+BODY["id"])["version"]==BODY["version"]
assert saved["filename"]=="project-"+BODY["digest"]+".csproject"
file=base/"output"/saved["filename"]
assert file.stat().st_size==saved["bytes"]<=LIMIT
raw=file.read_bytes()
emit(dict(visible_gpu_ids=ids,artifacts={},archive=base64.b64encode(raw).decode(),archive_bytes=len(raw),
          archive_sha256=checksum(raw),missing_receipt_rejected=True,installed_routes=True,
          export_idempotent=True,original_intact=True))
'''
RESTORE = COMMON + '''
raw=base64.b64decode(ARCHIVE,validate=True)
assert len(raw)<=LIMIT and checksum(raw)==EXPECTED["archive_sha256"]
file=base/"input"/BODY["file"]
with file.open("xb") as target:
    target.write(raw[:len(raw)//2])
transfer("inspect",BODY,SEAL,reject=True)
with file.open("ab") as target:
    target.write(raw[len(raw)//2:])
transfer("inspect",BODY,OTHER,reject=True)
transfer("import",dict(**BODY,confirm=True),OTHER,reject=True)
assert not request("api/creator/queue")["projects"]
review=transfer("inspect",BODY,SEAL)
assert review["notices"] and not review.get("existing")
body=dict(**BODY,confirm=True)
result=transfer("import",body,SEAL)
assert not result["existing"] and transfer("import",body,SEAL)==dict(id=result["id"],existing=True)
restored=request("api/creator/projects/"+result["id"])
scene,=restored["scenes"]
clip=scene["job"]
assert clip["imported"] and clip["origin"]["model"]==EXPECTED["renderer"]
assert clip["original_settings"]["seed"]==EXPECTED["seed"] and scene["caption"] and scene["narration_text"]
assert len(restored["export_options"]["audio"])==2 and restored["assembly"]["imported"]
def read(identifier,kind):
    return request("api/creator/media/"+identifier+"/"+kind)
assert checksum(read(clip["id"],"video"))==EXPECTED["clip_sha"]
assert checksum(read(restored["assembly_id"],"video"))==EXPECTED["delivery_sha"]
assert [checksum(read(restored["assembly_id"],kind)) for kind in ("srt","vtt")]==EXPECTED["subtitle_sha"]
for part in ("start-frame","last-frame"):
    assert Image.open(io.BytesIO(read(clip["id"],part))).size==(832,480)
emit(dict(visible_gpu_ids=ids,artifacts={},archive_sha256=checksum(raw),duplicate_reused=True,
          installed_routes=True,wrong_receipt_rejected=True,truncation_rejected=True,
          clip_export_and_captions_match=True,frames_preserved=True,two_audio_tracks=True,
          seed_and_model_preserved=True,notices=review["notices"]))
'''


def main(folder):
    folder.mkdir(mode=0o700)
    secret = os.urandom(32)
    content = {}

    def execute(key, deployment, task, known_hosts, *, timeout):
        scope = SOURCE if task == "source" else DEST
        if not (deployment["owner"] == OWNER and deployment["status"] == "READY" and
                deployment["name"].startswith("qual-phase243-installed-"+task+"-") and
                deployment["host_id"] == scope.host and deployment["gpu_count"] == scope.count):
            raise RuntimeError("The internal allocation identity changed.")
        deadline = time.monotonic() + timeout

        def call(program, **data):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Transfer deadline exceeded.")
            code = script(program, COUNT=scope.count, MODEL=scope.renderer, LIMIT=LIMIT, **data)
            return remote_script(key, deployment, code, known_hosts, timeout=remaining)

        if task == "source":
            result = call(PRODUCE, FPS=16, VOICES=VOICE_SCRIPTS, REFERENCE=False, EXTEND=False)
            project = dict(id=result.pop("project_id"), version=result.pop("version"))
            manifest = call(PREPARE, PROJECT=project)
            digest = manifest["digest"]
            output = call(EXPORT, BODY=dict(**project, digest=digest), SEAL=project_receipt(secret, OWNER, digest))
            raw = base64.b64decode(output.pop("archive"), validate=True)
            if len(raw) > LIMIT or hashlib.sha256(raw).hexdigest() != output["archive_sha256"]:
                raise RuntimeError("Transfer integrity failure.")
            content.update(data=raw, digest=digest, expected=dict(**result, renderer=scope.renderer,
                           archive_sha256=output["archive_sha256"]))
            return dict(**output, **result, file_count=manifest["files"], frame_choices=manifest["live_frame_choices"])
        digest = content["digest"]
        return call(RESTORE, BODY=dict(digest=digest, file="transfer.csproject"),
                    SEAL=project_receipt(secret, OWNER, digest), OTHER=project_receipt(secret, "other", digest),
                    ARCHIVE=base64.b64encode(content["data"]).decode(), EXPECTED=content["expected"])

    for task, scope, seconds in [("source", SOURCE, 720), ("target", DEST, 180)]:
        run(scope, task, "installed-"+task, seconds, folder/task, workload_runner=execute,
            campaign="phase243", creator_portability=True)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    main(parser.parse_args().folder)
