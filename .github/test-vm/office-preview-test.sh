#!/usr/bin/env bash
# Tries a preview of Marmota Office in the VM, before it is on FlatPark
# (office-preview-checks.sh): run by .github/workflows/test-server.yml (input
# "script"). The preview is only for this test: the image installs the
# Flatpak. For another preview, change the address and the checksum (from
# SHA256SUMS of the same release).
#
#   office-preview-test.sh IMAGE WORKDIR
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

GOLDFISH_PREVIEW_URL=https://github.com/wi-wissen/marmota-office/releases/download/v0.1.4-rc.25/Marmota-Office-0.1.4-rc.25-linux-x64.tar.gz
GOLDFISH_PREVIEW_SHA256=c6715dd73f673e8b12af4da19c3f1ce16f4211bcbf287b5f0015b7f62696ac2a
export GOLDFISH_PREVIEW_URL GOLDFISH_PREVIEW_SHA256
export GOLDFISH_TEST_ONLY=preview GOLDFISH_TEST_SKIP_APPS=1
exec "$here/run-test.sh" localhost:5001/goldfish-os:overlay "$work"
