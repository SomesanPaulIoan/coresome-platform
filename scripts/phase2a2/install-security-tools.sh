#!/usr/bin/env bash
set -Eeuo pipefail

# Install pinned, checksum-verified supply-chain tools outside PATH.

COSIGN_VERSION=${COSIGN_VERSION:-v3.1.6}
SYFT_VERSION=${SYFT_VERSION:-v1.58.0}
TRIVY_VERSION=${TRIVY_VERSION:-v0.77.0}
install_root=${CORESOME_SECURITY_TOOLS_ROOT:-/opt/coresome-security-tools}

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
install -d -m 0755 "${install_root}"
temporary=$(mktemp -d /var/tmp/coresome-security-tools.XXXXXX)
trap 'rm -rf -- "${temporary}"' EXIT

download() {
  local url=$1 destination=$2
  curl -fsSL --retry 5 --retry-delay 5 --retry-all-errors \
    --connect-timeout 30 --max-time 900 -o "${destination}" "${url}"
}

verify_download() {
  local filename=$1 expected actual
  expected=$(awk -v name="${filename}" '$2 == name {print $1}' "${temporary}/${filename}.checksums")
  [[ ${expected} =~ ^[0-9a-f]{64}$ ]] || {
    echo "missing checksum for ${filename}" >&2
    exit 1
  }
  actual=$(sha256sum "${temporary}/${filename}" | awk '{print $1}')
  [[ ${actual} == "${expected}" ]] || {
    echo "checksum mismatch for ${filename}" >&2
    exit 1
  }
}

syft_name="syft_${SYFT_VERSION#v}_linux_amd64.tar.gz"
trivy_name="trivy_${TRIVY_VERSION#v}_Linux-64bit.tar.gz"

download \
  "https://github.com/sigstore/cosign/releases/download/${COSIGN_VERSION}/cosign-linux-amd64" \
  "${temporary}/cosign-linux-amd64" &
cosign_pid=$!
download \
  "https://github.com/anchore/syft/releases/download/${SYFT_VERSION}/${syft_name}" \
  "${temporary}/${syft_name}" &
syft_pid=$!
download \
  "https://github.com/aquasecurity/trivy/releases/download/${TRIVY_VERSION}/${trivy_name}" \
  "${temporary}/${trivy_name}" &
trivy_pid=$!
download \
  "https://github.com/sigstore/cosign/releases/download/${COSIGN_VERSION}/cosign_checksums.txt" \
  "${temporary}/cosign-linux-amd64.checksums" &
cosign_sum_pid=$!
download \
  "https://github.com/anchore/syft/releases/download/${SYFT_VERSION}/syft_${SYFT_VERSION#v}_checksums.txt" \
  "${temporary}/${syft_name}.checksums" &
syft_sum_pid=$!
download \
  "https://github.com/aquasecurity/trivy/releases/download/${TRIVY_VERSION}/trivy_${TRIVY_VERSION#v}_checksums.txt" \
  "${temporary}/${trivy_name}.checksums" &
trivy_sum_pid=$!
wait "${cosign_pid}"
wait "${syft_pid}"
wait "${trivy_pid}"
wait "${cosign_sum_pid}"
wait "${syft_sum_pid}"
wait "${trivy_sum_pid}"

verify_download cosign-linux-amd64
verify_download "${syft_name}"
verify_download "${trivy_name}"
install -m 0755 "${temporary}/cosign-linux-amd64" "${install_root}/cosign"

syft_dir="${temporary}/syft"
install -d -m 0755 "${syft_dir}"
tar -xzf "${temporary}/${syft_name}" -C "${syft_dir}"
syft_binary=$(find "${syft_dir}" -type f -name syft -print -quit)
[[ -x ${syft_binary} ]] || { echo "syft binary missing" >&2; exit 1; }
install -m 0755 "${syft_binary}" "${install_root}/syft"

trivy_dir="${temporary}/trivy"
install -d -m 0755 "${trivy_dir}"
tar -xzf "${temporary}/${trivy_name}" -C "${trivy_dir}"
trivy_binary=$(find "${trivy_dir}" -type f -name trivy -print -quit)
[[ -x ${trivy_binary} ]] || { echo "trivy binary missing" >&2; exit 1; }
install -m 0755 "${trivy_binary}" "${install_root}/trivy"

"${install_root}/cosign" version
"${install_root}/syft" version
"${install_root}/trivy" --version
printf 'SECURITY_TOOLS_INSTALLED root=%s cosign=%s syft=%s trivy=%s\n' \
  "${install_root}" "${COSIGN_VERSION}" "${SYFT_VERSION}" "${TRIVY_VERSION}"
