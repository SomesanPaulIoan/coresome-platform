#!/usr/bin/env bash
set -Eeuo pipefail

# VPS-only cleanup for start-vps-staging.sh. The state directory is retained
# for evidence review unless an exact, verified staging path is supplied to
# the separate cleanup step.

[[ ${EUID} -eq 0 ]] || { echo "run as root on the Coresome VPS" >&2; exit 1; }
state_dir=${1:?state directory is required}
[[ ${state_dir} == /var/tmp/coresome-phase3b-staging.* && -d ${state_dir} ]] || {
  echo "invalid staging state path" >&2
  exit 2
}
for unit in coresome-phase3b-staging-gateway.service coresome-phase3b-staging-commercial.service; do
  if systemctl is-active --quiet "${unit}"; then
    systemctl stop "${unit}"
  fi
done
echo "PHASE3B_STAGING_STOPPED state=${state_dir}"
