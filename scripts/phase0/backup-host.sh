#!/usr/bin/env bash
set -Eeuo pipefail

usage() {
  cat <<'EOF'
Usage:
  sudo backup-host.sh --local-key <root-only-passphrase-file>
  sudo backup-host.sh --passphrase-stdin

Creates an encrypted Phase 0 host backup under the operator's
~/coresome-backups/phase0-20261217 directory. The archive is mode 0600.
EOF
}

if [[ ${EUID} -ne 0 ]]; then
  echo "This script must run as root." >&2
  exit 2
fi

mode=
local_key=
while [[ $# -gt 0 ]]; do
  case "$1" in
    --local-key)
      [[ $# -ge 2 ]] || { usage >&2; exit 2; }
      mode=local
      local_key=$2
      shift 2
      ;;
    --passphrase-stdin)
      mode=stdin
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

[[ -n ${mode} ]] || { usage >&2; exit 2; }

operator=${SUDO_USER:-}
if [[ -z ${operator} || ${operator} == root ]]; then
  operator=$(getent passwd | awk -F: '$3 >= 1000 && $3 < 65534 {print $1; exit}')
fi
[[ -n ${operator} ]] || { echo "Unable to identify operator account." >&2; exit 1; }
operator_home=$(getent passwd "${operator}" | awk -F: '{print $6}')
[[ -d ${operator_home} ]] || { echo "Operator home is missing." >&2; exit 1; }

stamp=$(date -u +%Y%m%dT%H%M%SZ)
host=$(hostname -s)
backup_root="${operator_home}/coresome-backups/phase0-20261217"
output="${backup_root}/${host}-phase0-${stamp}.tar.zst.gpg"
mkdir -p "${backup_root}"
chown "${operator}:${operator}" "${backup_root}"
chmod 0700 "${backup_root}"

stage=$(mktemp -d /var/tmp/coresome-backup.XXXXXX)
passfile=$(mktemp /var/tmp/coresome-pass.XXXXXX)
chmod 0600 "${stage}" "${passfile}"
cleanup() {
  shred -u "${passfile}" 2>/dev/null || true
  rm -rf -- "${stage}"
}
trap cleanup EXIT

if [[ ${mode} == local ]]; then
  [[ -r ${local_key} ]] || { echo "Passphrase key is not readable." >&2; exit 1; }
  install -m 0600 "${local_key}" "${passfile}"
else
  IFS= read -r passphrase
  [[ -n ${passphrase} ]] || { echo "Passphrase was not supplied on stdin." >&2; exit 1; }
  printf '%s\n' "${passphrase}" > "${passfile}"
  unset passphrase
fi

mkdir -p "${stage}/metadata" "${stage}/sensitive"

collect_metadata() {
  local name=$1
  shift
  {
    printf 'host=%s\ncaptured_at=%s\ncommand=' "${host}" "$(date -u +%FT%TZ)"
    printf '%q ' "$@"
    printf '\n\n'
    "$@" 2>&1 || true
  } > "${stage}/metadata/${name}.txt"
}

collect_metadata hostname hostname -f
collect_metadata os sh -c '. /etc/os-release; printf "%s %s\n" "$NAME" "$VERSION_ID"; uname -a'
collect_metadata addresses ip -details address
collect_metadata routes ip -details route
collect_metadata rules ip rule
collect_metadata mounts findmnt -rn -o TARGET,SOURCE,FSTYPE,OPTIONS
collect_metadata block-devices lsblk -b -o NAME,KNAME,RO,TYPE,SIZE,FSTYPE,MOUNTPOINTS,MODEL,SERIAL
collect_metadata pci lspci -Dnnk
collect_metadata modules lsmod
collect_metadata services systemctl list-unit-files --no-pager
collect_metadata active-services systemctl list-units --all --no-pager
collect_metadata user-services sh -c 'runuser -u "$1" -- systemctl --user list-unit-files --no-pager 2>&1 || true' sh "${operator}"
collect_metadata docker-containers docker ps -a --no-trunc
collect_metadata docker-images docker images --no-trunc
collect_metadata docker-info docker info
collect_metadata nvidia-smi nvidia-smi -q
collect_metadata nvidia-topology nvidia-smi topo -m
collect_metadata packages dpkg-query -W -f='${Package}=${Version}\n'
collect_metadata storage-usage sh -c 'du -xhd2 /var/lib /opt /home 2>/dev/null'

if command -v iptables-save >/dev/null 2>&1; then
  collect_metadata iptables iptables-save
fi
if command -v ip6tables-save >/dev/null 2>&1; then
  collect_metadata ip6tables ip6tables-save
fi
if command -v nft >/dev/null 2>&1; then
  collect_metadata nft nft list ruleset
fi

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  container_ids=$(docker ps -aq)
  if [[ -n ${container_ids} ]]; then
    # shellcheck disable=SC2086
    docker inspect ${container_ids} > "${stage}/sensitive/docker-containers.json" 2>&1 || true
  fi
  image_ids=$(docker images -q)
  if [[ -n ${image_ids} ]]; then
    # shellcheck disable=SC2086
    docker image inspect ${image_ids} > "${stage}/sensitive/docker-images.json" 2>&1 || true
  fi
  for container in $(docker ps -aq --filter name=pearl 2>/dev/null); do
    name=$(docker inspect -f '{{.Name}}' "${container}" 2>/dev/null | tr -d '/')
    [[ -n ${name} ]] || continue
    docker logs --tail 4000 "${container}" > "${stage}/sensitive/${name}.log" 2>&1 || true
  done
fi

if command -v pg_dumpall >/dev/null 2>&1 &&
   systemctl is-active --quiet postgresql 2>/dev/null; then
  runuser -u postgres -- pg_dumpall > "${stage}/sensitive/postgresql-all.sql" 2>"${stage}/metadata/postgresql-dump.err" || true
fi

for home in /home/*; do
  [[ -d ${home} ]] || continue
  user=$(basename "${home}")
  for candidate in \
    "${home}/.ssh" \
    "${home}/.gnupg" \
    "${home}/.config" \
    "${home}/.docker" \
    "${home}/.config/pearl-backup-recovery.key" \
    "${home}/.config/pearl-backup.key" \
    "${home}/.config/pearl-monitor.env" \
    "${home}/.config/pearl-monitor-rigs.json" \
    "${home}/.config/systemd/user/pearl-backup.service" \
    "${home}/.config/systemd/user/pearl-backup.timer" \
    "${home}/.config/systemd/user/pearl-finance.service" \
    "${home}/.config/systemd/user/pearl-monitor.service" \
    "${home}/.cloudgaming-game-library" \
    "${home}/Steam" \
    "${home}/gpu-rig-agent/data" \
    "${home}/gpu-control-center/data" \
    "${home}/gpu-control-center/.env" \
    "${home}/gpu-control-center-source"; do
    [[ -e ${candidate} ]] || continue
    target="${stage}/sensitive/home/${user}/$(basename "${candidate}")"
    mkdir -p "$(dirname "${target}")"
    cp -a -- "${candidate}" "${target}"
  done
  for candidate in \
    "${home}/pearl-backups" \
    "${home}/pearl-monitor" \
    "${home}/pearl-monitor-staging" \
    "${home}/pearl-monitor-before-rigs"* \
    "${home}/pearl-monitor-v11-wallet-fix" \
    "${home}/pearl-manager"; do
    [[ -e ${candidate} ]] || continue
    target="${stage}/sensitive/home/${user}/$(basename "${candidate}")"
    mkdir -p "$(dirname "${target}")"
    cp -a -- "${candidate}" "${target}"
  done
  for repo in \
    "${home}/private-cloud-gaming" \
    "${home}/cloudgaming-platform"; do
    [[ -d ${repo} ]] || continue
    while IFS= read -r -d '' secret; do
      target="${stage}/sensitive/repo-config${secret}"
      mkdir -p "$(dirname "${target}")"
      cp -a -- "${secret}" "${target}"
    done < <(
      find "${repo}" -maxdepth 3 -type f \
        \( -name '.env' -o -name '.env.*' -o -name '*.env' \
           -o -name '*.key' -o -name '*.sqlite' -o -name '*.sqlite3' \
           -o -iname '*credential*' -o -iname '*secret*' \) \
        -not -path '*/.git/*' -not -path '*/.venv/*' \
        -not -path '*/node_modules/*' -print0 2>/dev/null
    )
  done
done

git_repo=""
for candidate in \
  "${operator_home}/private-cloud-gaming" \
  "${operator_home}/cloudgaming-platform"; do
  if [[ -d ${candidate}/.git ]]; then
    git_repo=${candidate}
    break
  fi
done
if [[ -n ${git_repo} ]]; then
  {
    printf 'repo=%s\n' "${git_repo}"
    git -C "${git_repo}" status --short --branch
    git -C "${git_repo}" branch -avv
    git -C "${git_repo}" tag --sort=-creatordate
    git -C "${git_repo}" remote -v
  } > "${stage}/metadata/cloudgaming-git-state.txt"
  git -C "${git_repo}" bundle create "${stage}/sensitive/cloudgaming-platform.bundle" --all >/dev/null 2>&1 || true
fi

paths=()
shopt -s nullglob
for candidate in \
  /etc/default/grub \
  /etc/fstab \
  /etc/hosts \
  /etc/resolv.conf \
  /etc/netplan \
  /etc/NetworkManager/system-connections \
  /etc/systemd/network \
  /etc/network \
  /etc/ssh \
  /etc/sudoers.d \
  /etc/docker \
  /etc/nvidia-container-runtime \
  /etc/cdi \
  /etc/modprobe.d \
  /etc/modules-load.d \
  /etc/driverctl.d \
  /etc/pcg* \
  /etc/cloudgaming* \
  /etc/pearl* \
  /etc/systemd/system/pcg* \
  /etc/systemd/system/cloudgaming* \
  /etc/systemd/system/docker.service.d \
  /etc/systemd/system/vast* \
  /etc/systemd/system/pearl* \
  /etc/systemd/system/rig4-gpu* \
  /etc/systemd/system/pcie* \
  /etc/systemd/user/pearl* \
  /usr/local/sbin/pcg* \
  /usr/local/sbin/pearl* \
  /usr/local/sbin/coresome* \
  /var/lib/tailscale \
  /var/lib/pearl*; do
  [[ -e ${candidate} ]] && paths+=("${candidate#/}")
done

if [[ ${#paths[@]} -gt 0 ]]; then
  tar -C / --ignore-failed-read -cf "${stage}/sensitive/system-config.tar" "${paths[@]}" 2>"${stage}/metadata/tar-config-warnings.txt" || true
fi

{
  printf 'host=%s\n' "${host}"
  printf 'timestamp=%s\n' "${stamp}"
  printf 'kernel=%s\n' "$(uname -r)"
  printf 'operator=%s\n' "${operator}"
  printf 'cloudgaming_repo=%s\n' "${git_repo:-none}"
  printf 'encryption=AES-256 symmetric GPG, PBKDF2 SHA-512\n'
  find "${stage}" -type f -printf '%P %s bytes\n' | sort
} > "${stage}/MANIFEST.txt"

partial="${output}.partial"
umask 077
tar -C "${stage}" -cf - . |
  zstd -T0 -3 -q |
  gpg --batch --yes --symmetric --cipher-algo AES256 \
    --s2k-mode 3 --s2k-digest-algo SHA512 --s2k-count 65011712 \
    --pinentry-mode loopback --passphrase-file "${passfile}" \
    --compress-algo none --output "${partial}"

chown "${operator}:${operator}" "${partial}"
chmod 0600 "${partial}"
mv -- "${partial}" "${output}"

gpg --batch --quiet --decrypt --pinentry-mode loopback \
  --passphrase-file "${passfile}" "${output}" |
  zstd -t -q >/dev/null

(
  cd -- "$(dirname "${output}")"
  sha256sum "$(basename "${output}")"
) > "${output}.sha256"
chown "${operator}:${operator}" "${output}.sha256"
chmod 0600 "${output}.sha256"

size=$(stat -c '%s' "${output}")
printf 'BACKUP_OK host=%s bytes=%s archive=%s sha256_file=%s\n' \
  "${host}" "${size}" "${output}" "${output}.sha256"
