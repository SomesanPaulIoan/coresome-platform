"""Caddy's Docker bridge can appear after systemd starts the public sockets."""

import configparser
from pathlib import Path
import unittest


UNITS = Path(__file__).resolve().parents[1] / "systemd"


class PublicBridgeSockets(unittest.TestCase):
    def test_early_bind_preserves_exact_bridge_and_relay(self):
        for name, port, target in (
            ("commercial", 29484, "commercial"),
            ("workspace", 29485, "workspace"),
            ("jupyter-bridge", 29486, "jupyter"),
        ):
            with self.subTest(name=name):
                unit = configparser.ConfigParser(interpolation=None)
                unit.read(UNITS / f"coresome-public-{name}.socket")
                listener = unit["Socket"]
                self.assertEqual(listener["ListenStream"], f"172.18.0.1:{port}")
                self.assertTrue(listener.getboolean("FreeBind"))
                self.assertEqual(
                    listener["Service"], f"coresome-public-proxyd@{target}.service"
                )
                self.assertEqual(unit["Install"]["WantedBy"], "sockets.target")
