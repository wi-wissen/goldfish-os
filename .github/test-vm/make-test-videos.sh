#!/usr/bin/env bash
# Makes the test videos for the VM test (checks 18 and 19):
#
#   make-test-videos.sh DIR
#
# Files of 20 seconds, 1280x720: four plain colours of 5 seconds each, red,
# green, blue, yellow. A player that shows them in this order has decoded the
# file; a frozen first frame stays red. The sound track is a 440 Hz tone.
#   test-h264.mp4    H.264 and AAC in MP4
#   test-h265.mkv    H.265 (HEVC) and AAC in Matroska
#   test-vp9.webm    VP9 and Opus in WebM
#   concat-h264.mp4  H.264 in MP4, without sound, for the Concat check
set -euo pipefail

dir=$1
mkdir -p "$dir"

inputs=()
for colour in red green blue yellow; do
    inputs+=(-f lavfi -i "color=c=${colour}:s=1280x720:r=25:d=5")
done
inputs+=(-f lavfi -i "sine=frequency=440:sample_rate=48000:duration=20")
concat="[0:v][1:v][2:v][3:v]concat=n=4:v=1:a=0,format=yuv420p[v]"

encode() { # file options...
    local file=$1
    shift
    ffmpeg -hide_banner -loglevel error -y "${inputs[@]}" -filter_complex "$concat" -map '[v]' "$@" "$dir/$file"
}
# Input 4 is the tone.
encode test-h264.mp4 -map 4:a -c:v libx264 -preset veryfast -c:a aac -movflags +faststart
encode test-h265.mkv -map 4:a -c:v libx265 -preset veryfast -x265-params log-level=error -c:a aac
encode test-vp9.webm -map 4:a -c:v libvpx-vp9 -deadline realtime -cpu-used 8 -b:v 1M -c:a libopus
encode concat-h264.mp4 -c:v libx264 -preset veryfast -movflags +faststart

for file in test-h264.mp4 test-h265.mkv test-vp9.webm concat-h264.mp4; do
    echo "$file: $(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height \
        -show_entries format=duration,format_name -of compact=p=0:nk=1 "$dir/$file" | tr '\n' ' ')"
done
