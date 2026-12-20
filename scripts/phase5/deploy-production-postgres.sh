#!/usr/bin/env bash
set -Eeuo pipefail

# Deploy the bounded, loopback-only Coresome PostgreSQL 17 service on the
# existing production VPS. This script never modifies zle-prod-* containers or
# the educational database. Database activation is performed separately by the
# controlled cutover after encrypted backups and quiescence checks pass.

[[ ${EUID} -eq 0 ]] || { echo "run as root on the Coresome VPS" >&2; exit 1; }

image=postgres@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325
image_id=sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325
container=coresome-postgres
volume=coresome-postgres-data
network=coresome-postgres-internal
bind_address=127.0.0.3
host_port=55432
postgres_uid=70
postgres_gid=70

declare -A protected=(
  [zle-prod-app-1]=27f3c9f251b1
  [zle-prod-caddy-1]=66e392389e1f
  [zle-prod-postgres-1]=d9ae6154d8f2
)

for name in "${!protected[@]}"; do
  actual=$(docker inspect --format '{{slice .Id 0 12}}' "${name}" 2>/dev/null || true)
  [[ ${actual} == "${protected[${name}]}" ]] || {
    echo "protected container identity mismatch: ${name}" >&2
    exit 1
  }
done

docker image inspect "${image}" >/dev/null 2>&1 || docker pull "${image}" >/dev/null
installed_id=$(docker image inspect "${image}" --format '{{.Id}}')
[[ ${installed_id} == "${image_id}" ]] || {
  echo "pinned PostgreSQL image identity mismatch" >&2
  exit 1
}

install -d -m 0700 -o root -g root /etc/coresome-postgres
install -d -m 0700 -o root -g root /etc/coresome-postgres/secrets

env_file=/etc/coresome-postgres/postgres.env
if [[ ! -s ${env_file} ]]; then
  temporary=$(mktemp /etc/coresome-postgres/postgres.env.XXXXXX)
  chmod 0600 "${temporary}"
  superuser_password=$(openssl rand -hex 32)
  {
    printf 'POSTGRES_USER=postgres\n'
    printf 'POSTGRES_DB=postgres\n'
    printf 'POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256 --auth-local=trust --encoding=UTF8 --locale=C\n'
    printf 'POSTGRES_PASSWORD=%s\n' "${superuser_password}"
  } > "${temporary}"
  unset superuser_password
  mv "${temporary}" "${env_file}"
fi

if ! docker network inspect "${network}" >/dev/null 2>&1; then
  # Docker suppresses published ports on an --internal network. A dedicated
  # bridge with the host publication restricted to 127.0.0.3 keeps the
  # database unreachable from Tailscale/public interfaces without relying on
  # unverified host-firewall changes.
  docker network create --driver bridge "${network}" >/dev/null
fi
if ! docker volume inspect "${volume}" >/dev/null 2>&1; then
  docker volume create "${volume}" >/dev/null
fi

if ! docker container inspect "${container}" >/dev/null 2>&1; then
  # The one-shot helper only fixes ownership of the dedicated named volume.
  docker run --rm --network none --user 0:0 "${image}" \
    chown "${postgres_uid}:${postgres_gid}" /var/lib/postgresql/data

  docker run -d \
    --name "${container}" \
    --restart=unless-stopped \
    --user "${postgres_uid}:${postgres_gid}" \
    --read-only \
    --tmpfs /var/run/postgresql:rw,noexec,nosuid,nodev,size=16m,uid=${postgres_uid},gid=${postgres_gid},mode=0755 \
    --tmpfs /tmp:rw,noexec,nosuid,nodev,size=32m,uid=${postgres_uid},gid=${postgres_gid},mode=0700 \
    --cap-drop=ALL \
    --security-opt=no-new-privileges:true \
    --memory=384m \
    --memory-swap=384m \
    --cpus=0.25 \
    --cpu-shares=128 \
    --blkio-weight=100 \
    --pids-limit=64 \
    --oom-score-adj=500 \
    --network "${network}" \
    --network-alias coresome-postgres \
    --publish "${bind_address}:${host_port}:5432" \
    --mount "type=volume,source=${volume},target=/var/lib/postgresql/data" \
    --env-file "${env_file}" \
    --log-driver=json-file \
    --log-opt=max-size=10m \
    --log-opt=max-file=3 \
    --health-cmd='pg_isready -h 127.0.0.1 -p 5432 -U postgres -d postgres' \
    --health-interval=15s \
    --health-timeout=5s \
    --health-retries=6 \
    "${image}" \
    postgres \
      -c max_connections=40 \
      -c shared_buffers=48MB \
      -c work_mem=2MB \
      -c maintenance_work_mem=16MB \
      -c effective_cache_size=128MB \
      -c max_wal_size=512MB \
      -c min_wal_size=128MB \
      -c wal_compression=on \
      -c fsync=on \
      -c full_page_writes=on \
      -c synchronous_commit=on \
      -c password_encryption=scram-sha-256 \
      -c log_min_duration_statement=250 \
      -c idle_in_transaction_session_timeout=60s \
      -c lock_timeout=10s >/dev/null
else
  [[ $(docker inspect --format '{{.Config.Image}}' "${container}") == "${image}" ]]
  [[ $(docker inspect --format '{{.Config.User}}' "${container}") == "${postgres_uid}:${postgres_gid}" ]]
  [[ $(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "${container}") == true ]]
  [[ $(docker inspect --format '{{.HostConfig.Memory}}' "${container}") == 402653184 ]]
  [[ $(docker inspect --format '{{.HostConfig.NanoCpus}}' "${container}") == 250000000 ]]
  [[ $(docker inspect --format '{{.HostConfig.PidsLimit}}' "${container}") == 64 ]]
  [[ $(docker inspect --format '{{.HostConfig.OomScoreAdj}}' "${container}") == 500 ]]
  [[ $(docker inspect --format '{{range .HostConfig.CapDrop}}{{.}} {{end}}' "${container}") == 'ALL ' ]]
  docker start "${container}" >/dev/null
