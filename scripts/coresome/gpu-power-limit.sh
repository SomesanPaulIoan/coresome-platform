#!/usr/bin/env bash
set -Eeuo pipefail

if [[ -f /etc/coresome/thermal-enabled ]]; then
  cd /opt/coresome/current
  exec /usr/bin/python3 -B -m coresome.thermal_host boot
fi

config=${CORESOME_GPU_CONFIG:-/etc/coresome/mining-gpus.tsv}
waited=0

[[ ${EUID} -eq 0 ]] || { echo "gpu-power-limit must run as root" >&2; exit 1; }
[[ -r ${config} ]] || { echo "Missing GPU config: ${config}" >&2; exit 1; }
command -v nvidia-smi >/dev/null || { echo "nvidia-smi is missing" >&2; exit 1; }

mapfile -t entries < <(awk -F'|' '!/^#/ && NF >= 4 {print $1 "|" $4}' "${config}")
[[ ${#entries[@]} -gt 0 ]] || { echo "No GPUs are configured in ${config}" >&2; exit 1; }

while true; do
  visible=$(nvidia-smi --query-gpu=uuid --format=csv,noheader 2>/dev/null || true)
  missing=()
  for entry in "${entries[@]}"; do
    uuid=${entry%%|*}
    grep -Fxq "${uuid}" <<<"${visible}" || missing+=("${uuid}")
  done
  [[ ${#missing[@]} -eq 0 ]] && break
  if (( waited >= 60 )); then
    printf 'GPUs still missing after %ss: %s\n' "${waited}" "${missing[*]}" >&2
    exit 1
  fi
  sleep 5
  waited=$((waited + 5))
done

declare -A desired=()
failed=0
for entry in "${entries[@]}"; do
  uuid=${entry%%|*}
  watts=${entry##*|}
  [[ ${watts} =~ ^[0-9]+$ ]] || {
    echo "Invalid power limit for ${uuid}: ${watts}" >&2
    failed=1
    continue
  }
  desired["${uuid}"]=${watts}
  if ! nvidia-smi -i "${uuid}" -pm 1 >/dev/null; then
    echo "Failed to enable persistence mode on ${uuid}" >&2
    failed=1
  fi
done

for uuid in "${!desired[@]}"; do
  watts=${desired[${uuid}]}
  if ! nvidia-smi -i "${uuid}" -pl "${watts}" >/dev/null; then
    echo "Failed to set power limit ${watts}W on ${uuid}" >&2
    failed=1
  fi
done

sleep 2

for uuid in "${!desired[@]}"; do
  watts=${desired[${uuid}]}
  applied=$(nvidia-smi -i "${uuid}" --query-gpu=power.limit \
    --format=csv,noheader,nounits | tr -d ' ')
  if ! awk -v a="${applied}" -v b="${watts}" \
    'BEGIN { d=a-b; if (d<0) d=-d; exit !(d <= 2.0) }'; then
    echo "Power limit mismatch on ${uuid}: requested=${watts} applied=${applied}" >&2
    failed=1
    continue
  fi
  printf 'POWER_LIMIT_OK uuid=%s watts=%s\n' "${uuid}" "${applied}"
done

exit "${failed}"

