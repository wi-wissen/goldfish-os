# shellcheck shell=bash disable=SC2015,SC2086,SC2154 # sourced by in-container.sh: pass, fail, out, src, libexec
# Short hard power offs (app-outage.py), well inside the two minutes of
# Avahi's cached address, and files cut off by a power loss: an empty SSH
# host key on the pupil side, an empty devices.json on the teacher PC.
# Sourced by in-container.sh after the other checks.

echo "== short power offs, damaged files (app-outage.py, about 5 minutes)"
# Power lost while the host key was written: goldfish-classroom-prepare
# makes a new one (sshd could not start with it). Its certificate needs the
# school key: until the admin password is entered in Klassenraum here, or a
# school server sent one, the pupil side stays off.
: > /etc/ssh/ssh_host_ed25519_key
$libexec/goldfish-classroom-prepare > "$out/prepare-empty-key.txt" 2>&1 || true
if ssh-keygen -y -f /etc/ssh/ssh_host_ed25519_key > /dev/null 2>&1 && [ ! -e /run/goldfish-classroom/pupil ] &&
    grep -q "waits for this device's host certificate" "$out/prepare-empty-key.txt"; then
    pass "empty SSH host key (power lost): prepare makes a new one, the pupil side waits for its certificate"
else
    fail "empty SSH host key, before the password: $(cat "$out/prepare-empty-key.txt"; ls -la /run/goldfish-classroom)"
fi
echo "$ADMIN_PASSWORD" | $libexec/goldfish-classroom-unlock > "$out/unlock-new-certificate.txt" 2>&1 || true
$libexec/goldfish-classroom-prepare >> "$out/prepare-empty-key.txt" 2>&1 || true
if [ -e /run/goldfish-classroom/pupil ] &&
    ssh-keygen -L -f /etc/goldfish/classroom/host_ed25519_key-cert.pub 2>/dev/null | grep -q "r204-07" &&
    [ "$(stat -c '%U %a' /etc/ssh/ssh_host_ed25519_key)" = "root 600" ]; then
    pass "the admin password certifies the new host key (root, 0600), the pupil side is back"
else
    fail "empty SSH host key: $(cat "$out/prepare-empty-key.txt"; ls -la /etc/ssh/ssh_host_ed25519_key*)"
fi
# As at boot: sshd and the daemon (its sockets are in prepare's run
# directory) start after prepare.
pkill -f "sshd -f /usr/share/goldfish-classroom/sshd_config" || true
pkill -f goldfish-classroomd || true
sleep 1
/usr/sbin/sshd -f /usr/share/goldfish-classroom/sshd_config -o Port=47100 -E "$out/sshd.log"
($libexec/goldfish-classroomd >> "$out/daemon.log" 2>&1 &)
sleep 3
# Power lost while the teacher PC wrote what it knows.
cp -a /var/lib/goldfish-classroom/devices.json /tmp/devices.json.bak 2> /dev/null || true
: > /var/lib/goldfish-classroom/devices.json
printf '%s\n' 'echo r204-lehrer > /proc/sys/kernel/hostname' \
    "exec env GOLDFISH_CLASSROOM_TEST_STATE=/tmp/app-state5.json python3 $src/classroom/tests/app-outage.py" > /tmp/app5.sh
XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 timeout 600 unshare --uts sh /tmp/app5.sh \
    > "$out/outage-app.txt" 2> "$out/outage-app.log" || true
nft delete table inet gfoutage 2> /dev/null || true
pgrep -f goldfish-classroomd > /dev/null || ($libexec/goldfish-classroomd >> "$out/daemon.log" 2>&1 &)
ostep() { grep "^STEP $1 " "$out/outage-app.txt" | head -n 1 | cut -d ' ' -f 3-; }
ocheck() { # step condition text
    if python3 -c "import json, sys; p = json.loads(sys.argv[1]); sys.exit(0 if ($2) else 1)" "$(ostep "$1")" 2> /dev/null; then
        pass "short power off: $3"
    else
        fail "short power off: $3: $(ostep "$1") ($out/outage-app.txt, $out/outage-app.log)"
    fi
}
ocheck start "p['connected']" "with the new host key and an empty devices.json the app connects"
python3 -c 'import json; json.load(open("/var/lib/goldfish-classroom/devices.json"))["devices"]["r204-07"]' 2> /dev/null &&
    pass "an empty devices.json is written anew" || fail "devices.json: $(head -c 300 /var/lib/goldfish-classroom/devices.json)"
# What the later checks expect the teacher PC to know (r204-09).
[ -e /tmp/devices.json.bak ] && cp -a /tmp/devices.json.bak /var/lib/goldfish-classroom/devices.json
ocheck cached "p['noticed'] and p['back'] is not None and p['back'] <= 15" \
    "off for 45 s, Avahi's cached record unchanged: back within 15 s of its return"
ocheck expired "p['noticed'] and p['back'] is not None and p['back'] <= 15" \
    "off for 45 s, the cached address expired after 25 s (resolving fails): back within 15 s"
ocheck newip "p['noticed'] and p['back'] is not None and p['back'] <= 15" \
    "off for 45 s, back with another address: found under the new one within 15 s"
ocheck renamed "p['noticed'] and isinstance(p['back'], float) and p['back'] <= 25" \
    "its service name taken by another responder at its return: it keeps the name, announces when it is free, back within 25 s"
grep -q -i "name in use\|collision" "$out/daemon.log" && pass "short power off: the daemon saw the name taken and tried again" ||
    fail "short power off: no collision in $out/daemon.log"
