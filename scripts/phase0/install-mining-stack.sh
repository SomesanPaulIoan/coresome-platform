#!/usr/bin/env bash
set -Eeuo pipefail

usage() {
  cat <<'EOF'
Usage:
  sudo install-mining-stack.sh \
    --source <deployment-directory> \
    --config <rig-mining-gpus.tsv> \
    --public-env <rig-mining-public.env> \
    --wallet-file <root-only-file-containing-CORESOME_PEARL_WALLET=...> \
    [--enable-all]

Installs the Coresome per-GPU mining units and configuration. Installation and
activation are separate unless --enable-all is supplied.
EOF
}

source_dir=
config=
public_env=
wallet_file=
enable_all=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --source) source_dir=${2:-}; shift 2 ;;
    --config) config=${2:-}; shift 2 ;;
    --public-env) public_env=${2:-}; shift 2 ;;
    --wallet-file) wallet_file=${2:-}; shift 2 ;;
    --enable-all) enable_all=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ ${EUID} -eq 0 ]] || { echo "installer must run as root" >&2; exit 1; }
[[ -n ${source_dir} && -d ${source_dir} ]] || { echo "Missing --source directory" >&2; exit 1; }
[[ -r ${config} ]] || { echo "Missing --config" >&2; exit 1; }
[[ -r ${public_env} ]] || { echo "Missing --public-env" >&2; exit 1; }
[[ -r ${wallet_file} ]] || { echo "Missing --wallet-file" >&2; exit 1; }

for relative in \
  scripts/coresome/gpu-power-limit.sh \
  scripts/coresome/gpu-miner.sh \
  scripts/coresome/gpu-monitor.py \
  systemd/coresome-gpu-power-limit.service \
  systemd/coresome-miner@.service \
  systemd/coresome-gpu-monitor.service \
  systemd/coresome-gpu-monitor.timer; do
  [[ -r ${source_dir}/${relative} ]] || {
    echo "Deployment file missing: ${relative}" >&2
    exit 1
  }
done

mapfile -t configured_uuids < <(awk -F'|' '!/^#/ && NF >= 4 {print $1}' "${config}")
[[ ${#configured_uuids[@]} -gt 0 ]] || { echo "Config contains no GPUs" >&2; exit 1; }

duplicate=$(printf '%s\n' "${configured_uuids[@]}" | sort | uniq -d)
[[ -z ${duplicate} ]] || { echo "Duplicate GPU UUIDs in config: ${duplicate}" >&2; exit 1; }

mapfile -t live_uuids < <(nvidia-smi --query-gpu=uuid --format=csv,noheader)
for uuid in "${configured_uuids[@]}"; do
  printf '%s\n' "${live_uuids[@]}" | grep -Fxq "${uuid}" || {
    echo "Configured GPU is not visible: ${uuid}" >&2
    exit 1
  }
done

wallet_line=$(awk -F= '/^CORESOME_PEARL_WALLET=/{print $1}' "${wallet_file}")
[[ ${wallet_line} == CORESOME_PEARL_WALLET ]] || {
  echo "Wallet file must define CORESOME_PEARL_WALLET" >&2
  exit 1
}

work=$(mktemp -d /var/tmp/coresome-install.XXXXXX)
trap 'rm -rf -- "${work}"' EXIT
umask 077
cat "${public_env}" "${wallet_file}" > "${work}/mining.env"

set -a
# shellcheck disable=SC1090
source "${work}/mining.env"
set +a
for key in CORESOME_PEARL_IMAGE CORESOME_PEARL_PROXY CORESOME_PEARL_WALLET CORESOME_PEARL_WORKER; do
  [[ -n ${!key:-} ]] || { echo "Missing ${key} in mining environment" >&2; exit 1; }
done
docker image inspect "${CORESOME_PEARL_IMAGE}" >/dev/null 2>&1 || {
  echo "Validated Pearl image is missing: ${CORESOME_PEARL_IMAGE}" >&2
  exit 1
}

install -d -m 0755 /etc/coresome /usr/local/sbin
install -m 0644 "${config}" /etc/coresome/mining-gpus.tsv
install -m 0600 "${work}/mining.env" /etc/coresome/mining.env
install -m 0755 "${source_dir}/scripts/coresome/gpu-power-limit.sh" \
  /usr/local/sbin/coresome-gpu-power-limit
install -m 0755 "${source_dir}/scripts/coresome/gpu-miner.sh" \
  /usr/local/sbin/coresome-gpu-miner
install -m 0755 "${source_dir}/scripts/coresome/gpu-monitor.py" \
  /usr/local/sbin/coresome-gpu-monitor
install -m 0644 "${source_dir}/systemd/coresome-gpu-power-limit.service" \
  /etc/systemd/system/coresome-gpu-power-limit.service
install -m 0644 "${source_dir}/systemd/coresome-miner@.service" \
  /etc/systemd/system/coresome-miner@.service
install -m 0644 "${source_dir}/systemd/coresome-gpu-monitor.service" \
  /etc/systemd/system/coresome-gpu-monitor.service
install -m 0644 "${source_dir}/systemd/coresome-gpu-monitor.timer" \
  /etc/systemd/system/coresome-gpu-monitor.timer

systemctl daemon-reload
systemctl enable coresome-gpu-power-limit.service
systemctl restart coresome-gpu-power-limit.service
systemctl enable --now coresome-gpu-monitor.timer
/usr/local/sbin/coresome-gpu-monitor

if [[ ${enable_all} == true ]]; then
  for uuid in "${configured_uuids[@]}"; do
    systemctl enable --now "coresome-miner@${uuid}.service"
  done
fi

printf 'MINING_STACK_OK host=%s gpus=%s enabled_all=%s\n' \
  "$(hostname -s)" "${#configured_uuids[@]}" "${enable_all}"
