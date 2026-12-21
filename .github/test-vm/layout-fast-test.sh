#!/usr/bin/env bash
# Fast VM test of the desktop layouts (check 35, layout-test.sh), without an
# image build: run by .github/workflows/test-server.yml (input "script") on
# the published image with the branch's parts laid over it
# (overlay.Containerfile, which installs Dash to Dock, Tiling Assistant and
# Sushi with build/88-layouts.sh).
#
#   layout-fast-test.sh IMAGE WORKDIR
#
# As classroom-blocks-fast-test.sh: IMAGE goes into a second local registry
# (port 5001), then run-test.sh runs with the section "layout" only, without
# check 16 (the apps). The full image build with all checks stays the final
# proof.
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
mkdir -p "$HOME/.config/containers/registries.conf.d"
printf '[[registry]]\nlocation = "localhost:5001"\ninsecure = true\n' \
    > "$HOME/.config/containers/registries.conf.d/90-goldfish-overlay.conf"

# With a second monitor (a second graphics card), for the layouts' checks
# of two monitors (layout-test.sh, heads_check).
export GOLDFISH_TEST_ONLY=layout GOLDFISH_TEST_SKIP_APPS=1 GOLDFISH_TEST_HEADS=2
exec "$here/run-test.sh" localhost:5001/goldfish-os:overlay "$work"
