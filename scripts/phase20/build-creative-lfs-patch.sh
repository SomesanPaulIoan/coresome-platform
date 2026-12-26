#!/usr/bin/env bash
set -euo pipefail

base='coresome/comfyui:phase20-runtime-candidate'
expected='sha256:3306a96241d4a105ca716df81ce4b84229454ceeb5dcfde6e7c4c0c6b6a44992'
test "$(docker image inspect --format '{{.Id}}' "$base")" = "$expected"

build_dir=$(mktemp -d)
trap 'rm -rf -- "$build_dir"' EXIT
mkdir "$build_dir/image"
curl --fail --silent --show-error --location --max-time 120 --retry 2 \
  https://go.dev/dl/go1.27.5.linux-amd64.tar.gz --output "$build_dir/go.tgz"
curl --fail --silent --show-error --location --max-time 45 --retry 2 \
  https://codeload.github.com/git-lfs/git-lfs/tar.gz/refs/tags/v3.8.1 \
  --output "$build_dir/git-lfs.tgz"
(
  cd "$build_dir"
  sha256sum --check <<'SUMS'
174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91  go.tgz
6ab3e7ffa03014f3ca574f06c1df835ccf9e8c079a3c5c1134b95bdff9c106c0  git-lfs.tgz
SUMS
  tar -xzf go.tgz
  tar -xzf git-lfs.tgz
  cd git-lfs-3.8.1
  export GOTOOLCHAIN=local GOMAXPROCS=2 CGO_ENABLED=0 GOFLAGS=-modcacherw
  export GOCACHE="$build_dir/go-cache" GOMODCACHE="$build_dir/go-modules"
  go_bin="$build_dir/go/bin/go"
  "$go_bin" get github.com/klauspost/compress@v1.20.2 golang.org/x/net@v0.64.0
  sha256sum --check <<'SUMS'
bff3639b67b505b375674137efd4e2b06e22d527e13dbfb32ee4fb93c4b0ec08  go.mod
184d78b77a32d072afbc66e5bf0c0484475cec8dafadc28494a07c26e1dc6895  go.sum
SUMS
  "$go_bin" build -p 2 -mod=readonly -trimpath -buildvcs=false \
    -ldflags '-s -w -X github.com/git-lfs/git-lfs/v3/config.Vendor=Coresome' \
    -o "$build_dir/image/git-lfs" ./git-lfs.go
  "$go_bin" mod verify
  "$go_bin" version -m "$build_dir/image/git-lfs"
)

docker build --platform linux/amd64 --provenance=false --sbom=false --network none \
  --tag coresome/comfyui:phase20-lfs-patched -f - "$build_dir/image" <<'DOCKERFILE'
FROM coresome/comfyui:phase20-runtime-candidate
COPY --chmod=0755 git-lfs /usr/local/bin/git-lfs
RUN git lfs version | grep -q '^git-lfs/3\.8\.1 .*go 1\.27\.5' \
 && repo=$(mktemp -d) \
 && git -C "$repo" init -q \
 && git -C "$repo" lfs install --local \
 && git -C "$repo" lfs track '*.bin' \
 && printf 'synthetic artifact' > "$repo/sample.bin" \
 && git -C "$repo" add .gitattributes sample.bin \
 && git -C "$repo" show :sample.bin | grep -qx 'version https://git-lfs.github.com/spec/v1' \
 && rm -rf "$repo"
LABEL org.opencontainers.image.base.digest="sha256:3306a96241d4a105ca716df81ce4b84229454ceeb5dcfde6e7c4c0c6b6a44992"
DOCKERFILE
