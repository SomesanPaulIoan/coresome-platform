#!/usr/bin/env bash
set -Eeuo pipefail

usage() {
  cat <<'EOF'
Usage:
  sudo clean-cloudgaming.sh [--dry-run]

Stops and removes the CloudGaming runtime from a Coresome rig. The script:
  - preserves SSH, Tailscale, networking, NVIDIA packages, and Pearl data;
  - stops workers and QEMU, and disables CloudGaming/Vast units;
  - removes old Pearl/Vast containers but keeps the validated Pearl image;
  - repairs the Docker NVIDIA runtime away from the retired Vast shim;
  - removes PCG firewall tables/rules and staging namespaces;
  - removes only identified CloudGaming guest images, caches, and code;
  - keeps encrypted backups, Pearl Monitor data, and unknown directories.

Always run with --dry-run and inspect the output before the first real run.
EOF
}

dry_run=false
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      dry_run=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ ${EUID} -ne 0 ]]; then
  echo "This script must run as root." >&2
  exit 2
fi

host=$(hostname -s)
case "${host}" in
  paul-ioan-somesan-rig-ai-[1-4]) ;;
  *)
    echo "Refusing to run on unexpected host: ${host}" >&2
    exit 1
    ;;
esac

operator=${SUDO_USER:-}
if [[ -z ${operator} || ${operator} == root ]]; then
  operator=$(getent passwd | awk -F: '$3 >= 1000 && $3 < 65534 {print $1; exit}')
fi
operator_home=$(getent passwd "${operator}" | awk -F: '{print $6}')
[[ -d ${operator_home} ]] || {
  echo "Unable to resolve operator home for ${operator}." >&2
  exit 1
}

log() {
  printf '[%s] %s\n' "$(date -u +%FT%TZ)" "$*"
}

run() {
  if [[ ${dry_run} == true ]]; then
    printf 'DRY-RUN:'
    printf ' %q' "$@"
    printf '\n'
  else
    "$@"
  fi
}

