#!/usr/bin/env bash
set -Eeuo pipefail

# Pull immutable signed application images onto each existing rig. This only
# uses Docker's registry cache and never stops, restarts or prunes a container.
# Usage: distribute-app-images.sh <comfyui@sha256:...> <ollama@sha256:...>

[[ $# -eq 2 ]] || {
  echo "usage: $0 <comfyui-signed-reference> <ollama-signed-reference>" >&2
  exit 2
}
for reference in "$@"; do
  [[ ${reference} =~ ^100\.106\.202\.56:9500/phase3b/(comfyui|ollama)@sha256:[0-9a-f]{64}$ ]] || {
    echo "invalid Phase 3B signed reference: ${reference}" >&2
    exit 2
  }
done

rig1_host=${CORESOME_RIG1_HOST:-100.121.132.6}
rig1_user=${CORESOME_RIG1_USER:-paul-ioan-somesan-rig-ai-1}
rig3_host=${CORESOME_RIG3_HOST:-100.123.210.104}
rig3_user=${CORESOME_RIG3_USER:-paul-ioan-somesan-rig-ai-3}
rig4_host=${CORESOME_RIG4_HOST:-100.80.13.40}
rig4_user=${CORESOME_RIG4_USER:-paul-ioan-somesan-rig-ai-4}
identity=${CORESOME_RIG_SSH_KEY:-${HOME}/.ssh/pcg-rig-audit-ed25519}

pull_local() {
  local reference=$1
  sudo -n docker --config /etc/coresome-agent/registry-config pull "${reference}" >/dev/null
  sudo -n docker image inspect "${reference}" --format '{{.Id}}'
}

pull_remote() {
  local host=$1 user=$2 reference=$3
  ssh -n -o BatchMode=yes -o StrictHostKeyChecking=yes -i "${identity}" \
    "${user}@${host}" \
    "sudo -n docker --config /etc/coresome-agent/registry-config pull '${reference}' >/dev/null && sudo -n docker image inspect '${reference}' --format '{{.Id}}'"
}

printf 'rig2 %s %s\n' "$(pull_local "$1")" "$(pull_local "$2")"
printf 'rig1 %s %s\n' "$(pull_remote "${rig1_host}" "${rig1_user}" "$1")" "$(pull_remote "${rig1_host}" "${rig1_user}" "$2")"
printf 'rig3 %s %s\n' "$(pull_remote "${rig3_host}" "${rig3_user}" "$1")" "$(pull_remote "${rig3_host}" "${rig3_user}" "$2")"
printf 'rig4 %s %s\n' "$(pull_remote "${rig4_host}" "${rig4_user}" "$1")" "$(pull_remote "${rig4_host}" "${rig4_user}" "$2")"
