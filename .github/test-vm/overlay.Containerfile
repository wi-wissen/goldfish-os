# The fast VM test (.github/workflows/test-server.yml): the published image
# with the branch's own parts laid over it in one derived layer, the
# standard way to change a bootc image. Only for tests, never published.
#
#   podman build --build-arg BASE=IMAGE -f .github/test-vm/overlay.Containerfile .
ARG BASE
FROM ${BASE}
RUN --mount=type=bind,source=.,target=/ctx,ro bash /ctx/.github/test-vm/overlay.sh
