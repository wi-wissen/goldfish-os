# Goldfish OS image.
# Built by .github/workflows/build-image.yml; see README.md for a local build.

# Build context: make the repository parts the build steps need available
# without copying them into the final image as they are.
FROM scratch AS ctx
COPY build /build
COPY config /config
COPY system /system
COPY branding /branding
COPY netdrives /netdrives
COPY classroom /classroom
COPY server /server

# Firefox profile and policies, made with the Firefox Flatpak from Flathub
# in a stage of its own: the Flatpak's files are only here, never in the
# image (see build/firefox-profile.sh). The result is in /out.
FROM quay.io/fedora/fedora-silverblue:45 AS firefox-profile
RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=tmpfs,dst=/tmp \
    bash /ctx/build/firefox-profile.sh

# Base image. The Fedora release is pinned here; moving to the next release is
# one commit, made after the VM test has passed on a branch.
FROM quay.io/fedora/fedora-silverblue:45

# Set by the build workflow. The defaults mark a local development build.
ARG GOLDFISH_VERSION=dev
ARG GOLDFISH_BUILD_DATE=unknown
ARG GOLDFISH_GIT_COMMIT=unknown

# Run all build steps from build/ (see build/build.sh).
RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=bind,from=firefox-profile,source=/out,target=/firefox-profile \
    --mount=type=cache,dst=/var/cache \
    --mount=type=cache,dst=/var/log \
    --mount=type=tmpfs,dst=/tmp \
    /ctx/build/build.sh

# The initramfs in a layer of its own: it is the same from build to build, so
# devices do not download its 250 MB with every update (see build/initramfs.sh).
RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=tmpfs,dst=/tmp \
    --mount=type=tmpfs,dst=/var/tmp \
    bash /ctx/build/initramfs.sh

# The version, build date and commit in os-release, last: the only layer that
# differs in every build (the initramfs above copies os-release, so it gets
# the system's name without the version, which does not change from build to
# build).
RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    bash /ctx/build/os-release.sh

# config-version: the version of the configuration files (device.json and the
# others, "version": 1 in goldfish_config.py) this image reads. The installer
# refuses an image without it (before version 2, only goldfish.env) or with a
# lower number than it writes. Raise it only with a breaking change of the
# file format: older sticks keep working with newer images until then.
LABEL io.github.wi-wissen.goldfish-os.config-version="1" \
      org.opencontainers.image.title="Goldfish OS" \
      org.opencontainers.image.description="Linux image for shared school computers that resets the user session at every boot" \
      org.opencontainers.image.licenses="GPL-3.0-or-later" \
      org.opencontainers.image.version="${GOLDFISH_VERSION}" \
      org.opencontainers.image.created="${GOLDFISH_BUILD_DATE}" \
      org.opencontainers.image.revision="${GOLDFISH_GIT_COMMIT}"

# Check that the result is a valid bootc image.
RUN bootc container lint --fatal-warnings
