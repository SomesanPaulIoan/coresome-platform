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

    def test_approved_body_framing_keeps_portrait_and_explicit_choices(self):
        actor = self.items[0]
        version = actor["versions"][0]
        photo = version["media"][0]
        photo.update(view="Front portrait", primary=True)
        for i, angle in enumerate(library.BODY_ANGLES, 1):
            version["media"].append(
                {
                    "src": self.sources[i],
                    "role": "proposal",
                    "approved": True,
                    "room": "",
                    "view": "Full body · " + angle,
                }
            )
        version["media"].append(
            dict(version["media"][1], src=self.sources[5], approved=False)
        )
        revision = self.store.save(self.doc)["version"]

        def result(text, **kw):
            return self.store.validate_request(
                dict(self.request, prompt="@Ref0 " + text, revision=revision, **kw)
            )

        for text, slot in [
            ("portrait wearing an ivory jacket", 0),
            ("A close-up with a dress", 0),
            ("in a navy swimsuit", 1),
            ("full-length photograph", 1),
            ("walking away from behind", 2),
            ("în picioare din spate", 2),
            ("full body left profile", 3),
            ("corp întreg din profil dreapta", 4),
        ]:
            with self.subTest(text=text):
                self.assertEqual(result(text)["references"], [self.sources[slot]])
        binding = {
            "id": actor["id"],
            "version": version["id"],
            "room": "",
            "refs": [self.sources[0]],
        }
        self.assertEqual(
            result("walking", bindings=[binding])["references"], [self.sources[0]]
        )
        binding["refs"] = [self.sources[0], self.sources[1]]
        self.assertIn(
            "only once", result("walking", bindings=[binding])["conditioning"]
        )
        binding["refs"] = [self.sources[5]]
        with self.assertRaises(ValueError):
            result("walking", bindings=[binding])
        target = {
            "id": actor["id"],
            "version": version["id"],
            "room": "",
            "view": "Full body · back",
        }
        self.assertEqual(
            result("keep pose", target=target)["references"], [self.sources[2]]
        )
        instruction = result("keep pose", target=target)["conditioning"]
        self.assertIn("direct rear view", instruction)
        self.assertNotIn(version["brief"], instruction)
        self.assertIn(version["brief"], result("street scene")["conditioning"])
        version["media"][2]["approved"] = False
        self.doc["version"] = revision
        revision = self.store.save(self.doc)["version"]
        self.assertEqual(
            result("keep pose", target=target)["references"], [self.sources[1]]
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

    def test_binding_follows_tag_order_and_repeated_subject(self):
        item = self.items[0]
        pick = {
            "id": item["id"],
            "version": item["versions"][0]["id"],
            "room": "",
            "refs": [self.sources[0]],
        }
        for prompt, order in (
            ("@Ref2 @Ref0 @Ref2", [2, 0]),
            ("@Ref0 and @Ref2", [0, 2]),
        ):
            result = self.store.validate_request(
                dict(self.request, prompt=prompt, bindings=[pick])
            )
            self.assertEqual(result["references"], [self.sources[i] for i in order])
            self.assertEqual(
                [x["id"] for x in result["bindings"]],
                [self.items[i]["id"] for i in order],
            )

    def test_primary_view_is_explicit_versioned_and_scoped(self):
        item = self.items[0]
        original = item["versions"][0]
        edit = copy.deepcopy(original)
        edit.update(id=uid(), parent=original["id"])
        edit["media"].append(
            dict(edit["media"][0], src=self.sources[4], role="proposal", primary=True)
        )
        item["versions"].append(edit)
        item["cursor"] = 1
        self.doc.update(self.store.save(self.doc))
        req = dict(self.request, prompt="@Ref0", revision=self.doc["version"])
        self.assertEqual(
            self.store.validate_request(req)["references"], [self.sources[4]]
        )
        item["cursor"] = 0
        self.doc.update(self.store.save(self.doc))
        req["revision"] = self.doc["version"]
        self.assertEqual(
            self.store.validate_request(req)["references"], [self.sources[0]]
        )
        for attr in ({"approved": False}, {"primary": 1}, {"role": "plan"}):
            bad = copy.deepcopy(item)
            bad["versions"][1]["media"][-1].update(attr)
            with self.assertRaises(ValueError):
                library.validate({"schema": 1, "items": [bad]})
        edit["media"][0]["primary"] = True
        with self.assertRaisesRegex(ValueError, "one primary"):
            self.store.save(self.doc)
        del edit["media"][0]["primary"]
        for invalid in (uid(), edit["id"]):
            edit["parent"] = invalid
            with self.assertRaisesRegex(ValueError, "Missing parent"):
                self.store.save(self.doc)

    def test_plan_requires_explicit_selection(self):
        prop = self.items[1]
        version = prop["versions"][0]
        version["media"][0]["role"] = "plan"
        rev = self.store.save(self.doc)["version"]
        request = dict(self.request, prompt="@Ref1", revision=rev)
        with self.assertRaisesRegex(ValueError, "Approve"):
            self.store.validate_request(request)
        pick = {
            "id": prop["id"],
            "version": version["id"],
            "room": "",
            "refs": [self.sources[1]],
        }
        self.assertEqual(
            self.store.validate_request(dict(request, bindings=[pick]))["references"],
            [self.sources[1]],
        )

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
        pick.update(room=b["id"], refs=[])
        with self.assertRaisesRegex(ValueError, "in this room"):
            self.store.validate_request(req)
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

    def test_public_starter_requires_the_exact_pinned_manifest_and_all_media(self):
        from unittest.mock import patch

        from coresome import creator_asset_zip as package

        dest, path, body = self.transfer()
        contents = path.read_bytes()
        digest = body["digest"]
        alternate = dict(body, seal="a" * 64)
        with self.assertRaises(ValueError):
            dest.archive(alternate, "inspect")
        sample = contents[:-136] + package.SAMPLE_MAGIC + digest.encode() * 2
        path.write_bytes(sample)
        with self.assertRaises(ValueError):
            dest.archive(alternate, "inspect")
        with patch.object(package, "SAMPLES", {"Fixture.zip": digest}):
            self.assertTrue(dest.archive(alternate, "inspect")["profiles"])
            for changed in [
                sample[:-1] + b"x",
                sample.replace(b"IDAT", b"JDAT", 1),
                sample.replace(b"Sunset", b"Zunset"),
            ]:
                path.write_bytes(changed)
                with self.assertRaises(ValueError):
                    dest.archive(dict(alternate, confirm=True), "import")
            self.assertEqual(dest.list_projects(), [])
            path.write_bytes(sample)
            result = dest.archive(dict(alternate, confirm=True), "import")
            doc = dest.project(result["id"])
            self.assertEqual(doc["creative"], self.doc["creative"])
            request = {
                "id": doc["id"],
                "version": doc["version"],
                "format": package.FORMAT,
            }
            plan = dest.archive(request, "prepare")
            result = dest.archive(
                dict(request, digest=plan["digest"], seal=alternate["seal"]), "export"
            )
            self.assertEqual(
                (dest.base / "output" / result["filename"]).read_bytes()[-136:-128],
                package.MAGIC,
            )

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

    def test_edit_contract_and_three_distinct_streams(self):
        import json

        from coresome import creator_capabilities as caps
        from coresome import creator_qwen_edit as qwen

        self.store.models += (qwen.MODEL,)
        req = dict(self.request, model=qwen.MODEL, steps=40, prompt="@Ref0 @Ref1 @Ref2")
        with self.assertRaises(ValueError):
            self.store.validate_request(req)
        self.store.features |= {"qwen-edit"}
        self.assertEqual(
            self.store.validate_request(req)["references"], self.sources[:3]
        )
        for bad in [
            {"prompt": "Just text"},
            {"prompt": "@Ref0 @Ref1 @Ref2 @Ref3"},
            {"width": 2048},
            {"steps": 4},
            {"negative": "x"},
            {"rights": False},
        ]:
            with self.assertRaises(ValueError):
                self.store.validate_request(dict(req, **bad))
        graph = qwen.graph("Move left", 12, ["1.png", "2.png", "3.png"])
        for i in ("6", "7"):
            self.assertEqual(graph[i]["class_type"], "TextEncodeQwenImageEditPlus")
            self.assertEqual(
                [
                    graph[graph[i]["inputs"]["image" + str(n)][0]]["inputs"]["image"]
                    for n in (1, 2, 3)
                ],
                ["1.png", "2.png", "3.png"],
            )
        self.assertEqual(graph["10"]["inputs"]["steps"], 40)
        self.assertEqual(graph["10"]["inputs"]["cfg"], 4)
        self.assertEqual(caps.IMAGE_PRO_CACHE, (qwen.MODEL, qwen.REVISION))
        for variant in ["bf16", "int8_convrot", "fp8mixed"]:
            model = qwen.graph("Move left", 12, ["1.png"], variant=variant)["1"][
                "inputs"
            ]["unet_name"]
            path = (
                Path(__file__).resolve().parents[1]
                / "models/candidates"
                / ("qwen-image-edit-2511-" + variant.replace("_", "-") + ".json")
            )
            data = json.loads(path.read_text())
            self.assertEqual(
                sum(f["size_bytes"] for f in data["files"]), data["total_bytes"]
            )
            self.assertEqual(data["files"][0]["path"], "diffusion_models/" + model)
            self.assertEqual(data["revision"], qwen.REVISION)
            for f, expected in zip(data["files"], qwen.FILES, strict=True):
                if variant == "fp8mixed" or "diffusion_models" not in f["path"]:
                    self.assertEqual(
                        (f["path"], f["size_bytes"], f["sha256"]), expected
                    )
        with self.assertRaises(ValueError):
            qwen.graph("x", 1, ["a"], variant="../../weights")

    def test_pro_requires_qualified_placement_and_owner_at_both_boundaries(self):
        from unittest.mock import patch

        from coresome import creator_capabilities as c

        host = "rig2"
        gpu = "NVIDIA GeForce RTX 4090"
        config_id = "mc-image281-pro-example"
        raw = {
            "template_id": "comfyui-image",
            "gpu_model": gpu,
            "gpu_count": 1,
            "template_version": "phase5s",
            "cuda_version": "12.8",
            "driver_min": "580.178.04",
            "driver_max_exclusive": "581.0.0",
            "signature_required": True,
            "sbom_required": True,
            "registry_digest": c.WAN_IMAGE,
            "min_vcpus": 2,
            "image_digest": c.IMAGE_DEVICES[host, gpu],
            "cache_revisions": dict([studio.PINS[studio.FLUX]]),
        }
        features = ["inpaint", "base", "creative", "creative-base", "qwen-edit"]
        policy = {
            "release": c.IMAGE_RELEASE,
            "allow_account_ids": ["a", "b"],
            "pro_account_ids": ["a"],
            "devices": [gpu],
            "features": features,
            "profiles": [{"host": host, "model": c.IMAGE_PRIMARY, "gpu_count": 1}],
            "qualified": {host + "/" + gpu: features},
            "signed_projects": True,
        }
        config = {"image_studio": policy, "creator_portability": {"enabled": True}}

        def grant(account="a", key=config_id):
            return c.image_contract(
                config, account, host, c.IMAGE_PRIMARY, 1, raw, configuration_id=key
            )

        self.assertEqual(grant(), raw)
        with patch.dict(
            c.IMAGE_PRO_QUALIFIED,
            {(config_id, host, gpu): tuple(features + ["portable"])},
        ):
            self.assertEqual(grant("b"), raw)
            self.assertEqual(grant(key=config_id + "x"), raw)
            self.assertNotIn(
                "creative", grant(key="mc-image281-essential")["image_features"]
            )
            pro = grant()
            spec = {
                "template_qualification": pro,
                "model_id": c.IMAGE_PRIMARY,
                "image_id": pro["image_digest"],
                "gpu_uuids": ["one"],
                "memory_mb": 24576,
                "vcpus": 4,
                "model_cache_mounts": [
                    {"cache_id": k, "revision": r}
                    for k, r in pro["cache_revisions"].items()
                ],
            }
            self.assertIn(
                c.IMAGE_PRO_CACHE[0], c.image_runtime_config(host, spec)["image_models"]
            )
            self.assertFalse(
                c.image_runtime_config(
                    host, dict(spec, model_cache_mounts=spec["model_cache_mounts"][:-1])
                )
            )
            policy["signed_projects"] = False
            self.assertEqual(grant(), raw)
        self.assertFalse(c.image_runtime_config(host, spec))

        # Membership originates in authenticated workspace and deployment
        # endpoints. Public catalogs never carry a user id.
        policy["signed_projects"] = True
        policy.pop("pro_account_ids")
        key = c.IMAGE_PRO_CONFIGURATION
        self.assertEqual(grant("new", key), raw)
        policy["audience"] = "approved"
        self.assertEqual(grant("new", key), raw)
        policy["pro_audience"] = "approved"
        self.assertEqual(grant(None, key), raw)
        self.assertEqual(grant("new", key + "-other"), raw)
        self.assertNotIn(
            "creative", grant("new", "mc-image281-rig2-4090-1g")["image_features"]
        )
        public = grant("new", key)
        self.assertIn("creative", public["image_features"])
        self.assertEqual(public["image_pro_configuration"], key)
        self.assertTrue(
            c.image_runtime_config(host, dict(spec, template_qualification=public))
        )
        self.assertFalse(
            c.image_runtime_config(
                host,
                dict(spec, template_qualification=public, gpu_uuids=["one", "two"]),
            )
        )
        self.assertFalse(
            c.image_runtime_config(
                host, dict(spec, template_qualification=public, memory_mb=16384)
            )
        )
        self.assertFalse(
            c.image_runtime_config("rig3", dict(spec, template_qualification=public))
        )
        policy["temporary"] = ["new"]
        policy["expires"] = 1
        self.assertEqual(grant("new", key), raw)
        del policy["temporary"], policy["expires"]
        policy["profiles"] = []
        self.assertEqual(grant("new", key), raw)

    def test_quality_warning(self):
        self.assertIn("Short edge", library.quality(Image.new("RGB", (32, 32))))

    def test_merge_preserves_canvas_and_conflicts(self):
        dest, _path, body = self.transfer(selection=[self.items[0]["id"]])
        original = copy.deepcopy(self.doc)
        original.update(version=0, creative={"schema": 1, "items": [self.items[0]]})
        result = dest.save(original)
        merge = dict(
            body, confirm=True, merge={"id": result["id"], "version": result["version"]}
        )
        updated = dest.archive(merge, "import")
        saved = dest.project(updated["id"])
        self.assertEqual(saved["layers"], original["layers"])
        self.assertEqual(
            [x["name"] for x in saved["creative"]["items"]], ["Ref0", "Ref0-2"]
        )
        self.assertEqual(
            saved["creative"]["items"][1]["versions"], self.items[0]["versions"]
        )
        self.assertFalse(saved["missing"])
        with self.assertRaises(ValueError):
            dest.archive(merge, "import")
        self.assertEqual(dest.project(updated["id"]), saved)

    def test_confused_scope_and_essential_downgrade(self):
        for selection in (None, [], ["invalid"]):
            with self.assertRaises(ValueError):
                self.transfer(selection=selection)
        with self.assertRaisesRegex(ValueError, "Pro"):
            studio.Store(
                self.store.base, app, [studio.FLUX], features=["portable"]
            ).project(self.doc["id"])
        dest, _path, body = self.transfer()
        dest.features = frozenset(["portable"])
        with self.assertRaisesRegex(ValueError, "Pro"):
            dest.archive(dict(body, confirm=True), "import")
        self.assertEqual(list(dest.root.glob("*.png")), [])
