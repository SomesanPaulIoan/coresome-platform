"""Caddy's Docker bridge can appear after systemd starts the public sockets."""

import configparser
from pathlib import Path
import unittest

from scripts.phase2c1.relay_targets import targets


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

    def test_legacy_relays_follow_caddy_and_only_use_the_fixed_tls_ports(self):
        for ip in ("172.18.0.2", "172.18.0.4"):
            self.assertEqual(
                targets(f"true zle-prod caddy 1 172.18.0.1 {ip}\n"),
                {
                    "public-edge-v4": f"{ip}:8443",
                    "public-jupyter-v4": f"{ip}:9445",
                    "public-jupyter-v6": f"{ip}:9445",
                },
            )

    def test_legacy_relays_reject_unexpected_identity_or_address(self):
        for metadata in (
            "", "false zle-prod caddy 1 172.18.0.1 172.18.0.2",
            "true zle-prod app 1 172.18.0.1 172.18.0.2",
            "true zle-prod caddy 2 172.18.0.1 172.18.0.2",
            "true zle-prod caddy 1 172.18.0.1 172.18.0.1",
            "true zle-prod caddy 1 172.18.0.1 127.0.0.1",
            "true zle-prod caddy 1 172.18.0.1 172.18.0.2:22",
        ):
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                targets(metadata)
