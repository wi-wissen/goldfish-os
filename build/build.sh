#!/usr/bin/env bash
# Entry point of the image build, called once from the Containerfile.
# Runs every numbered step in build/ in order (10-..., 20-..., ...). The
# initramfs (build/initramfs.sh) and os-release (build/os-release.sh) follow
# in layers of their own; see the Containerfile.
# The repository's build/ and config/ directories are mounted at /ctx.
set -euo pipefail

for step in /ctx/build/[0-9][0-9]-*.sh; do
    echo "==> ${step##*/}"
    bash "$step"
done
