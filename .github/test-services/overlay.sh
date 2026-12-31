#!/usr/bin/env bash
# Runs in the Containerfile next to it: the files that server/install.sh and
# classroom/install.sh install, without their questions to the network. The
# containers' images come from .test-services-lock in the build context
# (container-test.sh writes it).
set -euo pipefail
cd /ctx
bash .github/test-reset/overlay.sh
install -d /usr/share/containers/systemd /usr/share/goldfish-server/cache
for file in server/goldfish-*; do install -m 0755 "$file" /usr/libexec/goldfish-server/; done
install -m 0644 server/goldfish_*.py classroom/goldfish_*.py /usr/lib/goldfish/
for file in classroom/goldfish-classroom*; do install -m 0755 "$file" /usr/libexec/goldfish-classroom/; done
install -m 0644 server/system/*.service server/system/*.socket classroom/system/*.service classroom/system/*.socket \
    /usr/lib/systemd/system/
install -m 0644 classroom/system/sshd_config /usr/share/goldfish-classroom/sshd_config
install -m 0644 classroom/system/goldfish-classroom.pam /usr/lib/pam.d/goldfish-classroom
install -m 0644 server/system/goldfish-server.tmpfiles /usr/lib/tmpfiles.d/goldfish-server.conf
install -m 0644 server/system/goldfish-server-classroom.tmpfiles /usr/lib/tmpfiles.d/goldfish-server-classroom.conf
install -m 0644 server/cache/nginx.conf server/cache/zot.json /usr/share/goldfish-server/cache/
install -m 0644 .test-services-lock /usr/share/goldfish-server/containers.lock
image() { sed -n "s/^$1=//p" .test-services-lock; }
for name in zot nginx; do
    sed "s|@IMAGE@|$(image "$name")|" "server/cache/goldfish-cache-$name.container" \
        > "/usr/share/containers/systemd/goldfish-cache-$name.container"
done
sed "s|@IMAGE@|$(image samba)|" server/system/goldfish-samba.container > /usr/share/containers/systemd/goldfish-samba.container
systemctl enable goldfish-server.service goldfish-server-session.socket goldfish-account-db.socket \
    goldfish-classroom-prepare.service goldfish-classroomd.service goldfish-classroom-ssh.socket goldfish-classroom-power.socket
problems=$(systemd-analyze verify --man=no goldfish-server.service goldfish-server-session@1.service goldfish-account-db@1.service \
    goldfish-classroomd.service goldfish-classroom-ssh@1.service goldfish-classroom-power@1.service 2>&1 |
    grep -iE 'goldfish-(server|account|classroom).*(unknown|failed|invalid|ignoring)' || true)
[ -z "$problems" ] || { echo "$problems" >&2; exit 1; }
