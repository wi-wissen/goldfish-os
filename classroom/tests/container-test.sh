#!/usr/bin/env bash
# Fast checks of the classroom management in a container, without building
# the image: the pupil side (announcement, pictures, Viewed, lock, what is
# refused), the app Klassenraum against it, and what goldfish-classroom-prepare
# does for the roles and without classroom.json. Takes about a minute and a
# half once the container is built (the first build downloads GNOME Shell
# and the rest, several minutes). The checks only the VM can do are listed at
# the end of the output; the VM test is .github/test-vm/classroom-test.sh.
#
#   classroom/tests/container-test.sh [OUTPUT-DIR]
#
# Needs podman with privileged containers (for the UTS namespace the app runs
# in). A proxy's CA certificate for the build: CONTAINER_TEST_CA=FILE.
# Another Fedora 45 image to build on (less to download and store):
# CONTAINER_TEST_BASE=IMAGE.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
out=${1:-$(mktemp -d)}
mkdir -p "$out"
# Another tag (and container name) for runs side by side: CONTAINER_TEST_IMAGE.
image=${CONTAINER_TEST_IMAGE:-localhost/goldfish-classroom-test}

build=(podman build -t "$image" -f "$here/Containerfile")
if [ -n "${CONTAINER_TEST_BASE:-}" ]; then
    build+=(--build-arg "BASE=$CONTAINER_TEST_BASE")
fi
if [ -n "${CONTAINER_TEST_CA:-}" ]; then
    build+=(-v "$CONTAINER_TEST_CA:/etc/pki/ca-trust/source/anchors/container-test.crt:ro"
        --build-arg "https_proxy=${https_proxy:-}" --network host)
fi
"${build[@]}" "$here" > "$out/build.log" 2>&1 || { tail -n 20 "$out/build.log"; exit 1; }

echo "Output in $out"
podman run --rm --name "$(basename "${image%%:*}")-$$" --privileged --hostname r204-07 --network slirp4netns \
    -v "$repo:/src:ro,Z" -v "$out:/out:Z" "$image" bash /src/classroom/tests/in-container.sh
