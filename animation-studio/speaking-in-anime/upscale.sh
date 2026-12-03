#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
  printf 'Usage: %s MASTER.mp4\n' "$0" >&2
  exit 2
fi

anime_master=$1
anime_output="${anime_master%.mp4}-1440p60.mp4"
if [[ -e "$anime_output" ]]; then
  printf 'Output already exists: %s\n' "$anime_output" >&2
  exit 1
fi

anime_candidate=$(mktemp "${anime_output%.mp4}.XXXXXX")
trap 'rm -f "$anime_candidate"' EXIT

ffmpeg -nostdin -v error -y -i "$anime_master" \
  -map 0:v:0 -map 0:a:0 -map 0:s:0 \
  -vf 'scale=2560:1440:flags=lanczos,setsar=1' \
  -c:v h264_videotoolbox -b:v 15M -maxrate 24M -profile:v high -pix_fmt yuv420p \
  -color_primaries bt709 -color_trc bt709 -colorspace bt709 \
  -c:a copy -c:s copy -map_metadata 0 -movflags +faststart -f mp4 "$anime_candidate"

ffmpeg -nostdin -v error -xerror -threads 8 -i "$anime_candidate" \
  -map 0:v:0 -map 0:a:0 -f null -
mv "$anime_candidate" "$anime_output"
printf '%s\n' "$anime_output"
