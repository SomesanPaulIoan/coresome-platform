#!/usr/bin/env bash
# VPS only. Stage both Vite bundles in the established release trees without
# reinstalling Python, changing configuration or interrupting gateway sessions.
set -Eeuo pipefail
umask 027
source_dir=${1:?directory containing web/dist and web/workspace-dist}
release=${2:?new release id}
[[ $EUID = 0 && $release =~ ^ui-[a-zA-Z0-9._-]{1,60}$ ]]
exec 9>/run/coresome-web-release.lock
flock -n 9
declare -A previous
services=(coresome-gateway coresome-commercial)
for service in "${services[@]}"; do
  root=/opt/$service
  previous[$service]=$(readlink -e "$root/current")
  [[ ${previous[$service]} == "$root"/releases/* && ! -e "$root/releases/$release" ]]
  systemctl is-active --quiet "$service"
  printf '%s previous=%s\n' "$service" "${previous[$service]}"
done

for service in "${services[@]}"; do
  dest=/opt/$service/releases/$release
  mkdir "$dest"
  cp -a "${previous[$service]}/." "$dest/"
  bundles=(dist)
  if [[ $service == coresome-gateway ]]; then bundles+=(workspace-dist); fi
  for bundle in "${bundles[@]}"; do
    src=$source_dir/web/$bundle
    [[ -s $src/index.html && -d $src/assets ]]
    # Retain earlier content-addressed assets for tabs opened during rollout.
    cp -a "$src/." "$dest/web/$bundle/"
    cmp "$src/index.html" "$dest/web/$bundle/index.html"
    for asset in "$src"/assets/*; do
      cmp "$asset" "$dest/web/$bundle/assets/${asset##*/}"
    done
  done
  chown -R root:"$service" "$dest"
  find "$dest" -type d -exec chmod 0750 {} +
  find "$dest" -type f -exec chmod 0640 {} +
done

switch_release() {
  local root=/opt/$1
  ln -s "$2" "$root/next-$release-$$"
  mv -Tf "$root/next-$release-$$" "$root/current"
}
rollback() {
  trap - ERR
  for service in "${services[@]}"; do
    switch_release "$service" "${previous[$service]}"
  done
  echo "Restored previous web releases" >&2
  exit 1
}
trap rollback ERR
for service in "${services[@]}"; do
  switch_release "$service" "releases/$release"
done
curl -fsS --max-time 10 http://127.0.0.3:29480/ | cmp - "$source_dir/web/dist/index.html"
curl -fsS --max-time 10 http://127.0.0.3:29480/healthz >/dev/null
echo "Active web release $release"
