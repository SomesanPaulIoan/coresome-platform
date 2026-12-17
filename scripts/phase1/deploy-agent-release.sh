#!/usr/bin/env bash
set -Eeuo pipefail

source_dir=
version=
while [[ $# -gt 0 ]]; do
  case "$1" in
    --source) source_dir=${2:-}; shift 2 ;;
    --version) version=${2:-}; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
source_dir=${source_dir:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}
[[ -d ${source_dir}/coresome ]] || { echo "invalid source" >&2; exit 1; }
if [[ -z ${version} ]]; then
  version=$(PYTHONPATH="${source_dir}" /usr/bin/python3 -c 'import coresome; print(coresome.__version__)')
fi
[[ ${version} =~ ^[0-9A-Za-z][0-9A-Za-z._-]+$ ]] || {
  echo "invalid release version" >&2
  exit 1
}

root=/opt/coresome
release=${root}/releases/${version}
install -d -m 0755 "${root}" "${root}/releases"
temporary=$(mktemp -d "${root}/releases/.deploy-${version}.XXXXXX")
trap 'rm -rf -- "${temporary}"' EXIT
cp -a "${source_dir}/coresome" "${temporary}/coresome"
install -m 0755 "${source_dir}/packaging/agent-entrypoint.py" \
  "${temporary}/agent-entrypoint.py"
if [[ -d ${release} ]]; then
  previous="${root}/releases/.previous-${version}-$$"
  mv -- "${release}" "${previous}"
  mv -- "${temporary}" "${release}"
  rm -rf -- "${previous}"
else
  mv -- "${temporary}" "${release}"
fi
replacement="${root}/.current-$$"
ln -s "${release}" "${replacement}"
mv -Tf -- "${replacement}" "${root}/current"
trap - EXIT
systemctl restart coresome-agent.service
sleep 2
systemctl is-active --quiet coresome-agent.service
printf 'AGENT_RELEASE_DEPLOYED host=%s version=%s\n' "$(hostname -s)" "${version}"
