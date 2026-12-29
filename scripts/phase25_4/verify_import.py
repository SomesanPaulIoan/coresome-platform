"""Decode the qualified 720p source with the application image's own PyAV without GPUs."""
from pathlib import Path
import tempfile
import uuid
import sys
from coresome.creator_queue import CreatorQueue
from coresome import creator_capabilities as caps, creator_wan_i2v


def check(source):
    with tempfile.TemporaryDirectory() as work:
        primary = caps.A14B_BLACKWELL[5]
        q = CreatorQueue(Path(work)/"ComfyUI", None, None, model=primary,
                         models=[primary, creator_wan_i2v.MODEL, caps.WAN], start=False)
        try:
            project = q.save_project(dict(title="Import", request_id=str(uuid.uuid4()),
                                          scenes=[dict(id=str(uuid.uuid4()))]))
            folder = q.base/"input"
            folder.mkdir(exist_ok=True)
            data = source.read_bytes()
            (folder/"sample.mp4").write_bytes(data)
            job = q.import_video(dict(id=project["id"], version=project["version"], file="sample.mp4",
                                      request_id=str(uuid.uuid4())))
            q._process(q._take())
            output = q.get_job(job["id"])["output"]
            assert [output[k] for k in ("width","height","frames","fps")] == [1280,720,49,16]
            with q.open_media(job["id"],"frame-43")[0] as image:
                assert image.read(8) == b"\x89PNG\r\n\x1a\n"
            assert (folder/"sample.mp4").read_bytes() == data
            print("720p import and trimmed-frame preview verified")
        finally:
            q.close()


if __name__ == "__main__":
    check(Path(sys.argv[1]))
