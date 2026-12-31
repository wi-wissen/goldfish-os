#!/usr/bin/env bash
# Which password opens what (rights-probe.py), with the real polkit, PAM and
# shadow-utils of the image but without a VM: the image runs in a container
# with systemd, and the files of this working tree lie over it, so that a
# change is checked before it is built. GNOME's dialog is not covered.
#
#     rights-test.sh [IMAGE] [--list]
#
# IMAGE defaults to the published testing image. Needs docker or podman and
# root (a privileged container). --list also prints polkit's answer to every
# action. Exit status 1 if a check failed.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
image=ghcr.io/wi-wissen/goldfish-os:testing
list=()
for arg in "$@"; do
    if [ "$arg" = --list ]; then list=(--list); else image=$arg; fi
done
engine=$(command -v docker || command -v podman) || { echo "docker or podman is missing" >&2; exit 1; }
name=goldfish-rights-$$
trap '"$engine" rm --force --volumes "$name" > /dev/null 2>&1 || true' EXIT

# systemd needs cgroup v2, which the host may not have mounted.
# shellcheck disable=SC2016  # expands in the container
"$engine" run --detach --name "$name" --privileged --cgroupns=private --tmpfs /run --tmpfs /tmp --env container=docker \
    --volume "$repo:/repo:ro" --entrypoint bash "$image" -c '
        umount -R /sys/fs/cgroup 2> /dev/null; mount -t cgroup2 none /sys/fs/cgroup
        exec /usr/sbin/init systemd.unit=multi-user.target' > /dev/null
inside() { "$engine" exec "$name" "$@"; }

for _ in $(seq 60); do
    inside systemctl is-active --quiet dbus-broker.service systemd-logind.service 2> /dev/null && break
    sleep 1
done
# The working tree over the image, as build/30-system.sh, server/install.sh
# and build/86-classroom.sh install it.
# shellcheck disable=SC2016
inside bash -euo pipefail -c '
    cp -r /repo/system/usr/. /usr/
    install -m 0755 /repo/server/goldfish-server-admin /repo/server/goldfish-server-lessons /usr/libexec/goldfish-server/
    install -m 0644 /repo/server/goldfish_*.py /repo/classroom/goldfish_*.py /usr/lib/goldfish/
    install -m 0644 /repo/server/system/*.rules /repo/classroom/system/*.rules /usr/share/polkit-1/rules.d/
    install -m 0644 /repo/server/system/*.policy /repo/classroom/system/*.policy /usr/share/polkit-1/actions/
    for program in $(cd /repo/classroom && ls -d goldfish-classroom*); do
        install -m 0755 "/repo/classroom/$program" /usr/libexec/goldfish-classroom/
    done
    install -m 0644 /repo/classroom/system/goldfish-classroom*.service /repo/classroom/system/goldfish-classroom*.socket \
        /usr/lib/systemd/system/
    install -m 0644 /repo/classroom/system/sshd_config /usr/share/goldfish-classroom/
    # The reset of the home at sign-in needs a disk of its own; it has its own
    # test (.github/test-reset/container-test.sh).
    rm -r /usr/lib/systemd/system/user@1000.service.d /usr/lib/systemd/system/user-runtime-dir@1000.service.d
    systemctl daemon-reload
    # The steps of build/30-system.sh for the modes and for the PAM service
    # passwd, unchanged.
    bash -euo pipefail -c "$(grep "^chmod 0755 .*goldfish-update-now" /repo/build/30-system.sh)"
    sed -n "/^passwd_pam=/,/^    { echo/p" /repo/build/30-system.sh > /tmp/passwd-pam.sh
    grep -q pam_succeed_if /tmp/passwd-pam.sh
    bash -euo pipefail /tmp/passwd-pam.sh
    # An image from before the account was renamed.
    if ! getent passwd guest > /dev/null; then
        usermod --login guest --home /var/home/guest schule
        groupmod --new-name guest schule
    fi
    mkdir -p /boot/grub2 /var/home/guest
    chown guest:guest /var/home/guest
    systemctl restart polkit.service'
inside env ADMIN_PW=Nur-fuer-den-Unterricht MAIN_PW=Das-liegt-im-Tresor python3 -B /repo/.github/test-vm/rights-probe.py "${list[@]}"
