#!/usr/bin/env bash
set -Eeuo pipefail

# Configure and apply the mandatory Coresome customer egress policy on a rig.
# Usage: configure-agent-egress-policy.sh <immutable-source-directory>

source_dir=${1:?source directory required}
[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ -s /etc/coresome-agent/config.json ]] || {
  echo "agent configuration is missing" >&2
  exit 1
}
[[ -r ${source_dir}/scripts/phase2a/apply-agent-network-policy.py ]] || {
  echo "network policy helper is missing" >&2
  exit 1
}
install -d -m 0700 /var/backups/coresome-agent
install -m 0644 "${source_dir}/scripts/phase2a/apply-agent-network-policy.py" \
  /var/tmp/coresome-apply-agent-network-policy.py
install -m 0755 /var/tmp/coresome-apply-agent-network-policy.py \
  /usr/local/sbin/coresome-apply-network-policy
python3 -c 'import pathlib; pathlib.Path("/var/tmp/coresome-apply-agent-network-policy.py").unlink(missing_ok=True)'

python3 - <<'PY'
import json
import os
from pathlib import Path

path = Path("/etc/coresome-agent/config.json")
backup = Path("/var/backups/coresome-agent/config-before-egress-policy.json")
original = path.read_bytes()
data = json.loads(original.decode("utf-8"))
if not backup.exists():
    backup.write_bytes(original)
    os.chmod(backup, 0o600)
data.update(
    {
        "iptables_bin": "/usr/sbin/iptables",
        "nft_bin": "/usr/sbin/nft",
        "container_egress_policy_enabled": True,
        "instance_rate_limit_enabled": True,
        "instance_upload_limit_mbps": 250,
        "instance_download_limit_mbps": 1000,
        "egress_deny_cidrs": ["31.97.46.227/32"],
    }
)
temporary = path.with_name(".config.json.egress")
temporary.write_text(
    json.dumps(data, indent=2, sort_keys=True) + "\n",
    encoding="utf-8",
)
os.chmod(temporary, 0o600)
os.replace(temporary, path)
PY

systemctl restart coresome-agent.service
systemctl is-active --quiet coresome-agent.service
/usr/local/sbin/coresome-apply-network-policy
systemctl is-active --quiet coresome-agent.service
printf 'AGENT_EGRESS_POLICY_CONFIGURED host=%s\n' "$(hostname -s)"
