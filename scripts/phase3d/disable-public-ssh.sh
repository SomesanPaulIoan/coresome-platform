#!/usr/bin/env bash
set -Eeuo pipefail

# Fail closed: remove public routing and revoke live authorization, while
# preserving browser gateway, stored keys, and deployment metadata.
[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
systemctl disable --now coresome-public-ssh.service >/dev/null 2>&1 || true

python3 - <<'PY'
import json
import os
from pathlib import Path

gateway_path = Path("/etc/coresome-gateway/config.json")
gateway = json.loads(gateway_path.read_text(encoding="utf-8"))
gateway["public_ssh_enabled"] = False
temporary = gateway_path.with_suffix(".json.new")
temporary.write_text(json.dumps(gateway, indent=2, sort_keys=True) + "\n", encoding="utf-8")
os.chmod(temporary, 0o640)
os.replace(temporary, gateway_path)

commercial_path = Path("/etc/coresome-commercial/config.json")
commercial = json.loads(commercial_path.read_text(encoding="utf-8"))
if isinstance(commercial.get("public_ssh"), dict):
    commercial["public_ssh"]["enabled"] = False
temporary = commercial_path.with_suffix(".json.new")
temporary.write_text(json.dumps(commercial, indent=2, sort_keys=True) + "\n", encoding="utf-8")
os.chmod(temporary, 0o640)
os.replace(temporary, commercial_path)
PY
chown root:coresome-gateway /etc/coresome-gateway/config.json
chown root:coresome-commercial /etc/coresome-commercial/config.json
systemctl restart coresome-gateway.service coresome-commercial.service
systemctl is-active --quiet coresome-gateway.service
systemctl is-active --quiet coresome-commercial.service
printf 'PUBLIC_SSH_DISABLED browser_gateway_active=true\n'
