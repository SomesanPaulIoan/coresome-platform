#!/bin/bash
# Run from the repository root with an empty private output directory.
set -euo pipefail
: "${CORESOME_AXE_PATH:?Set CORESOME_AXE_PATH to the reviewed axe.min.js}"
out=$(realpath "${1:?Supply an empty output directory}")
[[ -d $out && -z $(ls -A "$out") ]]
d=$(mktemp -d)
mkdir -p "$d/web/node_modules"
cp --parents coresome/*.py gateway/static/*.{js,html} gateway/static/brand/*.svg web/e2e/phase21-creator.mjs \
  docs/evidence/phase21/{connected.mp4,vertical.mp4,continuity.jpg,portrait.jpg} \
  docs/evidence/phase21-2/wan-{a14b-managed,i2v-managed-vertical}.mp4 "$d"
cp "$CORESOME_AXE_PATH" "$d/axe.min.js"
image=$(docker image inspect --format '{{.Id}}' coresome-local-test:browser-phase242-resolute)
docker run --rm --pull=never --init --network=none --cpus=2 --memory=2200m --shm-size=512m \
  --cap-drop=ALL --security-opt=no-new-privileges -u "$(id -u):$(id -g)" \
  -v "$d":/test:ro -v "$PWD/web/node_modules":/test/web/node_modules:ro -v "$out":/out:rw \
  -w /test -e HOME=/tmp -e CREATOR_BROWSER_CHANNEL=chrome -v /opt/google/chrome:/opt/google/chrome:ro \
  -e CORESOME_CREATOR_TEST_OUTPUT=/out -e CORESOME_CREATOR_LOCAL_STORYBOARD=1 \
  -e CORESOME_CREATOR_PRO=1 -e CORESOME_AXE_PATH=/test/axe.min.js "$image" node web/e2e/phase21-creator.mjs
