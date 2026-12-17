# shellcheck shell=bash disable=SC2154 # artifacts, here, work, classroom_key: set by run-test.sh
# VM test of the classroom management (classroom/), check 32. Sourced by
# run-test.sh (section "classroom"), after the apps are installed; uses its
# helpers (vm_root, as_schule, screenshot, press, ocr, polkit_check, ...).
#
#   check 32a the pupil side runs from the classroom.json of the first boot:
#             services, port 47100, the announcement (mDNS) with room and
#             seat, the extension; the menu entry exists; key files are
#             readable by root only
#   check 32b a controlling device in the network (the runner, through
#             QEMU's forwarded port, so from 10.0.2.2 through the firewall)
#             with the school key gets the state, small pictures every 2 s
#             and live pictures; the screen shows "Fernansicht aktiv"
#   check 32c lock: the cover is on the screen, Locked is true, keys do not
#             get past it, the VT does not change, the lock holds when the
#             controlling device goes away; unlock removes it
#   check 32d refused: another key, the right key for another device name
#             (host certificate), schule (key, classroom.json, control
#             socket, D-Bus property); the app asks schule for the admin
#             password (polkit)
#   check 32e the app's root helper on this device reaches the device by
#             its announced address and locks it; the app Klassenraum (as
#             root, under another host name: it hides its own device)
#             finds the device and shows its picture, unmarked; a device
#             that joins later (test-02) is marked new
#   check 32f teacher PC: with "role": "teacher" (Device setup) the polkit
#             rule is written, the app needs no password and the pupil
#             side is off; back to pupil by Device setup and by Read from
#             stick, the rule is gone
#   check 32g without classroom.json (Read from stick) nothing runs or
#             shows: no service, no port, no announcement, no menu entry
#
# The school key was made on the runner for this run only (run-test.sh).

cr_uuid=goldfish-classroom@wi-wissen.github.io
cr_bus="io.github.wi_wissen.GoldfishOS.Classroom /io/github/wi_wissen/GoldfishOS/Classroom io.github.wi_wissen.GoldfishOS.Classroom1"
cr_desktop=io.github.wi_wissen.GoldfishOS.Classroom.desktop
cr_teacher_rule=/etc/polkit-1/rules.d/09-goldfish-classroom-teacher.rules

cr_peer() { # output-name actions... (the runner as controlling device)
    python3 "$here/classroom-probe.py" peer "$classroom_key" test-01 47100 "$artifacts/$1" "${@:2}" \
        > "$artifacts/$1.txt" 2>&1
}
cr_summary() { tail -n 1 "$artifacts/$1.txt"; }
cr_locked() { vm_ssh "busctl get-property ${cr_bus} Locked"; }
# True if schule's menu has the app (GLib leaves out an entry whose TryExec
# is missing; Gio.DesktopAppInfo.new would raise for it in Python).
cr_menu_entry() {
    as_schule "python3 -c 'from gi.repository import Gio; print(any(a.get_id() == \"${cr_desktop}\" for a in Gio.AppInfo.get_all()))'"
}
cr_discover() { vm_ssh "python3 /tmp/classroom-probe.py discover 8" | tee "$artifacts/$1"; }
# Share of a screenshot in the lock cover's navy (#1B2B4B).
cover_share() {
    python3 - "$artifacts/$1" << 'PY'
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGB").resize((192, 108))
px = list(im.getdata())
navy = sum(1 for r, g, b in px if abs(r - 27) < 14 and abs(g - 43) < 14 and abs(b - 75) < 14)
print(round(navy / len(px), 3))
PY
}
# Orange pixels (GNOME's recording dot) in the taskbar at the bottom.
orange_in_taskbar() {
    python3 - "$artifacts/$1" << 'PY'
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGB")
w, h = im.size
bar = im.crop((0, h - 70, w, h))
print(sum(1 for r, g, b in bar.getdata() if r > 200 and 90 < g < 170 and b < 70))
PY
}
# Pixels in the orange (#F5821F) of the app's "new" mark and tile outline,
# above the taskbar (OCR does not read the small mark reliably).
mark_pixels() {
    python3 - "$artifacts/$1" << 'PY'
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGB")
w, h = im.size
area = im.crop((0, 0, w, h - 70))
print(sum(1 for r, g, b in area.getdata() if abs(r - 245) < 20 and abs(g - 130) < 25 and abs(b - 31) < 30))
PY
}
# Pixels in the navy (#1B2B4B) of the tiles' seat badges, above the taskbar
# (about 840 a badge; OCR does not read the small white digits reliably).
badge_pixels() {
    python3 - "$artifacts/$1" << 'PY'
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGB")
w, h = im.size
area = im.crop((0, 0, w, h - 70))
print(sum(1 for r, g, b in area.getdata() if abs(r - 27) < 12 and abs(g - 43) < 12 and abs(b - 75) < 12))
PY
}
at_least() { python3 -c "import sys; sys.exit(0 if float('${1:-0}') >= float('$2') else 1)"; }

