"""Run only inside the scheduler rental. No downloads or customer media."""

import os
import subprocess
import time
import uuid
from pathlib import Path


def sample():
    values = subprocess.check_output(
        [
            "nvidia-smi",
            "--query-gpu=memory.used,temperature.gpu,power.draw",
            "--format=csv,noheader,nounits",
        ],
        timeout=6,
        text=True,
    ).strip()
    return [
        *map(float, values.split(", ")),
        int(Path("/sys/fs/cgroup/memory.current").read_text()),
    ]


def prepare(params, batches, report, artifact, check):
    os.environ.update(
        CORESOME_COMFY_PROFILE="image", CORESOME_APPLICATION_KIND="comfyui"
    )
    import application_server as app
    import image_studio as studio

    start = time.monotonic()
    while not app._healthy() and time.monotonic() - start < 80:
        check()
        time.sleep(1)
    assert (
        app._healthy()
        and app._comfy_model_state(studio.FLUX).get("source") == "shared-cache"
    )

    def pressure():
        events = dict(
            x.split()
            for x in Path("/sys/fs/cgroup/memory.events").read_text().splitlines()
        )
        return {k: int(events[k]) for k in ("high", "max", "oom", "oom_kill")}

    report["memory_start"] = pressure()

    class Pilot(studio.Store):
        def call(self, path, data=None):
            if path == "/prompt":
                status, response = app._upstream_json(
                    path, method="POST", payload=data, timeout=30
                )
                if status != 200:
                    report["rejected_nodes"] = [
                        i
                        for i in response.get("node_errors", {})
                        if i in data["prompt"]
                    ]
                    report["http_status"] = status
                    raise ValueError("Fixed graph rejected.")
                return response
            try:
                response = super().call(path, data)
            except Exception:
                report["memory_end"] = pressure()
                report["engine_alive"] = app._healthy()
                raise
            if path.startswith("/history/"):
                for item in response.values():
                    for tag, detail in item.get("status", {}).get("messages", []):
                        if tag == "execution_error":
                            report["engine_error"] = {
                                "oom": "out of memory"
                                in detail.get("exception_message", "").lower(),
                                "node": str(detail.get("node_id"))[:5]
                                if str(detail.get("node_id")).isdigit()
                                else None,
                            }
            return response

        def verify(self, model):
            if model == studio.FLUX or "staging" not in params:
                return super().verify(model)
            assert model == params["models"][-1]
            if model == studio.extra.BASE:
                super().verify(studio.FLUX)
            for entry in params["staging"]["files"]:
                path = app.COMFY_BASE / "models" / entry["path"]
                assert (
                    path.resolve() == path
                    and path.stat().st_size == entry["size_bytes"]
                    and path.stat().st_mode & 0o777 == 0o400
                )
                key = (
                    path,
                    path.stat().st_ino,
                    path.stat().st_mtime_ns,
                    entry["sha256"],
                )
                if key not in self.verified:
                    assert app._sha256_file(path) == entry["sha256"]
                    self.verified.add(key)
            return True

    if "variant" in params:
        import functools

        studio.qwen_edit.graph = functools.partial(
            studio.qwen_edit.graph,
            variant=params["variant"],
            portrait_anchor=params.get("portrait_anchor", False),
        )
    store = Pilot(app.COMFY_BASE, app, params["models"], features=params["features"])
    project = uuid.uuid4().hex
    store.save(
        {
            "id": project,
            "version": 0,
            "schema": 1,
            "title": "Empty destination"
            if params.get("recovery")
            else "Costa de la Luz",
            "width": 1024,
            "height": 1024,
            "layers": [],
            "assets": [],
        }
    )
    items = []
    for tag, (kind, file, digest) in params.get("picks", {}).items():
        image = studio.decode(Path(file + ".png").read_bytes())
        assert store.save_image(image)["src"] == digest
        media = {
            "src": digest,
            "role": "proposal",
            "view": "approved study",
            "room": "",
            "approved": True,
        }
        version = {
            "id": uuid.uuid4().hex,
            "label": "Selected",
            "brief": "",
            "fields": {},
            "rooms": [],
            "media": [media],
        }
        items.append(
            {
                "id": uuid.uuid4().hex,
                "name": tag,
                "kind": kind,
                "cursor": 0,
                "versions": [version],
            }
        )
    for angle, digest in params.get("angles", {}).items():
        assert (
            store.save_image(studio.decode(Path(angle + ".png").read_bytes()))["src"]
            == digest
        )
        items[0]["versions"][0]["media"].append(dict(media, src=digest, view=angle))
    doc = store.project(project)
    doc["creative"] = {"schema": 1, "items": items}
    revision = store.save(doc)["version"]
    if params.get("recovery"):
        import hashlib
        import json
        import zipfile

        report["recovery"] = []
        for name, auth in params["recovery"].items():
            file = store.base / "input" / name
            if not params.get("staging", {}).get("samples"):
                Path(name).rename(file)
            else:
                assert file.resolve() == file and file.is_file()
                # A partially delivered file must leave the index untouched.
                partial = store.base / "input" / ("Partial-" + name)
                with partial.open("xb") as out, file.open("rb") as src:
                    out.write(src.read(1024**2))
                before = store.list_projects()
                try:
                    store.archive(dict(auth, file=partial.name, confirm=True), "import")
                except ValueError:
                    assert store.list_projects() == before
                    report.setdefault("rejected_partial", []).append(name)
                else:
                    raise AssertionError("Partial import was accepted")
                finally:
                    partial.unlink()
            body = dict(auth, file=name)
            info = store.archive(body, "inspect")
            result = store.archive(dict(body, confirm=True), "import")
            recovered = store.project(result["id"])
            assert (
                recovered.pop("missing") == []
                and recovered.pop("imported_from") == auth["digest"]
            )
            refs = studio.validate_project(recovered)
            for sha in refs:
                assert (
                    hashlib.sha256(
                        store.read(sha + ".png", studio.MAX_ASSET)
                    ).hexdigest()
                    == sha
                )
            with zipfile.ZipFile(file) as package:
                source = json.loads(package.read("manifest.json"))["project"]
            for d in (source, recovered):
                for key in ("id", "version", "saved"):
                    d.pop(key, None)
            assert recovered == source
            report["recovery"].append(
                {
                    "name": name,
                    "manifest": auth["digest"],
                    "files": len(refs),
                    "exact_document": True,
                    "exact_media": True,
                    "layers": len(source["layers"]),
                    "profiles": len(info["profiles"]),
                }
            )
            if name == "Costa.zip":
                private = {
                    "id": result["id"],
                    "version": result["version"],
                    "format": "coresome-assets",
                }
                plan = store.archive(private, "prepare")
                seal = os.urandom(32).hex()
                own = dict(private, digest=plan["digest"], seal=seal)
                export = store.archive(own, "export")
                newly = store.base / "input" / export["filename"]
                (store.base / "output" / export["filename"]).rename(newly)
                request = {"file": newly.name, "digest": plan["digest"], "seal": seal}
                try:
                    store.archive(dict(request, seal=os.urandom(32).hex()), "inspect")
                except ValueError:
                    report["wrong_receipt_rejected"] = True
                else:
                    raise AssertionError("Wrong receipt was accepted")
                assert store.archive(request, "inspect") == info
                again = store.archive(dict(request, confirm=True), "import")
                cloned = store.project(again["id"])
                for key in (
                    "id",
                    "version",
                    "saved",
                    "imported_from",
                    "missing",
                    "title",
                ):
                    cloned.pop(key, None)
                assert cloned == {
                    k: v
                    for k, v in source.items()
                    if k not in ("title", "imported_from")
                }
                report["reexport_exact"] = True
            if name in ("Mira.zip", "Costa.zip"):
                project = result["id"]
                revision = result["version"]
    if params.get("dual"):
        import dual

        try:
            return dual.run(store, project, revision, params, report, artifact, check)
        finally:
            report["memory_end"] = pressure()
    rows = report["renders"] = []
    for case in params["cases"]:
        check()
        name = case["name"]
        model = case.get("model", studio.FLUX)
        edge = case.get("edge", 1024)
        readings = [sample()]
        cold = store.resident != model
        bindings = []
        if "views" in case:
            mira = items[0]
            assert mira["name"] == "Mira"
            version = mira["versions"][0]
            bindings = [
                {
                    "id": mira["id"],
                    "version": version["id"],
                    "room": "",
                    "refs": [m["src"] for m in version["media"][: case["views"]]],
                }
            ]
        job = store.submit(
            {
                "project": project,
                "id": uuid.uuid4().hex,
                "operation": "generate",
                "model": model,
                "width": edge,
                "height": edge,
                "steps": 4
                if model == studio.FLUX
                else 40
                if model == studio.qwen_edit.MODEL
                else 50,
                "prompt": case["prompt"],
                "seed": case["seed"],
                "revision": revision,
                "rights": True,
                "bindings": bindings,
            }
        )
        while job["state"] not in ("complete", "failed", "cancelled"):
            check()
            time.sleep(0.28)
            readings.append(sample())
        rows.append(
            dict(
                case,
                model=model,
                edge=edge,
                cold=cold,
                state=job["state"],
                error=job.get("error"),
                refs=job["settings"].get("references", []),
                peaks=list(map(max, zip(*readings))),
                seconds=round(job["finished"] - job["started"], 4),
            )
        )
        report["memory_end"] = pressure()
        report["engine_alive"] = app._healthy()
        if job["state"] == "complete":
            image = store.image(job["output"]["src"])
            assert image.size == (edge, edge)
            Path(name + ".png").write_bytes(studio.png(image))
            artifact(name + ".png")
        else:
            break
    if "resolve_portrait" in params and rows[-1]["state"] == "complete":
        import hashlib

        assert name == "large" and edge == 2048
        villa = job["output"]["src"]
        portrait = store.save_image(studio.decode(Path("portrait.png").read_bytes()))
        assert portrait["src"] == params["resolve_portrait"]
        project_doc = store.project(project)
        masters = []
        for label, src, edge, profile in (
            ("PrintPortrait", portrait["src"], 4096, "portrait"),
            ("PrintVilla", villa, 8192, "landscape"),
        ):
            check()
            readings = [sample()]
            job = store.submit(
                {
                    "project": project,
                    "id": uuid.uuid4().hex,
                    "operation": "enhance",
                    "profile": profile,
                    "edge": edge,
                    "intensity": 45,
                    "restore": False,
                    "source": src,
                }
            )
            while job["state"] not in ("complete", "failed", "cancelled"):
                check()
                time.sleep(0.28)
                readings.append(sample())
            rows.append(
                {
                    "name": label,
                    "edge": edge,
                    "model": "resolve",
                    "cold": True,
                    "seed": None,
                    "prompt": f"Resolve · {profile} · 45%",
                    "refs": [src],
                    "state": job["state"],
                    "error": job.get("error"),
                    "seconds": round(job["finished"] - job["started"], 4),
                    "peaks": list(map(max, zip(*readings))),
                }
            )
            report["memory_end"] = pressure()
            if job["state"] != "complete":
                return {"attempts": len(rows)}
            out = job["output"]
            assert out["width"] == out["height"] == edge
            raw = store.read(out["src"] + ".png", studio.MAX_MASTER)
            assert hashlib.sha256(raw).hexdigest() == out["src"]
            Path(label + ".png").write_bytes(raw)
            artifact(label + ".png")
            masters.append(dict(out, assetId=uuid.uuid4().hex, name=label, source=src))
        # Walk the same ZIP writer, full inventory checker and restore code as
        # the editor with an ephemeral private receipt. Never export the receipt.
        project_doc["assets"].extend(masters)
        saved = store.save(project_doc)
        private = {
            "id": project,
            "version": saved["version"],
            "format": "coresome-assets",
        }
        plan = store.archive(private, "prepare")
        auth = {"digest": plan["digest"], "seal": os.urandom(32).hex()}
        file = store.archive(dict(private, **auth), "export")["filename"]
        (store.base / "output" / file).rename(store.base / "input" / file)
        check()
        restored = store.archive(dict(auth, file=file, confirm=True), "import")
        loaded = store.project(restored["id"])
        assert loaded["assets"] == masters and not loaded["missing"]
        for m in masters:
            data = store.read(m["src"] + ".png", studio.MAX_MASTER)
            assert hashlib.sha256(data).hexdigest() == m["src"]
        report["resolve_roundtrip"] = {
            "sizes": [m["width"] for m in masters],
            "total_bytes": plan["bytes"],
            "exact_media": True,
            "exact_entries": True,
        }
    return {"attempts": len(rows)}
