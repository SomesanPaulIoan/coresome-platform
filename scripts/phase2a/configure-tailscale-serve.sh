#!/usr/bin/env bash
set -Eeuo pipefail

# Expose only the mTLS agent API through the existing userspace Tailscale node.
# No public Funnel, DNS record, TLS certificate, reverse proxy, or firewall
# change is made. The script refuses to replace an existing Serve configuration.

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

tailscale_bin=${CORESOME_TAILSCALE_BIN:-/opt/cloudgaming-tailscale/tailscale}
tailscale_socket=${CORESOME_TAILSCALE_SOCKET:-/run/cloudgaming-tailscale/tailscaled.sock}
tailnet_port=${CORESOME_AGENT_TAILNET_PORT:-9443}
local_port=${CORESOME_AGENT_LOCAL_PORT:-29443}

[[ -x ${tailscale_bin} && -S ${tailscale_socket} ]] || {
  echo "existing Tailscale daemon is unavailable" >&2
  exit 1
}
[[ ${tailnet_port} =~ ^[0-9]+$ && ${local_port} =~ ^[0-9]+$ ]] || {
  echo "invalid ports" >&2
  exit 1
}

current=$("${tailscale_bin}" --socket="${tailscale_socket}" serve status --json)
if [[ ${current} != "{}" ]]; then
  echo "existing Tailscale Serve configuration is not empty; refusing to modify it" >&2
  exit 1
fi

"${tailscale_bin}" --socket="${tailscale_socket}" serve --bg \
  --tcp="${tailnet_port}" "tcp://127.0.0.1:${local_port}" >/dev/null

updated=$("${tailscale_bin}" --socket="${tailscale_socket}" serve status --json)
python3 - "${updated}" "${tailnet_port}" "${local_port}" <<'PY'
import json
import sys

config = json.loads(sys.argv[1])
port = sys.argv[2]
target = f"tcp://127.0.0.1:{sys.argv[3]}"
matches = []
for sections in config.values():
    if not isinstance(sections, dict):
        continue
    tcp = sections.get("TCP")
    if isinstance(tcp, dict) and port in tcp and tcp[port] == target:
        matches.append(port)
if matches != [port]:
    raise SystemExit("Tailscale Serve mapping validation failed")
PY

printf 'TAILSCALE_SERVE_READY tailnet_port=%s target=127.0.0.1:%s public=false\n' \
  "${tailnet_port}" "${local_port}"