vm_ssh "cat > /tmp/classroom-probe.py" < "$here/classroom-probe.py"

log "check 32a: the pupil side runs (classroom.json of the first boot)"
vm_root "systemctl status --no-pager goldfish-classroom-prepare.service goldfish-classroomd.service goldfish-classroom-ssh.socket;
    journalctl -b --no-pager -o cat -u goldfish-classroom-prepare.service; ls -la /run/goldfish-classroom /etc/goldfish/classroom;
    ls -l /etc/goldfish/config/classroom.json; ss -ltn" > "$artifacts/classroom-units.txt" 2>&1 || true
[ "$(vm_ssh systemctl is-active goldfish-classroomd.service)" = active ] ||
    fail "goldfish-classroomd is not running (classroom-units.txt)"
[ "$(vm_ssh systemctl is-active goldfish-classroom-ssh.socket)" = active ] ||
    fail "goldfish-classroom-ssh.socket is not listening (classroom-units.txt)"
vm_ssh "test -e /run/goldfish-classroom/pupil && test -e /etc/goldfish/classroom/host_ed25519_key-cert.pub" ||
    fail "goldfish-classroom-prepare did not set up the pupil side (classroom-units.txt)"
modes=$(vm_root "stat -c '%n %U %a' /etc/goldfish/config/classroom.json /run/goldfish-classroom/key")
echo "$modes"
[ "$(awk '{print $2 $3}' <<< "$modes" | sort -u)" = root600 ] || fail "classroom.json or the key is not root's with mode 0600: ${modes}"
cr_discover classroom-discover.txt
entry=$(grep '"name": "test-01"' "$artifacts/classroom-discover.txt" | head -n 1 || true)
if ! grep -q '"room": "test"' <<< "$entry" || ! grep -q '"seat": "01"' <<< "$entry"; then
    fail "Avahi does not show test-01 with room test and seat 01 (classroom-discover.txt)"
fi
for _ in $(seq 10); do
    info=$(as_schule "env LC_ALL=C.UTF-8 gnome-extensions info ${cr_uuid}" 2>&1 || true)
    grep -q "State: ACTIVE" <<< "$info" && break
    sleep 3
done
echo "$info" > "$artifacts/classroom-extension.txt"
grep -q "State: ACTIVE" <<< "$info" || fail "the extension ${cr_uuid} is not active in schule's session"
[ "$(cr_menu_entry)" = True ] || fail "the app Klassenraum has no menu entry although classroom.json is there"
pass "check 32a: prepare, goldfish-classroomd and the socket on 47100 run; classroom.json and the key are root's (0600); Avahi announces test-01 with room test and seat 01; the extension is ACTIVE; the menu entry exists (classroom-units.txt, classroom-discover.txt)"

log "check 32b: a controlling device in the network: state, pictures, indicator"
wake_screen
cr_peer classroom-peer wait:5 live wait:8 nolive wait:3 &
peer=$!
sleep 9
screenshot classroom-viewed.png
wait "$peer" || true
cat "$artifacts/classroom-peer.txt"
summary=$(cr_summary classroom-peer)
python3 -c "import json, sys; s = json.loads(sys.argv[1])['summary']; sys.exit(0 if s['thumbs'] >= 1 and s['live'] >= 1 and 'ok' in s['pictures'] else 1)" "$summary" ||
    fail "the controlling device did not get small and live pictures: ${summary} (classroom-peer.txt)"
