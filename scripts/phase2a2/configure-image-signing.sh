#!/usr/bin/env bash
set -Eeuo pipefail

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

cosign=${CORESOME_COSIGN_BIN:-/opt/coresome-security-tools/cosign}
registry_config=${CORESOME_REGISTRY_CONFIG:-/etc/coresome-registry}
agent_root=/etc/coresome-agent
signing_root="${registry_config}/signing"

[[ -x ${cosign} ]] || {
  echo "verified cosign binary is missing" >&2
  exit 1
}
install -d -m 0700 "${signing_root}" "${agent_root}"

if [[ ! -s ${signing_root}/password ]]; then
  umask 0077
  openssl rand -hex 48 > "${signing_root}/password"
  chmod 0600 "${signing_root}/password"
fi
if [[ ! -s ${signing_root}/cosign.key || ! -s ${signing_root}/cosign.pub ]]; then
  COSIGN_PASSWORD="$(cat "${signing_root}/password")" \
    "${cosign}" generate-key-pair \
      --output-key-prefix "${signing_root}/cosign" >/dev/null
fi
if [[ ! -s ${signing_root}/signing-config.json ]]; then
  "${cosign}" signing-config create \
    --no-default-fulcio --no-default-rekor \
    --no-default-oidc --no-default-tsa \
    --out "${signing_root}/signing-config.json"
fi
chmod 0600 "${signing_root}/cosign.key" "${signing_root}/password"
chmod 0644 "${signing_root}/cosign.pub" "${signing_root}/signing-config.json"

install -m 0644 "${signing_root}/cosign.pub" \
  "${agent_root}/image-signing.pub"
install -m 0644 "${registry_config}/tls/ca.crt" \
  "${agent_root}/registry-ca.crt"
install -d -m 0700 "${agent_root}/registry-config"
install -m 0600 "${registry_config}/docker-client/config.json" \
  "${agent_root}/registry-config/config.json"

python3 - <<'PY'
import json
import os
from pathlib import Path

path = Path("/etc/coresome-agent/config.json")
Path("/etc/coresome-agent/registry-config.json").unlink(missing_ok=True)
if path.is_file():
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("image_signature_required", False)
    data.setdefault("image_sbom_required", False)
    data["image_verification_key"] = "/etc/coresome-agent/image-signing.pub"
    data["registry_ca_file"] = "/etc/coresome-agent/registry-ca.crt"
    data["registry_docker_config"] = "/etc/coresome-agent/registry-config/config.json"
    data["cosign_bin"] = "/opt/coresome-security-tools/cosign"
    temporary = path.with_name(".config.json.signing")
    temporary.write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)
PY

printf 'IMAGE_SIGNING_CONFIGURED private_key=%s public_key=%s\n' \
  "${signing_root}/cosign.key" "${agent_root}/image-signing.pub"
