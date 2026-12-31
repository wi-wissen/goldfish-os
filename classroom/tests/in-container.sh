#!/usr/bin/env bash
# shellcheck disable=SC2015,SC2086 # "A && pass || fail": pass never fails; $bus is three words
# Runs inside the container of container-test.sh (as root, privileged, host
# name r204-07): sets up the classroom management from the repository at
# /src as the image would, with a headless GNOME Shell session of guest,
# and checks it. No systemd, logind or polkitd here: the units' work is
# done by hand, logind is python-dbusmock's.
set -euo pipefail

src=/src
out=${OUT:-/out}
libexec=/usr/libexec/goldfish-classroom
probe="$src/.github/test-vm/classroom-probe.py"
bus="io.github.wi_wissen.GoldfishOS.Classroom /io/github/wi_wissen/GoldfishOS/Classroom io.github.wi_wissen.GoldfishOS.Classroom1"
teacher_rule=/etc/polkit-1/rules.d/09-goldfish-classroom-teacher.rules
failed=0
pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*"; failed=1; }
guest() { runuser -u guest -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "$@"; }
prop() { busctl get-property $bus "$1"; }
peer() { # output-name actions...
    python3 "$probe" peer "$out/school_key" r204-07 47100 "$out/$1" "${@:2}" > "$out/$1.txt" 2>&1
}

echo "== setup"
mkdir -p "$out"
# The programs and libraries where the image has them.
install -d $libexec /usr/lib/goldfish /usr/share/goldfish-classroom /etc/goldfish/config /etc/polkit-1/rules.d
for program in goldfish-classroom goldfish-classroom-link goldfish-classroom-unlock goldfish-classroomd goldfish-classroom-capture \
    goldfish-classroom-session goldfish-classroom-prepare goldfish-classroom-viewer; do
    install -m 0755 "$src/classroom/$program" "$libexec/$program"