thumbs=("$artifacts"/classroom-peer/thumb-*.webp)
lives=("$artifacts"/classroom-peer/live-*.jpg)
cp "${thumbs[-1]}" "$artifacts/classroom-thumb.webp"
cp "${lives[-1]}" "$artifacts/classroom-live.jpg"
ocr classroom-viewed.png | grep -q "Fernansicht" || fail "the screen does not show \"Fernansicht aktiv\" while a device views it (classroom-viewed.png)"
dot_viewed=$(orange_in_taskbar classroom-viewed.png)
sleep 3
wake_screen
screenshot classroom-not-viewed.png
if ocr classroom-not-viewed.png | grep -q "Fernansicht"; then
    fail "\"Fernansicht aktiv\" stays after the controlling device went away (classroom-not-viewed.png)"
fi
pass "check 32b: through the firewall with the school key: ${summary}; \"Fernansicht aktiv\" while viewed and gone afterwards; orange pixels in the taskbar while viewed: ${dot_viewed} (classroom-viewed.png, classroom-thumb.webp, classroom-live.jpg)"

log "check 32c: lock"
wake_screen
cr_peer classroom-lock wait:3 lock wait:70 &
peer=$!
sleep 8
screenshot classroom-locked.png
[ "$(cr_locked)" = "b true" ] || fail "Locked is not true after lock"
share=$(cover_share classroom-locked.png)
at_least "$share" 0.85 || fail "the lock cover covers only ${share} of the screen (classroom-locked.png)"
ocr classroom-locked.png | grep -q "gesperrt" || fail "the cover does not say \"Bildschirm ist gesperrt\" (classroom-locked.png)"
escaped=""
for keys in meta_l alt-tab alt-f2 meta_l-a meta_l-s meta_l-v print; do
    press "$keys"
    sleep 3
    screenshot "classroom-key-${keys}.png"
    share=$(cover_share "classroom-key-${keys}.png")
    at_least "$share" 0.85 || escaped+="${keys}(${share}) "
    press esc
    sleep 1
done
[ -z "$escaped" ] || fail "keys got past the lock: ${escaped}(classroom-key-*.png)"
vt_before=$(vm_root "cat /sys/class/tty/tty0/active")
press ctrl-alt-f3
sleep 4
vt_after=$(vm_root "cat /sys/class/tty/tty0/active")
[ "$vt_before" = "$vt_after" ] || { vm_root "chvt ${vt_before#tty}"; fail "Ctrl+Alt+F3 switched from ${vt_before} to ${vt_after} while locked"; }
wait "$peer" || true
sleep 3
[ "$(cr_locked)" = "b true" ] || fail "the lock did not hold after the controlling device went away"
screenshot classroom-locked-after.png
at_least "$(cover_share classroom-locked-after.png)" 0.85 || fail "the cover is gone after the controlling device went away (classroom-locked-after.png)"
cr_peer classroom-unlock wait:3 unlock wait:3
[ "$(cr_locked)" = "b false" ] || fail "Locked is not false after unlock (classroom-unlock.txt)"
sleep 2
screenshot classroom-unlocked.png
if ocr classroom-unlocked.png | grep -q "gesperrt"; then
    fail "the cover is still there after unlock (classroom-unlocked.png)"
fi
pass "check 32c: locked: cover on the whole screen with \"Bildschirm ist gesperrt\"; Super, Alt+Tab, Alt+F2, Super+A, Super+S, Super+V, Print and Ctrl+Alt+F3 do not get past it; the lock holds after the controlling device went away; unlock removes it (classroom-locked*.png, classroom-key-*.png, classroom-unlocked.png)"

log "check 32d: what is refused"
ssh-keygen -q -t ed25519 -N "" -C other -f "$work/other-key"
ssh -F none -T -i "$work/other-key" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=no \
    -o UserKnownHostsFile=/dev/null -p 47100 goldfish-classroom@127.0.0.1 true > "$artifacts/classroom-other-key.txt" 2>&1 || true
