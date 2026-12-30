"""Generate private browser fixtures with a disposable commercial database and fake infrastructure."""
import json
import sys
import time
from pathlib import Path

from tests.test_commercial_platform import CommercialPlatformTests

STATES = ("REQUESTING", "PROVISIONING", "READY", "STOPPING", "STOPPED", "STARTING", "RESTARTING",
          "INTERRUPTED", "TERMINATING", "TERMINATED", "FAILED")


def project(kind):
    test = CommercialPlatformTests()
    test.setUp()
    service, auth = test.f.service, test.f.customer_auth
    try:
        video = kind == "video"
        deployed = test._deploy(auth, test._offer(), test._add_key(auth), env={}, storage_gb=120,
                                template_id="comfyui-video" if video else "comfyui-image",
                                name={"image":"mountain-light","video":"showreel","standalone":"proof-sheet"}[kind])
        db = service._connection()
        try:
            row = dict(db.execute("SELECT * FROM deployments WHERE id=?", (deployed["id"],)).fetchone())
            contract = json.loads(row["qualification_json"])
            configuration = {}
            if kind == "image":
                contract["image_studio"] = "image-28.2"
                configuration["image_studio"] = "image-28.2"
            elif video:
                contract["creator_editor"] = "studio-25.1"
                configuration["limits"] = {"creator_studio": True}
            model = dict(id="comfyui-video-wan22-ti2v-5b" if video else "comfyui-image-flux2-klein-4b",
                         name="Wan 2.2 TI2V 5B" if video else "FLUX.2 Klein 4B FP8", configuration=configuration)
            db.execute("UPDATE deployments SET qualification_json=?,model_snapshot_json=? WHERE id=?",
                       (json.dumps(contract), json.dumps(model), deployed["id"]))
            db.commit()
            row = dict(db.execute("SELECT * FROM deployments WHERE id=?", (deployed["id"],)).fetchone())
            now = time.time()
            row.update(created_at=now-3700)
            output = {}
            for status in STATES:
                if status == "READY":
                    test.f.infra.make_ready(next(iter(test.f.infra.instances)), gpu_seconds=3600)
                    service.instance_detail(auth, deployed["id"])
                    output["billing"] = service.billing_summary(auth)
                    row = dict(db.execute("SELECT * FROM deployments WHERE id=?", (deployed["id"],)).fetchone())
                    row.update(created_at=now-3700, ready_at=now-3600)
                row.update(status=status, updated_at=now, terminated_at=now if status=="TERMINATED" else None)
                view = service._deployment_public(db, row, include_events=True)
                view.update(id="demo-" + kind)
                output[status] = view
            return output
        finally:
            db.close()
    finally:
        test.tearDown()


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(json.dumps({kind: project(kind) for kind in ("image","video","standalone")}))
