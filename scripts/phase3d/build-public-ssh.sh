#!/usr/bin/env bash
set -Eeuo pipefail

# Build the static public SSH ingress binary from the reviewed Go module.
# The toolchain is intentionally pinned; set CORESOME_GO_BIN to override only
# with the same toolchain version after reviewing the resulting checksum.

repo_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
output_arg=${1:-${repo_dir}/build/phase3d/coresome-public-ssh}
go_bin=${CORESOME_GO_BIN:-$(command -v go || true)}
expected_go=go1.27.5

[[ -n ${go_bin} && -x ${go_bin} ]] || {
  echo "Go ${expected_go} is required; set CORESOME_GO_BIN" >&2
  exit 1
}
[[ $(${go_bin} env GOVERSION) == "${expected_go}" ]] || {
  echo "expected ${expected_go}, got $(${go_bin} env GOVERSION)" >&2
  exit 1
}
mkdir -p "$(dirname "${output_arg}")"
output=$(cd "$(dirname "${output_arg}")" && pwd)/$(basename "${output_arg}")
(
  cd "${repo_dir}/public_ssh"
  "${go_bin}" mod verify
  "${go_bin}" test ./...
  "${go_bin}" vet ./...
  CGO_ENABLED=0 GOOS=linux GOARCH=${CORESOME_PUBLIC_SSH_GOARCH:-amd64} \
    "${go_bin}" build -trimpath -buildvcs=false \
      -ldflags='-s -w -buildid=' -o "${output}" .
)
chmod 0755 "${output}"
(cd "$(dirname "${output}")" && sha256sum "$(basename "${output}")" > "$(basename "${output}").sha256")
printf 'PUBLIC_SSH_BINARY_READY path=%s sha256=%s\n' \
  "${output}" "$(sha256sum "${output}" | awk '{print $1}')"
