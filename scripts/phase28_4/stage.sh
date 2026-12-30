#!/bin/bash
# Stage a committed gateway build for the locked, idle-window installer.
set -euo pipefail
umask 077
cd "$(git rev-parse --show-toplevel)"
rev=$(git rev-parse --verify "${1:?Committed revision}^{commit}")
target=/root/image284-${rev:0:12}
remote=(ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -i "$HOME/.ssh/pcg-hostinger-edge-ed25519" root@100.119.169.43)
files=(scripts coresome commercial gateway/server.py gateway/static/image-{studio.js,export.js,studio.css}
  docs/evidence/phase28-1 docs/evidence/phase28-2/stage3-deploy.json docs/evidence/phase28-3/deployment.json
  docs/evidence/phase21-2/comfy-{image-assessment,signature-sbom}.json web/public/licenses/sdxl-base-1.0.txt)
git archive "$rev" "${files[@]}" | "${remote[@]}" "set -eu; umask 077; mkdir '$target'; cd '$target'
  tar -xf -; mkdir -p web/dist/licenses agents
  cp web/public/licenses/sdxl-base-1.0.txt web/dist/licenses/
  printf %s '$rev' >revision
  python3 -B scripts/phase28_4/release.py check '$rev'"
