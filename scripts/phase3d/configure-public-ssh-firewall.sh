#!/usr/bin/env bash
set -Eeuo pipefail

# Add or remove a port-scoped connection limiter without flushing, replacing,
# or otherwise changing any existing firewall table or unrelated rule.
#
# Usage: configure-public-ssh-firewall.sh <enable|disable> <port>

action=${1:?enable or disable required}
port=${2:?port required}
chain=CORESOME-PUBLIC-SSH
hashlimit_name=coresome-ssh

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
[[ ${action} == enable || ${action} == disable ]] || {
  echo "action must be enable or disable" >&2
  exit 2
}
[[ ${port} =~ ^[0-9]{4,5}$ ]] || { echo "invalid port" >&2; exit 2; }
(( port >= 1024 && port <= 65535 && port != 29443 && port != 29444 ))

ensure_chain() {
  local tool=$1
  "${tool}" -w -N "${chain}" 2>/dev/null || true
}

if [[ ${action} == enable ]]; then
  for tool in iptables ip6tables; do
    command -v "${tool}" >/dev/null
    ensure_chain "${tool}"
    if ! "${tool}" -w -C "${chain}" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT 2>/dev/null; then
      "${tool}" -w -A "${chain}" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
    fi
    if ! "${tool}" -w -C "${chain}" -m hashlimit --hashlimit-above 30/min \
        --hashlimit-burst 20 --hashlimit-mode srcip \
        --hashlimit-name "${hashlimit_name}" -j DROP 2>/dev/null; then
      "${tool}" -w -A "${chain}" -m hashlimit --hashlimit-above 30/min \
        --hashlimit-burst 20 --hashlimit-mode srcip \
        --hashlimit-name "${hashlimit_name}" -j DROP
    fi
    if ! "${tool}" -w -C "${chain}" -j ACCEPT 2>/dev/null; then
      "${tool}" -w -A "${chain}" -j ACCEPT
    fi
    if ! "${tool}" -w -C INPUT -p tcp --dport "${port}" -j "${chain}" 2>/dev/null; then
      "${tool}" -w -I INPUT 1 -p tcp --dport "${port}" -j "${chain}"
    fi
  done
  printf 'PUBLIC_SSH_FIREWALL_ACTIVE port=%s chain=%s new_connections=30/min burst=20\n' \
    "${port}" "${chain}"
  exit 0
fi

for tool in iptables ip6tables; do
  command -v "${tool}" >/dev/null || continue
  while "${tool}" -w -C INPUT -p tcp --dport "${port}" -j "${chain}" 2>/dev/null; do
    "${tool}" -w -D INPUT -p tcp --dport "${port}" -j "${chain}"
  done
  if "${tool}" -w -S "${chain}" >/dev/null 2>&1; then
    "${tool}" -w -F "${chain}"
    "${tool}" -w -X "${chain}"
  fi
done
printf 'PUBLIC_SSH_FIREWALL_REMOVED port=%s\n' "${port}"
