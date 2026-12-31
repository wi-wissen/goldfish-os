#!/usr/bin/env bash
# The public keys of the image signature and what the device accepts
# (build/image-signing.py). The last step, so that no package update writes
# over the rules. Stops the build while config/signing/ has no keys.
set -euo pipefail
python3 /ctx/build/image-signing.py install /ctx/config
