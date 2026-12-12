#!/usr/bin/env bash
# Record the Goldfish version, build date and Git commit in /usr/lib/os-release.
# The values come from build arguments set by the build workflow.
#
# IMAGE_ID and IMAGE_VERSION are standard os-release fields for image-based
# systems. The GOLDFISH_ fields are project-specific, as os-release(5)
# recommends for vendor extensions. NAME, ID and VERSION_ID stay Fedora's,
# because tools such as dnf and bootc rely on them.
set -euo pipefail

: "${GOLDFISH_VERSION:?build argument GOLDFISH_VERSION is not set}"
: "${GOLDFISH_BUILD_DATE:?build argument GOLDFISH_BUILD_DATE is not set}"
: "${GOLDFISH_GIT_COMMIT:?build argument GOLDFISH_GIT_COMMIT is not set}"

# In the Fedora base image this is a regular file. readlink -f makes sure that
# we edit the real file even if it becomes a symlink one day, because sed -i
# would replace a symlink with a regular file.
os_release=$(readlink -f /usr/lib/os-release)

# Remove values from an earlier build step, if any, then append the new ones.
sed -i -E '/^(IMAGE_ID|IMAGE_VERSION|GOLDFISH_[A-Z_]+)=/d' "$os_release"
cat >> "$os_release" <<EOF
IMAGE_ID=goldfish-os
IMAGE_VERSION=${GOLDFISH_VERSION}
GOLDFISH_VERSION=${GOLDFISH_VERSION}
GOLDFISH_BUILD_DATE=${GOLDFISH_BUILD_DATE}
GOLDFISH_GIT_COMMIT=${GOLDFISH_GIT_COMMIT}
EOF
# The base image ships the file as 0664; system files should not be group-writable.
chmod 0644 "$os_release"

cat "$os_release"