grep -q "Permission denied (publickey)" "$artifacts/classroom-other-key.txt" ||
    fail "sshd does not refuse another key with 'Permission denied (publickey)' (classroom-other-key.txt)"
python3 "$here/classroom-probe.py" peer "$classroom_key" test-02 47100 "$work/wrong-name" wait:3 lock \
    > "$artifacts/classroom-wrong-name.txt" 2>&1 || true
cat "$artifacts/classroom-wrong-name.txt"
if ! grep -q "not a listed principal" "$artifacts/classroom-wrong-name.txt" ||
    ! grep -q '"thumbs": 0' "$artifacts/classroom-wrong-name.txt" ||
    grep -q '"type": "state"' "$artifacts/classroom-wrong-name.txt"; then
    fail "the controlling device accepted test-01's certificate for test-02 (classroom-wrong-name.txt)"
fi
refused=$(as_schule "cat /run/goldfish-classroom/key /etc/goldfish/config/classroom.json 2>&1;
    python3 /tmp/classroom-probe.py socket 2>&1; busctl set-property ${cr_bus} Locked b true 2>&1" || true)
echo "$refused" | tee "$artifacts/classroom-schule.txt"
[ "$(grep -c "Permission denied\|Keine Berechtigung" <<< "$refused")" -ge 2 ] || fail "schule can read the key or classroom.json (classroom-schule.txt)"
grep -q "BEGIN OPENSSH" <<< "$refused" && fail "schule read the school key (classroom-schule.txt)"
grep -q "socket answer: \(closed\|refused\)" <<< "$refused" || fail "the control socket answered schule (classroom-schule.txt)"
[ "$(cr_locked)" = "b false" ] || fail "schule locked the device"
[ "$(polkit_check io.github.wi_wissen.GoldfishOS.classroom)" = auth ] ||
    fail "polkit does not ask for the admin password for the app on a pupil device"
in_session goldfish-test-classroom /usr/libexec/goldfish-classroom/goldfish-classroom
sleep 10
screenshot classroom-app-schule-asks.png
ocr classroom-app-schule-asks.png > /dev/null
press esc
sleep 3
screenshot classroom-app-schule-refused.png
vm_root "systemctl --user --machine=schule@.host stop goldfish-test-classroom" || true
pass "check 32d: another key: Permission denied (publickey); the right key for test-02: the certificate of test-01 is refused; schule cannot read the key or classroom.json, gets no answer on the control socket and cannot set Locked; polkit asks schule for the admin password (classroom-app-schule-asks.png, classroom-app-schule-refused.png)"

log "check 32e: the app's root helper and the app Klassenraum on this device"
address=$(grep '"name": "test-01"' "$artifacts/classroom-discover.txt" | head -n 1 | jq -r .address)
vm_root "python3 /tmp/classroom-probe.py link test-01 ${address} /tmp/classroom-link wait:4 lock wait:2 unlock wait:2" |
    tee "$artifacts/classroom-link.txt"
summary=$(tail -n 1 "$artifacts/classroom-link.txt")
python3 -c "import json, sys; s = json.loads(sys.argv[1])['summary']; sys.exit(0 if 'connected' in s['types'] and True in s['locked'] and s['locked'][-1] is False and s['thumbs'] >= 1 else 1)" "$summary" ||
    fail "goldfish-classroom-link did not connect, lock and unlock test-01 at ${address}: ${summary}"
wake_screen
# The app hides the device it runs on (it must not lock itself), so it runs
# here under another host name in a UTS namespace of its own, like on the
# teacher PC of room test.
vm_root "printf '%s\n' 'echo test-lehrer > /proc/sys/kernel/hostname' \
    'exec /usr/libexec/goldfish-classroom/goldfish-classroom' > /tmp/classroom-app-elsewhere"
show_as_root goldfish-test-classroom-app "unshare --uts sh /tmp/classroom-app-elsewhere"
sleep 15
screenshot classroom-app.png
app_text=$(ocr classroom-app.png)
# A second device joins: test-02, announced (test only) with avahi-publish
# at this VM's address, where the host certificate is test-01's, so the app
# cannot connect to it ("Nicht erreichbar"); it is new, so it is marked.
vm_root "systemd-run --quiet --unit=goldfish-test-fake-device avahi-publish-service test-02 _goldfish-classroom._tcp 47100 v=1 room=test seat=02 boot=000000000000"
sleep 12
screenshot classroom-app-two.png
two_text=$(ocr classroom-app-two.png)
vm_root "systemctl stop goldfish-test-fake-device" || true
stop_as_root goldfish-test-classroom-app
# The tiles show the seat number only (the name is in their tooltip); the
# room is in the room selector.
grep -Eq "Raum ?test" <<< "$app_text" || fail "the app Klassenraum does not show room test in its room selector (classroom-app.png)"
badges_first=$(badge_pixels classroom-app.png)
marked_first=$(mark_pixels classroom-app.png)
marked_two=$(mark_pixels classroom-app-two.png)
echo "orange of the new mark: ${marked_first} at the start, ${marked_two} after test-02 joined"
at_least 300 "$marked_first" || fail "test-01 was there when the app started, but its tile is marked new (classroom-app.png: ${marked_first} orange pixels)"
badges_two=$(badge_pixels classroom-app-two.png)
echo "navy of the seat badges: ${badges_first} with one device, ${badges_two} with two"
{ at_least "$badges_first" 600 && at_least 1200 "$badges_first"; } ||
    fail "the app Klassenraum does not show one seat badge (classroom-app.png: ${badges_first} navy pixels)"
at_least "$badges_two" 1400 || fail "the app Klassenraum does not show the seat badge of test-02 that joined (classroom-app-two.png: ${badges_two} navy pixels)"
grep -q "erreichbar" <<< "$two_text" || fail "the tile of test-02 does not say that it cannot be reached (classroom-app-two.png)"
at_least "$marked_two" 1500 || fail "the tile of test-02, which joined later, is not marked new (classroom-app-two.png: ${marked_two} orange pixels)"
pass "check 32e: goldfish-classroom-link connected to test-01 at ${address} (host certificate), locked and unlocked it; the app Klassenraum (room test in the room selector) shows seat 01 with its picture and no mark, then seat 02 (test-02) that joined later, marked new and not reachable (classroom-link.txt, classroom-app.png, classroom-app-two.png)"

log "check 32f: teacher PC (Device setup)"
apply_json '{"device": {"version": 1, "room": "test", "number": "01", "role": "teacher"}}' > "$artifacts/classroom-teacher.txt" 2>&1 ||
    fail "Device setup could not make test-01 the teacher PC (classroom-teacher.txt)"
sleep 5
vm_ssh "test -e /run/goldfish-classroom/teacher && test ! -e /run/goldfish-classroom/pupil" ||
    fail "the teacher PC has no teacher mark or still the pupil mark"
[ "$(vm_ssh systemctl is-active goldfish-classroomd.service)" != active ] || fail "the pupil side still runs on the teacher PC"
[ "$(vm_root "stat -c '%U %a' ${cr_teacher_rule}")" = "root 644" ] ||
    fail "the teacher PC has no polkit rule ${cr_teacher_rule} (root, 0644)"
[ "$(polkit_check io.github.wi_wissen.GoldfishOS.classroom)" = yes ] ||
    fail "polkit asks for a password on the teacher PC"
in_session goldfish-test-classroom /usr/libexec/goldfish-classroom/goldfish-classroom
sleep 12
screenshot classroom-app-teacher.png
teacher_text=$(ocr classroom-app-teacher.png)
vm_root "systemctl --user --machine=schule@.host stop goldfish-test-classroom" || true
grep -q "Anmeldung erforderlich" <<< "$teacher_text" && fail "the app asks for a password on the teacher PC (classroom-app-teacher.png)"
# Not announced itself (the pupil side is off) and no other device: the
# empty room, which the app shows only once its root helper runs.
grep -q "Keine Geräte gefunden" <<< "$teacher_text" ||
    fail "the app on the teacher PC does not show the room overview (classroom-app-teacher.png)"
apply_json '{"device": {"version": 1, "room": "test", "number": "01", "role": "pupil"}}' >> "$artifacts/classroom-teacher.txt" 2>&1 ||
    fail "Device setup could not make test-01 a pupil device again"
sleep 5
[ "$(vm_ssh systemctl is-active goldfish-classroomd.service)" = active ] || fail "the pupil side does not run again after role pupil"
vm_root "test ! -e ${cr_teacher_rule}" || fail "the teacher PC's polkit rule is still there after role pupil (Device setup)"
[ "$(polkit_check io.github.wi_wissen.GoldfishOS.classroom)" = auth ] || fail "polkit does not ask again after role pupil"
# Teacher PC again, then back to pupil with "Read from stick" and a stick
# whose device.json sets the role.
apply_json '{"device": {"version": 1, "room": "test", "number": "01", "role": "teacher"}}' >> "$artifacts/classroom-teacher.txt" 2>&1 ||
    fail "Device setup could not make test-01 the teacher PC again"
sleep 5
vm_root "test -e ${cr_teacher_rule}" || fail "the teacher PC has no polkit rule the second time"
stick_from_config
vm_root "printf '%s\n' '{\"version\": 1, \"room\": \"test\", \"number\": \"01\", \"role\": \"pupil\"}' > /root/stick/device.json"
read_stick read-stick-classroom-role.txt || fail "Read from stick with role pupil failed"
vm_root "rm -rf /root/stick"
sleep 5
[ "$(vm_ssh systemctl is-active goldfish-classroomd.service)" = active ] || fail "the pupil side does not run again after Read from stick with role pupil"
vm_root "test ! -e ${cr_teacher_rule}" || fail "the teacher PC's polkit rule is still there after Read from stick with role pupil"
[ "$(polkit_check io.github.wi_wissen.GoldfishOS.classroom)" = auth ] || fail "polkit does not ask again after Read from stick with role pupil"
pass "check 32f: as teacher PC (Device setup) the polkit rule is there, the app opens the room overview without a password and the pupil side is off; as pupil device again, by Device setup and by Read from stick with role pupil, the rule is gone, the pupil side runs and polkit asks (classroom-app-teacher.png, classroom-teacher.txt, read-stick-classroom-role.txt)"

log "check 32g: without classroom.json nothing runs (Read from stick)"
stick_from_config
vm_root "rm -f /root/stick/classroom.json"
read_stick read-stick-classroom.txt || fail "Read from stick without classroom.json failed"
vm_root "rm -rf /root/stick"
sleep 5
vm_root "systemctl status --no-pager goldfish-classroom-prepare.service goldfish-classroomd.service goldfish-classroom-ssh.socket; ss -ltn; ls -la /run/goldfish-classroom /etc/goldfish/classroom /etc/goldfish/config" \
    > "$artifacts/classroom-off.txt" 2>&1 || true
[ "$(vm_ssh systemctl is-active goldfish-classroomd.service)" != active ] || fail "goldfish-classroomd still runs without classroom.json"
[ "$(vm_ssh systemctl is-active goldfish-classroom-ssh.socket)" != active ] || fail "port 47100 is still open without classroom.json"
vm_ssh "ss -ltn" | grep -q ":47100 " && fail "something listens on 47100 without classroom.json"
vm_ssh "test ! -e /run/goldfish-classroom && test ! -e /etc/goldfish/classroom && test ! -e /etc/goldfish/config/classroom.json" ||
    fail "the key or the classroom files are still there without classroom.json (classroom-off.txt)"
vm_root "test ! -e ${cr_teacher_rule}" || fail "the teacher PC's polkit rule is there without classroom.json"
cr_discover classroom-discover-off.txt
grep -q '"found": 0' "$artifacts/classroom-discover-off.txt" || fail "test-01 is still announced without classroom.json"
[ "$(cr_menu_entry)" = False ] || fail "the app Klassenraum is still in the menu without classroom.json"
wake_screen
screenshot classroom-off.png
pass "check 32g: without classroom.json no service, nothing on port 47100, no announcement, no key, no menu entry (classroom-off.txt, classroom-off.png)"
