#!/usr/bin/env bash
set -Eeuo pipefail

if [[ ${EUID} -eq 0 ]]; then
  echo "Run as the operator account, not root." >&2
  exit 1
fi

ssh_dir="${HOME}/.ssh"
config_dir="${ssh_dir}/config.d"
main_config="${ssh_dir}/config"
rig_config="${config_dir}/coresome-rigs.conf"
identity="${ssh_dir}/pcg-rig-audit-ed25519"

[[ -r ${identity} ]] || {
  echo "Missing private audit key: ${identity}" >&2
  exit 1
}

umask 077
install -d -m 0700 "${ssh_dir}" "${config_dir}"

cat > "${rig_config}" <<'EOF'
Host coresome-rig1
  HostName 100.121.132.6
  User paul-ioan-somesan-rig-ai-1
  IdentityFile ~/.ssh/pcg-rig-audit-ed25519
  IdentitiesOnly yes
  StrictHostKeyChecking yes
  ServerAliveInterval 15
  ServerAliveCountMax 4

Host coresome-rig3
  HostName 100.123.210.104
  User paul-ioan-somesan-rig-ai-3
  IdentityFile ~/.ssh/pcg-rig-audit-ed25519
  IdentitiesOnly yes
  StrictHostKeyChecking yes
  ServerAliveInterval 15
  ServerAliveCountMax 4

Host coresome-rig4
  HostName 100.80.13.40
  User paul-ioan-somesan-rig-ai-4
  IdentityFile ~/.ssh/pcg-rig-audit-ed25519
  IdentitiesOnly yes
  StrictHostKeyChecking yes
  ServerAliveInterval 15
  ServerAliveCountMax 4
EOF
chmod 0600 "${rig_config}"

touch "${main_config}"
chmod 0600 "${main_config}"
if ! grep -Fqx 'Include ~/.ssh/config.d/*.conf' "${main_config}"; then
  temporary=$(mktemp "${ssh_dir}/config.XXXXXX")
  {
    printf 'Include ~/.ssh/config.d/*.conf\n\n'
    cat "${main_config}"
  } > "${temporary}"
  chmod 0600 "${temporary}"
  mv -- "${temporary}" "${main_config}"
fi

for host in coresome-rig1 coresome-rig3 coresome-rig4; do
  ssh -G "${host}" >/dev/null
  printf 'SSH_ALIAS_OK host=%s\n' "${host}"
done

