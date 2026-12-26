#!/usr/bin/env bash
set -euo pipefail

baseline=coresome/cuda-ubuntu:phase5s
baseline_id=sha256:221446466acb3e403bc0b08b102a93840cb2880b57d91f81035141e340927c17
tool_donor=coresome/comfyui:phase20-lfs-patched
tool_donor_id=sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488
test "$(docker image inspect --format '{{.Id}}' "$baseline")" = "$baseline_id"
test "$(docker image inspect --format '{{.Id}}' "$tool_donor")" = "$tool_donor_id"

context=$(mktemp -d)
trap 'rmdir -- "$context"' EXIT
docker build --platform linux/amd64 --provenance=false --sbom=false \
  --tag coresome/cuda-ubuntu:phase20-2-remediation-candidate -f - "$context" <<'DOCKERFILE'
FROM coresome/comfyui:phase20-lfs-patched AS release-tools
FROM coresome/cuda-ubuntu:phase5s
RUN apt-get update \
 && apt-get install -y --no-install-recommends --only-upgrade linux-libc-dev=6.8.0-163.163 \
 && test "$(dpkg-query -W -f '${Version}' linux-libc-dev)" = 6.8.0-163.163 \
 && dpkg --purge git-lfs python3-pip python3-setuptools python3-wheel \
 && apt-get clean \
 && find /var/lib/apt/lists -maxdepth 1 -type f -delete
COPY --from=release-tools --chmod=0755 /usr/local/bin/git-lfs /usr/local/bin/git-lfs
COPY --from=release-tools --chmod=0644 /usr/share/doc/git-lfs-upstream/LICENSE.md /usr/share/doc/git-lfs-upstream/LICENSE.md
RUN git lfs version | grep -q '^git-lfs/3\.8\.1 .*go 1\.27\.5' \
 && python --version && python3 --version && pip --version && pip3 --version \
 && python3 -m pip check \
 && python3 -c 'import setuptools, wheel; print(setuptools.__version__, wheel.__version__)' \
 && python3 -m venv --system-site-packages /tmp/verify-venv \
 && /tmp/verify-venv/bin/python -m pip --version \
 && rm -rf /tmp/verify-venv
LABEL org.opencontainers.image.base.digest="sha256:221446466acb3e403bc0b08b102a93840cb2880b57d91f81035141e340927c17"
DOCKERFILE
