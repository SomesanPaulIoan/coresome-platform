"""Playback is a one-file backport. Test activation and rollback without a live gateway."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.studio_playback import release


class PlaybackRelease(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.previous = self.root / release.BASE
        self.previous.mkdir()
        self.current = self.root / "current"
        self.current.symlink_to(self.previous)
        self.target = self.root / "studio-playback-123456789abc"
        self.target.mkdir()

        def mock(obj, name, **options):
            ctx = patch.object(obj, name, **options)
            self.addCleanup(ctx.stop)
            return ctx.start()

        mock(release.EDGE, "GATEWAY", new=self.root)
        mock(release.EDGE, "GATEWAY_FILES", new=())
        mock(release, "digest", return_value="a" * 64)
        self.hashes = mock(release, "hashes", side_effect=lambda path:
                           release.PINNED if path == self.previous else {**release.PINNED, release.EDITOR: "a" * 64})
        mock(release.site, "verify_backup", return_value={})
        self.work = mock(release.site.docs, "active_work", return_value={"gpu_claims": 0, "active_instances": 0})
        self.guard = mock(release, "idle")
        mock(release.workspace, "protected_state", return_value=(["a", "b", "c", "d"], {}, {}))
        self.health = mock(release, "check_live", return_value={})
        self.install = mock(release.EDGE, "install_gateway", return_value=(self.previous, self.target))
        self.activate = mock(release, "activate", side_effect=self.switch)

    def switch(self, target):
        self.current.unlink()
        self.current.symlink_to(target)

    def deploy(self, apply=True):
        return release.deploy("123456789abc", "a" * 64, apply)

    def test_existing_rental_blocks_activation(self):
        self.work.return_value = {"gpu_claims": 4, "active_instances": 1}
        self.assertFalse(self.deploy(False)["activated"])
        with self.assertRaises(RuntimeError):
            self.deploy()
        self.install.assert_not_called()
        self.activate.assert_not_called()

    def test_changed_predecessor_blocks_staging(self):
        self.hashes.side_effect = lambda _: {}
        with self.assertRaises(RuntimeError):
            self.deploy()
        self.install.assert_not_called()

    def test_recheck_before_switch(self):
        self.guard.side_effect = [None, RuntimeError("New connection")]
        with self.assertRaises(RuntimeError):
            self.deploy()
        self.activate.assert_not_called()

    def test_rollback_on_failed_probe(self):
        self.health.side_effect = [{}, RuntimeError("Unexpected response")]
        with self.assertRaises(RuntimeError):
            self.deploy()
        self.assertEqual(self.current.resolve(), self.previous)
        self.assertEqual(self.activate.call_count, 2)

    def test_only_editor_activated(self):
        self.assertEqual(self.deploy()["activated"], self.target.name)
        self.assertEqual(release.EDGE.GATEWAY_FILES, (release.EDITOR,))
        self.assertEqual(self.current.resolve(), self.target)

    def test_idle_socket_required_for_waiter(self):
        with patch.object(release.workspace, "require_idle_gateway",
                          side_effect=RuntimeError("established customer connections")):
            self.assertFalse(release.deploy("123456789abc", "a" * 64, False, True)["idle"])
        self.activate.assert_not_called()


class DrainWindow(unittest.TestCase):
    def test_busy_then_idle(self):
        from scripts.studio_playback import rollout
        receipt = {"activated": "studio-playback-123456789abc", "sha256": "a" * 64}
        with patch.object(rollout, "remote", side_effect=[{"idle": False}, {"idle": True}, receipt]) as ssh, \
                patch.object(rollout.time, "sleep") as sleep, patch.object(rollout.subprocess, "run") as backup, \
                patch("builtins.print"):
            rollout.run("123456789abc", "a" * 64, 10)
            sleep.assert_called_once_with(60)
            backup.assert_called_once()
            self.assertEqual([call.args[-1] for call in ssh.call_args_list],
                             ["--availability", "--availability", "--deploy"])

    def test_expired_window_never_switches(self):
        from scripts.studio_playback import rollout
        with patch.object(rollout, "remote", return_value={"idle": True}) as ssh, \
                patch.object(rollout.time, "monotonic", side_effect=[0, 1, 200]), \
                patch.object(rollout.subprocess, "run"), patch("builtins.print"):
            with self.assertRaises(TimeoutError):
                rollout.run("123456789abc", "a" * 64, 1)
            ssh.assert_called_once_with("123456789abc", "a" * 64, "--availability")
