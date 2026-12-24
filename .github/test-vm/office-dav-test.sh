#!/usr/bin/env bash
# Marmota Office on WebDAV drives, with a plain server and a Nextcloud
# (office-dav-checks.sh). Run by .github/workflows/test-server.yml (input
# "script").
#
#   office-dav-test.sh IMAGE WORKDIR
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

export GOLDFISH_TEST_ONLY=officedav GOLDFISH_TEST_SKIP_APPS=1
exec "$here/run-test.sh" localhost:5001/goldfish-os:overlay "$work"
