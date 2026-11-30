#!/bin/sh
set -eu
source_file=$1
render_file=$2
progress_file=$3

ffmpeg -nostdin -n -hide_banner -loglevel warning -nostats -stats_period 3 -xerror \
  -progress "$progress_file" -filter_threads 8 -i "$source_file" \
  -map 0:v:0 -map 0:a:0 -map_metadata -1 \
  -vf 'scale=in_color_matrix=bt709,format=bgr0,xbr=n=2,scale=1280:720:flags=area:out_color_matrix=bt709,format=yuv420p' \
  -c:v libx264 -preset veryfast -crf 14 -threads:v 6 -fps_mode passthrough -video_track_timescale 24000 \
  -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709 \
  -c:a copy -metadata title='Awkward Fan Encounters — Authorized Demo' \
  -movflags +faststart "$render_file"