remove_path() {
  local path=$1
  [[ -e ${path} || -L ${path} ]] || return 0

  case "${path}" in
    /var/lib/pcg-*|/var/lib/cloudgaming*|\
    /var/tmp/pcg-*|/tmp/pcg-*|\
    /var/tmp/cloudgaming*|/tmp/cloudgaming*|\
    /opt/cloudgaming*|\
    /etc/pcg-*|/etc/cloudgaming*|\
    /etc/systemd/system/pcg*|/etc/systemd/system/cloudgaming*|\
    /etc/systemd/system/*.wants/pcg*|\
    /etc/systemd/system/*.wants/cloudgaming*|\
    /etc/systemd/system/*.wants/private-cloud-gaming*|\
    /etc/systemd/system/*.wants/vast*|\
    /etc/systemd/system/docker.service.d/*vast*|\
    /etc/systemd/system/private-cloud-gaming*|\
    /etc/systemd/user/private-cloud-gaming*|\
    /etc/systemd/system/vast*|\
    /usr/local/sbin/pcg-*|\
    /var/lib/docker-temporarily-renamed|\
    "${operator_home}/private-cloud-gaming"|\
    "${operator_home}"/cloudgaming-*|\
    "${operator_home}"/pcg-*|\
    "${operator_home}"/gpu-rig-agent|\
    "${operator_home}"/gpu-control-center|\
    "${operator_home}"/gpu-control-center-source|\
    "${operator_home}/.cloudgaming-game-library"|\
    "${operator_home}/Steam"|\
    "${operator_home}"/vast-install-debug|\
    "${operator_home}"/vast-bandwidth-tests|\
    "${operator_home}"/vast-backup-*|\
    "${operator_home}"/vast-logs|\
    "${operator_home}"/vast-uninstall.py|\
    "${operator_home}"/vast_host_install.log|\
    "${operator_home}"/vast_host_uninstall.log|\
    "${operator_home}"/vast_machine_id_backup|\
    "${operator_home}"/vastai_install_logs.tar.gz|\
    "${operator_home}"/rig4-dual-vfio-bundle|\
    "${operator_home}"/rig4-dual-vfio-recovery-bundle|\
    "${operator_home}"/evidence-pcg-*|\
    "${operator_home}/.config"/cloudgaming*|\
    "${operator_home}/.config/systemd/user"/cloudgaming*|\
    "${operator_home}/.config/systemd/user"/pcg*|\
    "${operator_home}/.config/systemd/user/"*.wants/cloudgaming*|\
    "${operator_home}/.config/systemd/user/"*.wants/pcg*|\
    "${operator_home}/.config/systemd/user/"*.wants/private-cloud-gaming*|\
    "${operator_home}/.config/systemd/user/"*.wants/vast*|\
    "${operator_home}/.local/lib/cloudgaming") ;;
    *)
      echo "Refusing to remove unverified path: ${path}" >&2
      exit 1
      ;;
  esac

  run rm -rf --one-file-system -- "${path}"
}

log "host=${host} dry_run=${dry_run}"
log "pre-cleanup filesystem"
df -h / /var/lib/docker

if ! systemctl is-enabled --quiet ssh.service &&
   ! systemctl is-enabled --quiet ssh.socket; then
  echo "Refusing to continue: neither ssh.service nor ssh.socket is enabled." >&2
  exit 1
fi
if ! systemctl is-enabled --quiet tailscaled.service ||
   ! systemctl is-active --quiet tailscaled.service; then
  echo "Refusing to continue: tailscaled.service is not enabled and active." >&2
  exit 1
fi

mapfile -t unit_files < <(
  systemctl list-unit-files --type=service --type=timer --no-legend --plain 2>/dev/null |
    awk '$1 ~ /^(pcg-|cloudgaming-|vast|private-cloud-gaming-|private-cloudgaming-)/ {print $1}' | sort -u
)
mapfile -t active_units < <(
  systemctl list-units --all --type=service --type=timer --no-legend --plain 2>/dev/null |
    awk '$1 ~ /^(pcg-|cloudgaming-|vast|private-cloud-gaming-|private-cloudgaming-)/ {print $1}' | sort -u
)
mapfile -t all_units < <(
  printf '%s\n' "${unit_files[@]}" "${active_units[@]}" |
    awk 'NF' | sort -u
)

log "stopping ${#all_units[@]} CloudGaming/Vast units"
for unit in "${all_units[@]}"; do
  [[ ${unit} == *.timer ]] || continue
  log "stop timer ${unit}"
  run systemctl stop "${unit}" || true
done
for unit in "${all_units[@]}"; do
  [[ ${unit} == *.timer ]] && continue
  [[ ${unit} == pcg-windows-profile-volume.service ]] && continue
  log "stop service ${unit}"
  run systemctl stop "${unit}" || true
done

log "stopping encrypted CloudGaming profile mount"
run systemctl stop pcg-windows-profile-volume.service || true

if [[ ${dry_run} == false ]]; then
  mapfile -t qemu_pids < <(pgrep -u "${operator}" -x qemu-system-x86 || true)
  if [[ ${#qemu_pids[@]} -gt 0 ]]; then
    log "terminating ${#qemu_pids[@]} remaining QEMU processes"
    kill -TERM "${qemu_pids[@]}" 2>/dev/null || true
    for _ in {1..30}; do
      pgrep -u "${operator}" -x qemu-system-x86 >/dev/null || break
      sleep 1
    done
    mapfile -t qemu_pids < <(pgrep -u "${operator}" -x qemu-system-x86 || true)
    if [[ ${#qemu_pids[@]} -gt 0 ]]; then
      log "forcing ${#qemu_pids[@]} unresponsive QEMU processes"
      kill -KILL "${qemu_pids[@]}" 2>/dev/null || true
      sleep 2
    fi
  fi
  if pgrep -u "${operator}" -x qemu-system-x86 >/dev/null; then
    echo "QEMU processes remain; refusing to delete guest data." >&2
    exit 1
  fi
fi

for unit in "${all_units[@]}"; do
  log "disable ${unit}"
  run systemctl disable "${unit}" || true
done

operator_uid=$(id -u "${operator}")
user_systemd_runtime="/run/user/${operator_uid}"
declare -a user_control=(
  runuser -u "${operator}" --
  env "XDG_RUNTIME_DIR=${user_systemd_runtime}"
  "DBUS_SESSION_BUS_ADDRESS=unix:path=${user_systemd_runtime}/bus"
  systemctl --user
)
if [[ -S ${user_systemd_runtime}/systemd/private ]]; then
  mapfile -t user_unit_files < <(
    "${user_control[@]}" list-unit-files --type=service --type=timer \
      --no-legend --plain 2>/dev/null |
      awk '$1 ~ /^(pcg-|cloudgaming-|vast|private-cloud-gaming-|private-cloudgaming-)/ {print $1}' | sort -u
  )
  mapfile -t user_active_units < <(
    "${user_control[@]}" list-units --all --type=service --type=timer \
      --no-legend --plain 2>/dev/null |
      awk '$1 ~ /^(pcg-|cloudgaming-|vast|private-cloud-gaming-|private-cloudgaming-)/ {print $1}' | sort -u
  )
  mapfile -t user_units < <(
    printf '%s\n' "${user_unit_files[@]}" "${user_active_units[@]}" |
      awk 'NF' | sort -u
  )
  log "stopping ${#user_units[@]} user CloudGaming/Vast units"
  for unit in "${user_units[@]}"; do
    [[ ${unit} == *.timer ]] || continue
    log "stop user timer ${unit}"
    run "${user_control[@]}" stop "${unit}" || true
  done
  for unit in "${user_units[@]}"; do
    [[ ${unit} == *.timer ]] && continue
    log "stop user service ${unit}"
    run "${user_control[@]}" stop "${unit}" || true
  done
  for unit in "${user_units[@]}"; do
    log "disable user unit ${unit}"
    run "${user_control[@]}" disable "${unit}" || true
  done
fi

if [[ ${dry_run} == false ]]; then
  while IFS= read -r target; do
    [[ -n ${target} ]] || continue
    if mountpoint -q "${target}"; then
      log "unmount ${target}"
      umount "${target}"
    fi
  done < <(findmnt -R -n -o TARGET /var/lib/pcg-windows-catalog 2>/dev/null | sort -r || true)
  if cryptsetup status pcg-windows-profile >/dev/null 2>&1; then
    log "closing pcg-windows-profile LUKS mapping"
    cryptsetup close pcg-windows-profile
  fi
  if [[ -n $(findmnt -R -n -o TARGET /var/lib/pcg-windows-catalog 2>/dev/null || true) ]]; then
    echo "A mount remains beneath /var/lib/pcg-windows-catalog; refusing cleanup." >&2
    exit 1
  fi
fi

log "removing PCG network namespaces"
while IFS= read -r netns; do
  [[ -n ${netns} ]] || continue
  run ip netns del "${netns}" || true
done < <(ip netns list 2>/dev/null | awk '$1 ~ /^pcg-/ {print $1}' | sort -u)

log "removing PCG and retired Vast nftables tables"
if command -v nft >/dev/null 2>&1; then
  while read -r family table; do
    [[ ${table} == pcg_* || ${table} == vast-metadata-filter ]] || continue
    run nft delete table "${family}" "${table}" || true
  done < <(nft list tables 2>/dev/null | awk '{print $2, $3}')
fi

if command -v iptables >/dev/null 2>&1; then
  python3 - "${dry_run}" <<'PY'
import shlex
import subprocess
import sys

dry_run = sys.argv[1] == "true"
for ipv6 in (False, True):
    save = "ip6tables-save" if ipv6 else "iptables-save"
    delete = "ip6tables" if ipv6 else "iptables"
    try:
        rules = subprocess.check_output([save, "-t", "filter"], text=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        continue
    for line in rules.splitlines():
        if not line.startswith("-A DOCKER-USER ") or "pcg-staging:" not in line:
            continue
        spec = shlex.split(line)[2:]
        cmd = [delete, "-w", "-D", "DOCKER-USER", *spec]
        if dry_run:
            print("DRY-RUN:", shlex.join(cmd))
        else:
            subprocess.run(cmd, check=False)
PY
fi

log "inspecting containers before selective removal"
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  while IFS= read -r id; do
    [[ -n ${id} ]] || continue
    name=$(docker inspect -f '{{.Name}}' "${id}" | tr -d '/')
    case "${name}" in
      pearl*|cloudgaming*|pcg*|vast*)
        log "remove container ${name}"
        run docker rm -f "${id}"
        ;;
      *)
        log "preserving unknown container ${name}"
        ;;
    esac
  done < <(docker ps -aq)

  keep_image_id=$(
    docker image inspect -f '{{.Id}}' pearlfortune/pearl-miner:v2.3.7 2>/dev/null |
      sed 's/^sha256://' || true
  )
  while IFS='|' read -r repository tag id; do
    [[ -n ${id} ]] || continue
    if [[ -n ${keep_image_id} && ${keep_image_id} == "${id}"* ]]; then
      log "keep validated Pearl image ${repository}:${tag} ${id}"
      continue
    fi
    log "remove old image ${repository}:${tag} ${id}"
    run docker image rm "${id}" || true
  done < <(docker images --format '{{.Repository}}|{{.Tag}}|{{.ID}}')

  log "repoint Docker nvidia runtime to NVIDIA Container Toolkit"
  run nvidia-ctk runtime configure --runtime=docker
  run systemctl restart docker
  if [[ ${dry_run} == false ]]; then
    runtime_path=$(
      python3 -c 'import json; print(json.load(open("/etc/docker/daemon.json"))["runtimes"]["nvidia"]["path"])'
    )
    if [[ -z ${runtime_path} || ${runtime_path} == *vast* ]]; then
      echo "Docker nvidia runtime is unsafe: ${runtime_path}" >&2
      exit 1
    fi
    if [[ ${runtime_path} == */* ]]; then
      [[ -x ${runtime_path} ]] || {
        echo "Docker nvidia runtime is not executable: ${runtime_path}" >&2
        exit 1
      }
    else
      command -v "${runtime_path}" >/dev/null || {
        echo "Docker nvidia runtime is not on PATH: ${runtime_path}" >&2
        exit 1
      }
    fi
    if [[ ${runtime_path} == *vast* ]]; then
      echo "Docker still references Vast runtime: ${runtime_path}" >&2
      exit 1
    fi
  fi
