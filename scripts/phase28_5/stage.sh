#!/bin/bash
# Rebuild the committed revision and stage only the two reviewed gateway changes.
set -euo pipefail
umask 077
cd "$(git rev-parse --show-toplevel)"
rev=$(git rev-parse --verify "${1:?Committed revision}^{commit}")
base=77bc22cb8faff6af7a9f7b9d3df66be720f808ab
stage=$(mktemp -d)
target=/root/identity285-${rev:0:12}
remote=(ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -i "$HOME/.ssh/pcg-hostinger-edge-ed25519" root@100.119.169.43)
mkdir -p "$stage"/{source,build,source/gateway/static}
git archive "$rev" web | tar xf - -C "$stage/build"
ln -s "$PWD/web/node_modules" "$stage/build/web/node_modules"
(cd "$stage/build/web" && npm run build:commercial >"$stage/build.log" 2>&1)
diff -qr web/dist "$stage/build/web/dist"
git archive "$rev" scripts coresome commercial gateway/static/image-studio.js docs/evidence/phase28-2/stage3-deploy.json \
  docs/evidence/phase28-3/deployment.json docs/evidence/phase28-4/deployment.json | tar xf - -C "$stage/source"
mkdir "$stage/source/web"
cp -R "$stage/build/web/dist" "$stage/source/web/dist"
# The installed shell predates independent development changes in main.
app=gateway/static/application.js
"${remote[@]}" "cat /opt/coresome-gateway/current/$app" >"$stage/source/$app"
echo "30f934b7ec1b5f2f3b2cb58d53f1e8e1bba51e826d3b3ed53f8acdaa8d853495  $stage/source/$app" | sha256sum -c - >&2
git diff -U0 "$base" "$rev" -- "$app" | (cd "$stage/source" && git apply --unidiff-zero -)
echo "4164e82eca0d687cab8215d48ac23f56e1f22d7f900b4a62c228c4a589179c82  $stage/source/$app" | sha256sum -c - >&2
printf %s "$rev" >"$stage/source/revision"
tar -C "$stage/source" -czf "$stage/source.tgz" .
sum=$(sha256sum "$stage/source.tgz" | cut -d' ' -f1)
"${remote[@]}" "set -eu; umask 077; mkdir '$target'; cd '$target'; cat >source.tgz
  echo '$sum  source.tgz' | sha256sum -c - >&2
  tar -xzf source.tgz
  python3 -B scripts/phase28_5/release.py check '$rev'" <"$stage/source.tgz"
