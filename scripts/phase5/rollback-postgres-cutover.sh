#!/usr/bin/env bash
set -Eeuo pipefail

# Emergency rollback from PostgreSQL to the exact quiescent SQLite snapshots
# taken before the Phase 5 cutover. This script refuses to overwrite a write
# gap unless the operator explicitly confirms it has been reconciled.

usage() {
  cat >&2 <<'EOF'
usage: rollback-postgres-cutover.sh SNAPSHOT_DIR --apply --confirm-write-gap-reconciled

SNAPSHOT_DIR must be a timestamped directory beneath
/var/backups/coresome-postgres-cutover containing control.db, commercial.db,
gateway.db and manifest.json. Without --apply the command is a non-mutating
validation.
EOF
  exit 2
}

[[ $# -ge 1 ]] || usage
snapshot_dir=$1
shift
apply=false
confirmed=false
for arg in "$@"; do
  case "${arg}" in
    --apply) apply=true ;;
    --confirm-write-gap-reconciled) confirmed=true ;;
    *) usage ;;
  esac
done

[[ ${EUID} -eq 0 ]] || { echo "run as root on the Coresome VPS" >&2; exit 1; }
[[ ${snapshot_dir} =~ ^/var/backups/coresome-postgres-cutover/[0-9]{8}T[0-9]{6}Z$ ]] || {
  echo "snapshot directory is outside the approved rollback root" >&2
  exit 1
}
[[ -d ${snapshot_dir} && -f ${snapshot_dir}/manifest.json ]] || {
  echo "rollback snapshot is incomplete" >&2
  exit 1
}
[[ ${snapshot_dir} != *".."* ]]
for label in control commercial gateway; do
  [[ -f ${snapshot_dir}/${label}.db ]] || { echo "missing ${label}.db" >&2; exit 1; }
done

python3 - "${snapshot_dir}" <<'PY'
import hashlib, json, sqlite3, sys
from pathlib import Path
root = Path(sys.argv[1])
manifest = json.loads((root / "manifest.json").read_text())
for label in ("control", "commercial", "gateway"):
    path = root / f"{label}.db"
    expected = manifest["databases"][label]["sha256"]
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit(f"rollback snapshot checksum mismatch: {label}")
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        if connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit(f"rollback snapshot integrity failed: {label}")
        if connection.execute("PRAGMA foreign_key_check").fetchall():
            raise SystemExit(f"rollback snapshot foreign-key check failed: {label}")
    finally:
        connection.close()
PY

for service in coresome-control-plane.service coresome-commercial.service coresome-gateway.service; do
  printf 'current=%s\n' "${service}=$(systemctl is-active "${service}" || true)"
done
printf 'rollback_snapshot=%s apply=%s write_gap_confirmed=%s\n' \
  "${snapshot_dir}" "${apply}" "${confirmed}"

if [[ ${apply} != true ]]; then
  echo "DRY_RUN no production changes applied"
  exit 0
fi
[[ ${confirmed} == true ]] || {
  echo "refusing rollback without --confirm-write-gap-reconciled; PostgreSQL may contain post-cutover writes" >&2
  exit 1
}

stamp=$(date -u +%Y%m%dT%H%M%SZ)
quarantine=${snapshot_dir}/pg-era-${stamp}
install -d -m 0700 -o root -g root "${quarantine}"

# Stop the authoritative controller first. No two authorities may accept writes.
systemctl stop coresome-control-plane.service || true
systemctl stop coresome-commercial.service coresome-gateway.service || true
for service in coresome-control-plane.service coresome-commercial.service coresome-gateway.service; do
  state=$(systemctl is-active "${service}" || true)
  [[ ${state} != active && ${state} != activating ]] || {
    echo "Coresome service did not stop: ${service}" >&2
    exit 1
  }
done

restore_db() {
  local snapshot=$1 target=$2 owner=$3 group=$4
  local basename
  basename=$(basename "${target}")
  for suffix in '' '-wal' '-shm'; do
    if [[ -e ${target}${suffix} ]]; then
      mv "${target}${suffix}" "${quarantine}/${basename}${suffix}"
    fi
  done
  install -o "${owner}" -g "${group}" -m 0600 "${snapshot}" "${target}"
}

restore_db "${snapshot_dir}/control.db" /var/lib/coresome/control.db coresome coresome
restore_db "${snapshot_dir}/commercial.db" /var/lib/coresome-commercial/commercial.db coresome-commercial coresome-commercial
restore_db "${snapshot_dir}/gateway.db" /var/lib/coresome-gateway/gateway.db coresome-gateway coresome-gateway

for spec in \
  /etc/systemd/system/coresome-control-plane.service.d/20-postgresql.conf \
  /etc/systemd/system/coresome-commercial.service.d/20-postgresql.conf \
  /etc/systemd/system/coresome-gateway.service.d/20-postgresql.conf; do
  if [[ -e ${spec} ]]; then
    mv "${spec}" "${quarantine}/$(basename "$(dirname "${spec}")")-20-postgresql.conf"
  fi
done
systemctl daemon-reload

systemctl start coresome-control-plane.service
systemctl start coresome-commercial.service
systemctl start coresome-gateway.service
for _ in $(seq 1 30); do
  control=$(curl -ksS -o /dev/null -w '%{http_code}' --max-time 2 https://127.0.0.2:29444/healthz || true)
  commercial=$(curl -sS -o /dev/null -w '%{http_code}' --max-time 2 http://127.0.0.3:29480/healthz || true)
  gateway=$(curl -ksS -o /dev/null -w '%{http_code}' --max-time 2 https://127.0.0.7:29481/healthz || true)
  [[ ${control} == 200 && ${commercial} == 200 && ${gateway} == 200 ]] && break
  sleep 1
done
[[ ${control} == 200 && ${commercial} == 200 && ${gateway} == 200 ]] || {
  echo "SQLite rollback services did not become healthy" >&2
  exit 1
}

zecela=$(curl -sS -o /dev/null -w '%{http_code}' --max-time 10 \
  --resolve zecelaexamene.ro:443:127.0.0.1 https://zecelaexamene.ro/ || true)
python3 - "${snapshot_dir}/rollback-${stamp}.json" "${snapshot_dir}" "${quarantine}" "${zecela}" <<'PY'
import json, sys, time
from pathlib import Path
output, snapshot, quarantine, zecela = sys.argv[1:]
Path(output).write_text(json.dumps({
    "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "result": "rolled_back_to_sqlite",
    "snapshot": snapshot,
    "quarantined_postgresql_era_files": quarantine,
    "services_healthz": {"control": 200, "commercial": 200, "gateway": 200},
    "zecelaexamene_http": int(zecela),
    "postgresql_container_preserved": True,
}, indent=2, sort_keys=True) + "\n")
PY
echo "ROLLBACK_OK snapshot=${snapshot_dir} quarantine=${quarantine}"
