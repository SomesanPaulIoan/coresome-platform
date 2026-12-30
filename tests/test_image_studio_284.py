"""Export planning and publication must stay inside the project and workspace."""

import json
import tempfile
import threading
import time
import unittest
import uuid
import zipfile
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

from PIL import Image

from coresome import application_server
from coresome import image_studio as studio
from coresome.application_bridge import _prepare_headers
from gateway.server import Handler, ServiceClientError


def uid():
    return uuid.uuid4().hex


class ExportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name) / "ComfyUI"
        self.output = self.base / "output"
        self.output.mkdir(parents=True)
        self.store = self.open()
        self.exports = self.store.exports
        self.asset = self.asset_for("Forest.png", (512, 96))
        self.doc = self.project([self.asset])
        self.options = dict(
            project=self.doc["id"],
            version=1,
            batch=False,
            items=[0],
            format="png",
            compression="standard",
            quality=94,
            resolution="original",
            alpha=True,
        )

    def open(self):
        return studio.Store(
            self.base, application_server, [], features=["enhance", "resolve", "photo", "ultra"]
        )

    def asset_for(self, name, size, color=(25, 45, 80, 120)):
        return dict(
            self.store.save_image(Image.new("RGBA", size, color), master=True), name=name, assetId=uid()
        )

    def project(self, assets):
        a = assets[0]
        layer = dict(
            type="image",
            id=uid(),
            name="Photo",
            x=0,
            y=0,
            w=a["width"],
            h=a["height"],
            src=a["src"],
            angle=0,
            opacity=0.8,
            blend="source-over",
        )
        doc = dict(
            id=uid(),
            version=0,
            schema=1,
            width=a["width"],
            height=a["height"],
            layers=[layer],
            assets=assets,
            activeAsset=a["assetId"],
            title="Portfolio",
        )
        doc.update(self.store.save(doc))
        return doc

    def plan(self, **kw):
        return self.exports.plan({**self.options, **kw})

    def wait(self, job, state="complete"):
        end = time.monotonic() + 10
        while time.monotonic() < end:
            item = self.exports.status(job["project"])["current"]
            if item["state"] not in ("processing", "packaging"):
                self.assertEqual(item["state"], state, item)
                return item
            time.sleep(0.01)
        self.fail("Export worker timeout")

    def test_scoped_indexes_render_and_stale_plan(self):
        other = self.project([self.asset_for("Other", (512, 96), "red")])
        for item in (1, -1, True, other["assets"][0]["src"], dict(src=other["assets"][0]["src"])):
            with self.assertRaises(ValueError):
                self.plan(items=[item])
        token = uid()
        project = self.doc["id"]
        data = studio.png(Image.new("RGBA", (512, 96), "green"))
        prefix = f"render/{project}/1/active/{token}/"
        self.exports.render(prefix + "0/more", data[:100])
        with self.assertRaises(ValueError):
            self.exports.render(prefix + "101/end", data[100:])
        self.exports.render(prefix + "100/end", data[100:])
        item = dict(view="active", render=token)
        with self.assertRaises(ValueError):
            self.plan(project=other["id"], items=[item])
        job = self.plan(items=[item])
        with self.assertRaises(ValueError):
            self.exports.start(dict(job, project=other["id"]), None)
        self.store.save(self.doc)
        with self.assertRaisesRegex(ValueError, "changed"):
            self.exports.start(job, None)
        with self.assertRaises(FileNotFoundError):
            self.exports.status(uid())
        self.assertFalse(list(self.output.iterdir()))

    def test_duplicate_pixels_filenames_redownload_and_restart(self):
        assets = [
            dict(self.asset, assetId=uid(), name=name)
            for name in ("Forest", "FOREST.png", "Forest (2)", "../Forest", "CON", "a/b", "a:b")
        ]
        doc = self.project(assets)
        job = self.plan(project=doc["id"], batch=True, items=list(range(len(assets))))
        self.exports.start(job, None)
        self.exports.start(job, None)
        self.wait(job)
        self.assertEqual(len(list(self.output.iterdir())), 1)
        with zipfile.ZipFile(self.output / job["filename"]) as z:
            self.assertEqual(len(set(n.casefold() for n in z.namelist())), len(assets))
            for name in z.namelist():
                self.assertNotIn("/", name)
                self.assertFalse(name.startswith("."))
                self.assertEqual(sha256(z.read(name)).hexdigest(), self.asset["src"])
        reopened = self.open()
        self.assertEqual(reopened.exports.status(doc["id"])["files"][0]["filename"], job["filename"])
        self.assertFalse(reopened.exports.status(self.doc["id"])["files"])
        self.assertEqual(self.store.project(doc["id"])["assets"], assets)

    def test_resolution_failures_and_no_implicit_downscale(self):
        self.assertEqual(studio.export_size(1024, 768, "4k"), (3840, 2880))
        self.assertEqual(studio.export_size(1080, 1920, "8k"), (4320, 7680))
        self.assertEqual(studio.export_size(2048, 2048, "8k"), (8192, 8192))
        self.assertEqual(studio.export_size(1024, 1024, "4k"), (4096, 4096))
        for size, res in [((4096, 4096), "4k"), ((8192, 8192), "8k")]:
            self.assertEqual(studio.export_size(*size, res), size)
        for size, res in [((1919, 800), "8k"), ((8192, 8192), "4k"), ((479, 80), "4k")]:
            with self.assertRaises(ValueError):
                studio.export_size(*size, res)
        doc = self.project([self.asset, self.asset_for("Small", (64, 64))])
        self.assertIn(
            "Small", self.plan(project=doc["id"], batch=True, items=[0, 1], resolution="4k")["problems"][0]
        )
        self.assertIsNone(self.store.worker)
        self.store.features = frozenset(["enhance", "photo"])
        with self.assertRaisesRegex(ValueError, "rental"):
            self.plan(resolution="4k")

    def test_enhance_deduplicates_serializes_and_keeps_project_unmodified(self):
        job = self.plan(batch=True, items=[0, 0], resolution="4k")
        self.assertEqual((job["seconds"], job["new"]), (180, 1))
        with self.assertRaisesRegex(ValueError, "credit"):
            self.exports.start(job, "1")
        with patch("shutil.disk_usage", return_value=SimpleNamespace(free=0)):
            with self.assertRaisesRegex(ValueError, "storage"):
                self.exports.start(job, "180")
            with self.assertRaisesRegex(ValueError, "storage"):
                self.plan()
        with patch.object(self.store, "run", return_value=self.asset_for("Result", (3840, 720))) as run:
            self.exports.start(job, "180")
            self.wait(job)
            self.assertEqual(run.call_count, 1)
            settings = run.call_args.args[0]["settings"]
            self.assertEqual(
                settings,
                dict(
                    project=self.doc["id"],
                    profile="preserve",
                    intensity=90,
                    edge=3840,
                    source=self.asset["src"],
                    operation="enhance",
                    restore=False,
                ),
            )
        self.assertEqual(self.plan(resolution="4k")["new"], 0)
        self.assertEqual(self.open().exports.plan(dict(self.options, resolution="4k"))["new"], 0)
        self.assertEqual(self.store.project(self.doc["id"]), dict(self.doc, missing=[]))
        self.assertFalse(self.store.jobs)

    def test_resolve_reads_rendered_pixels_without_importing_them(self):
        project = self.doc["id"]
        token = uid()
        raw = studio.png(Image.new("RGBA", (512, 96), "orange"))
        digest = sha256(raw).hexdigest()
        self.exports.render(f"render/{project}/1/active/{token}/0/end", raw)
        job = self.plan(items=[dict(view="active", render=token)], resolution="4k")
        # Exercise the real isolated-worker preparation up to the GPU boundary.
        with patch.object(self.store, "unload", side_effect=InterruptedError) as boundary:
            self.exports.start(job, "180")
            self.wait(job, "cancelled")
            boundary.assert_called_once()
            task = boundary.call_args.args[0]
            self.assertEqual(task["settings"]["source"], digest)
            self.assertIsNotNone(task["staged"])
            task["staged"].close()
        with self.assertRaises(FileNotFoundError):
            self.store.image(digest)
        self.assertFalse(list(self.output.iterdir()))
        self.assertEqual(self.store.project(project), dict(self.doc, missing=[]))

    def test_exact_master_identity_only(self):
        master = self.asset_for("Forest 4K", (3840, 720))
        settings = dict(
            operation="enhance",
            source=self.asset["src"],
            profile="preserve",
            intensity=90,
            edge=3840,
            restore=False,
        )
        for changes in (
            {},
            dict(profile="detail"),
            dict(intensity=91),
            dict(restore=True),
            dict(source="0" * 64),
        ):
            asset = dict(master, source=self.asset["src"], settings={**settings, **changes})
            doc = self.project([self.asset, asset])
            self.assertEqual(self.plan(project=doc["id"], resolution="4k")["new"], int(bool(changes)))

    def test_no_partial_output_on_failure_cancellation_or_collision(self):
        started = threading.Event()

        def infer(task):
            started.set()
            for _ in range(500):
                if task.get("cancel"):
                    raise InterruptedError
                time.sleep(0.01)
            raise AssertionError("Cancellation not observed")

        with patch.object(self.store, "run", side_effect=infer):
            job = self.plan(resolution="4k")
            self.exports.start(job, "180")
            self.assertTrue(started.wait(3))
            self.exports.status(job["project"], job["id"])
            self.wait(job, "cancelled")
        self.assertFalse(list(self.output.iterdir()))
        fresh = self.plan()
        path = self.output / fresh["filename"]
        path.write_bytes(b"untouched")
        self.exports.start(fresh, None)
        self.wait(fresh, "failed")
        self.assertEqual(path.read_bytes(), b"untouched")
        retry = self.plan()
        self.exports.start(retry, None)
        self.wait(retry)
        self.assertEqual(
            sha256((self.output / retry["filename"]).read_bytes()).hexdigest(), self.asset["src"]
        )

    def test_budget_is_live_scoped_and_headers_cannot_be_forged(self):
        session = dict(
            workspace_path_id="w",
            user_id="user",
            deployment_id="deployment",
            authorization_id="a",
            application_kind="comfyui",
        )
        budget = dict(estimated_remaining_seconds=180, available_credit_usd=1, estimated_cost_usd=0.01)
        details = dict(session, active=True, creator_budget=budget)
        client = SimpleNamespace(authorize=lambda *a, **kw: details)
        handler = SimpleNamespace(
            command="POST",
            headers={"X-Image-Export-Seconds": "9999"},
            runtime=SimpleNamespace(commercial=client),
        )

        def wire(seconds):
            return Handler._application_request_bytes(
                handler,
                session,
                urlsplit("/workspace/w/proxy/api/creator/image/exports/start"),
                upgrade=False,
                body=json.dumps({"seconds": seconds}).encode(),
            )

        self.assertNotIn(b"9999", wire(0))
        self.assertIn(b"X-Image-Export-Seconds: 180", _prepare_headers(wire(180).split(b"\r\n\r\n")[0]))
        for seconds in (True, -1, 181, 100001):
            with self.assertRaises(ServiceClientError):
                wire(seconds)
        budget["available_credit_usd"] = 0
        with self.assertRaises(ServiceClientError):
            wire(180)
        details["user_id"] = "stranger"
        with self.assertRaises(ServiceClientError) as err:
            wire(180)
        self.assertEqual(err.exception.status, 404)