fi

for _ in $(seq 1 60); do
  status=$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "${container}")
  [[ ${status} == healthy ]] && break
  [[ ${status} == exited || ${status} == dead ]] && {
    echo "Coresome PostgreSQL exited during startup" >&2
    docker logs --tail 60 "${container}" >&2
    exit 1
  }
  sleep 1
done
[[ ${status} == healthy ]] || { echo "Coresome PostgreSQL did not become healthy" >&2; exit 1; }

# The Unix socket exists only inside this container. Host connections still use
# SCRAM, while root-only docker exec can administer the cluster without putting
# the superuser password in a process argument or shell history. Normalize an
# already-initialized volume from the first deployment attempt as well.
docker exec -u "${postgres_uid}:${postgres_gid}" "${container}" \
  sed -i -E 's/^local([[:space:]]+all[[:space:]]+all[[:space:]]+)scram-sha-256$/local\1trust/' \
  /var/lib/postgresql/data/pg_hba.conf
docker exec -u "${postgres_uid}:${postgres_gid}" "${container}" \
  pg_ctl reload -D /var/lib/postgresql/data >/dev/null
[[ $(docker exec "${container}" psql -X -A -t -U postgres -d postgres -c "SHOW max_connections") == 40 ]] || {
  echo "Coresome PostgreSQL connection budget is not 40" >&2
  exit 1
}

declare -A databases=(
  [control]=coresome_control
  [commercial]=coresome_commercial
  [gateway]=coresome_gateway
)
declare -A services=(
  [control]=coresome
  [commercial]=coresome-commercial
  [gateway]=coresome-gateway
)
declare -A dsn_files=(
  [control]=/etc/coresome/postgres.dsn
  [commercial]=/etc/coresome-commercial/postgres.dsn
  [gateway]=/etc/coresome-gateway/postgres.dsn
)

for label in control commercial gateway; do
  password_file=/etc/coresome-postgres/secrets/${label}.pass
  if [[ ! -s ${password_file} ]]; then
    umask 077
    openssl rand -hex 32 > "${password_file}"
  fi
  [[ $(stat -c '%U:%G %a' "${password_file}") == 'root:root 600' ]]
done

python3 - <<'PY' | docker exec -i "${container}" psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres >/dev/null
from pathlib import Path
passwords = {
    label: Path(f"/etc/coresome-postgres/secrets/{label}.pass").read_text().strip()
    for label in ("control", "commercial", "gateway")
}
print("BEGIN;")
for label in ("control", "commercial", "gateway"):
    owner = f"coresome_{label}_owner"
    app = f"coresome_{label}_app"
    password = passwords[label]
    if not password.isalnum():
        raise SystemExit("generated password has unexpected characters")
    print(f"DO $do$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{owner}') THEN CREATE ROLE {owner} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE; END IF; END $do$;")
    print(f"DO $do$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{app}') THEN CREATE ROLE {app} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS; END IF; END $do$;")
    print(f"ALTER ROLE {app} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS PASSWORD '{password}';")
print("COMMIT;")
PY

for label in control commercial gateway; do
  database=${databases[${label}]}
  owner=coresome_${label}_owner
  exists=$(docker exec "${container}" psql -X -A -t -U postgres -d postgres \
    -c "SELECT 1 FROM pg_database WHERE datname='${database}'")
  if [[ ${exists} != 1 ]]; then
    docker exec "${container}" psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres \
      -c "CREATE DATABASE \"${database}\" OWNER \"${owner}\" TEMPLATE template0 ENCODING 'UTF8';" >/dev/null
  fi
done

for label in control commercial gateway; do
  service_user=${services[${label}]}
  target=${dsn_files[${label}]}
  install -d -m 0755 -o root -g root "$(dirname "${target}")"
  password=$(cat "/etc/coresome-postgres/secrets/${label}.pass")
  dsn="postgresql://coresome_${label}_app:${password}@${bind_address}:${host_port}/${databases[${label}]}?connect_timeout=10&application_name=coresome-${label}"
  temporary=$(mktemp "${target}.XXXXXX")
  chmod 0600 "${temporary}"
  printf '%s\n' "${dsn}" > "${temporary}"
  unset password dsn
  chown "${service_user}:${service_user}" "${temporary}"
  chmod 0400 "${temporary}"
  mv "${temporary}" "${target}"
done

[[ $(docker inspect --format '{{.State.Running}}' "${container}") == true ]]
[[ $(docker inspect --format '{{.State.Health.Status}}' "${container}") == healthy ]]
[[ $(docker inspect --format '{{(index (index .NetworkSettings.Ports "5432/tcp") 0).HostIp}}' "${container}") == "${bind_address}" ]]
[[ $(docker inspect --format '{{(index (index .NetworkSettings.Ports "5432/tcp") 0).HostPort}}' "${container}") == "${host_port}" ]]
[[ $(docker network inspect "${network}" --format '{{.Internal}}') == false ]]

printf 'CORESOME_POSTGRES_READY container=%s image=%s bind=%s:%s memory_mb=384 cpu=0.25 pids=64 databases=3 dsn_files=staged\n' \
  "${container}" "${image_id}" "${bind_address}" "${host_port}"
