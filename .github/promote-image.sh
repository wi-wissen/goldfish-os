#!/usr/bin/env bash
# Gives the image that SOURCE points to further tags in the same repository,
# without rebuilding or re-uploading anything: the digest of SOURCE is
# resolved once, then each TAG gets exactly that digest (skopeo copy
# --preserve-digests of IMAGE@DIGEST; within one repository only the
# manifest is written, the layers are already there). Every tag is checked
# afterwards. The signature (.github/sign-image.sh) is stored under the digest,
# so it holds for the new tags too and needs no copying.
#
#   promote-image.sh [--expect-version VERSION] IMAGE:SOURCE TAG...
#
# Used by build-image.yml (a tested build becomes :testing) and
# build-stick.yml (a stable release: the tested version becomes :stable and
# :latest). --expect-version refuses to promote if the image's version
# label is not VERSION (the version the maintainer tested). Prints the
# version and the digest that were promoted. The registry login comes from
# the caller. TLS_VERIFY=false is only for the test against a local registry
# without TLS (.github/test-vm/test-promote.sh).
set -euo pipefail
tls=${TLS_VERIFY:-true}

expected=""
if [ "${1:-}" = --expect-version ]; then
    expected=$2
    shift 2
fi
if [ $# -lt 2 ]; then
    echo "usage: $0 [--expect-version VERSION] IMAGE:SOURCE TAG..." >&2
    exit 2
fi
source_ref=$1
shift
image=${source_ref%:*}
case "$image" in
    "" | */ | *@*) echo "::error::not an image with a tag: ${source_ref}" >&2; exit 2 ;;
esac

inspect=$(skopeo inspect --tls-verify="$tls" "docker://${source_ref}")
digest=$(jq -r .Digest <<< "$inspect")
version=$(jq -r '.Labels["org.opencontainers.image.version"] // empty' <<< "$inspect")
case "$digest" in
    sha256:*) ;;
    *) echo "::error::${source_ref} has no digest" >&2; exit 1 ;;
esac
if [ -n "$expected" ] && [ "$version" != "$expected" ]; then
    echo "::error::${source_ref} is version ${version:-unknown}, not ${expected}; nothing was promoted." >&2
    exit 1
fi

for tag in "$@"; do
    skopeo copy --preserve-digests --src-tls-verify="$tls" --dest-tls-verify="$tls" \
        "docker://${image}@${digest}" "docker://${image}:${tag}"
done
for tag in "$@"; do
    found=$(skopeo inspect --tls-verify="$tls" --format '{{.Digest}}' "docker://${image}:${tag}")
    if [ "$found" != "$digest" ]; then
        echo "::error::${image}:${tag} is ${found}, not ${digest}" >&2
        exit 1
    fi
done
echo "version=${version}"
echo "digest=${digest}"
