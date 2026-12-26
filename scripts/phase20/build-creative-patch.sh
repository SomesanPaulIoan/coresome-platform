#!/usr/bin/env bash
set -euo pipefail

# Patch only the Ubuntu UAPI headers in the reviewed ComfyUI runtime.
# The resulting local image must pass the full image publication gate.
base='coresome/comfyui:phase5s'
expected='sha256:04254f31e0b112fee70657a7d6c61667b112685893370ec7a1bda71454c2dfde'
test "$(docker image inspect --format '{{.Id}}' "$base")" = "$expected"
docker build --platform linux/amd64 --provenance=false --sbom=false \
  --tag coresome/comfyui:phase20-headers-163 - <<'DOCKERFILE'
FROM coresome/comfyui:phase5s
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends --only-upgrade linux-libc-dev=6.8.0-163.163 \
 && test "$(dpkg-query -W -f '${Version}' linux-libc-dev)" = 6.8.0-163.163 \
 && nvidia_header=/usr/include/linux/types.h \
 && test -r "$nvidia_header" \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*
LABEL org.opencontainers.image.base.digest="sha256:04254f31e0b112fee70657a7d6c61667b112685893370ec7a1bda71454c2dfde"
DOCKERFILE
