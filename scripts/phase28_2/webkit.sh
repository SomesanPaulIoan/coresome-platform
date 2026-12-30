#!/bin/bash
# Keep the fixture private and run in the existing offline WebKit lab.
set -euo pipefail
umask 077
out=$(realpath "${1:?Output directory}")
fixture=$(realpath "${2:?Directory of authorized sources}")
mkdir -m 700 "$out"
d=$(mktemp -d "$out/lab.XXXXXXXX")
mkdir -p "$d/web/node_modules"
cp --parents coresome/*.py gateway/static/*.{js,html,css} gateway/static/brand/*.svg web/e2e/phase282-{editor,checks}.mjs scripts/phase28_2/browser.py \
    scripts/phase25/editor_test.py scripts/phase28/browser.py "$d"
mkdir "$d/fixtures"
cp "$fixture"/*.png "$d/fixtures/"
cp "${AXE_CORE:?Reviewed axe.min.js}" "$d/axe.min.js"
pillow=$(python3 -c 'from pathlib import Path; import PIL; assert PIL.__version__=="12.3.0"; print(Path(PIL.__file__).parent.parent)')
cp -R "$pillow/PIL" "$pillow/pillow.libs" "$d"
img=sha256:2f29369043d81d6d69a815ceb80760f55e85f5020371ad06a4d996f18503ad1c
sudo -n docker run --rm --pull=never --init --network=none --cpus=2 --memory=3400m --tmpfs /tmp:rw,nosuid,nodev,size=750m,mode=1777 --shm-size=512m \
    --cap-drop=ALL --security-opt=no-new-privileges -u "$(id -u):$(id -g)" \
    -v "$d":/test:ro -v "$PWD/web/node_modules":/test/web/node_modules:ro -v "$out":/out:rw \
    -w /test -e HOME=/tmp -e PYTHONPATH=/test -e AXE_CORE=/test/axe.min.js "$img" \
    python3 -B scripts/phase28_2/browser.py /out/results /test/fixtures webkit
