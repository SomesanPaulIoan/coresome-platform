#!/usr/bin/env bash
set -Eeuo pipefail

usage() {
  cat <<'EOF'
Usage: sudo install-agent.sh \
  --source <repository-root> \
  --host-id <rig1|rig2|rig3|rig4> \
  --control-url <https://100.106.202.56:9443> \
  --ca-file <control-plane-CA-certificate> \
  --token-file <one-time-enrollment-token-file> \
  --tailscale-ip <host-tailscale-ip>
EOF
}

source_dir=
host_id=
control_url=
ca_file=
token_file=
tailscale_ip=
while [[ $# -gt 0 ]]; do
  case "$1" in
    --source) source_dir=${2:-}; shift 2 ;;
    --host-id) host_id=${2:-}; shift 2 ;;
    --control-url) control_url=${2:-}; shift 2 ;;
    --ca-file) ca_file=${2:-}; shift 2 ;;
    --token-file) token_file=${2:-}; shift 2 ;;
    --tailscale-ip) tailscale_ip=${2:-}; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

[[ ${EUID} -eq 0 ]] || { echo "run as root" >&2; exit 1; }
for value in source_dir host_id control_url ca_file token_file tailscale_ip; do
  [[ -n ${!value} ]] || { echo "missing --${value//_/-}" >&2; exit 1; }
done
[[ -d ${source_dir}/coresome ]] || { echo "invalid source" >&2; exit 1; }
[[ -r ${ca_file} && -r ${token_file} ]] || { echo "missing PKI/token file" >&2; exit 1; }

version=$(PYTHONPATH="${source_dir}" /usr/bin/python3 -c 'import coresome; print(coresome.__version__)')
root=/opt/coresome
release=${root}/releases/${version}
install -d -m 0755 "${root}" "${root}/releases"
install -d -m 0700 /var/lib/coresome-agent /var/lib/coresome-agent/instances
install -d -m 0700 /etc/coresome-agent

temporary=$(mktemp -d "${root}/releases/.install-${version}.XXXXXX")
trap 'rm -rf -- "${temporary}"' EXIT
cp -a "${source_dir}/coresome" "${temporary}/coresome"
if [[ -d ${source_dir}/models/cache ]]; then
  install -d -m 0755 "${temporary}/coresome/model_cache_manifests"
  install -m 0644 "${source_dir}"/models/cache/*.json \
    "${temporary}/coresome/model_cache_manifests/"
fi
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

PYTHONPATH="${release}" /usr/bin/python3 -m coresome.enroll \
  --host-id "${host_id}" \
  --control-url "${control_url}" \
  --ca-file "${ca_file}" \
  --token-file "${token_file}" \
  --output-dir /etc/coresome-agent \
  --tailscale-ip "${tailscale_ip}"
rm -f -- "${ca_file}" "${token_file}"

install -m 0644 "${source_dir}/systemd/coresome-agent.service" \
  /etc/systemd/system/coresome-agent.service
systemctl daemon-reload
systemctl enable --now coresome-agent.service
sleep 2
systemctl is-active --quiet coresome-agent.service || {
  systemctl --no-pager status coresome-agent.service >&2 || true
  exit 1
}
printf 'AGENT_OK host=%s version=%s\n' "${host_id}" "${version}"

