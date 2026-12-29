#!/usr/bin/env bash
# Editorial cut of existing, already published Coresome results. No optical flow or new generation.
set -euo pipefail
out=web/public/home
src=web/public/docs/benchmarks
sha256sum --quiet -c scripts/phase26_1/sources.sha256
for kind in mp4 webm; do
  if [[ "$kind" == mp4 ]]; then
    codec=(-c:v libx264 -preset slow -crf 22 -movflags +faststart -c:a aac -b:a 128k)
  else
    codec=(-c:v libvpx-vp9 -b:v 0 -crf 31 -row-mt 1 -cpu-used 3 -c:a libopus -b:a 96k)
  fi
  ffmpeg -v error -n -nostdin -threads 2 -ss 2.8 -i "$out/ridge.mp4" -t 7.5 -an -map_metadata -1 \
    -vf 'fps=16,scale=960:540:flags=lanczos' "${codec[@]}" -threads 3 "$out/hero.$kind"
  ffmpeg -v error -n -nostdin -threads 2 -filter_complex_threads 2 \
    -i "$out/ridge.mp4" -i "$src/first-light.mp4" \
    -framerate 24 -loop 1 -t 2.25 -i "$src/flux-klein-observatory.jpg" \
    -framerate 24 -loop 1 -t 2.25 -i "$src/qwen-2512-blue-hour.jpg" \
    -framerate 24 -loop 1 -t 1.75 -i "$src/wan-tram-frame.jpg" -i "$src/wan-a14b-managed.mp4" \
    -filter_complex '[0:v]split=2[a][z];
     [a]trim=end_frame=78,setpts=PTS-STARTPTS,setsar=1[v0];
     [1:v]fps=24,trim=end_frame=84,scale=1280:720,setsar=1[v1];
     [2:v]scale=1280:1280,crop=1280:720:0:270,setsar=1,fade=in:n=6,fade=out:s=48:n=6[v2];
     [3:v]scale=1280:1280,crop=1280:720:0:235,setsar=1,fade=in:n=6,fade=out:s=48:n=6[v3];
     [4:v]scale=1280:720,setsar=1,fade=in:n=6,fade=out:s=36:n=6[v4];
     [5:v]fps=24,trim=end_frame=66,scale=1280:738,crop=1280:720,setsar=1[v5];
     [z]trim=start_frame=378,setpts=PTS-STARTPTS,setsar=1,fade=out:s=48:n=12[v6];
     [v0][v1][v2][v3][v4][v5][v6]concat=n=7:v=1:a=0,format=yuv420p[v]' \
    -map '[v]' -map 0:a:0 -map_metadata -1 -t 18.25 "${codec[@]}" -threads 3 "$out/reel.$kind"
done
ffmpeg -v error -n -nostdin -i "$out/ridge.mp4" -vn -map_metadata -1 -c:a copy -movflags +faststart "$out/ridge.m4a"
