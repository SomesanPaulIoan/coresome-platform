#!/usr/bin/env bash
set -Eeuo pipefail

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo_dir=$(cd "${script_dir}/../.." && pwd)
source_file=${repo_dir}/packaging/ssh-audit-compat/audit_compat.c
output=${1:-${repo_dir}/coresome/sshd_audit_compat.so}

[[ -r ${source_file} ]] || { echo "missing shim source" >&2; exit 1; }
command -v gcc >/dev/null || { echo "gcc is required" >&2; exit 1; }

temporary="${output}.tmp.$$"
trap 'python3 -c '\''import pathlib,sys; pathlib.Path(sys.argv[1]).unlink(missing_ok=True)'\'' "${temporary}"' EXIT
gcc -shared -fPIC -O2 -Wall -Wextra -Werror -o "${temporary}" "${source_file}"
chmod 0644 "${temporary}"
mv -f "${temporary}" "${output}"
trap - EXIT
sha256sum "${output}"