done
install -m 0644 "$src"/classroom/goldfish_classroom*.py "$src/classroom/goldfish_rfb.py" \
    "$src"/system/usr/lib/goldfish/*.py /usr/lib/goldfish/
install -D -m 0755 "$src/system/usr/libexec/goldfish/goldfish-askpass" /usr/libexec/goldfish/goldfish-askpass
install -D -m 0644 "$src/classroom/system/goldfish-classroom.pam" /usr/lib/pam.d/goldfish-classroom
install -m 0644 "$src/classroom/system/sshd_config" /usr/share/goldfish-classroom/sshd_config
install -D -m 0644 "$src/classroom/system/io.github.wi_wissen.GoldfishOS.Classroom.conf" \
    /usr/share/dbus-1/system.d/io.github.wi_wissen.GoldfishOS.Classroom.conf
ext=/usr/share/gnome-shell/extensions/goldfish-classroom@wi-wissen.github.io
install -d $ext && install -m 0644 "$src"/classroom/extension/* $ext/
install -D -m 0644 "$src/classroom/icons/io.github.wi_wissen.GoldfishOS.Classroom.svg" \
    /usr/share/icons/hicolor/scalable/apps/io.github.wi_wissen.GoldfishOS.Classroom.svg
install -D -m 0644 "$src/classroom/icons/io.github.wi_wissen.GoldfishOS.Classroom-symbolic.svg" \
    /usr/share/icons/hicolor/symbolic/apps/io.github.wi_wissen.GoldfishOS.Classroom-symbolic.svg
gtk-update-icon-cache --force --quiet /usr/share/icons/hicolor
# The menu entry: the Shell matches the app's window to it by its app ID.
install -D -m 0644 "$src/classroom/io.github.wi_wissen.GoldfishOS.Classroom.desktop" \
    /usr/share/applications/io.github.wi_wissen.GoldfishOS.Classroom.desktop
# An image as the base has some of these accounts.
id guest > /dev/null 2>&1 || useradd -u 1000 -m guest
id goldfish-classroom > /dev/null 2>&1 || useradd -r -s /bin/sh -d / goldfish-classroom
id admin > /dev/null 2>&1 || useradd -u 1010 -m admin
# The admin password opens the school key in Klassenraum (the app-*.py read it).
export ADMIN_PASSWORD="Nur-fuer-den-Unterricht"
echo "admin:$ADMIN_PASSWORD" | chpasswd
ssh-keygen -A > /dev/null
# The school's key (made here, for this run only) and this device.
ssh-keygen -q -t ed25519 -N "" -C test -f "$out/school_key"
ssh-keygen -q -t ed25519 -N "" -C other -f "$out/other_key"
echo '{"version": 1, "room": "r204", "number": "07"}' > /etc/goldfish/config/device.json
# As goldfish-apply-setup stores it on a pupil device: encrypted with the
# admin password, after making the host certificate.
python3 -c 'import os, sys
sys.path.insert(0, "/usr/lib/goldfish")
import goldfish_school_key as school_key
state = school_key.state_of({"private_key": open(sys.argv[1]).read()})
state["locked"] = school_key.lock(state["private"], os.environ["ADMIN_PASSWORD"])
assert state["locked"] and school_key.sign_host(state["private"], state["public"])
school_key.save(dict(state, private=None))' "$out/school_key"
echo '{"version": 1, "rooms": [{"name": "r204"}, {"name": "library"}]}' > /etc/goldfish/config/rooms.json
install -d /run/dbus && dbus-daemon --system --fork
(python3 -m dbusmock --system --template logind > "$out/logind.log" 2>&1 &)
sleep 1
avahi-daemon -D --no-rlimits
# shellcheck source=stage2-setup.sh
source "$src/classroom/tests/stage2-setup.sh"
$libexec/goldfish-classroom-prepare
# sshd as goldfish-classroom-ssh.socket runs it, here as a daemon.
/usr/sbin/sshd -f /usr/share/goldfish-classroom/sshd_config -o Port=47100 -E "$out/sshd.log"
# The volume monitor of "Meine Dateien" (netdrives/install.sh), before the
# session starts: every GIO process asks it once at its start. Without
# systemd, the session bus starts it by the Exec line of its service file.
install -D -m 0755 "$src/netdrives/goldfish-netdrives-volumes" /usr/libexec/goldfish-netdrives/goldfish-netdrives-volumes
install -D -m 0644 "$src/netdrives/goldfish-netdrives.monitor" /usr/share/gvfs/remote-volume-monitors/goldfish-netdrives.monitor
install -D -m 0644 "$src/netdrives/org.gtk.vfs.GoldfishNetDrivesVolumeMonitor.service" \
    /usr/share/dbus-1/services/org.gtk.vfs.GoldfishNetDrivesVolumeMonitor.service
# guest's session: session bus, PipeWire, headless GNOME Shell with the extension.
install -d -m 0700 -o guest -g guest /run/user/1000
guest dbus-daemon --session --address=unix:path=/run/user/1000/bus --fork
(guest pipewire > "$out/pipewire.log" 2>&1 &)
sleep 1
(guest wireplumber > "$out/wireplumber.log" 2>&1 &)
guest gsettings set org.gnome.shell enabled-extensions "['goldfish-classroom@wi-wissen.github.io', 'goldfish-test-probe@wi-wissen.github.io']"
guest gsettings set org.gnome.shell disable-user-extensions false
(guest env LANG=de_DE.UTF-8 gnome-shell --headless --wayland --virtual-monitor 1280x800 > "$out/shell.log" 2>&1 &)
for _ in $(seq 40); do
    guest gdbus introspect --session -d org.gnome.Mutter.ScreenCast -o /org/gnome/Mutter/ScreenCast > /dev/null 2>&1 && break
    sleep 1
done
($libexec/goldfish-classroomd > "$out/daemon.log" 2>&1 &)
sleep 3

if [ -n "${SETUP_ONLY:-}" ]; then
    echo "Set up; SETUP_ONLY: no checks."
    exec sleep infinity
fi

if [ "${ONLY:-}" = show ]; then
    # Only the checks of "Bildschirm zeigen" (a few minutes instead of all).
    # shellcheck source=show-checks.sh
    source "$src/classroom/tests/show-checks.sh"
    echo "== result: $failed failed"
    exit "$((failed > 0))"
fi

echo "== discovery"
python3 "$probe" discover 5 > "$out/discover.txt" 2>&1 || true
if grep -q '"name": "r204-07".*"seat": "07", "room": "r204"' "$out/discover.txt"; then
    pass "Avahi announces r204-07 with room r204 and seat 07"
else
    fail "r204-07 is not announced as expected ($out/discover.txt)"
fi
extension_active() {
    guest env LC_ALL=C.UTF-8 gnome-extensions info goldfish-classroom@wi-wissen.github.io 2>&1 | grep -q "State: ACTIVE"
}
for _ in $(seq 10); do extension_active && break; sleep 1; done
if extension_active; then
    pass "the extension is active in guest's session"
else
    fail "the extension is not active (see $out/shell.log)"
fi

echo "== viewing"
peer view wait:11 &
viewer=$!
sleep 7
viewed=$(prop Viewed)
wait "$viewer" || true
sleep 3
summary=$(tail -n 1 "$out/view.txt")
if python3 -c 'import json, sys; s = json.loads(sys.argv[1])["summary"]; sys.exit(0 if s["thumbs"] >= 1 and "ok" in s["pictures"] else 1)' "$summary"; then
    pass "with the school key: overview pictures ($summary)"
else
    fail "no pictures: $summary ($out/view.txt)"
fi
[ "$viewed" = "b true" ] && pass "Viewed is true while viewed (the indicator's signal)" || fail "Viewed while viewed: $viewed"
[ "$(prop Viewed)" = "b false" ] && pass "Viewed is false afterwards" || fail "Viewed afterwards: $(prop Viewed)"

echo "== overview pictures only on change"
# Not across a minute change: the panel's clock is a change, too.
while [ "$(date +%S)" -gt 35 ] || [ "$(date +%S)" -lt 2 ]; do sleep 1; done
peer change wait:22 &
viewer=$!
sleep 7
still_from=$(date +%s.%N)
sleep 10
change_at=$(date +%s.%N)
# A change: a window opens for a few seconds.
guest env WAYLAND_DISPLAY=wayland-0 GDK_DEBUG=no-portals python3 -c '
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib
Gtk.init()
Gtk.Window(title="Change", default_width=600, default_height=400).present()
loop = GLib.MainLoop()
GLib.timeout_add(3000, loop.quit)
loop.run()' > /dev/null 2>&1 &
wait "$viewer" || true
timing=$(python3 - "$out/change" "$still_from" "$change_at" <<'PY'
import os, sys
d, still, change = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
times = sorted(os.path.getmtime(os.path.join(d, f)) for f in os.listdir(d) if f.startswith("thumb"))
during_still = sum(1 for t in times if still <= t < change)
after = [t - change for t in times if t >= change]
print(during_still, round(after[0], 2) if after else "none", len(times))
PY
)
read -r during_still first_after total <<< "$timing"
if [ "$during_still" = 0 ] && [ "$first_after" != none ] && python3 -c "import sys; sys.exit(0 if float('$first_after') <= 2 else 1)"; then
    pass "still screen: no picture in 10 s; a change: a picture after ${first_after} s ($total pictures in all)"
else
    fail "pictures on change: ${during_still} while still, first after the change: ${first_after} s ($out/change)"
fi

echo "== lock"
peer lock wait:2 lock wait:2
[ "$(prop Locked)" = "b true" ] && pass "lock: Locked is true, also after the controlling device went away" || fail "lock: $(prop Locked)"
peer unlock wait:2 unlock wait:2
[ "$(prop Locked)" = "b false" ] && pass "unlock: Locked is false" || fail "unlock: $(prop Locked)"

echo "== what is refused"
other=$(ssh -i "$out/other_key" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes \
    -p 47100 goldfish-classroom@127.0.0.1 true 2>&1 || true)
grep -q "Permission denied (publickey)" <<< "$other" && pass "another key: Permission denied (publickey)" || fail "another key: $other"
python3 "$probe" peer "$out/school_key" r204-02 47100 "$out/wrong-name" wait:2 lock > "$out/wrong-name.txt" 2>&1 || true
grep -q "not a listed principal" "$out/wrong-name.txt" && [ "$(prop Locked)" = "b false" ] &&
    pass "the school key for another name: r204-07's certificate is refused" || fail "wrong name ($out/wrong-name.txt)"
if [ ! -e /run/goldfish-classroom/key ] && ! grep -rqF -- "$(sed -n 3p "$out/school_key")" /run/goldfish-classroom /etc/goldfish; then
    pass "a pupil device holds the school key only encrypted"
else
    fail "the usable school key is on the pupil device: $(ls -la /run/goldfish-classroom)"
fi
wrong=$(echo "falsch-falsch-falsch" | $libexec/goldfish-classroom-unlock 2>&1; echo "status $?")
[ "$wrong" = "status 3" ] && pass "another password does not open the school key" || fail "another password: $wrong"
refused=$(guest bash -c "cat /etc/shadow /etc/goldfish/config/classroom.json 2>&1;
    python3 $probe socket 2>&1; busctl set-property $bus Locked b true 2>&1" || true)
echo "$refused" > "$out/guest.txt"
if [ "$(grep -c "Permission denied" <<< "$refused")" -ge 2 ] && ! grep -q "BEGIN OPENSSH" <<< "$refused" &&
    grep -q "socket answer: \(closed\|refused\)" <<< "$refused" && grep -q "Access denied" <<< "$refused" &&
    [ "$(prop Locked)" = "b false" ]; then
    pass "guest cannot read the passwords or classroom.json, gets no answer on the control socket, cannot set Locked"
else
    fail "guest got further than it may ($out/guest.txt)"
fi

echo "== the app"
app() { # seconds [join-name room seat]
    printf '%s\n' 'echo r204-lehrer > /proc/sys/kernel/hostname' \
        "exec env SWITCH_ROOM=${SWITCH_ROOM:-} GOLDFISH_CLASSROOM_TEST_STATE=/tmp/app-state.json python3 $src/classroom/tests/app-headless.py $*" > /tmp/app.sh
    XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 unshare --uts sh /tmp/app.sh 2> "$out/app.log" | tail -n 1
}
devices=$(app 18 r204-02 r204 02)
echo "$devices" > "$out/app.txt"
if python3 -c '
import json, sys
d = json.loads(sys.argv[1])["devices"]
first, joined = d.get("r204-07", {}), d.get("r204-02", {})
ok = (first.get("connection") == "connected" and first.get("picture") and first.get("mark") is None
      and joined.get("mark") == "new" and joined.get("connection") in ("unreachable", "connecting"))
sys.exit(0 if ok else 1)' "$devices"; then
    pass "app: r204-07 found, connected, with picture and unmarked; r204-02 joined later, marked new, not reachable"
else
    fail "app: $devices ($out/app.log)"
fi
# The test hook the VM test reads (GOLDFISH_CLASSROOM_TEST_STATE).
cp /tmp/app-state.json "$out/app-state.json"
if python3 -c '
import json, sys
s = json.load(open(sys.argv[1]))
d = s["devices"]
ok = (s["ready"] and s["room"] == "r204" and s["page"] == "tiles" and d["r204-07"]["seat"] == "07"
      and d["r204-07"]["connection"] == "connected" and d["r204-07"]["picture"] and d["r204-07"]["mark"] is None
      and d["r204-02"]["mark"] == "new")
sys.exit(0 if ok else 1)' /tmp/app-state.json; then
    pass "app test hook: the state file shows the same"
else
    fail "app test hook: $(cat /tmp/app-state.json)"
fi
# The room selector: rooms of rooms.json and of the network; switching shows
# the other room's devices.
avahi-publish-service r205-03 _goldfish-classroom._tcp 47100 v=1 room=r205 seat=03 boot=000000000000 \
    > /dev/null 2>&1 &
other_room=$!
sleep 2
devices=$(SWITCH_ROOM=r205 app 12)
kill "$other_room"
echo "$devices" >> "$out/app.txt"
if python3 -c '
import json, sys
d = json.loads(sys.argv[1])
sys.exit(0 if d["room"] == "r205" and list(d["devices"]) == ["r205-03"]
         and {"r204", "r205", "library"} <= set(d["rooms"]) else 1)' "$devices"; then
    pass "room selector: rooms of rooms.json and the network; switched to r205, it shows r205-03 only"
else
    fail "room selector: $devices ($out/app.log)"
fi

# The large view: RFB, Ansehen and Steuern, "Fernsteuerung aktiv".
# shellcheck source=liveview-test.sh
source "$src/classroom/tests/liveview-test.sh"
# Stage 2: power, internet block, drive lock, signs, Wake-on-LAN.
# shellcheck source=stage2-checks.sh
source "$src/classroom/tests/stage2-checks.sh"
# Both together: the indicator in every combination.
# shellcheck source=combined-checks.sh
source "$src/classroom/tests/combined-checks.sh"
# A hard power off and the return, minimised window, standby.
# shellcheck source=rejoin-checks.sh
source "$src/classroom/tests/rejoin-checks.sh"
# Short power offs, files cut off by a power loss.
# shellcheck source=outage-checks.sh
source "$src/classroom/tests/outage-checks.sh"
# The seating plan ("Anordnen").
# shellcheck source=layout-checks.sh
source "$src/classroom/tests/layout-checks.sh"

# shellcheck source=sidebar-checks.sh
source "$src/classroom/tests/sidebar-checks.sh"

# shellcheck source=tablet-checks.sh
source "$src/classroom/tests/tablet-checks.sh"
# The drive lock against a real SMB server.
# shellcheck source=netdrives-smb-checks.sh
source "$src/classroom/tests/netdrives-smb-checks.sh"
# "Bildschirm zeigen": the teacher's screen on the device.
# shellcheck source=show-checks.sh
source "$src/classroom/tests/show-checks.sh"
# "Steuern" takes the keyboard shortcuts without a question.
# shellcheck source=shortcuts-checks.sh
source "$src/classroom/tests/shortcuts-checks.sh"

echo "== teacher PC and back"
echo '{"version": 1, "room": "r204", "number": "07", "role": "teacher"}' > /etc/goldfish/config/device.json
$libexec/goldfish-classroom-prepare > /dev/null
if [ -e /run/goldfish-classroom/teacher ] && [ ! -e /run/goldfish-classroom/pupil ] &&
    [ ! -e /etc/goldfish/classroom/authorized_keys ] && [ "$(stat -c '%U %a' $teacher_rule 2>&1)" = "root 644" ]; then
    pass "role teacher: teacher mark and polkit rule (root, 0644), no pupil side"
else
    fail "role teacher: $(ls -la /run/goldfish-classroom $teacher_rule 2>&1)"
fi
echo '{"version": 1, "room": "r204", "number": "07"}' > /etc/goldfish/config/device.json
$libexec/goldfish-classroom-prepare > /dev/null
[ ! -e $teacher_rule ] && [ -e /run/goldfish-classroom/pupil ] && [ -e /etc/goldfish/classroom/host_ed25519_key-cert.pub ] &&
    pass "back to pupil: the rule is gone, pupil side prepared" || fail "back to pupil: $(ls -la /run/goldfish-classroom $teacher_rule 2>&1)"

echo "== without classroom.json"
echo '{"version": 1, "room": "r204", "number": "07", "role": "teacher"}' > /etc/goldfish/config/device.json
$libexec/goldfish-classroom-prepare > /dev/null
rm /etc/goldfish/config/classroom.json
$libexec/goldfish-classroom-prepare > /dev/null
[ ! -e /run/goldfish-classroom ] && [ ! -e /etc/goldfish/classroom ] && [ ! -e $teacher_rule ] &&
    pass "without classroom.json: no key, no state, no polkit rule" || fail "without classroom.json something is left"

echo
echo "Only the VM test (.github/test-vm/classroom-test.sh) checks: the image build and the"
echo "units (socket activation, firewall on 47100), the cover on screen and the keys it"
echo "blocks, the indicator and the missing orange dot on screen, polkit's answers (no"
echo "polkitd and logind here), Device setup and its page USB stick, the menu entry."
[ "$failed" = 0 ] && echo "All container checks passed." || { echo "Some container checks failed (logs in $out)."; exit 1; }
