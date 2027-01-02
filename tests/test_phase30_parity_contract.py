from dataclasses import replace
import hashlib
import unittest

from coresome import creator_parity as c
from coresome import creator_capabilities as caps


def fixture(shape, runtime="e"*64):
    scope = c.fingerprint(shape, runtime)
    takes = tuple(c.Observation(scope, p, "fp16" if p.model == c.TINY else "bf16",
                                hashlib.sha256(repr(p).encode()).hexdigest(), True, True, True)
                  for p in c.profiles(shape))
    return c.Review(scope, takes, "a"*64, True, True, True, True, True)


def tests_for(*shapes):
    return {shape: ("e"*64, fixture(shape)) for shape in shapes}


class CandidateContract(unittest.TestCase):
    def test_scoped_pins(self):
        for shape in c.CANDIDATES:
            self.assertFalse(c.issues(shape, "c"*64, fixture(shape, "c"*64)))
            self.assertTrue(c.issues(shape, "a"*64, fixture(shape, "c"*64)))
            self.assertTrue(c.issues(shape, "a"*64, None))
        self.assertNotEqual(c.fingerprint(c.PAIR, "a"*64), c.fingerprint(c.TRIO, "a"*64))
        for k in (c.PAIR._replace(host="rig4"), c.ADA._replace(boards=4), c.SINGLE._replace(boards=True)):
            with self.assertRaises(ValueError):
                c.profiles(k)
        self.assertEqual(c.recommend({}), {})

    def test_no_catalog_change(self):
        for shape in (c.ADA, c.PAIR, c.TRIO):
            self.assertFalse(any((s.host, s.count) == (shape.host, shape.boards)
                                 for s in caps.PRO_WORKSPACES))
        self.assertEqual({s.count for s in caps.PRO_WORKSPACES}, {4, 5})

    def test_all_or_nothing(self):
        for shape in c.CANDIDATES:
            for index in range(len(c.profiles(shape))):
                record = fixture(shape)
                partial = replace(record, takes=record.takes[:index]+record.takes[index+1:])
                self.assertTrue(c.issues(shape, "e"*64, partial))

    def test_exact_inputs(self):
        self.assertIs(c.profiles(c.ADA), c.profiles(c.PAIR))
        self.assertIs(c.profiles(c.PAIR), c.profiles(c.TRIO))
        self.assertIs(c.profiles(c.SUPER), c.profiles(c.SINGLE))
        self.assertEqual({p.model for p in c.PRO}, {c.TINY, c.CAT, c.TEXT, c.IMAGE})
        self.assertEqual({p.input for p in c.PRO if p.model == c.TEXT}, {"text"})
        self.assertEqual({p.input for p in c.PRO if p.model == c.IMAGE}, {"image"})
        for p in c.ESSENTIAL:
            for candidate in (c.SUPER, c.SINGLE):
                self.assertIn(p.pictures, caps.COMPACT_NATIVE[candidate.gpu][p.width, p.height])

    def test_no_cross_machine_credit_or_shortcuts(self):
        r = fixture(c.PAIR)
        last = r.takes[-1]
        for extra in (dict(precision="fp8"), dict(scope=fixture(c.TRIO).scope), dict(receipt="a"*20),
                      dict(accepted=False), dict(cleaned=False), dict(complete=False),
                      dict(profile=replace(last.profile, steps=16)),
                      dict(profile=replace(last.profile, pictures=17)),
                      dict(profile=replace(last.profile, width=1280, height=720))):
            self.assertTrue(c.issues(c.PAIR, "e"*64, replace(r, takes=r.takes[:-1]+(replace(last, **extra),))))

    def test_no_unreleased_peers(self):
        for field in ("operational", "rights", "security", "approved", "rotation_accepted", "switch_receipt"):
            partial = replace(fixture(c.ADA), **{field: None})
            groups = tests_for(c.PAIR, c.TRIO)
            groups[c.ADA] = ("e"*64, partial)
            self.assertEqual(c.recommend(groups), {})

    def test_prefer_pair_then_validated_fallback(self):
        data = tests_for(*c.CANDIDATES)
        self.assertEqual(c.recommend(data), {"Essential": (c.SUPER, c.SINGLE), "Pro": (c.ADA, c.PAIR)})
        data[c.PAIR] = ("e"*64, replace(fixture(c.PAIR), takes=fixture(c.PAIR).takes[:-1]))
        self.assertEqual(c.recommend(data)["Pro"], (c.ADA, c.TRIO))
        del data[c.TRIO]
        self.assertNotIn("Pro", c.recommend(data))
        del data[c.SUPER]
        self.assertEqual(c.recommend(data), {})


class ObservationTables(unittest.TestCase):
    def test_check_published(self):
        from scripts.phase30parity import matrix as m
        for filename, table in m.reports().items():
            self.assertEqual((m.HD / filename).read_text(), table)

    def test_no_diagnostic_credit_and_no_time_projection(self):
        from scripts.phase30parity import matrix as m
        rows = list(m.trials())
        self.assertEqual(len(rows), 36)
        self.assertTrue(all(r["decoded"] in (16, 17) and r["generation_s"] is None for r in rows))
        self.assertEqual({r["host"] for r in rows if r["model"] == c.TEXT}, {"rig4"})
        self.assertTrue(all(r["denoise_s"] < r["denoise_decode_encode_s"] for r in rows))

    def test_revision_and_edition_consistency(self):
        from scripts.phase30parity import matrix as m
        register = m.read(m.HD / "weights.json")
        for model, publisher in [(c.CAT, "meituan-longcat/LongCat-Video"),
                                 (c.TINY, "Comfy-Org/Wan-2.2"),
                                 (c.IMAGE, "Wan-AI/Wan2.2-I2V-A14B"),
                                 (c.TEXT, "Wan-AI/Wan2.2-T2V-A14B")]:
            self.assertEqual(register[publisher]["revision"], c.REVISIONS[model])
        self.assertEqual(len(list(m.targets())), 23)
        self.assertEqual(len(list(m.legacy())), 6)
        self.assertEqual(len(list(m.essential())), 20)
        self.assertTrue(any("rejected" in r["outcome"] for r in m.essential()))
