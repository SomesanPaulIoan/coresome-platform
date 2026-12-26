#!/usr/bin/env bash
set -Eeuo pipefail

# Publish one cached image to the private registry, sign its immutable digest,
# attach a signed SPDX SBOM, and produce a vulnerability report.

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }

# Trivy uses a shared cache/database. Serialize image publications so two
# release jobs cannot expire the scanner cache lock and misclassify a valid
# image as blocked.
publish_lock=${CORESOME_PUBLISH_LOCK:-/run/lock/coresome-image-publish.lock}
install -d -m 0755 "$(dirname "${publish_lock}")"
exec 9>"${publish_lock}"
flock -w 3600 9

source_image=${1:?source image required}
repository=${2:?registry repository required}
registry_host=${CORESOME_REGISTRY_BIND:-100.106.202.56}
registry_port=${CORESOME_REGISTRY_PORT:-9500}
registry_prefix="${registry_host}:${registry_port}"
config_root=/etc/coresome-registry
artifact_root=/var/lib/coresome-registry/artifacts
tools_root=/opt/coresome-security-tools
script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
assessment_tool="${script_dir}/../../tools/image_vulnerability_policy.py"

[[ ${repository} =~ ^[a-z0-9]+([._/-][a-z0-9]+)*$ ]] || {
  echo "invalid registry repository" >&2
  exit 1
}
for executable in "${tools_root}/cosign" "${tools_root}/syft" "${tools_root}/trivy"; do
  [[ -x ${executable} ]] || { echo "missing security tool: ${executable}" >&2; exit 1; }
done
[[ -s ${config_root}/signing/cosign.key && -r ${config_root}/signing/password ]] || {
  echo "signing key is not configured" >&2
  exit 1
}
[[ -f ${assessment_tool} ]] || {
  echo "image vulnerability assessment tool is missing" >&2
  exit 1
}

export DOCKER_CONFIG="${config_root}/docker-client"
export SSL_CERT_FILE="${config_root}/tls/ca.crt"
source_id=$(docker image inspect "${source_image}" --format '{{.Id}}')
[[ ${source_id} =~ ^sha256:[0-9a-f]{64}$ ]] || {
  echo "source image did not resolve to an immutable ID" >&2
  exit 1
}
tag="sha-${source_id#sha256:}"
tag="${tag:0:16}"
target="${registry_prefix}/${repository}:${tag}"

if docker manifest inspect "${target}" >/dev/null 2>&1; then
  echo "immutable publication tag already exists: ${target}" >&2
  exit 1
fi

docker tag "${source_image}" "${target}"
pending=$(mktemp -d /var/tmp/coresome-image-publish.XXXXXX)
trap 'rm -rf -- "${pending}"' EXIT
set +e
TRIVY_DB_REPOSITORY="${TRIVY_DB_REPOSITORY:-ghcr.io/aquasecurity/trivy-db:2}" \
  "${tools_root}/trivy" image \
  --scanners vuln \
  --severity HIGH,CRITICAL \
  --timeout 20m \
  --no-progress \
  --format json \
  --output "${pending}/vulnerabilities.json" \
  "${source_id}"
scan_status=$?
set -e
assessment_status=1
if [[ ${scan_status} -eq 0 && -s ${pending}/vulnerabilities.json ]]; then
  set +e
  python3 "${assessment_tool}" \
    --scan "${pending}/vulnerabilities.json" \
    --image-id "${source_id}" \
    --output "${pending}/vulnerability-assessment.json" \
    --docker-bin "${CORESOME_DOCKER_BIN:-docker}"
  assessment_status=$?
  set -e
fi
if [[ ${scan_status} -ne 0 || ${assessment_status} -ne 0 ]]; then
  quarantine="${artifact_root}/_quarantine/${source_id#sha256:}"
  install -d -m 0700 "${quarantine}"
  if [[ -s ${pending}/vulnerabilities.json ]]; then
    install -m 0600 "${pending}/vulnerabilities.json" "${quarantine}/vulnerabilities.json"
  fi
  if [[ -s ${pending}/vulnerability-assessment.json ]]; then
    install -m 0600 "${pending}/vulnerability-assessment.json" \
      "${quarantine}/vulnerability-assessment.json"
  fi
  echo "image blocked by vulnerability policy; report=${quarantine}" >&2
  exit 1
fi
"${tools_root}/syft" "${source_id}" \
  -o "spdx-json=${pending}/sbom.spdx.json"