fi

log "removing identified CloudGaming files and caches"
remove_path /var/lib/pcg-windows-catalog
remove_path /var/lib/pcg-vm
remove_path /var/lib/docker-temporarily-renamed

while IFS= read -r -d '' path; do
  remove_path "${path}"
done < <(
  find /var/lib -mindepth 1 -maxdepth 1 -xdev -type d \
    \( -name 'pcg-*' -o -name 'cloudgaming*' \) -print0 2>/dev/null
)

for pattern in \
  "/var/tmp/pcg-*" \
  "/tmp/pcg-*" \
  "/var/tmp/cloudgaming-*" \
  "/tmp/cloudgaming-*" \
  "/opt/cloudgaming*" \
  "/etc/pcg-*" \
  "/etc/cloudgaming*" \
  "/usr/local/sbin/pcg-*" \
  "/etc/systemd/system/pcg-*" \
  "/etc/systemd/system/cloudgaming*" \
  "/etc/systemd/system/private-cloud-gaming*" \
  "/etc/systemd/user/private-cloud-gaming*" \
  "/etc/systemd/system/vast*" \
  "/etc/systemd/system/docker.service.d/*vast*" \
  "/home/*/cloudgaming-playout.*" \
  "/home/*/cloudgaming-streaming-full" \
  "/home/*/cloudgaming-v2" \
  "/home/*/cloudgaming-v2-cinematic-final" \
  "/home/*/pcg-*" \
  "/home/*/private-cloud-gaming" \
  "/home/*/.cloudgaming-game-library" \
  "/home/*/gpu-rig-agent" \
  "/home/*/gpu-control-center" \
  "/home/*/gpu-control-center-source" \
  "/home/*/vast-install-debug" \
  "/home/*/vast-bandwidth-tests" \
  "/home/*/vast-backup-*" \
  "/home/*/vast-logs" \
  "/home/*/vast-uninstall.py" \
  "/home/*/vast_host_install.log" \
  "/home/*/vast_host_uninstall.log" \
  "/home/*/vast_machine_id_backup" \
  "/home/*/vastai_install_logs.tar.gz" \
  "/home/*/rig4-dual-vfio-bundle" \
  "/home/*/rig4-dual-vfio-recovery-bundle" \
  "/home/*/evidence-pcg-*" \
  "/home/*/.config/cloudgaming*" \
  "/home/*/.config/systemd/user/cloudgaming*" \
  "/home/*/.config/systemd/user/pcg*" \
  "/home/*/.local/lib/cloudgaming"; do
  shopt -s nullglob
  matches=()
  # Intentional glob expansion: each pattern is constrained to identified PCG paths.
  # shellcheck disable=SC2206
  matches=(${pattern})
  for path in "${matches[@]}"; do
    remove_path "${path}"
  done
