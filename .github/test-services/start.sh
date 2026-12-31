#!/usr/bin/env bash
# The first process of the container: a device that is school server and
# cache, with a school key of its own, then systemd.
set -euo pipefail
mkdir -p /etc/goldfish/config /etc/containers/containers.conf.d
echo '{"version": 1, "room": "r12", "number": "01", "server": true, "cache": true}' > /etc/goldfish/config/device.json
ssh-keygen -q -t ed25519 -N "" -C test -f /etc/goldfish/test_school_key
python3 -c 'import json; print(json.dumps({"version": 1, "private_key": open("/etc/goldfish/test_school_key").read()}))' \
    > /etc/goldfish/config/classroom.json
chmod 0600 /etc/goldfish/config/classroom.json
useradd --create-home admin 2> /dev/null || true
printf "admin:Adminpasswort-1\nroot:Hauptpasswort-1\n" | chpasswd
# The host of the test may not hand its limit of processes on.
printf '[containers]\npids_limit = 0\n' > /etc/containers/containers.conf.d/test.conf
exec bash /repo/.github/test-reset/start.sh
