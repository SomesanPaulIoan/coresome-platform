#!/usr/bin/env bash
set -Eeuo pipefail

# Pull verified signed customer-runtime images onto all four rigs without
# restarting Docker, agents, miners or customer workloads.
#
# Usage: distribute-customer-images.sh <signed-registry-reference> [...]

[[ $# -ge 1 ]] || {
  echo "usage: $0 <signed-registry-reference> [...]" >&2
  exit 2
}

registry_prefix=${CORESOME_REGISTRY_BIND:-100.106.202.56}:${CORESOME_REGISTRY_PORT:-9500}
for reference in "$@"; do
  [[ ${reference} =~ ^${registry_prefix}/(phase2b2|phase3b|phase3d|phase5s)/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$ ]] || {
    echo "invalid signed customer-image reference: ${reference}" >&2
    exit 2
  }
done

cosign=${CORESOME_COSIGN:-/opt/coresome-security-tools/cosign}
cosign_public_key=${CORESOME_COSIGN_PUBLIC_KEY:-/etc/coresome-registry/signing/cosign.pub}
if ! sudo -n test -x "${cosign}" || ! sudo -n test -r "${cosign_public_key}"; then
  echo "cosign verification tools are unavailable; refusing unverified distribution" >&2
  exit 1
fi

for reference in "$@"; do
  sudo -n env \
    DOCKER_CONFIG=/etc/coresome-agent/registry-config \
    SSL_CERT_FILE=/etc/coresome-registry/tls/ca.crt \
    "${cosign}" verify-attestation \
      --key "${cosign_public_key}" \
      --insecure-ignore-tlog=true \
      --type spdxjson \
      "${reference}" >/dev/null
  sudo -n env \
    DOCKER_CONFIG=/etc/coresome-agent/registry-config \
    SSL_CERT_FILE=/etc/coresome-registry/tls/ca.crt \
    "${cosign}" verify \
      --key "${cosign_public_key}" \
      --insecure-ignore-tlog=true \
      "${reference}" >/dev/null
done

rig1_host=${CORESOME_RIG1_HOST:-100.121.132.6}
rig1_user=${CORESOME_RIG1_USER:-paul-ioan-somesan-rig-ai-1}
rig2_host=${CORESOME_RIG2_HOST:-100.106.202.56}
rig2_user=${CORESOME_RIG2_USER:-paul-ioan-somesan-rig-ai-2}
rig3_host=${CORESOME_RIG3_HOST:-100.123.210.104}
rig3_user=${CORESOME_RIG3_USER:-paul-ioan-somesan-rig-ai-3}
rig4_host=${CORESOME_RIG4_HOST:-100.80.13.40}
rig4_user=${CORESOME_RIG4_USER:-paul-ioan-somesan-rig-ai-4}
identity=${CORESOME_RIG_SSH_KEY:-${HOME}/.ssh/pcg-rig-audit-ed25519}

pull_local() {
  local reference=$1
  if [[ $(hostname -s) == "${rig2_user}" ]]; then
    sudo -n docker --config /etc/coresome-agent/registry-config pull "${reference}" >/dev/null
    sudo -n docker image inspect "${reference}" --format '{{.Id}}'
  else
    ssh -n -o BatchMode=yes -o StrictHostKeyChecking=yes -i "${identity}" \
      "${rig2_user}@${rig2_host}" \
      "sudo -n docker --config /etc/coresome-agent/registry-config pull '${reference}' >/dev/null && sudo -n docker image inspect '${reference}' --format '{{.Id}}'"
  fi
}

pull_remote() {
  local host=$1 user=$2 reference=$3
  ssh -n -o BatchMode=yes -o StrictHostKeyChecking=yes -i "${identity}" \
    "${user}@${host}" \
    "sudo -n docker --config /etc/coresome-agent/registry-config pull '${reference}' >/dev/null && sudo -n docker image inspect '${reference}' --format '{{.Id}}'"
}

for reference in "$@"; do
  printf 'IMAGE %s\n' "${reference}"
  printf 'rig1 %s\n' "$(pull_remote "${rig1_host}" "${rig1_user}" "${reference}")"
  printf 'rig2 %s\n' "$(pull_local "${reference}")"
  printf 'rig3 %s\n' "$(pull_remote "${rig3_host}" "${rig3_user}" "${reference}")"
  printf 'rig4 %s\n' "$(pull_remote "${rig4_host}" "${rig4_user}" "${reference}")"
done
