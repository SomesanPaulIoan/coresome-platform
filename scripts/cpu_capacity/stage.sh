#!/usr/bin/env bash
# Build the isolated service overlays on the release workstation.
set -euo pipefail
out=${1:?new staging directory}
live_core=${2:?verified production core.py}
test "$(sha256sum "$live_core" | cut -d' ' -f1)" = fc85d9c2efb1c64e649c00dc242107275675ed0810ea8852b247c6d07d7a6c9f
git diff --exit-code HEAD -- commercial coresome scripts web/src tests >/dev/null
mkdir -m 700 "$out"
git archive HEAD scripts coresome commercial | tar -xf - -C "$out"
# Do not release unrelated dormant controller changes from the working tree.
cp "$live_core" "$out/coresome/core.py"
git diff 20e7470 HEAD -- coresome/core.py | (cd "$out"; patch --batch --fuzz=0 -p1)
mkdir -p "$out/web"
cp -a web/dist "$out/web/"
(cd "$out"; python3 -B -c 'from coresome.core import Orchestrator; from commercial.service import CommercialService')
