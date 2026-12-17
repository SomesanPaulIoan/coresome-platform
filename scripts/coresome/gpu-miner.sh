#!/usr/bin/env bash
set -Eeuo pipefail

readonly config=/etc/coresome/mining-gpus.tsv
readonly env_file=/etc/coresome/mining.env
readonly monitor=/usr/local/sbin/coresome-gpu-monitor

usage() {
  cat <<'EOF'
Usage: coresome-gpu-miner <command> [UUID|GROUP]

Commands:
  list                         Show configured GPUs and service state
  status [UUID|GROUP|all]      Show live power, temperature, hashrate, shares
  start UUID                   Enable and start one GPU (persists after reboot)
  stop UUID                    Stop and disable one GPU (persists after reboot)
  start-group GROUP|all|LIST   Enable/start a group or comma-separated UUID list
  stop-group GROUP|all|LIST    Stop/disable a group or comma-separated UUID list

GPU UUIDs are the stable identifiers. A stopped GPU stays disabled after reboot
until start or start-group explicitly enables it.
EOF
}

die() {
  echo "ERROR: $*" >&2
  exit 1
}

require_root() {
  [[ ${EUID} -eq 0 ]] || die "run as root (for example with sudo)"
}

load_env() {
  [[ -r ${env_file} ]] || die "missing ${env_file}"
  set -a
  # shellcheck disable=SC1090
  source "${env_file}"
  set +a
  for key in CORESOME_PEARL_IMAGE CORESOME_PEARL_PROXY CORESOME_PEARL_WALLET CORESOME_PEARL_WORKER; do
    [[ -n ${!key:-} ]] || die "missing ${key} in ${env_file}"
  done
}

lookup() {
  local uuid=$1
  awk -F'|' -v uuid="${uuid}" \
    '!/^#/ && $1 == uuid {print $2 "|" $3 "|" $4; found=1; exit}
     END {if (!found) exit 1}' "${config}"
}

all_uuids() {
  awk -F'|' '!/^#/ && NF >= 4 {print $1}' "${config}"
}

group_uuids() {
  local group=$1
  if [[ ${group} == all ]]; then
    all_uuids
  elif [[ ${group} == GPU-* || ${group} == *,* ]]; then
    local -a requested
    IFS=',' read -r -a requested <<<"${group}"
    local uuid
    for uuid in "${requested[@]}"; do
      lookup "${uuid}" >/dev/null || return 1
    done
    printf '%s\n' "${requested[@]}" | sort -u | awk '!seen[$0]++'
  else
    awk -F'|' -v group="${group}" \
      '!/^#/ && $2 == group {print $1}' "${config}"
  fi
}

unit_for() {
  printf 'coresome-miner@%s.service\n' "$1"
}

container_for() {
  local hex=${1#GPU-}
  printf 'coresome-pearl-%s\n' "${hex:0:8}"
}

start_uuid() {
  local uuid=$1
  lookup "${uuid}" >/dev/null || die "GPU is not configured: ${uuid}"
  systemctl enable --now "$(unit_for "${uuid}")"
}

stop_uuid() {
  local uuid=$1
  lookup "${uuid}" >/dev/null || die "GPU is not configured: ${uuid}"
  systemctl disable --now "$(unit_for "${uuid}")"
}

cmd_run() {
  require_root
  [[ $# -eq 1 ]] || die "run requires exactly one GPU UUID"
  local uuid=$1
  local row group alias power
  row=$(lookup "${uuid}") || die "GPU is not configured: ${uuid}"
  IFS='|' read -r group alias power <<<"${row}"
  load_env
  docker image inspect "${CORESOME_PEARL_IMAGE}" >/dev/null 2>&1 ||
    die "validated image is missing: ${CORESOME_PEARL_IMAGE}"

  local name
  name=$(container_for "${uuid}")
  if docker container inspect "${name}" >/dev/null 2>&1; then
    die "container already exists: ${name}"
  fi

  exec docker run --rm --pull=never \
    --name "${name}" \
    --hostname "${name}" \
    --runtime=nvidia \
    --gpus "device=${uuid}" \
    --log-driver=none \
    --label coresome.managed=true \
    --label "coresome.gpu.uuid=${uuid}" \
    --label "coresome.gpu.alias=${alias}" \
    --label "coresome.group=${group}" \
    "${CORESOME_PEARL_IMAGE}" \
    --proxy "${CORESOME_PEARL_PROXY}" \
    --address "${CORESOME_PEARL_WALLET}" \
    --worker "${CORESOME_PEARL_WORKER}" \
    --gpu-devices all
}

cmd_container_stop() {
  require_root
  [[ $# -eq 1 ]] || die "container-stop requires exactly one GPU UUID"
  local name
  name=$(container_for "$1")
  if docker container inspect "${name}" >/dev/null 2>&1; then
    docker stop --time 15 "${name}" >/dev/null || true
  fi
}

cmd_list() {
  require_root
  printf '%-44s %-8s %-7s %-10s %-10s\n' UUID ALIAS GROUP ACTIVE ENABLED
  while IFS='|' read -r uuid group alias power; do
    [[ -n ${uuid} && ${uuid} != \#* ]] || continue
    active=$(systemctl is-active "$(unit_for "${uuid}")" 2>/dev/null || true)
    enabled=$(systemctl is-enabled "$(unit_for "${uuid}")" 2>/dev/null || true)
    printf '%-44s %-8s %-7s %-10s %-10s\n' \
      "${uuid}" "${alias}" "${group}" "${active:-inactive}" "${enabled:-disabled}"
  done < "${config}"
}

cmd_status() {
  require_root
  "${monitor}"
  "${monitor}" --print "${1:-all}"
}

cmd_group() {
  local action=$1
  local group=$2
  local -a uuids
  mapfile -t uuids < <(group_uuids "${group}")
  [[ ${#uuids[@]} -gt 0 ]] || die "unknown or empty group: ${group}"
  for uuid in "${uuids[@]}"; do
    if [[ ${action} == start ]]; then
      start_uuid "${uuid}"
    else
      stop_uuid "${uuid}"
    fi
  done
}

[[ $# -ge 1 ]] || { usage; exit 2; }
command=$1
shift

case "${command}" in
  run)
    cmd_run "$@"
    ;;
  container-stop)
    cmd_container_stop "$@"
    ;;
  list)
    [[ $# -eq 0 ]] || die "list takes no arguments"
    cmd_list
    ;;
  status)
    [[ $# -le 1 ]] || die "status takes at most one UUID or group"
    cmd_status "${1:-all}"
    ;;
  start)
    require_root
    [[ $# -eq 1 ]] || die "start requires one GPU UUID"
    start_uuid "$1"
    ;;
  stop)
    require_root
    [[ $# -eq 1 ]] || die "stop requires one GPU UUID"
    stop_uuid "$1"
    ;;
  start-group)
    require_root
    [[ $# -eq 1 ]] || die "start-group requires one group, all, or UUID list"
    cmd_group start "$1"
    ;;
  stop-group)
    require_root
    [[ $# -eq 1 ]] || die "stop-group requires one group, all, or UUID list"
    cmd_group stop "$1"
    ;;
  -h|--help|help)
    usage
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac

