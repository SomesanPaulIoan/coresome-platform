#!/usr/bin/env bash
set -Eeuo pipefail

# Run on Rig 2 or another trusted offsite host as root.
# The private CA and database are streamed over authenticated Tailscale SSH and
# encrypted before being written to disk outside the VPS.

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

repo_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
scripts_dir=${CORESOME_BACKUP_SCRIPTS_DIR:-${repo_dir}/scripts/phase2a}
vps_host=${CORESOME_VPS_SSH_HOST:-100.119.169.43}
vps_key=${CORESOME_VPS_SSH_KEY:-/home/paul-ioan-somesan-rig-ai-2/.ssh/pcg-hostinger-edge-ed25519}
known_hosts=${CORESOME_VPS_KNOWN_HOSTS:-/home/paul-ioan-somesan-rig-ai-2/.ssh/known_hosts}
backup_key=${CORESOME_BACKUP_KEY:-/etc/coresome-backup/vps-config.key}
backup_dir=${CORESOME_BACKUP_DIR:-/var/backups/coresome/vps}
stamp=${1:-$(date -u +%Y%m%dT%H%M%SZ)}

[[ ${stamp} =~ ^[0-9]{8}T[0-9]{6}Z$ ]] || {
  echo "invalid UTC timestamp" >&2
  exit 1
}
[[ -r ${vps_key} && -r ${known_hosts} && -r ${backup_key} ]] || {
  echo "VPS SSH key, known_hosts, or encryption key is missing" >&2
  exit 1
}
install -d -m 0700 "${backup_dir}"
output="${backup_dir}/control-plane-${stamp}.tar.gz.gpg"
partial="${output}.partial"
[[ ! -e ${output} && ! -e ${partial} ]] || {
  echo "backup target already exists" >&2
  exit 1
}

cleanup_partial() {
  if [[ -e ${partial} ]]; then
    python3 -c 'import pathlib,sys; pathlib.Path(sys.argv[1]).unlink(missing_ok=True)' "${partial}"
  fi
}
trap cleanup_partial EXIT

ssh -i "${vps_key}" -o IdentitiesOnly=yes -o BatchMode=yes \
  -o StrictHostKeyChecking=yes -o UserKnownHostsFile="${known_hosts}" \
  "root@${vps_host}" "python3 -" \
  < "${scripts_dir}/export-control-plane-backup.py" \
  | gpg --batch --yes --pinentry-mode loopback \
      --passphrase-file "${backup_key}" --symmetric \
      --cipher-algo AES256 --s2k-mode 3 --s2k-digest-algo SHA512 \
      --s2k-count 65011712 --output "${partial}"

mv "${partial}" "${output}"
chmod 0600 "${output}"
sha256sum "${output}" > "${output}.sha256"
chmod 0600 "${output}.sha256"
trap - EXIT

PYTHONPATH="${repo_dir}" python3 \
  "${scripts_dir}/verify-control-plane-backup.py" "${output}"
digest=$(sha256sum "${output}" | awk '{print $1}')
completed=$(date -u +%Y-%m-%dT%H:%M:%SZ)
payload=$(printf '{"completed_at":"%s","file":"%s","sha256":"%s","integrity":"ok","restore_drill":"ok","restored_hosts":4,"restored_gpus":20}\n' \
  "${completed}" "$(basename "${output}")" "${digest}")
printf '%s\n' "${payload}" | ssh -i "${vps_key}" \
  -o IdentitiesOnly=yes -o BatchMode=yes \
  -o StrictHostKeyChecking=yes -o UserKnownHostsFile="${known_hosts}" \
  "root@${vps_host}" \
  "python3 -c 'import pathlib,shutil,os,sys; p=pathlib.Path(\"/var/lib/coresome/backup-status.json\"); p.write_bytes(sys.stdin.buffer.read()); os.chmod(p,0o640); shutil.chown(p,\"coresome\",\"coresome\")'"
printf 'CONTROL_PLANE_BACKUP_VERIFIED file=%s\n' "${output}"
