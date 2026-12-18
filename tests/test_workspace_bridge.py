from __future__ import annotations

import hashlib
import io
import os
import tempfile
import unittest
from pathlib import Path

from coresome import workspace_bridge as bridge


class WorkspaceBridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "workspace"
        self.outside = Path(self.temporary.name) / "outside"
        self.root.mkdir()
        self.outside.mkdir()
        self.original_workspace = bridge.WORKSPACE
        bridge.WORKSPACE = self.root
        self.root_fd = bridge._open_root()

    def tearDown(self) -> None:
        os.close(self.root_fd)
        bridge.WORKSPACE = self.original_workspace
        self.temporary.cleanup()

    def test_rejects_traversal_absolute_escape_and_symlink_following(self) -> None:
        secret = self.outside / "secret.txt"
        secret.write_text("not-customer-workspace", encoding="utf-8")
        (self.root / "escape").symlink_to(secret)
        with self.assertRaisesRegex(bridge.BridgeError, "traversal"):
            bridge._parts("/../outside/secret.txt")
        with self.assertRaises(bridge.BridgeError):
            bridge._list(self.root_fd, "/escape")
        listing = bridge._list(self.root_fd, "/")
        escape = next(
            item for item in listing["entries"] if item["display_name"] == "escape"
        )
        self.assertEqual(escape["type"], "symlink")
        with self.assertRaisesRegex(bridge.BridgeError, "Symbolic links"):
            bridge._copy(self.root_fd, "/escape", "/copied")
        bridge._delete(self.root_fd, "/escape")
        self.assertTrue(secret.is_file())
        self.assertEqual(secret.read_text(encoding="utf-8"), "not-customer-workspace")

    def test_chunked_upload_resumes_verifies_and_streams_ranges(self) -> None:
        content = (b"coresome-workspace-" * 9000) + b"end"
        checksum = hashlib.sha256(content).hexdigest()
        midpoint = len(content) // 2
        first = bridge._upload(
            self.root_fd,
            {
                "upload_id": "a" * 32,
                "path": "/dataset.bin",
                "offset": 0,
                "length": midpoint,
                "expected_size": len(content),
                "final": False,
            },
            io.BytesIO(content[:midpoint]),
        )
        self.assertEqual(first["offset"], midpoint)
        self.assertFalse(first["finalized"])
        status = bridge._upload_status(self.root_fd, "a" * 32)
        self.assertEqual(status["offset"], midpoint)
        final = bridge._upload(
            self.root_fd,
            {
                "upload_id": "a" * 32,
                "path": "/dataset.bin",
                "offset": midpoint,
                "length": len(content) - midpoint,
                "expected_size": len(content),
                "final": True,
                "sha256": checksum,
            },
            io.BytesIO(content[midpoint:]),
        )
        self.assertTrue(final["finalized"])
        self.assertEqual(final["sha256"], checksum)
        self.assertEqual((self.root / "dataset.bin").read_bytes(), content)
        header, descriptor, length = bridge._download(
            self.root_fd,
            {
                "op": "download",
                "path": "/dataset.bin",
                "offset": 17,
                "length": 64,
            },
        )
        try:
            self.assertTrue(header["ok"])
            self.assertEqual(length, 64)
            self.assertEqual(os.read(descriptor, 64), content[17:81])
        finally:
            os.close(descriptor)

    def test_failed_checksum_keeps_partial_for_recovery_and_discard_removes_it(self) -> None:
        with self.assertRaisesRegex(bridge.BridgeError, "checksum"):
            bridge._upload(
                self.root_fd,
                {
                    "upload_id": "b" * 32,
                    "path": "/bad.bin",
                    "offset": 0,
                    "length": 4,
                    "expected_size": 4,
                    "final": True,
                    "sha256": "0" * 64,
                },
                io.BytesIO(b"test"),
            )
        self.assertFalse((self.root / "bad.bin").exists())
        self.assertEqual(
            bridge._upload_status(self.root_fd, "b" * 32)["offset"], 4
        )
        bridge._discard_upload(self.root_fd, "b" * 32)
        self.assertFalse(
            bridge._upload_status(self.root_fd, "b" * 32)["exists"]
        )

    def test_directory_copy_and_bounded_search_do_not_follow_links(self) -> None:
        (self.root / "project" / "nested").mkdir(parents=True)
        (self.root / "project" / "readme.txt").write_text(
            "hello", encoding="utf-8"
        )
        (self.root / "project" / "nested" / "train.py").write_text(
            "print('train')", encoding="utf-8"
        )
        (self.root / "project" / "outside-link").symlink_to(
            self.outside
        )
        with self.assertRaisesRegex(bridge.BridgeError, "Symbolic links"):
            bridge._copy(self.root_fd, "/project", "/project-copy")
        self.assertFalse((self.root / "project-copy").exists())
        bridge._delete(self.root_fd, "/project/outside-link")
        bridge._copy(self.root_fd, "/project", "/project-copy")
        self.assertTrue((self.root / "project-copy" / "nested" / "train.py").is_file())
        found = bridge._search(self.root_fd, "/", "train")
        self.assertEqual(
            [item["path"] for item in found["results"]],
            ["/project/nested/train.py", "/project-copy/nested/train.py"],
        )

    def test_internal_transfer_directory_is_reserved(self) -> None:
        transfers = bridge._transfer_directory(self.root_fd)
        os.close(transfers)
        self.assertEqual(
            bridge._list(self.root_fd, "/")["entries"],
            [],
        )
        with self.assertRaisesRegex(bridge.BridgeError, "internal transfer"):
            bridge._list(
                self.root_fd,
                f"/{bridge.TRANSFER_DIRECTORY}",
            )
        with self.assertRaisesRegex(bridge.BridgeError, "internal transfer"):
            bridge._upload(
                self.root_fd,
                {
                    "upload_id": "c" * 32,
                    "path": f"/{bridge.TRANSFER_DIRECTORY}/escape.bin",
                    "offset": 0,
                    "length": 4,
                    "expected_size": 4,
                    "final": True,
                },
                io.BytesIO(b"test"),
            )
        self.assertFalse(
            (self.root / bridge.TRANSFER_DIRECTORY / "escape.bin").exists()
        )


if __name__ == "__main__":
    unittest.main()
