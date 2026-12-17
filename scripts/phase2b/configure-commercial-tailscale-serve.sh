#!/usr/bin/env bash
set -Eeuo pipefail

# Add only the private customer web mapping to the existing userspace Tailscale
# Serve configuration. The existing agent mapping must remain unchanged.

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

tailscale_bin=${CORESOME_TAILSCALE_BIN:-/opt/cloudgaming-tailscale/tailscale}
tailscale_socket=${CORESOME_TAILSCALE_SOCKET:-/run/cloudgaming-tailscale/tailscaled.sock}
agent_port=${CORESOME_AGENT_TAILNET_PORT:-9443}
agent_target=${CORESOME_AGENT_TARGET:-127.0.0.2:29443}
web_port=${CORESOME_COMMERCIAL_TAILNET_PORT:-8443}
web_target=${CORESOME_COMMERCIAL_TARGET:-127.0.0.3:29480}

[[ -x ${tailscale_bin} && -S ${tailscale_socket} ]] || {
  echo "existing Tailscale daemon is unavailable" >&2; exit 1
}
current=$("${tailscale_bin}" --socket="${tailscale_socket}" serve status --json)
python3 - "${current}" "${agent_port}" "${agent_target}" "${web_port}" "${web_target}" <<'PY'
import json
import sys

config = json.loads(sys.argv[1])
agent_port, agent_target, web_port, web_target = sys.argv[2:]
tcp = config.get("TCP", {})
if tcp.get(agent_port, {}).get("TCPForward") != agent_target:
    raise SystemExit("existing agent Serve mapping does not match the validated baseline")
entry = tcp.get(web_port)
if entry is not None and entry != {"TCPForward": web_target}:
    raise SystemExit("the configured commercial port is already used by another mapping")
if config.get("Web") or config.get("AllowFunnel"):
    raise SystemExit("unexpected Web or Funnel configuration; refusing to modify")
PY

if ! python3 - "${current}" "${web_port}" <<'PY'
import json
import sys
config = json.loads(sys.argv[1])
raise SystemExit(0 if sys.argv[2] in config.get("TCP", {}) else 1)
PY
then
  "${tailscale_bin}" --socket="${tailscale_socket}" serve --bg \
    --tcp="${web_port}" "tcp://${web_target}" >/dev/null
fi

updated=$("${tailscale_bin}" --socket="${tailscale_socket}" serve status --json)
python3 - "${updated}" "${agent_port}" "${agent_target}" "${web_port}" "${web_target}" <<'PY'
import json
import sys

config = json.loads(sys.argv[1])
agent_port, agent_target, web_port, web_target = sys.argv[2:]
tcp = config.get("TCP", {})
if tcp.get(agent_port, {}).get("TCPForward") != agent_target:
    raise SystemExit("agent mapping changed unexpectedly")
if tcp.get(web_port, {}).get("TCPForward") != web_target:
    raise SystemExit("commercial mapping validation failed")
if config.get("Web") or config.get("AllowFunnel"):
    raise SystemExit("public Web/Funnel exposure detected")
PY

printf 'COMMERCIAL_TAILSCALE_SERVE_READY tailnet_port=%s target=%s public=false\n' \
  "${web_port}" "${web_target}"
