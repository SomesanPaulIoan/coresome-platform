#!/usr/bin/env bash
set -Eeuo pipefail

# Add only the two private browser-workspace TCP mappings. The gateway performs
# trusted TLS termination itself using the Tailscale-issued certificate.
# Existing agent and commercial Serve mappings must remain unchanged.

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

tailscale_bin=${CORESOME_TAILSCALE_BIN:-/opt/cloudgaming-tailscale/tailscale}
tailscale_socket=${CORESOME_TAILSCALE_SOCKET:-/run/cloudgaming-tailscale/tailscaled.sock}
agent_port=${CORESOME_AGENT_TAILNET_PORT:-9443}
agent_target=${CORESOME_AGENT_TARGET:-127.0.0.2:29443}
commercial_port=${CORESOME_COMMERCIAL_TAILNET_PORT:-8443}
commercial_target=${CORESOME_COMMERCIAL_TARGET:-127.0.0.3:29480}
workspace_port=${CORESOME_WORKSPACE_TAILNET_PORT:-9444}
workspace_target=${CORESOME_WORKSPACE_TARGET:-127.0.0.7:29481}
jupyter_port=${CORESOME_JUPYTER_TAILNET_PORT:-9445}
jupyter_target=${CORESOME_JUPYTER_TARGET:-127.0.0.8:29482}

[[ -x ${tailscale_bin} && -S ${tailscale_socket} ]] || {
  echo "existing Tailscale daemon is unavailable" >&2; exit 1
}

for port in "${workspace_port}" "${jupyter_port}"; do
  [[ ${port} =~ ^[0-9]+$ && ${port} -ge 1024 && ${port} -le 65535 ]] || {
    echo "invalid workspace Serve port: ${port}" >&2
    exit 1
  }
done

current=$("${tailscale_bin}" --socket="${tailscale_socket}" serve status --json)
python3 - "${current}" \
  "${agent_port}" "${agent_target}" \
  "${commercial_port}" "${commercial_target}" \
  "${workspace_port}" "${workspace_target}" \
  "${jupyter_port}" "${jupyter_target}" <<'PY'
import json
import sys

config = json.loads(sys.argv[1])
(
    agent_port,
    agent_target,
    commercial_port,
    commercial_target,
    workspace_port,
    workspace_target,
    jupyter_port,
    jupyter_target,
) = sys.argv[2:]
tcp = config.get("TCP", {})
if tcp.get(agent_port, {}).get("TCPForward") != agent_target:
    raise SystemExit("existing agent Serve mapping does not match baseline")
if tcp.get(commercial_port, {}).get("TCPForward") != commercial_target:
    raise SystemExit("existing commercial Serve mapping does not match baseline")
for port, target in (
    (workspace_port, workspace_target),
    (jupyter_port, jupyter_target),
):
    entry = tcp.get(port)
    if entry is not None and entry != {"TCPForward": target}:
        raise SystemExit(f"Serve port {port} is already used by another mapping")
if config.get("Web") or config.get("AllowFunnel"):
    raise SystemExit("unexpected public Web/Funnel configuration; refusing to modify")
PY

for mapping in \
  "${workspace_port}:${workspace_target}" \
  "${jupyter_port}:${jupyter_target}"; do
  port=${mapping%%:*}
  target=${mapping#*:}
  if ! python3 - "${current}" "${port}" <<'PY'
import json
import sys
raise SystemExit(0 if sys.argv[2] in json.loads(sys.argv[1]).get("TCP", {}) else 1)
PY
  then
    "${tailscale_bin}" --socket="${tailscale_socket}" serve --bg \
      --tcp="${port}" "tcp://${target}" >/dev/null
  fi
done

updated=$("${tailscale_bin}" --socket="${tailscale_socket}" serve status --json)
python3 - "${updated}" \
  "${agent_port}" "${agent_target}" \
  "${commercial_port}" "${commercial_target}" \
  "${workspace_port}" "${workspace_target}" \
  "${jupyter_port}" "${jupyter_target}" <<'PY'
import json
import sys

config = json.loads(sys.argv[1])
expected = {
    sys.argv[2]: sys.argv[3],
    sys.argv[4]: sys.argv[5],
    sys.argv[6]: sys.argv[7],
    sys.argv[8]: sys.argv[9],
}
tcp = config.get("TCP", {})
for port, target in expected.items():
    if tcp.get(port, {}).get("TCPForward") != target:
        raise SystemExit(f"Serve mapping {port} failed validation")
if config.get("Web") or config.get("AllowFunnel"):
    raise SystemExit("public Web/Funnel exposure detected")
PY

printf 'GATEWAY_TAILSCALE_SERVE_READY workspace=%s jupyter=%s public=false\n' \
  "${workspace_port}" "${jupyter_port}"
