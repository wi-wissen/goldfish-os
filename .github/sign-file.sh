#!/usr/bin/env bash
# Signs a file with the project's key (the one of the images, see
# .github/sign-image.sh) and writes the signature next to it, FILE.sig.
# Anyone can check it with OpenSSL and the public key:
#
#   openssl dgst -sha256 -verify main.pub -signature FILE.sig FILE
#
#   sign-file.sh FILE
#
# The key comes from the environment: SIGNING_KEY (the content of
# main.private) and SIGNING_PASSPHRASE. cosign reads that file; its container
# runs without a network, so nothing about the file goes anywhere. CONFIG_DIR
# is for the test (.github/test-vm/test-signing.sh).
set -euo pipefail

file=$1
root=$(cd "$(dirname "$0")/.." && pwd)
public=${CONFIG_DIR:-$root/config}/signing/main.pub
# v3.1.7
cosign=ghcr.io/sigstore/cosign/cosign@sha256:14c59b6bf8c81a92558aef3628978860e0ca4997797cff8d1bb363d61266134d

if [ -z "${SIGNING_KEY:-}" ] || [ -z "${SIGNING_PASSPHRASE:-}" ]; then
    echo "::error::The private key is missing: set the secrets IMAGE_SIGNING_KEY and IMAGE_SIGNING_PASSPHRASE of the environment \"signing\" (config/signing/README.md)." >&2
    exit 1
fi
rm -f "$file.sig"
# The values reach the container by their names, not on a command line.
COSIGN_PRIVATE_KEY=$SIGNING_KEY COSIGN_PASSWORD=$SIGNING_PASSPHRASE \
    "${CONTAINER_TOOL:-docker}" run --rm -i --network none -e COSIGN_PRIVATE_KEY -e COSIGN_PASSWORD "$cosign" \
    sign-blob --yes --key env://COSIGN_PRIVATE_KEY --new-bundle-format=false --use-signing-config=false \
    --tlog-upload=false - < "$file" | base64 -d > "$file.sig.new"
openssl dgst -sha256 -verify "$public" -signature "$file.sig.new" "$file" > /dev/null || {
    rm -f "$file.sig.new"
    echo "::error::The signature of ${file} does not match config/signing/main.pub." >&2
    exit 1
}
mv "$file.sig.new" "$file.sig"
echo "${file} signed: ${file}.sig"
