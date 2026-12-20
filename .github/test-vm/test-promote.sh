#!/usr/bin/env bash
# Test of .github/promote-image.sh, the release of the update channels (job
# "Release as testing" of build-image.yml, workflow "Release as stable"),
# against a local registry without TLS, never the real one:
#
#   test-promote.sh REGISTRY REPOSITORY VERSION ARTIFACTS
#
# REGISTRY/REPOSITORY:latest must exist and carry the version label VERSION.
# Afterwards :testing, :stable and :latest are that image. Checks: a tested
# image becomes :testing with its digest; "Release as stable" refuses
# another version than the expected one and creates nothing; with the right
# version :stable and :latest get exactly the digest of :testing.
set -euo pipefail

registry=$1
repo=$2
version=$3
artifacts=$4
here=$(cd "$(dirname "$0")" && pwd)

conf=$(mktemp)
trap 'rm -f "$conf"' EXIT
printf '[[registry]]\nlocation = "%s"\ninsecure = true\n' "$registry" > "$conf"
export CONTAINERS_REGISTRIES_CONF=$conf
fail() {
    echo "::error::FAIL: $*"
    exit 1
}
promote() { "$here/../promote-image.sh" "$@"; }
digest_of() { skopeo inspect --format '{{.Digest}}' "docker://${registry}/${repo}:$1"; }

promote "${registry}/${repo}:latest" testing > "$artifacts/promote-testing.txt" 2>&1 ||
    fail "promote-image.sh could not give the image the tag testing (promote-testing.txt)"
[ "$(digest_of testing)" = "$(digest_of latest)" ] || fail ":testing is not the digest of the tested image"
promote --expect-version "${version}-other" "${registry}/${repo}:testing" stable latest > "$artifacts/promote-wrong.txt" 2>&1 &&
    fail "promote-image.sh released although the version is not the expected one (promote-wrong.txt)"
! digest_of stable > /dev/null 2>&1 || fail "a refused release created :stable"
promote --expect-version "$version" "${registry}/${repo}:testing" stable latest > "$artifacts/promote-stable.txt" 2>&1 ||
    fail "promote-image.sh could not release ${version} as stable (promote-stable.txt)"
[ "$(digest_of stable)" = "$(digest_of testing)" ] && [ "$(digest_of latest)" = "$(digest_of testing)" ] ||
    fail ":stable and :latest are not the digest of :testing (promote-stable.txt)"
echo "PASS: the release of the update channels: a tested image becomes :testing, \"Release as stable\" gives exactly its digest $(digest_of stable | cut -c1-19) the tags :stable and :latest and refuses another version than the expected one (promote-*.txt)"
