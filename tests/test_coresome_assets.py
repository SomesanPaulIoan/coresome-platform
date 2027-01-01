import copy
import tempfile
import unittest
import uuid
from pathlib import Path

from PIL import Image

from coresome import application_server as app
from coresome import creator_assets as library
from coresome import image_studio as studio


def uid():
    return uuid.uuid4().hex


def profile(name, src, kind="Character"):
    media = {
        "src": src,
        "role": "original",
        "view": "front",
        "room": "",
        "approved": True,
    }
    v = {
        "id": uid(),
        "label": "First",
        "brief": "Description",
        "fields": {},
        "rooms": [],
        "media": [media],
    }
    return {"name": name, "id": uid(), "versions": [v], "kind": kind, "cursor": 0}


class Profiles(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.store = self.open("rental")
        self.sources = [
            self.store.save_image(Image.new("RGB", (96, 64), (i, 50, 100)))["src"]
            for i in range(6)
        ]
        self.items = [
            profile("Ref" + str(i), self.sources[i], kind)
            for i, kind in enumerate(library.KINDS)
        ]
        self.doc = {
            "schema": 1,
            "id": uid(),
            "title": "Sunset",
            "version": 0,
            "width": 1024,
            "height": 1024,
            "assets": [],
            "layers": [],
            "creative": {"schema": 1, "items": self.items},
        }
        self.doc.update(self.store.save(self.doc))
        self.request = {
            "project": self.doc["id"],
            "model": studio.FLUX,
            "operation": "generate",
            "steps": 4,
            "seed": 3,
            "width": 1024,
            "height": 1024,
            "rights": True,
            "revision": 1,
            "prompt": "@Ref2 and @REF0",
        }

    def open(self, name):
        base = self.root / name / "ComfyUI"
        for folder in ("input", "output"):
            (base / folder).mkdir(parents=True, exist_ok=True)
        return studio.Store(
            base, app, [studio.FLUX, studio.SDXL], features=["portable", "creative"]
        )

    def test_order_and_closed_selection(self):
        result = self.store.validate_request(self.request)
        self.assertEqual(result["references"], [self.sources[2], self.sources[0]])
        self.assertIn("Image 1 is Ref2", result["conditioning"])
        for kw in [
            {"revision": 0},
            {"rights": False},
            {"prompt": "@Missing"},
            {"model": studio.SDXL},
            {"prompt": "@Ref0 @Ref1 @Ref2 @Ref3 @Ref4"},
            {"references": self.sources},
            {"bindings": [dict(result["bindings"][0], refs=[self.sources[0]])]},
        ]:
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.store.validate_request(dict(self.request, **kw))
        self.items[0]["versions"][0]["media"][0]["approved"] = False
        rev = self.store.save(self.doc)["version"]
        with self.assertRaisesRegex(ValueError, "Approve"):
            self.store.validate_request(dict(self.request, revision=rev))

    def test_room_scope_and_links(self):
        prop = self.items[1]
        version = prop["versions"][0]
        a, b = [
            {
                "id": uid(),
                "name": n,
                "floor": "1",
                "brief": "Oak",
                "fields": {},
                "connects": [],
            }
            for n in ("Hall", "Kitchen")
        ]
        a["connects"].append(b["id"])
        version["rooms"] = [a, b]
        version["media"].append(
            {
                "src": self.sources[3],
                "role": "proposal",
                "view": "corner",
                "room": a["id"],
                "approved": True,
            }
        )
        rev = self.store.save(self.doc)["version"]
        pick = {"id": prop["id"], "version": version["id"], "room": a["id"], "refs": []}
        req = dict(self.request, bindings=[pick], prompt="Night", revision=rev)
        result = self.store.validate_request(req)
        self.assertEqual(result["references"], [self.sources[3]])
        self.assertIn("Adjacent to Kitchen", result["conditioning"])
        pick.update(room=b["id"], refs=[self.sources[3]])
        with self.assertRaises(ValueError):
            self.store.validate_request(req)
        a["connects"] = [uid()]
        with self.assertRaises(ValueError):
            library.validate(self.doc["creative"])

    def test_versions_scope_and_drift(self):
        item = self.items[0]
        original = item["versions"][0]
        next_version = copy.deepcopy(original)
        next_version.update(id=uid(), fields={"Hair": "Copper"})
        item["versions"].append(next_version)
        item["cursor"] = 1
        self.doc.update(self.store.save(self.doc))
        result = self.store.validate_request(dict(self.request, revision=2))
        self.assertIn("Copper", result["conditioning"])
        item["cursor"] = 0
        self.doc.update(self.store.save(self.doc))
        with self.assertRaises(ValueError):
            self.store.validate_request(dict(result, revision=3))
        self.assertNotIn(
            "Copper",
            self.store.validate_request(dict(self.request, revision=3))["conditioning"],
        )
        self.assertEqual(studio.validate_project(self.doc), set(self.sources))
        self.assertEqual(self.open("another").list_projects(), [])
        essential = studio.Store(
            self.root / "another" / "ComfyUI", app, [studio.FLUX], features=["portable"]
        )
        with self.assertRaisesRegex(ValueError, "Pro"):
            essential.save(dict(self.doc, version=0))

    def test_malformed(self):
        for kw in [
            {"name": "Ref1"},
            {"kind": "Python"},
            {"cursor": True},
            {"versions": []},
            {"path": "/tmp"},
        ]:
            with self.assertRaises(ValueError):
                library.validate(
                    {"schema": 1, "items": [dict(self.items[0], **kw), *self.items[1:]]}
                )

    def test_graph(self):
        graph = {"63": {"inputs": {"positive": ["74", 0], "negative": ["76", 0]}}}
        library.condition(graph, ["a.png", "b.png"])
        for side, first in (("positive", "74"), ("negative", "76")):
            node = graph["63"]["inputs"][side][0]
            for file in ("b.png", "a.png"):
                enc = graph[graph[node]["inputs"]["latent"][0]]
                self.assertEqual(
                    graph[enc["inputs"]["pixels"][0]]["inputs"]["image"], file
                )
                node = graph[node]["inputs"]["conditioning"][0]
            self.assertEqual(node, first)

    def transfer(self, **kw):
        import shutil

        from gateway.server import project_receipt

        req = dict(
            format="coresome-assets",
            id=self.doc["id"],
            version=self.doc["version"],
            **kw,
        )
        plan = self.store.archive(req, "prepare")
        sign = {
            "digest": plan["digest"],
            "seal": project_receipt(b"a" * 32, "one", plan["digest"]),
        }
        name = self.store.archive(dict(req, **sign), "export")["filename"]
        dest = self.open("restore")
        path = dest.base / "input" / name
        shutil.copyfile(self.store.base / "output" / name, path)
        return dest, path, dict(file=name, **sign)

    def test_collection_exact_and_idempotent(self):
        import zipfile

        self.doc["mask"] = self.sources[4]
        self.doc["views"] = {
            "composition": {
                "width": 64,
                "height": 64,
                "layers": [],
                "mask": self.sources[5],
            }
        }
        self.doc.update(self.store.save(self.doc))
        dest, path, body = self.transfer()
        with zipfile.ZipFile(path) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(len(z.namelist()), 7)
        preview = dest.archive(body, "inspect")
        self.assertEqual(len(preview["profiles"]), 6)
        self.assertEqual(dest.list_projects(), [])
        with self.assertRaises(ValueError):
            dest.archive(body, "import")
        result = dest.archive(dict(body, confirm=True), "import")
        doc = dest.project(result["id"])
        for k in ("creative", "mask", "views", "assets", "layers"):
            self.assertEqual(doc[k], self.doc[k])
        for src in self.sources:
            self.assertEqual(dest.read(src + ".png"), self.store.read(src + ".png"))
        doc["title"] = "My edits"
        dest.save(doc)
        result = dest.archive(dict(body, confirm=True), "import")
        self.assertEqual(dest.project(result["id"])["title"], "My edits")

    def test_selective_export_does_not_leak_or_overwrite(self):
        import zipfile

        self.doc.update(original=self.sources[3], settings={"prompt": "PRIVATE BRIEF"})
        self.doc.update(self.store.save(self.doc))
        dest, path, body = self.transfer(selection=[self.items[0]["id"]])
        self.assertNotIn(b"PRIVATE BRIEF", path.read_bytes())
        with zipfile.ZipFile(path) as z:
            self.assertEqual(
                z.namelist(), ["manifest.json", "media/" + self.sources[0] + ".png"]
            )
        dest.save(
            dict(self.doc, version=0, title="Ref0", creative={"schema": 1, "items": []})
        )
        result = dest.archive(dict(body, confirm=True), "import")
        self.assertEqual(dest.project(result["id"])["title"], "Ref0 (2)")
        self.assertFalse((dest.root / (self.sources[3] + ".png")).exists())

    def test_untrusted_zip(self):
        from gateway.server import project_receipt

        dest, path, body = self.transfer()
        raw = path.read_bytes()
        with self.assertRaises(ValueError):
            dest.archive(
                dict(body, seal=project_receipt(b"a" * 32, "two", body["digest"])),
                "inspect",
            )
        corruptions = [
            raw[:72],
            raw[:-1],
            raw + b"x",
            raw.replace(b"media/", b"../xx/", 1),
            raw.replace(b"manifest.json", b"manifest.pyxx", 1),
            raw.replace(b"Sunset", b"Zunset"),
            raw.replace(b"PK\x03\x04", b"PK\x05\x06", 1),
        ]
        for offset in (
            8,
            18,
            22,
            raw.index(b"PK\x01\x02") + 40,
            raw.index(b"IDAT") + 5,
        ):
            corruptions.append(
                raw[:offset] + bytes([raw[offset] ^ 8]) + raw[offset + 1 :]
            )
        for blob in corruptions:
            path.write_bytes(blob)
            with self.assertRaises(ValueError):
                dest.archive(dict(body, confirm=True), "import")
            self.assertFalse(dest.list_projects())
            self.assertFalse(list(dest.root.glob("*.png")))
        path.unlink()
        path.symlink_to(self.store.base / "output" / body["file"])
        with self.assertRaises((ValueError, OSError)):
            dest.archive(body, "inspect")
