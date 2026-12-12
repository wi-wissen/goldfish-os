#!/usr/bin/env bash
# Makes the test videos for the VM test (checks 18 and 19):
#
#   make-test-videos.sh DIR
#
# Three files of 20 seconds, 1280x720: four plain colours of 5 seconds each,
# red, green, blue, yellow. A player that shows them in this order has
# decoded the file; a frozen first frame stays red.
#   test-h264.mp4   H.264 in MP4
#   test-h265.mkv   H.265 (HEVC) in Matroska
#   test-vp9.webm   VP9 in WebM
set -euo pipefail

dir=$1
mkdir -p "$dir"

inputs=()
for colour in red green blue yellow; do
    inputs+=(-f lavfi -i "color=c=${colour}:s=1280x720:r=25:d=5")
done
concat="[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0,format=yuv420p[v]"

encode() { # file codec options...
    local file=$1
    shift
    ffmpeg -hide_banner -loglevel error -y "${inputs[@]}" -filter_complex "$concat" -map '[v]' "$@" "$dir/$file"
}
encode test-h264.mp4 -c:v libx264 -preset veryfast -movflags +faststart
encode test-h265.mkv -c:v libx265 -preset veryfast -x265-params log-level=error
encode test-vp9.webm -c:v libvpx-vp9 -deadline realtime -cpu-used 8 -b:v 1M

for file in test-h264.mp4 test-h265.mkv test-vp9.webm; do
    echo "$file: $(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height \
        -show_entries format=duration,format_name -of compact=p=0:nk=1 "$dir/$file" | tr '\n' ' ')"
done