done

while IFS= read -r -d '' path; do
  remove_path "${path}"
done < <(
  find /etc/systemd/system /home/*/.config/systemd/user -xdev -type l \
    \( -name 'pcg-*' -o -name 'cloudgaming*' -o -name 'private-cloud-gaming*' \
       -o -name 'private-cloudgaming*' -o -name 'vast*' \) \
    -print0 2>/dev/null
)

if [[ "${host}" == *-rig-ai-2 && -d ${operator_home}/Steam ]]; then
  remove_path "${operator_home}/Steam"
fi

log "removing retired Vast runtime data"
if [[ ${dry_run} == true ]] || [[ ! -e /var/lib/vastai_kaalia ]]; then
  if [[ -e /var/lib/vastai_kaalia ]]; then
    printf 'DRY-RUN: rm -rf --one-file-system -- /var/lib/vastai_kaalia\n'
  fi
else
  rm -rf --one-file-system -- /var/lib/vastai_kaalia
fi

if [[ ${dry_run} == false ]]; then
  systemctl daemon-reload
  systemctl reset-failed 2>/dev/null || true
  if systemctl is-active --quiet docker.service; then
    systemctl restart docker.service
  fi
  if [[ -S ${user_systemd_runtime}/systemd/private ]]; then
    "${user_control[@]}" daemon-reload 2>/dev/null || true
    "${user_control[@]}" reset-failed 2>/dev/null || true
  fi
fi

log "post-cleanup filesystem"
df -h / /var/lib/docker
log "cleanup complete"
