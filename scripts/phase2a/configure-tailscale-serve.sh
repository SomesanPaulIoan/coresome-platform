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
local_bind=${CORESOME_AGENT_BIND:-127.0.0.2}

[[ -x ${tailscale_bin} && -S ${tailscale_socket} ]] || {
  echo "existing Tailscale daemon is unavailable" >&2
  exit 1
}
[[ ${tailnet_port} =~ ^[0-9]+$ && ${local_port} =~ ^[0-9]+$ ]] || {
  echo "invalid ports" >&2
  exit 1
}
[[ ${local_bind} =~ ^127\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$ ]] || {
  echo "Serve target must use an explicit loopback address" >&2
  exit 1
}

current=$("${tailscale_bin}" --socket="${tailscale_socket}" serve status --json)
if [[ ${current} != "{}" ]]; then
  python3 - "${current}" "${tailnet_port}" "${local_port}" "${local_bind}" <<'PY'
import json
import sys

config = json.loads(sys.argv[1])
port = sys.argv[2]
target = f"{sys.argv[4]}:{sys.argv[3]}"
entry = config.get("TCP", {}).get(port)
if set(config) != {"TCP"} or entry != {"TCPForward": target} or len(config["TCP"]) != 1:
    raise SystemExit("existing Tailscale Serve configuration is not the expected mapping")
PY
  printf 'TAILSCALE_SERVE_READY tailnet_port=%s target=%s:%s public=false existing=true\n' \
    "${tailnet_port}" "${local_bind}" "${local_port}"
  exit 0
fi

"${tailscale_bin}" --socket="${tailscale_socket}" serve --bg \
  --tcp="${tailnet_port}" "tcp://${local_bind}:${local_port}" >/dev/null

updated=$("${tailscale_bin}" --socket="${tailscale_socket}" serve status --json)
python3 - "${updated}" "${tailnet_port}" "${local_port}" "${local_bind}" <<'PY'
import json
import sys

config = json.loads(sys.argv[1])
port = sys.argv[2]
target = f"{sys.argv[4]}:{sys.argv[3]}"
entry = config.get("TCP", {}).get(port)
if not isinstance(entry, dict) or entry.get("TCPForward") != target:
    raise SystemExit("Tailscale Serve mapping validation failed")
PY

printf 'TAILSCALE_SERVE_READY tailnet_port=%s target=%s:%s public=false\n' \
  "${tailnet_port}" "${local_bind}" "${local_port}"
