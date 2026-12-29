#!/usr/bin/env bash
# Run from the repository root with the approved export and the Studio-only recording.
set -euo pipefail
ridge=${1:?original Light-over-the-Ridge.mp4}
recording=${2:?Studio recording from the first cut}
public=web/public/docs/benchmarks
out=web/public/home
mkdir -p "$out"
check_source() {
  test "$(sha256sum "$1" | cut -d' ' -f1)" = "$2" || { echo "Unreviewed source" >&2; exit 1; }
}
check_source "$ridge" c066614ef8198177139c1316ada4f2476f7cff028ba67a487902406768fadb88
check_source "$recording" 8ed377213cdba39f43fca087b669d80092205305005aee3c9d1f10852e732422
check_source "$public/first-light.mp4" f8671fc28b84420ad7c9efcfa7883447391d7d17732c1b3635a605810ec864f5
encode() {
  ffmpeg -nostdin -loglevel error -n -threads 2 "$@"
}
for kind in mp4 webm; do
  if [[ "$kind" == mp4 ]]; then
    codec=(-c:v libx264 -preset slow -crf 21 -movflags +faststart -c:a aac -b:a 128k)
  else
    codec=(-c:v libvpx-vp9 -b:v 0 -crf 30 -row-mt 1 -cpu-used 3 -c:a libopus -b:a 96k)
    encode -i "$public/first-light.mp4" -an -map_metadata -1 "${codec[@]}" -threads 3 "$out/coast.webm"
  fi
  encode -i "$ridge" -map_metadata -1 -vf scale=1280:720:flags=lanczos "${codec[@]}" -threads 3 "$out/ridge.$kind"
  # Omit the idle interval and the entire account / elapsed-charge toolbar.
  encode -ss 1744 -t 27 -i "$recording" -an -map_metadata -1 \
    -vf "select='lt(t,13)+gte(t,16)',setpts=N/25/TB,crop=1440:904:0:96,fps=15" \
    "${codec[@]}" -threads 3 "$out/workflow.$kind"
done
poster() {
  local -a seek=()
  if [[ "$2" != 0 ]]; then seek=(-ss "$2"); fi
  encode "${seek[@]}" -i "$1" -frames:v 1 -map_metadata -1 -vf "${5:-}scale=$4:-2:flags=lanczos" \
    -c:v libwebp -quality 86 -compression_level 6 "$out/$3-$4.webp"
  test -s "$out/$3-$4.webp"
}
for w in 640 1120 1920; do poster "$ridge" 2.8 ridge "$w"; done
for w in 480 832; do
  poster "$public/first-light.mp4" 1 coast "$w"
  poster "$public/flux-klein-observatory.jpg" 0 observatory "$w"
  poster "$public/wan-tram-frame.jpg" 0 tram "$w"
done
for w in 720 1440; do
  poster docs/evidence/phase25-4/production-timeline.png 0 studio "$w" 'crop=1440:904:0:96,'
done
