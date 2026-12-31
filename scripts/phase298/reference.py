"""Generate private first-frame candidates through the Image Studio queue in an image rental."""
import os
from pathlib import Path
import time
import uuid


def prepare(params, batches, report, artifact, check):
    os.environ.update(CORESOME_COMFY_PROFILE="image", CORESOME_APPLICATION_KIND="comfyui")
    import application_server as app
    import image_studio as studio
    start = time.monotonic()
    while not app._healthy() and time.monotonic()-start < 80:
        check()
        time.sleep(1)
    assert app._healthy() and app._comfy_model_state(studio.FLUX).get("source") == "shared-cache"
    store = studio.Store(app.COMFY_BASE, app, [studio.FLUX])
    project = uuid.uuid4().hex
    store.save(dict(id=project, version=0, schema=1, title="Soleil", width=1280, height=704, layers=[], assets=[]))
    rows = report["references"] = []
    for name, prompt, seed in params["references"]:
        check()
        job = store.submit(dict(project=project, id=uuid.uuid4().hex, operation="generate", model=studio.FLUX,
                                width=1280, height=704, steps=4, prompt=prompt, seed=seed))
        while job["state"] not in ("complete", "failed", "cancelled"):
            check()
            time.sleep(.25)
        rows.append(dict(name=name, seed=seed, prompt=prompt, state=job["state"],
                         seconds=round(job["finished"]-job["started"], 4)))
        if job["state"] == "complete":
            image = store.image(job["output"]["src"])
            assert image.size == (1280, 704)
            Path(name+".png").write_bytes(studio.png(image))
            artifact(name+".png")
    return dict(attempts=len(rows))
