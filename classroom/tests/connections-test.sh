#!/usr/bin/env bash
# A stranger in the network must not take the places for the connections of
# the controlling device: goldfish-classroom-ssh.socket and sshd_config of
# this repository, with the real systemd and sshd of an image of Goldfish OS
# in a container. About a minute.
#
#   classroom/tests/connections-test.sh IMAGE       (docker or podman, as root)
#
# The stand-in for goldfish-classroomd only answers; its own checks are in
# container-test.sh.
set -euo pipefail

repo=$(cd "$(dirname "$0")/../.." && pwd)
engine=$(command -v podman || command -v docker)
name=goldfish-connections-test-$$
trap '"$engine" rm -f "$name" > /dev/null 2>&1 || true' EXIT
# systemd needs cgroup v2, which the host may not have mounted.
"$engine" run -d --name "$name" --privileged --network none --hostname r204-07 --tmpfs /run --tmpfs /tmp \
    -e container=docker -v "$repo:/src:ro" --entrypoint bash "${1:?image}" -c \
    'if [ ! -e /sys/fs/cgroup/cgroup.controllers ]; then umount -R /sys/fs/cgroup; mount -t cgroup2 none /sys/fs/cgroup; fi
     exec /usr/lib/systemd/systemd --unit=sysinit.target' > /dev/null
for _ in $(seq 30); do
    "$engine" exec "$name" systemctl is-active --quiet sysinit.target 2> /dev/null && break
    sleep 1
done
"$engine" exec "$name" python3 /src/classroom/tests/connections-in-container.py
