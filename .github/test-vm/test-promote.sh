#!/usr/bin/env bash
# Test of .github/promote-image.sh, the release of the update channels (job
# "Release as testing" of build-image.yml, a stable release of build-stick.yml),
# against a local registry without TLS, never the real one:
#
#   test-promote.sh REGISTRY REPOSITORY VERSION ARTIFACTS
#
# REGISTRY/REPOSITORY:latest must exist and carry the version label VERSION.
# It is first tagged build-VERSION, as build-image.yml pushes a build.
# Afterwards :build-VERSION, :VERSION, :testing, :stable and :latest are that
# image. Checks: a tested build gets its version tag and :testing with its
# digest, and refuses to do so under another version; a stable release
# refuses another version than the expected one and creates nothing; with
# the right version :stable and :latest get exactly the digest of :VERSION.
set -euo pipefail

registry=$1
repo=$2
version=$3
artifacts=$4
here=$(cd "$(dirname "$0")" && pwd)

export TLS_VERIFY=false
fail() {
    echo "::error::FAIL: $*"
    exit 1
}
promote() { "$here/../promote-image.sh" "$@"; }
digest_of() { skopeo inspect --tls-verify=false --format '{{.Digest}}' "docker://${registry}/${repo}:$1"; }

skopeo copy --quiet --preserve-digests --src-tls-verify=false --dest-tls-verify=false \
    "docker://${registry}/${repo}:latest" "docker://${registry}/${repo}:build-${version}"
promote --expect-version "${version}-other" "${registry}/${repo}:build-${version}" "${version}-other" testing \
    > "$artifacts/promote-testing-wrong.txt" 2>&1 &&
    fail "promote-image.sh tagged a build under another version (promote-testing-wrong.txt)"
! digest_of testing > /dev/null 2>&1 || fail "a refused release created :testing"
promote --expect-version "$version" "${registry}/${repo}:build-${version}" "$version" testing \
    > "$artifacts/promote-testing.txt" 2>&1 ||
    fail "promote-image.sh could not give the build the tags ${version} and testing (promote-testing.txt)"
[ "$(digest_of testing)" = "$(digest_of "build-${version}")" ] && [ "$(digest_of "$version")" = "$(digest_of "build-${version}")" ] ||
    fail ":${version} and :testing are not the digest of :build-${version}"
promote --expect-version "${version}-other" "${registry}/${repo}:${version}" stable latest > "$artifacts/promote-wrong.txt" 2>&1 &&
    fail "promote-image.sh released although the version is not the expected one (promote-wrong.txt)"
! digest_of stable > /dev/null 2>&1 || fail "a refused release created :stable"
promote --expect-version "$version" "${registry}/${repo}:${version}" stable latest > "$artifacts/promote-stable.txt" 2>&1 ||
    fail "promote-image.sh could not release ${version} as stable (promote-stable.txt)"
[ "$(digest_of stable)" = "$(digest_of "$version")" ] && [ "$(digest_of latest)" = "$(digest_of "$version")" ] ||
    fail ":stable and :latest are not the digest of :${version} (promote-stable.txt)"
echo "PASS: the release of the update channels: a tested :build-${version} gets the tags :${version} and :testing (not under another version), a stable release gives exactly its digest $(digest_of stable | cut -c1-19) the tags :stable and :latest and refuses another version than the expected one (promote-*.txt)"
