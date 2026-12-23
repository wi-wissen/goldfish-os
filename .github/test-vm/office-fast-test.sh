#!/usr/bin/env bash
# Fast VM test of Marmota Office (check 21 of run-test.sh), without an image
# build: run by .github/workflows/test-server.yml (input "script") on the
# published image with the branch's parts laid over it
# (overlay.Containerfile, which takes the app list of the branch too). Its
# folder site-shots/ has the pictures of the desktop and the office apps for
# the website.
#
#   office-fast-test.sh IMAGE WORKDIR
#
# As classroom-blocks-fast-test.sh: IMAGE goes into a second local registry
# (port 5001), then run-test.sh runs with the sections "office" and
# "pictures" (site-pictures.sh, further apps for the website), without
# check 16 (the section waits for the app). The full image build with all
# checks stays the final proof.
set -euo pipefail

image=$1
work=$2
here=$(cd "$(dirname "$0")" && pwd)

command -v skopeo > /dev/null || sudo apt-get install -y -q skopeo
python3 -c 'import docx' 2> /dev/null || sudo apt-get install -y -q python3-docx
command -v ffmpeg > /dev/null || sudo apt-get install -y -q ffmpeg
command -v mkfs.vfat > /dev/null || sudo apt-get install -y -q dosfstools
sudo podman run --detach --name overlay-registry --publish 5001:5000 docker.io/library/registry:2
for _ in $(seq 30); do curl -sf http://localhost:5001/v2/ > /dev/null && break; sleep 1; done
sudo podman push --quiet --tls-verify=false "$image" docker://localhost:5001/goldfish-os:overlay
sudo podman rmi "$image" > /dev/null || true
mkdir -p "$HOME/.config/containers/registries.conf.d"
printf '[[registry]]\nlocation = "localhost:5001"\ninsecure = true\n' \
    > "$HOME/.config/containers/registries.conf.d/90-goldfish-overlay.conf"

export GOLDFISH_TEST_ONLY=office,pictures GOLDFISH_TEST_SKIP_APPS=1
exec "$here/run-test.sh" localhost:5001/goldfish-os:overlay "$work"
