#!/usr/bin/env bash
set -Eeuo pipefail

# Tailscale 1.104 derives its certificate cache from --statedir. The existing
# userspace VPS daemon used --state=<file>, which preserves the identity but
# leaves TailscaleVarRoot empty and makes `tailscale cert` fail.
#
# This script keeps the exact same state directory/file, adds a drop-in that
# uses --statedir instead, preserves every Serve mapping, and restores the
# original unit automatically if Tailscale does not reconnect.

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

unit=cloudgaming-hostinger-tailscaled.service
tailscale_bin=${CORESOME_TAILSCALE_BIN:-/opt/cloudgaming-tailscale/tailscale}
tailscale_socket=${CORESOME_TAILSCALE_SOCKET:-/run/cloudgaming-tailscale/tailscaled.sock}
state_dir=/var/lib/cloudgaming-tailscale
state_file=${state_dir}/tailscaled.state
dropin_root=/etc/systemd/system/${unit}.d
dropin=${dropin_root}/10-coresome-certificates.conf
backup_dir=/var/backups/coresome-tailscale
timestamp=$(date -u +%Y%m%dT%H%M%SZ)

[[ -S ${tailscale_socket} && -s ${state_file} ]] || {
  echo "existing userspace Tailscale state is unavailable" >&2; exit 1
}
unit_text=$(systemctl cat "${unit}")
grep -F -- "--state=${state_file}" <<<"${unit_text}" >/dev/null || {
  echo "Tailscale unit does not match the reviewed --state baseline" >&2; exit 1
}
grep -F -- "--tun=userspace-networking" <<<"${unit_text}" >/dev/null || {
  echo "Tailscale unit is no longer userspace networking" >&2; exit 1
}

before_serve=$("${tailscale_bin}" --socket="${tailscale_socket}" serve status --json)
before_self=$("${tailscale_bin}" --socket="${tailscale_socket}" status --self --json)
before_ip=$(python3 - "${before_self}" <<'PY'
import json
import sys
print(json.loads(sys.argv[1])["Self"]["TailscaleIPs"][0])
PY
)

tailscale_ready() {
  local current
  current=$(
    "${tailscale_bin}" --socket="${tailscale_socket}" status --self --json \
      2>/dev/null
  ) || return 1
  python3 - "${current}" <<'PY'
import json
import sys
if json.loads(sys.argv[1]).get("BackendState") != "Running":
    raise SystemExit(1)
PY
}

install -d -m 0700 "${backup_dir}"
[[ ! -e ${backup_dir}/${timestamp} ]] || {
  echo "backup timestamp already exists" >&2; exit 1
}
install -d -m 0700 "${backup_dir}/${timestamp}"
cp -a /etc/systemd/system/${unit} "${backup_dir}/${timestamp}/${unit}"
printf '%s\n' "${before_serve}" > "${backup_dir}/${timestamp}/serve-before.json"

had_dropin=false
if [[ -e ${dropin} ]]; then
  if grep -Fq -- "--statedir=${state_dir}" "${dropin}"; then
    echo "Tailscale certificate drop-in is already active"
    exit 0
  fi
  echo "unexpected Tailscale drop-in exists: ${dropin}" >&2
  exit 1
fi

rollback() {
  local status=$?
  trap - ERR
  rm -f -- "${dropin}"
  rmdir -- "${dropin_root}" 2>/dev/null || true
  systemctl daemon-reload
  systemctl restart "${unit}" || true
  for _ in $(seq 1 40); do
    if [[ -S ${tailscale_socket} ]] && tailscale_ready; then
      break
    fi
    sleep 0.5
  done
  exit "${status}"
}
trap rollback ERR

install -d -m 0755 "${dropin_root}"
install -m 0644 /dev/null "${dropin}"
cat > "${dropin}" <<EOF
[Service]
ExecStart=
ExecStart=/opt/cloudgaming-tailscale/tailscaled --tun=userspace-networking --socket=${tailscale_socket} --statedir=${state_dir} --socks5-server=127.0.0.1:11055 --port=0
EOF

systemctl daemon-reload
systemctl restart "${unit}"

connected=false
for _ in $(seq 1 60); do
  if [[ -S ${tailscale_socket} ]] && tailscale_ready; then
    connected=true
    break
  fi
  sleep 0.5
done
[[ ${connected} == true ]] || false

after_serve=$("${tailscale_bin}" --socket="${tailscale_socket}" serve status --json)
after_self=$("${tailscale_bin}" --socket="${tailscale_socket}" status --self --json)
after_ip=$(python3 - "${after_self}" <<'PY'
import json
import sys
print(json.loads(sys.argv[1])["Self"]["TailscaleIPs"][0])
PY
)
[[ ${before_ip} == "${after_ip}" ]] || {
  echo "Tailscale node IP changed unexpectedly" >&2
  false
}
python3 - "${before_serve}" "${after_serve}" <<'PY'
import json
import sys
before = json.loads(sys.argv[1])
after = json.loads(sys.argv[2])
if before.get("TCP") != after.get("TCP"):
    raise SystemExit("Tailscale Serve mappings changed unexpectedly")
if before.get("Web") != after.get("Web") or before.get("AllowFunnel") != after.get("AllowFunnel"):
    raise SystemExit("Tailscale public exposure settings changed unexpectedly")
PY

trap - ERR
printf 'TAILSCALE_CERTIFICATES_READY ip=%s state_dir=%s serve_unchanged=true\n' \
  "${after_ip}" "${state_dir}"
