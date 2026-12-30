#!/bin/bash
# Run in the retained browser lab. Only approved example inputs are mounted.
set -euo pipefail
umask 077
out=$(realpath "${1:?Output directory}")
sources=$(realpath "${2:?Phase 28.2 sample directory}")
mkdir -m 700 "$out"
d=$(mktemp -d "$out/lab.XXXXXXXX")
mkdir -p "$d/web/node_modules" "$d/samples/Resolve" "$d/samples/Retouch"
cp --parents coresome/*.py gateway/*.py gateway/static/*.{js,html,css} gateway/static/brand/*.svg \
    docs/evidence/phase28-2/browser/masters2.json web/e2e/phase284-export.mjs scripts/phase28_4/browser.py \
    scripts/phase25/editor_test.py scripts/phase28/browser.py "$d"
cp "$sources"/Resolve/{Villa-native,master-4096,master-8192}.png "$d/samples/Resolve/"
cp "$sources"/Retouch/{perfume,cutout,expanded,beach}.png "$d/samples/Retouch/"
cp "${AXE_CORE:?Reviewed axe.min.js}" "$d/axe.min.js"
pillow=$(python3 -c 'from pathlib import Path; import PIL; assert PIL.__version__=="12.3.0"; print(Path(PIL.__file__).parent.parent)')
cp -R "$pillow/PIL" "$pillow/pillow.libs" "$d"
img=sha256:2f29369043d81d6d69a815ceb80760f55e85f5020371ad06a4d996f18503ad1c
sudo -n docker run --rm --pull=never --init --network=none --cpus=2 --memory=4900m --tmpfs /tmp:rw,nosuid,nodev,size=1800m,mode=1777 --shm-size=512m \
    --cap-drop=ALL --security-opt=no-new-privileges -u "$(id -u):$(id -g)" \
    -v "$d":/test:ro -v "$PWD/web/node_modules":/test/web/node_modules:ro -v "$out":/out:rw \
    -w /test -e HOME=/tmp -e PYTHONPATH=/test -e AXE_CORE=/test/axe.min.js "$img" \
    python3 -B scripts/phase28_4/browser.py /out/results /test/samples webkit
