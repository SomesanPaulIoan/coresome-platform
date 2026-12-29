"""Loopback reader for the real Studio client and queue. Generation execution stays disabled."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import uuid

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase25.editor_test import Fixture, app, caps, CreatorQueue
from coresome import creator_wan_i2v

class Local(Fixture):
    def do_GET(self):
        if self.path == "/app/proxy/api/meta":
            primary = self.server.primary
            profiles = caps.studio_controls(primary, storyboard=False, voices=[])
            profiles.update(timeline_schema=1,models=caps.model_registry(primary,
                (primary,creator_wan_i2v.MODEL,caps.WAN),lambda _:True))
            return self._json(200,dict(kind="comfyui",name="Creator Studio",profile="video",
                creator_studio=profiles,selected_model_id=primary,upstream_healthy=True,
                workflows=["text_to_video","image_to_video"],
                models=[dict(id=primary,state="ready",name=profiles["name"],workflows=["text_to_video"])]))
        return super().do_GET()

    def do_POST(self):
        if self.path == "/fixture/finish" and self.server.replay:
            # Only the loopback test server can replay an existing asset.
            # Exercise the actual insertion, persistence and browser poll.
            queue=app._creator()
            with queue.transaction():
                job, = [j for j in queue.snapshot()["jobs"] if j["state"]=="queued"]
                job=queue._get(job["id"])
                assert job["settings"]["conditioning_required"]
                attach_video(queue,job,self.server.replay)
                queue._insert_result(job)
            return self._json(200,{"fixture":True})
        if self.path in ["/app/proxy/api/creator/"+p for p in ("references/upload","jobs")]:
            self.path=self.path.removeprefix("/app/proxy")
            return app.Handler.do_POST(self)
        return super().do_POST()


def attach_video(queue,job,path):
    import av
    idx=job["id"]
    stage=queue.staging/idx
    stage.mkdir()
    with av.open(str(path)) as movie:
        track=movie.streams.video[0]
        out=dict(frames=track.frames,width=track.width,height=track.height,fps=int(track.average_rate))
        for i,frame in enumerate(movie.decode(video=0)):
            if i==0:frame.to_image().save(stage/"start-frame.png")
            if i==track.frames-1:frame.to_image().save(stage/"last-frame.png")
    shutil.copyfile(path,queue.outputs/(idx+".mp4"))
    out.update(filename=idx+".mp4",url=f"api/creator/media/{idx}/video",
        last_frame_url=f"api/creator/media/{idx}/last-frame",start_frame_url=f"api/creator/media/{idx}/start-frame",
        bytes=path.stat().st_size,duration_seconds=out["frames"]/out["fps"])
    job["output"]=out
    job["imported"]=True
    queue._finish(job,"completed")


def main():
    primary=caps.A14B_BLACKWELL[5] if "--5080" in sys.argv else caps.A14B
    with tempfile.TemporaryDirectory() as work:
        queue=CreatorQueue(Path(work)/"ComfyUI",None,None,model=primary,
                           models=[primary,creator_wan_i2v.MODEL,caps.WAN],start=False)
        app._creator=lambda:queue
        project=queue.save_project(dict(title="First light",request_id=str(uuid.uuid4()),
            scenes=[dict(id=str(uuid.uuid4()))],canvas={"aspect":"16:9"}))
        import av
        for arg in sys.argv[2:]:
            if arg.startswith("--"):
                continue
            path=Path(arg)
            with av.open(str(path)) as movie:
                track=movie.streams.video[0]
                out=dict(frames=track.frames,width=track.width,height=track.height,fps=int(track.average_rate))
                settings=dict(project_id=project["id"],title="Morning light",renderer=primary,
                    width=track.width,height=480 if track.height==468 else track.height,
                    length=track.frames,fps=out["fps"],aspect="16:9 HD" if track.width==1280 else "16:9")
            attach_video(queue,queue._enqueue("video",settings),path)
        with app.Server(("127.0.0.1",0),Local) as server:
            server.primary=primary
            server.inputs={}
            server.replay=next((Path(a.split("=",1)[1]) for a in sys.argv if a.startswith("--replay=")), None)
            Path(sys.argv[1]).write_text(str(server.server_port))
            server.serve_forever()

if __name__=="__main__":
    main()
