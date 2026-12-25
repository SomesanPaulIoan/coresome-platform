#!/usr/bin/env bash
set -Eeuo pipefail

# Install stable IPv4 resolvers on the Rig 2 operational uplink without
# touching addresses, routes, Tailscale, systemd-resolved or networkd.
#
# The provider-supplied 100.100.0.1/1 servers intermittently degraded and
# prevented external monitoring and Purelymail SMTP hostname resolution.
# The runtime resolver is switched immediately; the atomic Netplan edit makes
# the same setting persistent for the next boot.

[[ ${EUID} -eq 0 ]] || {
  echo "run as root" >&2
  exit 1
}

interface=${1:-eno1}
netplan_file=${2:-/etc/netplan/50-cloud-init.yaml}
read -r -a resolvers <<< "${CORESOME_OPERATIONAL_DNS:-9.9.9.9 8.8.8.8}"
[[ ${#resolvers[@]} -ge 2 ]] || {
  echo "at least two operational DNS resolvers are required" >&2
  exit 1
}
[[ -s ${netplan_file} ]] || {
  echo "netplan configuration is missing: ${netplan_file}" >&2
  exit 1
}

backup_dir=/var/backups/coresome-network
install -d -m 0700 "${backup_dir}"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
backup=${backup_dir}/$(basename "${netplan_file}").pre-dns-${stamp}

changed=$(python3 - "${netplan_file}" "${backup}" "${interface}" "${resolvers[*]}" <<'PY'
import os
import sys
from pathlib import Path

path = Path(sys.argv[1])
backup = Path(sys.argv[2])
interface = sys.argv[3]
resolvers = sys.argv[4].split()
original = path.read_text(encoding="utf-8")

old = f"    {interface}:\n      dhcp4: true\n"
if old not in original:
    raise SystemExit(f"expected DHCP block for {interface} was not found")

addresses = ", ".join(resolvers)
replacement = (
    f"    {interface}:\n"
    "      dhcp4: true\n"
    "      dhcp4-overrides:\n"
    "        use-dns: false\n"
    "      nameservers:\n"
    f"        addresses: [{addresses}]\n"
)

if replacement in original:
    print("unchanged")
    raise SystemExit(0)

backup.write_text(original, encoding="utf-8")
os.chmod(backup, 0o600)
temporary = path.with_suffix(path.suffix + ".coresome-new")
temporary.write_text(original.replace(old, replacement, 1), encoding="utf-8")
os.chmod(temporary, 0o600)
os.replace(temporary, path)
print(f"changed:{backup}")
PY
)

if [[ ${changed} == changed:* ]]; then
  echo "NETPLAN_UPDATED ${netplan_file} backup=${changed#changed:}"
else
  echo "NETPLAN_ALREADY_CONFIGURED ${netplan_file}"
fi

# Runtime-only change: preserve the existing address, routes and Tailscale.
resolvectl dns "${interface}" "${resolvers[@]}"
resolvectl flush-caches
echo "RUNTIME_DNS_UPDATED interface=${interface} resolvers=${resolvers[*]}"
