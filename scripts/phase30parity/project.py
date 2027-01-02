"""Offline editor replay of real screening cuts. No rental, no scheduling, no model invocation."""
import argparse
import json
from pathlib import Path
import secrets
import shutil
import tempfile
from uuid import uuid4
from unittest.mock import patch

from coresome import creator_portability as transfer, creator_capabilities as caps
from coresome.creator_queue import CreatorQueue
from gateway.server import project_receipt
from scripts.phase30.safepoint import digest, write_new, json_bytes
from scripts.phase30.verify import verify_video
from scripts.phase30parity.recipes import CAST
from scripts.phase30profile.launch import ROOT, archived
from scripts.phase30profile.receipts import require


def archive():
    # Entirely local copies of earlier, independent rentals. Never claim these
    # were originally generated in a single session.
    a = ROOT.parent/"LongCatDual"/"rig3-guided-b"/"Review"
    b = ROOT/"Profile"/"rig4-3-t2v-pair"/"Review"
    c = ROOT/"Profile"/"rig3-3-i2v-pair"/"Review"
    files = []
    for path, key in [(a,"dual-31100"), (b,"fp8-31100"), (a,"dual-72103"), (c,"fp8-31100")]:
        source = path/(key+"-play.mp4")
        video = json.loads((path/(key+".json")).read_bytes())["playback"]["video"]
        require(video == verify_video(source,30,30,[1920,1080]),"Changed presentation")
        files.append(source)
    return files


def session_room(path):
    receipt = json.loads((path/"receipt.json").read_bytes())
    require([r["family"] for r in receipt["runs"]] == ["longcat","t2v","longcat","i2v"]
            and receipt["mining_restored"] and receipt["storage_released"], "Incomplete rotation")
    result = []
    for r in receipt["runs"]:
        name = r["name"]
        source = path/(name+"-play.mp4")
        meta = json.loads((path/(name+".json")).read_bytes())
        require(r["media"]["sha256"] == meta["native"]["source_sha256"]
                and meta["playback"]["video"] == verify_video(source,60,30,[1920,1080]), "Changed playback")
        result.append(source)
    return result


def uid():
    return str(uuid4())


def replay(sources, seconds):
    def upstream(path, **kwargs):
        require(path == "/queue", "No live API permitted")
        return 200, dict(queue_running=[], queue_pending=[])

    original = archived(ROOT,"inputs/cast0.png")
    require(digest(original) == CAST, "Changed project image")
    cards = {"GPU-"+uid(): 270, "GPU-"+uid(): 19}
    counters = "".join(f"{key}, {value}\n" for key,value in reversed(cards.items()))
    rows = []
    with tempfile.TemporaryDirectory() as work:
        base = Path(work)/"ComfyUI"
        def editor():
            return CreatorQueue(base, upstream, None, start=False, idle_gpu_mib=cards)
        q = editor()
        try:
            project = q.save_project(dict(title="Shore", request_id=uid(), scenes=[dict(id=uid())]))
            ref = q.import_reference(data=original)["id"]
            stored_ref = digest((q.references/(ref+".png")).read_bytes())
            clips = []
            for index,(source,engine) in enumerate(zip(sources, ("masterpiece",caps.A14B,"masterpiece",
                                                         caps.creator_wan_i2v.MODEL), strict=True)):
                name = f"take-{index+1}.mp4"
                shutil.copyfile(source,base/"input"/name)
                request = dict(id=project["id"],version=project["version"],request_id=uid(),file=name)
                item = q.import_video(request)
                require(q.import_video(request)["id"] == item["id"],"Duplicate job")
                # Exercise the actual editor release gate with simulated readings.
                # No measurement here is used for physical GPU qualification.
                with patch("subprocess.check_output", return_value=counters) as probe:
                    q._switch(item["id"],engine)
                    require(probe.call_count == 1, "Missing handoff")
                q._process(q._take())
                result = q.get_job(item["id"])
                require(result["state"] == "completed", "Editor import did not complete")
                media = result["output"]
                current = q.outputs/media["filename"]
                rows.append(dict(input_sha256=digest(source.read_bytes()),editor_sha256=digest(current.read_bytes()),
                                 width=media["width"],height=media["height"],frames=media["frames"],fps=media["fps"]))
                require(media["frames"] == seconds*media["fps"], "Elapsed time changed")
                clips.append(dict(id=uid(),track="video",at=index*30*seconds,duration=30*seconds,asset=item["id"]))
                project = q.save_project(
                    {**project,"request_id":uid(),"timeline":dict(schema=1,fps=30,tracks={},clips=list(clips))})
                require(digest((q.references/(ref+".png")).read_bytes()) == stored_ref, "Reference changed")
                for clip, row in zip(clips,rows,strict=True):
                    path = q.outputs/q.get_job(clip["asset"])["output"]["filename"]
                    require(digest(path.read_bytes()) == row["editor_sha256"],"Lost earlier output")
            q.close()
            q = editor()
            reopened = q.project(project["id"])
            require(reopened["timeline"] == project["timeline"] and q.get_reference(ref)["id"] == ref,
                    "Queue restart lost project content")
            body = dict(id=project["id"],version=project["version"])
            proof = transfer.export(q,body,prepare=True)["digest"]
            ticket = dict(digest=proof,seal=project_receipt(secrets.token_bytes(32),"offline-replay",proof))
            package = transfer.export(q,{**body,**ticket})["filename"]
            other = Path(work)/"separate"
            other.mkdir()
            target = CreatorQueue(other/"ComfyUI",None,None,start=False)
            try:
                shutil.copyfile(base/"output"/package,target.base/"input"/package)
                request = dict(**ticket,file=package,confirm=True)
                require(not transfer.restore(target,request,inspect=True)["existing"], "Non-empty destination")
                restored = target.project(transfer.restore(target,request)["id"])
                require(transfer.restore(target,request)["existing"], "Duplicate restore")
                require(restored["id"] != project["id"], "Project identifier reused")
                for old,new,row in zip(clips,restored["timeline"]["clips"],rows,strict=True):
                    require(new["asset"] != old["asset"] and new["at"] == old["at"] and
                            new["duration"] == old["duration"], "Timeline mismatch")
                    path = target.outputs/target.get_job(new["asset"])["output"]["filename"]
                    require(digest(path.read_bytes()) == row["editor_sha256"],"Restore changed a clip")
            finally:
                target.close()
        finally:
            q.close()
    return dict(observation="Offline imports, simulated device counters, actual project database and archive",
                seconds_per_source=seconds, files=rows, restart_verified=True, restored_independent_ids=True,
                timeline_fps=30, restored_editor_hashes=True, reference_preserved=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--session",type=Path)
    a = p.parse_args()
    result = replay(session_room(a.session),2) if a.session else replay(archive(),1)
    write_new(a.output,json_bytes(result))
    print("verified",len(result["files"]),"editor media hashes")
