#!/bin/bash
# Test only. No publication or changes to existing services.
set -euo pipefail
cd "$(dirname "$0")"
context=$(mktemp -d)
trap 'rm -f -- "$context"/{busybox,busybox-binsh,ssl_client}-1.38.0-r13.apk; rmdir "$context"' EXIT
for package in busybox busybox-binsh ssl_client; do
    file="$package-1.38.0-r13.apk"
    curl --fail --retry 2 -o "$context/$file" "https://dl-cdn.alpinelinux.org/alpine/v3.25/main/x86_64/$file"
done
(cd "$context" && sha256sum --check - <<'SUMS'
c052b732278c0ddae64ae49c1e1c0c0243a2657402a3dbd2028d6e75f24b1c8b  busybox-1.38.0-r13.apk
dff14c9e59422138bc9317b8a6eedaf23aae8ed05b82b02a7d3a1dbf12cad7a4  busybox-binsh-1.38.0-r13.apk
5933ae84f4ad0d1e60752ff39a8016e4a649f0e6817f3cb712f82234a7e97b0f  ssl_client-1.38.0-r13.apk
SUMS
)
docker build -f PostgreSQL.Dockerfile --tag coresome-local-test:pg17-phase241 "$context"
docker build -f Browser.Dockerfile --tag coresome-local-test:browser-phase241 "$context"
