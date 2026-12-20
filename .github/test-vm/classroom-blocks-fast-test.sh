#!/usr/bin/env bash
# Fast VM test of the classroom management's blocks for removable storage
# and media devices, without an image build: run by
# .github/workflows/test-server.yml (input "script") on the published image
# with the branch's parts laid over it (overlay.Containerfile).
#
#   classroom-blocks-fast-test.sh IMAGE WORKDIR
#
# IMAGE is in root's local container storage. run-test.sh takes its image
# from a registry, so the image goes into a second local registry (port
# 5001; run-test.sh starts its own on 5000). Then run-test.sh runs with the
# section "classroom" only, without check 16 (the apps), and of that the checks 32a (the pupil side runs),
# 32o, 32p, 32q (classroom-blocks-test.sh), 32r (a blank screen) and 32k (a restart lifts the
# blocks). The full image build with all checks stays the final proof.
set -euo pipefail

image=$1
work=$2
here=$(cd "$(dirname "$0")" && pwd)

command -v skopeo > /dev/null || sudo apt-get install -y -q skopeo
command -v mkfs.vfat > /dev/null || sudo apt-get install -y -q dosfstools
sudo podman run --detach --name overlay-registry --publish 5001:5000 docker.io/library/registry:2
for _ in $(seq 30); do curl -sf http://localhost:5001/v2/ > /dev/null && break; sleep 1; done
sudo podman push --quiet --tls-verify=false "$image" docker://localhost:5001/goldfish-os:overlay
sudo podman rmi "$image" > /dev/null || true
# skopeo (run-test.sh) reads the registry without TLS.
mkdir -p "$HOME/.config/containers/registries.conf.d"
printf '[[registry]]\nlocation = "localhost:5001"\ninsecure = true\n' \
    > "$HOME/.config/containers/registries.conf.d/90-goldfish-overlay.conf"

export GOLDFISH_TEST_ONLY=classroom GOLDFISH_TEST_SKIP_APPS=1
export GOLDFISH_CLASSROOM_CHECKS=${GOLDFISH_CLASSROOM_CHECKS:-"a o p q r k"}
exec "$here/run-test.sh" localhost:5001/goldfish-os:overlay "$work"
