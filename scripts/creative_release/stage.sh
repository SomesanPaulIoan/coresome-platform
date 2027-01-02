#!/bin/bash
# Overlay only the committed Image Studio delta on the attested public release.
set -euo pipefail
umask 077
cd "$(git rev-parse --show-toplevel)"
rev=$(git rev-parse --verify "${1:?Committed revision}^{commit}")
base=8c6671ad58bc04e3f97a491aaf6bf4aa1d679a3b
delta=$(git rev-parse --verify a32e34a^{commit})
stage=${2:?New private build directory outside the repository}
[[ $stage = /* && ! -e $stage && ! -L $stage ]]
mkdir "$stage"
stage=$(realpath "$stage")
remote=(ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -i "$HOME/.ssh/pcg-hostinger-edge-ed25519" root@100.119.169.43)
mkdir "$stage/source" "$stage/build"
paths=(commercial/service.py gateway/server.py gateway/static/image-studio.js gateway/static/image-studio.css)
git archive "$base" web "${paths[@]}" | tar xf - -C "$stage/build"
git diff -U1 "$delta" "$rev" -- "${paths[@]}" gateway/static/coresome-assets.js web/src/AppsPages.tsx web/src/types.ts |
  (cd "$stage/build" && git apply -)
# The deployed Video page predates its in-progress edition selector. Scope shared styles to Image.
git show "$rev":web/src/apps.css | python3 -c '
import sys
css=sys.stdin.read().splitlines()
desktop=[s for s in css if s.startswith(".vs-editions")]
mobile=[s.strip() for s in css if s.startswith("  .vs-editions")]
image=[s for s in css if s.startswith((".is-config #image-gpu", ".is-config:has(#image-gpu)"))]
assert (len(desktop),len(mobile),len(image))==(7,2,2)
print()
for row in desktop: print(".is-config "+row)
print("@container(max-width:390px) {")
for row in mobile: print("  .is-config "+row)
print("}")
print(*image,sep="\n")
' >>"$stage/build/web/src/apps.css"
ln -s "$PWD/web/node_modules" "$stage/build/web/node_modules"
(cd "$stage/build/web" && ./node_modules/.bin/tsc -b && npm run build:commercial) >"$stage/build.log" 2>&1
git archive "$rev" scripts coresome commercial docs/evidence/phase28-2/stage3-deploy.json \
  docs/evidence/phase28-3/deployment.json docs/evidence/phase28-4/deployment.json \
  docs/evidence/phase28-5/deployment.json docs/evidence/coresome-assets/rig2.json \
  docs/evidence/phase21-2/comfy-image-assessment.json docs/evidence/phase21-2/comfy-signature-sbom.json \
  models/candidates/qwen-image-edit-2511-fp8mixed.json | tar xf - -C "$stage/source"
mkdir "$stage/source/web"
cp -R "$stage/build/web/dist" "$stage/source/web/dist"
cp -R "$stage/build/gateway" "$stage/source/gateway"
cp "$stage/build/commercial/service.py" "$stage/source/commercial/"
caps=coresome/creator_capabilities.py
"${remote[@]}" "cat /opt/coresome-commercial/current/$caps" >"$stage/baseline.py"
python3 - "$stage/baseline.py" "$stage/source/$caps" <<'PY'
import sys, hashlib
from pathlib import Path
src,dst=map(Path,sys.argv[1:])
old,new=src.read_bytes(),dst.read_bytes()
assert hashlib.sha256(old).hexdigest()=="f779ce3beceb73650e8e83e0122bcbe35501df32c763b94601886ea6388822e2"
k=b"\n\nIMAGE_RELEASE ="
assert old.count(k)==new.count(k)==1
dst.write_bytes(old[:old.index(k)]+new[new.index(k):])
PY
printf %s "$rev" >"$stage/source/revision"
(cd "$stage/source" && python3 -B -c 'from commercial.service import CommercialService; from coresome.creator_capabilities import IMAGE_PRO_CONFIGURATION; print(IMAGE_PRO_CONFIGURATION)')
tar -C "$stage/source" -czf "$stage/source.tgz" .
if [[ ${3:-} == --stage ]]; then
  sum=$(sha256sum "$stage/source.tgz" | cut -d' ' -f1)
  target=/root/imagepro-${rev:0:12}
  "${remote[@]}" "set -eu; umask 077; mkdir '$target'; cd '$target'; cat >source.tgz
    echo '$sum  source.tgz' | sha256sum -c - >&2
    tar -xzf source.tgz
    python3 -B -m scripts.creative_release.release check '$rev'" <"$stage/source.tgz"
fi
