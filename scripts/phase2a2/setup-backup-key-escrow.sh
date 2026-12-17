#!/usr/bin/env bash
set -Eeuo pipefail

# Run on Rig 2 as a sudo-capable operator user.
# Encrypt the active backup key separately to two independent rig-held RSA
# recovery keys. Private recovery keys never leave their escrow rig.

backup_key=${CORESOME_BACKUP_KEY:-/etc/coresome-backup/vps-config.key}
escrow_hosts=${CORESOME_ESCROW_HOSTS:-"coresome-rig1 coresome-rig3"}
[[ -r ${backup_key} ]] || sudo test -r "${backup_key}" || {
  echo "backup encryption key is unavailable" >&2
  exit 1
}

temporary=$(mktemp -d /var/tmp/coresome-escrow.XXXXXX)
chmod 0700 "${temporary}"
trap 'rm -rf -- "${temporary}"' EXIT
umask 0077

expected_hash=$(sudo sha256sum "${backup_key}" | awk '{print $1}')
count=0
for host in ${escrow_hosts}; do
  count=$((count + 1))
  public_key="${temporary}/${host}.pub"
  ciphertext="${temporary}/${host}.enc"
  ssh -o BatchMode=yes "${host}" '
    set -Eeuo pipefail
    sudo install -d -m 0700 -o root -g root /etc/coresome-backup/escrow
    if ! sudo test -s /etc/coresome-backup/escrow/recovery-private.pem; then
      sudo openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 \
        -out /etc/coresome-backup/escrow/recovery-private.pem 2>/dev/null
      sudo chmod 0600 /etc/coresome-backup/escrow/recovery-private.pem
    fi
    sudo openssl pkey -in /etc/coresome-backup/escrow/recovery-private.pem \
      -pubout 2>/dev/null
  ' > "${public_key}"

  sudo cat "${backup_key}" | openssl pkeyutl -encrypt \
    -pubin -inkey "${public_key}" \
    -pkeyopt rsa_padding_mode:oaep \
    -pkeyopt rsa_oaep_md:sha256 \
    -pkeyopt rsa_mgf1_md:sha256 \
    -in /dev/stdin -out "${ciphertext}"

  cat "${ciphertext}" | ssh -o BatchMode=yes "${host}" '
    set -Eeuo pipefail
    sudo python3 -c "
from pathlib import Path
import os, sys
p = Path(\"/etc/coresome-backup/escrow/vps-backup-key.enc\")
p.write_bytes(sys.stdin.buffer.read())
os.chmod(p, 0o600)
"
  '
  recovered_hash=$(ssh -o BatchMode=yes "${host}" '
    sudo openssl pkeyutl -decrypt \
      -inkey /etc/coresome-backup/escrow/recovery-private.pem \
      -in /etc/coresome-backup/escrow/vps-backup-key.enc \
      -pkeyopt rsa_padding_mode:oaep \
      -pkeyopt rsa_oaep_md:sha256 \
      -pkeyopt rsa_mgf1_md:sha256 2>/dev/null |
      sha256sum | awk '\''{print $1}'\''
  ')
  [[ ${recovered_hash} == "${expected_hash}" ]] || {
    echo "escrow verification failed on ${host}" >&2
    exit 1
  }
  printf 'BACKUP_KEY_ESCROW_VERIFIED host=%s ciphertext=/etc/coresome-backup/escrow/vps-backup-key.enc\n' \
    "${host}"
done

[[ ${count} -ge 2 ]] || {
  echo "at least two escrow hosts are required" >&2
  exit 1
}