# The image scan and the signed inventory expose different package surfaces.
# Assess both before publishing, including Go modules embedded in binaries.
if ! TRIVY_DB_REPOSITORY="${TRIVY_DB_REPOSITORY:-ghcr.io/aquasecurity/trivy-db:2}" \
    "${tools_root}/trivy" sbom \
    --scanners vuln --skip-db-update --cache-backend memory \
    --severity HIGH,CRITICAL --timeout 5m --no-progress --format json \
    --output "${pending}/sbom-vulnerabilities.json" "${pending}/sbom.spdx.json" \
  || ! python3 "${assessment_tool}" \
    --scan "${pending}/sbom-vulnerabilities.json" \
    --image-id "${source_id}" \
    --output "${pending}/sbom-vulnerability-assessment.json" \
    --docker-bin "${CORESOME_DOCKER_BIN:-docker}"; then
  quarantine="${artifact_root}/_quarantine/${source_id#sha256:}"
  install -d -m 0700 "${quarantine}"
  for report in vulnerabilities.json vulnerability-assessment.json sbom.spdx.json \
    sbom-vulnerabilities.json sbom-vulnerability-assessment.json; do
    if [[ -s ${pending}/${report} ]]; then
      install -m 0600 "${pending}/${report}" "${quarantine}/${report}"
    fi
  done
  echo "image blocked by signed-inventory vulnerability policy; report=${quarantine}" >&2
  exit 1
fi

push_output=$(docker push "${target}")
digest=$(printf '%s\n' "${push_output}" |
  sed -n 's/.*digest: \(sha256:[0-9a-f]\{64\}\).*/\1/p' | tail -n 1)
[[ ${digest} =~ ^sha256:[0-9a-f]{64}$ ]] || {
  echo "registry did not return an immutable digest" >&2
  exit 1
}
digest_ref="${registry_prefix}/${repository}@${digest}"
artifacts="${artifact_root}/${repository}/${digest#sha256:}"
install -d -m 0700 "${artifacts}"
mv "${pending}/vulnerabilities.json" "${artifacts}/vulnerabilities.json"
mv "${pending}/vulnerability-assessment.json" "${artifacts}/vulnerability-assessment.json"
mv "${pending}/sbom.spdx.json" "${artifacts}/sbom.spdx.json"
mv "${pending}/sbom-vulnerabilities.json" "${artifacts}/sbom-vulnerabilities.json"
mv "${pending}/sbom-vulnerability-assessment.json" "${artifacts}/sbom-vulnerability-assessment.json"

password=$(cat "${config_root}/signing/password")
COSIGN_PASSWORD="${password}" "${tools_root}/cosign" sign \
  --key "${config_root}/signing/cosign.key" \
  --signing-config "${config_root}/signing/signing-config.json" \
  --yes "${digest_ref}"

COSIGN_PASSWORD="${password}" "${tools_root}/cosign" attest \
  --key "${config_root}/signing/cosign.key" \
  --type spdxjson --predicate "${artifacts}/sbom.spdx.json" \
  --signing-config "${config_root}/signing/signing-config.json" \
  --yes "${digest_ref}"

"${tools_root}/cosign" verify \
  --key "${config_root}/signing/cosign.pub" \
  --insecure-ignore-tlog=true "${digest_ref}" >/dev/null
"${tools_root}/cosign" verify-attestation \
  --key "${config_root}/signing/cosign.pub" \
  --insecure-ignore-tlog=true --type spdxjson "${digest_ref}" >/dev/null

python3 - "${artifacts}/publication.json" "${source_image}" "${source_id}" "${digest_ref}" "${artifacts}" <<'PY'
import json
import sys
import time
from pathlib import Path

path = Path(sys.argv[1])
path.write_text(
    json.dumps(
        {
            "source_image": sys.argv[2],
            "source_image_id": sys.argv[3],
            "registry_reference": sys.argv[4],
            "signature": "cosign-local-key",
            "sbom": "signed-spdx-json",
            "vulnerability_policy": "block-with-content-verified-header-assessment",
            "vulnerability_assessment": "content-verified",
            "artifacts_dir": sys.argv[5],
            "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
        indent=2,
        sort_keys=True,
    )
    + "\n",
    encoding="utf-8",
)
PY
chmod 0600 "${artifacts}/publication.json" "${artifacts}/sbom.spdx.json" \
  "${artifacts}/vulnerabilities.json" \
  "${artifacts}/vulnerability-assessment.json"
printf 'SIGNED_IMAGE_PUBLISHED reference=%s signature=verified sbom=signed scan=passed\n' \
  "${digest_ref}"
