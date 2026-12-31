#!/usr/bin/env bash
# The first process of the test container: systemd, on the unified cgroup
# hierarchy also where the host still has the old one.
# A device keeps /etc, a container does not: settings a check left for the
# next start.
if [ -d /var/test-config ]; then
    mkdir -p /etc/goldfish/config
    cp /var/test-config/* /etc/goldfish/config/
fi
if [ "$(stat -f -c %T /sys/fs/cgroup)" != cgroup2fs ]; then
    umount -R /sys/fs/cgroup 2> /dev/null
    mount -t cgroup2 none /sys/fs/cgroup || exit 1
    mkdir -p /sys/fs/cgroup/goldfish-test
    echo 1 > /sys/fs/cgroup/goldfish-test/cgroup.procs
    exec unshare --cgroup bash -c 'umount /sys/fs/cgroup; mount -t cgroup2 none /sys/fs/cgroup
        mount --make-rshared /
        export container=docker; exec /sbin/init'
fi
# As systemd does it on a device: what is unmounted is unmounted for the
# services with file system views of their own, too.
mount --make-rshared /
export container=docker
exec /sbin/init
