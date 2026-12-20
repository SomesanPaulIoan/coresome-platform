from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "phase5" / "configure-coresome-domain.sh"


class DomainMigrationScriptTests(unittest.TestCase):
    def _run_with_dig(self, a_records: str, aaaa_records: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as temporary:
            fake_dig = Path(temporary) / "dig"
            fake_dig.write_text(
                textwrap.dedent(
                    f"""\
                    #!/usr/bin/env bash
                    set -Eeuo pipefail
                    if [[ "$*" == *" AAAA "* ]]; then
                      printf '%b\\n' {aaaa_records!r}
                    else
                      printf '%b\\n' {a_records!r}
                    fi
                    """
                ),
                encoding="utf-8",
            )
            fake_dig.chmod(fake_dig.stat().st_mode | stat.S_IXUSR)
            environment = os.environ.copy()
            environment["PATH"] = f"{temporary}:{environment.get('PATH', '')}"
            return subprocess.run(
                ["bash", str(SCRIPT)],
                cwd=ROOT,
                env=environment,
                text=True,
                capture_output=True,
                timeout=15,
                check=False,
            )

    def test_cname_chain_names_are_filtered_from_dns_answers(self) -> None:
        result = self._run_with_dig(
            "31.97.46.227\ncoresome.eu.",
            "coresome.eu.\n2a02:4780:41:78d::1",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("DRY_RUN "), result.stdout)
        self.assertIn("public_ip=31.97.46.227", result.stdout)

    def test_parking_address_is_rejected(self) -> None:
        result = self._run_with_dig(
            "2.57.91.91\ncoresome.eu.",
            "coresome.eu.",
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("DNS_NOT_READY host=coresome.eu", result.stderr)
        self.assertIn("actual=2.57.91.91", result.stderr)

    def test_unexpected_aaaa_answer_is_rejected(self) -> None:
        result = self._run_with_dig(
            "31.97.46.227\ncoresome.eu.",
            "coresome.eu.\n2001:db8::1",
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("DNS_AAAA_MISMATCH", result.stderr)
        self.assertIn("actual=2001:db8::1", result.stderr)

    def test_configuration_transform_preserves_gateway_origin_separation(self) -> None:
        source = SCRIPT.read_text(encoding="utf-8")
        marker = (
            'python3 - "${commercial_config}" "${gateway_config}" '
            '"${domain}" "${jupyter_domain}" <<\'PY\'\n'
        )
        code = source.split(marker, 1)[1].split("\nPY\n", 1)[0]
        commercial = {
            "public_origin": "http://100.119.169.43:8443",
            "allowed_origins": ["https://legacy.example"],
            "secure_origins": ["https://legacy.example"],
            "trusted_forwarded_hosts": ["legacy.example"],
            "workspace_origin_map": {
                "http://100.119.169.43:8443": {
                    "terminal": "https://workspace.private.example",
                    "files": "https://workspace.private.example",
                    "jupyter": "https://jupyter.private.example",
                }
            },
            "payments": {
                "enabled": False,
                "webhook_path": "/api/v1/payments/revolut/webhook",
            },
            "email_delivery": {"enabled": False},
            "public_ssh": {"host": "legacy.example", "port": 2222},
            "unrelated_secret_reference": "preserve-me",
        }
        gateway = {
            "workspace_origin": "https://workspace.private.example",
            "workspace_origins": ["https://legacy.example"],
            "jupyter_origin": "https://jupyter.private.example",
            "jupyter_origins": ["https://legacy-jupyter.example"],
            "allow_public_origins": False,
            "unrelated_secret_reference": "preserve-me",
        }
        with tempfile.TemporaryDirectory() as temporary:
            commercial_path = Path(temporary) / "commercial.json"
            gateway_path = Path(temporary) / "gateway.json"
            commercial_path.write_text(json.dumps(commercial), encoding="utf-8")
            gateway_path.write_text(json.dumps(gateway), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    code,
                    str(commercial_path),
                    str(gateway_path),
                    "coresome.eu",
                    "jupyter.coresome.eu",
                ],
                text=True,
                capture_output=True,
                timeout=15,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            updated_commercial = json.loads(commercial_path.read_text(encoding="utf-8"))
            updated_gateway = json.loads(gateway_path.read_text(encoding="utf-8"))

        self.assertIn("https://coresome.eu", updated_commercial["allowed_origins"])
        self.assertIn("https://coresome.eu", updated_commercial["secure_origins"])
        self.assertNotIn("https://jupyter.coresome.eu", updated_commercial["secure_origins"])
        self.assertEqual(
            updated_commercial["workspace_origin_map"]["https://coresome.eu"],
            {
                "terminal": "https://coresome.eu",
                "files": "https://coresome.eu",
                "jupyter": "https://jupyter.coresome.eu",
            },
        )
        self.assertEqual(
            updated_commercial["payments"]["webhook_url"],
            "https://coresome.eu/api/v1/payments/revolut/webhook",
        )
        self.assertFalse(updated_commercial["payments"]["enabled"])
        self.assertEqual(updated_commercial["public_ssh"]["host"], "coresome.eu")
        self.assertEqual(updated_commercial["public_ssh"]["port"], 2222)
        self.assertEqual(updated_commercial["unrelated_secret_reference"], "preserve-me")
        self.assertIn("https://coresome.eu", updated_gateway["workspace_origins"])
        self.assertIn("https://jupyter.coresome.eu", updated_gateway["jupyter_origins"])
        self.assertNotIn("https://coresome.eu", updated_gateway["jupyter_origins"])
        self.assertTrue(updated_gateway["allow_public_origins"])
        self.assertEqual(updated_gateway["unrelated_secret_reference"], "preserve-me")


if __name__ == "__main__":
    unittest.main()
