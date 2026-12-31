#!/usr/bin/env bash
# The image a job of test-vm.yml tests, written to GITHUB_ENV as IMAGE.
#
#   choose-image.sh IMAGE [ARCHIVE]
#
# IMAGE    image with tag; empty for IMAGE:latest from config/school.env
# ARCHIVE  the image as a file (podman save, zstd), from a run on a
#          development branch, which publishes nothing (build-image.yml): it is
#          loaded into root's container storage, where IMAGE is its name.
set -euo pipefail

image=${1:-}
archive=${2:-}
here=$(cd "$(dirname "$0")" && pwd)
if [ -n "$archive" ]; then
    [[ "$image" == localhost/* ]] || { echo "::error::an image from a file must be named localhost/..., not '${image}'"; exit 1; }
    zstd -dc "$archive" | sudo podman load
    rm -f "$archive"
    sudo podman image exists "$image" || { echo "::error::${image} is not in ${archive}"; exit 1; }
elif [ -z "$image" ]; then
    image="$(bash "$here/../../system/usr/libexec/goldfish/env-value" "$here/../../config/school.env" IMAGE):latest"
fi
echo "IMAGE=${image,,}" >> "$GITHUB_ENV"
echo "Testing ${image,,}"
