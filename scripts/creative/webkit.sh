#!/bin/bash
# The retained browser runtime has the WebKit GTK dependencies. No GPU or network.
set -euo pipefail
umask 077
out=$(realpath "${1:?empty output path}")
samples=$(realpath "${2:?qualification anchors}")
pillow=$(python3 -c 'from pathlib import Path; import PIL; print(Path(PIL.__file__).parent.parent)')
if [[ ! -d "$pillow/pillow.libs" || ! -f "$pillow/PIL/_imaging.cpython-312-x86_64-linux-gnu.so" ]]; then
    echo 'Activate the Python 3.12 environment with the Linux x86_64 Pillow wheel and bundled libraries.' >&2
    exit 2
fi
mkdir -m 700 "$out"
lab=$(mktemp -d "$out/lab.XXXXXXXX")
mkdir -p "$lab/web/node_modules" "$lab/samples"
cp --parents coresome/*.py gateway/*.py gateway/static/*.{js,html,css} gateway/static/brand/*.svg \
  scripts/creative/browser.py scripts/phase28_4/browser.py scripts/phase25/editor_test.py \
  scripts/phase28/browser.py web/e2e/coresome-assets.mjs "$lab"
cp "$samples"/{mira0,mira2,mira3,casa1,nara0,sol1}.png "$lab/samples/"
extra=()
if [[ $# == 3 ]]; then
    mkdir "$lab/templates"
    cp "$3"/{Mira,CasaMarea}.zip "$lab/templates/"
    extra=(--templates /test/templates)
fi
cp -R "$pillow/PIL" "$pillow/pillow.libs" "$lab"
img=sha256:2f29369043d81d6d69a815ceb80760f55e85f5020371ad06a4d996f18503ad1c
sudo -n docker run --rm --pull=never --init --network=none --cpus=2 --memory=3600m \
    --tmpfs /tmp:rw,nosuid,nodev,size=1200m,mode=1777 --shm-size=512m --cap-drop=ALL \
    --security-opt=no-new-privileges -u "$(id -u):$(id -g)" -v "$lab":/test:ro \
    -v "$PWD/web/node_modules":/test/web/node_modules:ro -v "$out":/out:rw \
    -w /test -e HOME=/tmp -e PYTHONPATH=/test "$img" python3 -B scripts/creative/browser.py /out/results /test/samples webkit "${extra[@]}"
