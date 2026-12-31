#!/usr/bin/env bash
# Tests the reset of the shared account (goldfish-reset-home) without a VM:
# a published image with the branch laid over it, started with systemd,
# systemd-logind, NetworkManager, CUPS and AccountsService in a privileged
# container, with /var on an XFS image as on a device. "Restart" means a new
# container with the same /var.
#
#   container-test.sh [IMAGE]      as root, with Docker (or DOCKER=podman);
#                                  CHECKS="[45]" runs only checks/4*.sh and 5*.sh
#
# Takes about two minutes. What it cannot show: SELinux (a container has no
# policy of its own), GDM's screens and a real session of GNOME. For these
# there is .github/test-vm/reset-test.sh.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
docker=${DOCKER:-docker}
base=${1:-ghcr.io/wi-wissen/goldfish-os:testing}
image=goldfish-reset-test
name=goldfish-reset-test-$$
work=$(mktemp -d)

finish() {
    result=$?
    [ "$result" -eq 0 ] || "$docker" exec "$name" journalctl --no-pager -o short-monotonic -u goldfish-reset-home -u goldfish-guest-session -u goldfish-home-cleanup -u systemd-logind 2> /dev/null | grep -v pids.max | tail -n 40 || true
    "$docker" rm --force "$name" > /dev/null 2>&1 || true
    # Busy for a moment after the container has gone.
    for _ in $(seq 20); do
        mountpoint --quiet "$work/var" || break
        umount "$work/var" 2> /dev/null || sleep 0.5
    done
    rm -rf "$work"
    exit "$result"
}
trap finish EXIT

"$docker" build --quiet --build-arg "BASE=$base" --tag "$image" --file "$here/Containerfile" "$repo" > /dev/null

truncate --size 3G "$work/var.img"
"$docker" run --rm --volume "$work:/work" "$image" mkfs.xfs -q /work/var.img
mkdir "$work/var"
mount -o loop "$work/var.img" "$work/var"
"$docker" run --rm --volume "$work/var:/new" "$image" cp -a /var/. /new/

start() {
    local state=""
    "$docker" rm --force "$name" > /dev/null 2>&1 || true
    "$docker" run --detach --name "$name" --privileged --hostname r310-01 --tmpfs /run:exec --tmpfs /tmp \
        --volume "$work/var:/var" --volume "$repo:/repo:ro" "$image" bash /repo/.github/test-reset/start.sh > /dev/null
    for _ in $(seq 60); do
        state=$("$docker" exec "$name" systemctl is-system-running 2> /dev/null || true)
        case "$state" in running | degraded) return 0 ;; esac
        sleep 1
    done
    echo "systemd did not start in the container (${state})" >&2
    return 1
}

for checks in "$here"/checks/${CHECKS:-}*.sh; do
    start
    "$docker" exec "$name" bash "/repo/.github/test-reset/checks/${checks##*/}"
done
echo "All checks passed."
