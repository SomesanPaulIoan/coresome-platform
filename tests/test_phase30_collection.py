"""Integrity checks for the private, offline review room."""
from pathlib import Path
import tempfile
import unittest
import zipfile

from scripts.phase30profile.collection import build, digest, manifest, study_manifest, subpage


class CollectionTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.source = self.root / "Study-01"
        self.source.mkdir()
        self.record = self.source / "SHA256SUMS"
        self.movie = self.source / "take.mp4"
        self.movie.write_bytes(b"fixture")
        self.line = digest(b"fixture") + "  take.mp4\n"
        self.record.write_text(self.line)
        self.expected = {"take.mp4"}

    def archive(self, extra=None):
        with zipfile.ZipFile(self.source.with_suffix(".zip"), "x") as archive:
            for path in (self.movie, self.record):
                archive.write(path, path.name)
            if extra:
                archive.writestr(extra, b"private")

    def test_require_exact_entries(self):
        for body in ("", self.line * 2, self.line[1:], self.line.replace("take", "../take"),
                     self.line.replace("take", "/take"), self.line + self.line.replace("take", "more")):
            with self.subTest(body=body):
                self.record.write_text(body)
                with self.assertRaises(ValueError):
                    manifest(self.source, self.expected)

    def test_detect_changed_media_even_if_rehashed(self):
        self.archive()
        self.assertEqual(study_manifest(self.source, self.expected), {"take.mp4": digest(b"fixture")})
        self.movie.write_bytes(b"changed")
        self.record.write_text(digest(b"changed") + "  take.mp4\n")
        with self.assertRaises(ValueError):
            study_manifest(self.source, self.expected)

    def test_block_symlink_sources(self):
        self.archive()
        self.movie.rename(self.root / "outside")
        self.movie.symlink_to(self.root / "outside")
        with self.assertRaises(ValueError):
            study_manifest(self.source, self.expected)

    def test_block_unlisted_private_key(self):
        self.archive("assignment.json")
        with self.assertRaises(ValueError):
            study_manifest(self.source, self.expected)

    def test_review_page_links_second_group_with_original_ballot_id(self):
        for codes in ("ABC", "AB"):
            before, after = subpage(codes, "0123456789ab" + "0" * 52)
            self.assertNotIn(b"location.hash", before)
            self.assertIn(b'location.hash==="#02"', after)
            self.assertEqual(after.count(b"0123456789ab"), 1)
            self.assertNotIn(b"assignment.json", after)
            self.assertNotIn(b"__CODES__", after)

    def test_preserve_existing_output_and_reject_unpaired_hardware_claims(self):
        dest = self.root / "Review"
        with self.assertRaises(ValueError):
            build(self.root, dest, include_pair=True, include_i2v=False, compact=True)
        self.assertFalse(dest.exists())
        dest.with_suffix(".zip").write_bytes(b"previous")
        with self.assertRaises(ValueError):
            build(self.root, dest, include_i2v=False, compact=True)
        self.assertEqual(dest.with_suffix(".zip").read_bytes(), b"previous")
        self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main()
