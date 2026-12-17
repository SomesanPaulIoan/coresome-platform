#!/usr/bin/env bash
set -Eeuo pipefail

[[ ${EUID} -eq 0 ]] || {
  echo "run as root" >&2
  exit 1
}

disk_mb=${CORESOME_BENCH_DISK_MB:-1024}
memory_mb=${CORESOME_BENCH_MEMORY_MB:-512}
seconds=${CORESOME_BENCH_SECONDS:-2}

[[ ${disk_mb} =~ ^[0-9]+$ && ${disk_mb} -ge 128 && ${disk_mb} -le 4096 ]] || {
  echo "CORESOME_BENCH_DISK_MB must be 128..4096" >&2
  exit 2
}
[[ ${memory_mb} =~ ^[0-9]+$ && ${memory_mb} -ge 128 && ${memory_mb} -le 2048 ]] || {
  echo "CORESOME_BENCH_MEMORY_MB must be 128..2048" >&2
  exit 2
}
[[ ${seconds} =~ ^[0-9]+$ && ${seconds} -ge 1 && ${seconds} -le 30 ]] || {
  echo "CORESOME_BENCH_SECONDS must be 1..30" >&2
  exit 2
}

tmp=$(mktemp -d /var/tmp/coresome-host-bench.XXXXXX)
memory_file="/dev/shm/coresome-host-bench-$$.bin"
cleanup() {
  for file in \
    "${memory_file}" \
    "${tmp}/disk.bin" \
    "${tmp}/disk-write.json" \
    "${tmp}/disk-read.json" \
    "${tmp}/memory-write.json" \
    "${tmp}/memory-read.json" \
    "${tmp}/cpu.txt"; do
    [[ ! -e ${file} ]] || unlink -- "${file}"
  done
  rmdir -- "${tmp}" 2>/dev/null || true
}
trap cleanup EXIT

run_fio() {
  local name=$1
  local output=$2
  shift 2
  fio --name="${name}" --group_reporting --output-format=json \
    --output="${output}" "$@"
}

run_fio disk_write "${tmp}/disk-write.json" \
  --filename="${tmp}/disk.bin" --size="${disk_mb}M" --bs=1M \
  --iodepth=16 --direct=1 --rw=write --end_fsync=1
run_fio disk_read "${tmp}/disk-read.json" \
  --filename="${tmp}/disk.bin" --size="${disk_mb}M" --bs=1M \
  --iodepth=16 --direct=1 --rw=read
run_fio memory_write "${tmp}/memory-write.json" \
  --filename="${memory_file}" --size="${memory_mb}M" --bs=1M \
  --iodepth=16 --direct=0 --rw=write
run_fio memory_read "${tmp}/memory-read.json" \
  --filename="${memory_file}" --size="${memory_mb}M" --bs=1M \
  --iodepth=16 --direct=0 --rw=read

openssl speed -elapsed -multi 4 -seconds "${seconds}" \
  -evp aes-256-gcm >"${tmp}/cpu.txt" 2>/dev/null

jq -n \
  --arg host "$(hostname -s)" \
  --arg kernel "$(uname -r)" \
  --arg captured_at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --argjson disk_mb "${disk_mb}" \
  --argjson memory_mb "${memory_mb}" \
  --argjson seconds "${seconds}" \
  --slurpfile disk_write "${tmp}/disk-write.json" \
  --slurpfile disk_read "${tmp}/disk-read.json" \
  --slurpfile memory_write "${tmp}/memory-write.json" \
  --slurpfile memory_read "${tmp}/memory-read.json" \
  --rawfile cpu_raw "${tmp}/cpu.txt" \
  '{
    host: $host,
    kernel: $kernel,
    captured_at: $captured_at,
    disk: {
      file_size_mb: $disk_mb,
      write_bw_bytes_s: $disk_write[0].jobs[0].write.bw_bytes,
      write_iops: $disk_write[0].jobs[0].write.iops,
      read_bw_bytes_s: $disk_read[0].jobs[0].read.bw_bytes,
      read_iops: $disk_read[0].jobs[0].read.iops
    },
    memory: {
      file_size_mb: $memory_mb,
      write_bw_bytes_s: $memory_write[0].jobs[0].write.bw_bytes,
      write_iops: $memory_write[0].jobs[0].write.iops,
      read_bw_bytes_s: $memory_read[0].jobs[0].read.bw_bytes,
      read_iops: $memory_read[0].jobs[0].read.iops
    },
    cpu: {
      tool: "openssl-speed",
      threads: 4,
      seconds: $seconds,
      command: (
        "openssl speed -elapsed -multi 4 -seconds "
        + ($seconds | tostring)
        + " -evp aes-256-gcm"
      ),
      output: ($cpu_raw | split("\n") | map(select(length > 0)))
    }
  }'
