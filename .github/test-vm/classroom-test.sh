# shellcheck shell=bash disable=SC2154 # artifacts, here, work, classroom_key: set by run-test.sh
# VM test of the classroom management (classroom/), check 32. Sourced by
# run-test.sh (section "classroom"), after the apps are installed; uses its
# helpers (vm_root, as_guest, screenshot, press, ocr, polkit_check, ...).
#
#   check 32a the pupil side runs from the classroom.json of the first boot:
#             services, port 47100, the announcement (mDNS) with room and
#             seat, the extension; the menu entry exists; key files are
#             readable by root only
#   check 32b a controlling device in the network (the runner, through
#             QEMU's forwarded port, so from 10.0.2.2 through the firewall)
#             with the school key gets the state and small pictures; the
#             screen shows "Fernansicht aktiv"
#   check 32c lock: the cover is on the screen, Locked is true, keys do not
#             get past it, the VT does not change, the lock holds when the
#             controlling device goes away; unlock removes it
#   check 32d refused: another key, the right key for another device name
#             (host certificate), guest (key, classroom.json, control
#             socket, D-Bus property); the app asks guest for the admin
#             password and refuses another one
#   check 32e the app's root helper on this device reaches the device by
#             its announced address and locks it; the app Klassenraum (as
#             root, under another host name: it hides its own device)
#             finds the device and shows its picture, unmarked; a device
#             that joins later (test-02) is marked new
#   check 32f teacher PC: with "role": "teacher" (Device setup) the polkit
#             rule is written, the app needs no password and the pupil
#             side is off; back to pupil by Device setup and by Read from
#             stick, the rule is gone
#   check 32g without classroom.json (reading the stick) nothing runs or
#             shows: no service, no port, no announcement, no menu entry,
#             no indicator, no capture agent, no internet block
#   checks 32l-32n (large view, Steuern, together): classroom-view-test.sh
#   checks 32h-32k (stage 2): classroom-stage2-test.sh
#   checks 32o-32q (removable storage, media devices): classroom-blocks-test.sh
#
# The school key was made on the runner for this run only (run-test.sh).
#
# Each check runs with run_check (run-test.sh): a failure is recorded
# with a screenshot and the next check goes on. What the app Klassenraum
# shows is read from its test hook (cr_app_state), not from screenshots;
# OCR reads only what the pupil sees (indicator, lock cover).

cr_uuid=goldfish-classroom@wi-wissen.github.io
cr_bus="io.github.wi_wissen.GoldfishOS.Classroom /io/github/wi_wissen/GoldfishOS/Classroom io.github.wi_wissen.GoldfishOS.Classroom1"
cr_desktop=io.github.wi_wissen.GoldfishOS.Classroom.desktop
cr_teacher_rule=/etc/polkit-1/rules.d/09-goldfish-classroom-teacher.rules
# The test hook of the app (cr_app_state) writes here.
cr_state=/tmp/goldfish-test-classroom-state.json

cr_peer() { # output-name actions... (the runner as controlling device)
    python3 "$here/classroom-probe.py" peer "$classroom_key" test-01 47100 "$artifacts/$1" "${@:2}" \
        > "$artifacts/$1.txt" 2>&1
}
# Opens Quick Settings (Super+S), takes the screenshot FILE, closes it and
# prints the text on it: the rows that name the blocks are at its top.
cr_quick_settings() { # FILE
    press meta_l-s
    sleep 2
    screenshot "$1"
    press esc
    sleep 1
    ocr "$1"
}
cr_summary() { tail -n 1 "$artifacts/$1.txt"; }
cr_locked() { vm_ssh "busctl get-property ${cr_bus} Locked"; }
# True if guest's menu has the app (GLib leaves out an entry whose TryExec
# is missing; Gio.DesktopAppInfo.new would raise for it in Python).
cr_menu_entry() {
    as_guest "python3 -c 'from gi.repository import Gio; print(any(a.get_id() == \"${cr_desktop}\" for a in Gio.AppInfo.get_all()))'"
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
at_least() { python3 -c "import sys; sys.exit(0 if float('${1:-0}') >= float('$2') else 1)"; }
# What the app Klassenraum shows, read from the file its test hook
# (GOLDFISH_CLASSROOM_TEST_STATE) writes every half second, not from a
# screenshot: waits up to SECONDS until the Python CONDITION holds for the
# state s, keeps the last state in the artifacts.
cr_app_state() { # state-file seconds condition artifact-name
    local deadline=$((SECONDS + $2)) state
    while :; do
        state=$(vm_root "cat $1 2> /dev/null" || true)
        echo "$state" > "$artifacts/$4"
        python3 -c "import json, sys; s = json.loads(sys.argv[1]); sys.exit(0 if ($3) else 1)" "$state" 2> /dev/null && return 0
        [ $SECONDS -lt "$deadline" ] || return 1
        sleep 1
    done
}
# The app on a pupil device opens the school key with the admin password.
cr_app_unlock() {
    cr_app_state "$cr_state" 30 "s['page'] == 'status'" classroom-app-asks.json || fail "the app Klassenraum does not ask for the admin password (classroom-app-asks.json)"
    vm_root "printf '%s\n' $(printf '%q' "password $admin_password") > ${cr_state}.cmd"
}
# After a failed check: leave nothing behind that the next checks trip over.
cr_recover() {
    vm_root "systemctl --user --machine=guest@.host stop goldfish-test-classroom; systemctl stop goldfish-test-fake-device" > /dev/null 2>&1 || true
    stop_as_root goldfish-test-classroom-app
    if [ "$(cr_locked 2> /dev/null)" = "b true" ]; then
        cr_peer classroom-recover-unlock wait:2 unlock wait:2 || true
    fi
    # A check that ended early must not leave its block or lock to the next.
    if [ "$(cr_prop InternetBlocked 2> /dev/null)" = "b true" ] || [ "$(cr_prop DrivesLocked 2> /dev/null)" = "b true" ] ||
        [ "$(cr_prop LocalSendBlocked 2> /dev/null)" = "b true" ]; then
        cr_peer classroom-recover-blocks wait:2 'send:{"cmd":"internet","on":false}' 'send:{"cmd":"drives","on":false}' \
            'send:{"cmd":"localsend","on":false}' wait:3 || true
    fi
    vm_root "systemctl --user --machine=guest@.host stop goldfish-test-inhibit" > /dev/null 2>&1 || true
    cr_blocks_recover
    if vm_ssh "test -e /etc/goldfish/config/netdrives.json" 2> /dev/null && section netdrives; then
        cr_drives_off
    fi
    press esc
    vm_root "rm -rf /root/stick" || true
}

vm_ssh "cat > /tmp/classroom-probe.py" < "$here/classroom-probe.py"

cr_32a() {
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
    # The first boot had the admin password: the key is there encrypted only.
    modes=$(vm_root "stat -c '%n %U %a' /etc/goldfish/config/classroom.json")
    echo "$modes"
    [ "$(awk '{print $2 $3}' <<< "$modes")" = root600 ] || fail "classroom.json is not root's with mode 0600: ${modes}"
    vm_root "test ! -e /run/goldfish-classroom/key" || fail "the usable school key is in /run on a pupil device"
    [ "$(vm_root "jq -r 'keys | join(\" \")' /etc/goldfish/config/classroom.json")" = "locked_key school_public_key version" ] ||
        fail "classroom.json of a pupil device does not hold the encrypted key and the public key only"
    vm_root "python3 -I -c 'import json, sys; sys.path.insert(0, \"/usr/lib/goldfish\"); import goldfish_config as c; c.parse_locked_key(json.load(open(\"/etc/goldfish/config/classroom.json\"))[\"locked_key\"])'" ||
        fail "the school key in classroom.json is not encrypted"
    cr_discover classroom-discover.txt
    entry=$(grep '"name": "test-01"' "$artifacts/classroom-discover.txt" | head -n 1 || true)
    if ! grep -q '"room": "test"' <<< "$entry" || ! grep -q '"seat": "01"' <<< "$entry"; then
        fail "Avahi does not show test-01 with room test and seat 01 (classroom-discover.txt)"
    fi
    for _ in $(seq 10); do
        # A blanked screen (idle) puts GNOME Shell in the session mode
        # unlock-dialog, in which the extension is off until it wakes (32r).
        wake_screen
        info=$(as_guest "env LC_ALL=C.UTF-8 gnome-extensions info ${cr_uuid}" 2>&1 || true)
        grep -q "State: ACTIVE" <<< "$info" && break
        sleep 3
    done
    echo "$info" > "$artifacts/classroom-extension.txt"
    grep -q "State: ACTIVE" <<< "$info" || fail "the extension ${cr_uuid} is not active in guest's session"
    [ "$(cr_menu_entry)" = True ] || fail "the app Klassenraum has no menu entry although classroom.json is there"
    pass "check 32a: prepare, goldfish-classroomd and the socket on 47100 run; classroom.json is root's (0600) and holds the school key encrypted only; Avahi announces test-01 with room test and seat 01; the extension is ACTIVE; the menu entry exists (classroom-units.txt, classroom-discover.txt)"
}

cr_32b() {
    log "check 32b: a controlling device in the network: state, pictures, indicator"
    wake_screen
    cr_peer classroom-peer wait:16 &
    peer=$!
    sleep 9
    screenshot classroom-viewed.png
    wait "$peer" || true
    cat "$artifacts/classroom-peer.txt"
    summary=$(cr_summary classroom-peer)
    python3 -c "import json, sys; s = json.loads(sys.argv[1])['summary']; sys.exit(0 if s['thumbs'] >= 1 and 'ok' in s['pictures'] else 1)" "$summary" ||
        fail "the controlling device did not get small pictures: ${summary} (classroom-peer.txt)"
    thumbs=("$artifacts"/classroom-peer/thumb-*.webp)
    cp "${thumbs[-1]}" "$artifacts/classroom-thumb.webp"
    ocr classroom-viewed.png | grep -q "Fernansicht" || fail "the screen does not show \"Fernansicht aktiv\" while a device views it (classroom-viewed.png)"
    dot_viewed=$(orange_in_taskbar classroom-viewed.png)
    sleep 3
    wake_screen
    screenshot classroom-not-viewed.png
    if ocr classroom-not-viewed.png | grep -q "Fernansicht"; then
        fail "\"Fernansicht aktiv\" stays after the controlling device went away (classroom-not-viewed.png)"
    fi
    pass "check 32b: through the firewall with the school key: ${summary}; \"Fernansicht aktiv\" while viewed and gone afterwards; orange pixels in the taskbar while viewed: ${dot_viewed} (classroom-viewed.png, classroom-thumb.webp)"
}

cr_32c() {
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
}

cr_32d() {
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
    # Another peer (here: the VM itself) that opens connections and says nothing keeps four; this one still connects.
    vm_root "timeout 25 python3 -c '
import socket, time
s = [socket.create_connection((\"127.0.0.1\", 47100), 10) for _ in range(20)]
def kept(c):
    try: return c.recv(100).startswith(b\"SSH-\")
    except OSError: return False
print(\"kept\", sum(map(kept, s)), flush=True); time.sleep(7)'" > "$artifacts/classroom-places.txt" 2>&1 &
    local stranger=$!
    sleep 4
    cr_peer classroom-places-peer wait:3 || true
    wait "$stranger" || true
    grep -qx "kept 4" "$artifacts/classroom-places.txt" || fail "one address does not keep exactly 4 of 20 connections (classroom-places.txt)"
    grep -q '"type": "state"' "$artifacts/classroom-places-peer.txt" ||
        fail "the controlling device does not get in while another one holds connections (classroom-places-peer.txt)"
    refused=$(as_guest "cat /etc/shadow /etc/goldfish/config/classroom.json 2>&1;
        python3 /tmp/classroom-probe.py socket 2>&1; busctl set-property ${cr_bus} Locked b true 2>&1" || true)
    echo "$refused" | tee "$artifacts/classroom-guest.txt"
    [ "$(grep -c "Permission denied\|Keine Berechtigung" <<< "$refused")" -ge 2 ] || fail "guest can read the passwords or classroom.json (classroom-guest.txt)"
    grep -q "BEGIN OPENSSH" <<< "$refused" && fail "guest read the school key (classroom-guest.txt)"
    grep -q "socket answer: \(closed\|refused\)" <<< "$refused" || fail "the control socket answered guest (classroom-guest.txt)"
    [ "$(cr_locked)" = "b false" ] || fail "guest locked the device"
    [ "$(polkit_check io.github.wi_wissen.GoldfishOS.classroom)" = no ] ||
        fail "polkit starts the app's root helper without the school key's password on a pupil device"
    [ "$(polkit_check io.github.wi_wissen.GoldfishOS.classroom-unlock)" = yes ] ||
        fail "polkit does not let guest's session enter the admin password in the app"
    vm_root "rm -f ${cr_state}"
    in_session goldfish-test-classroom --setenv=GOLDFISH_CLASSROOM_TEST_STATE=${cr_state} /usr/libexec/goldfish-classroom/goldfish-classroom
    sleep 10
    screenshot classroom-app-guest-asks.png
    cr_app_state "$cr_state" 5 "not s['ready'] and s['page'] == 'status' and s['status'] in ('Gesperrt', 'Locked')" classroom-app-guest-asks.json ||
        fail "the app Klassenraum does not ask guest for the admin password (classroom-app-guest-asks.json, classroom-app-guest-asks.png)"
    # Another password, typed into the focused field.
    press f a l s c h ret
    sleep 4
    cr_app_state "$cr_state" 10 "not s['ready'] and s['page'] == 'status' and s['status'] in ('Gesperrt', 'Locked')" classroom-app-guest-refused.json ||
        refused_app=no
    screenshot classroom-app-guest-refused.png
    ocr classroom-app-guest-refused.png | grep -qi "falsch\|wrong" || refused_app=no
    vm_root "systemctl --user --machine=guest@.host stop goldfish-test-classroom" || true
    [ -z "${refused_app:-}" ] ||
        fail "the app Klassenraum does not refuse another password with a message (classroom-app-guest-refused.json, classroom-app-guest-refused.png)"
    pass "check 32d: another key: Permission denied (publickey); the right key for test-02: the certificate of test-01 is refused; guest cannot read the key or classroom.json, gets no answer on the control socket and cannot set Locked; the app asks guest for the admin password and refuses another one (classroom-app-guest-asks.png, classroom-app-guest-refused.png)"
}

cr_32e() {
    log "check 32e: the app's root helper and the app Klassenraum on this device"
    address=$(grep '"name": "test-01"' "$artifacts/classroom-discover.txt" | head -n 1 | jq -r .address)
    vm_root "ADMIN_PASSWORD=$(printf '%q' "$admin_password") python3 /tmp/classroom-probe.py link test-01 ${address} /tmp/classroom-link wait:4 lock wait:2 unlock wait:2" |
        tee "$artifacts/classroom-link.txt"
    summary=$(tail -n 1 "$artifacts/classroom-link.txt")
    python3 -c "import json, sys; s = json.loads(sys.argv[1])['summary']; sys.exit(0 if 'connected' in s['types'] and True in s['locked'] and s['locked'][-1] is False and s['thumbs'] >= 1 else 1)" "$summary" ||
        fail "goldfish-classroom-link did not connect, lock and unlock test-01 at ${address}: ${summary}"
    wake_screen
    # The app hides the device it runs on (it must not lock itself), so it runs
    # here under another host name in a UTS namespace of its own, like on the
    # teacher PC of room test.
    vm_root "rm -f ${cr_state}; printf '%s\n' 'echo test-lehrer > /proc/sys/kernel/hostname' \
        'export GOLDFISH_CLASSROOM_TEST_STATE=${cr_state}' \
        'exec /usr/libexec/goldfish-classroom/goldfish-classroom' > /tmp/classroom-app-elsewhere"
    show_as_root goldfish-test-classroom-app "unshare --uts sh /tmp/classroom-app-elsewhere"
    cr_app_unlock
    # Room test is chosen; seat 01 (test-01) is connected and has its
    # picture; it was there from the start, so it is not marked. The tiles
    # show the seat only (the name is in their tooltip).
    cr_app_state "$cr_state" 30 "s['ready'] and s['room'] == 'test' and s['page'] == 'tiles' and list(s['devices']) == ['test-01'] and s['devices']['test-01']['seat'] == '01' and s['devices']['test-01']['connection'] == 'connected' and s['devices']['test-01']['picture'] and s['devices']['test-01']['mark'] is None" classroom-app.json ||
        app_first=no
    screenshot classroom-app.png
    # A second device joins: test-02, announced (test only) with avahi-publish
    # at this VM's address, where the host certificate is test-01's, so the app
    # cannot connect to it ("Nicht erreichbar"); it is new, so it is marked.
    vm_root "systemd-run --quiet --unit=goldfish-test-fake-device avahi-publish-service test-02 _goldfish-classroom._tcp 47100 v=1 room=test seat=02 boot=000000000000"
    cr_app_state "$cr_state" 30 "'test-02' in s['devices'] and s['devices']['test-02']['seat'] == '02' and s['devices']['test-02']['mark'] == 'new' and s['devices']['test-02']['connection'] == 'unreachable' and s['devices']['test-01']['mark'] is None" classroom-app-two.json ||
        app_two=no
    screenshot classroom-app-two.png
    vm_root "systemctl stop goldfish-test-fake-device" || true
    stop_as_root goldfish-test-classroom-app
    [ -z "${app_first:-}" ] ||
        fail "the app Klassenraum does not show room test with seat 01 (test-01) connected, with its picture and unmarked (classroom-app.json, classroom-app.png)"
    [ -z "${app_two:-}" ] ||
        fail "the app Klassenraum does not show seat 02 (test-02), which joined later, marked new and not reachable (classroom-app-two.json, classroom-app-two.png)"
    pass "check 32e: goldfish-classroom-link connected to test-01 at ${address} (host certificate), locked and unlocked it; the app Klassenraum (room test in the room selector) shows seat 01 with its picture and no mark, then seat 02 (test-02) that joined later, marked new and not reachable (classroom-link.txt, classroom-app.png, classroom-app-two.png)"
}

cr_32f() {
    log "check 32f: teacher PC (Device setup)"
    apply_json '{"device": {"version": 1, "room": "test", "number": "01", "role": "teacher"}, "current_admin_password": "'"$admin_password"'"}' > "$artifacts/classroom-teacher.txt" 2>&1 ||
        fail "Device setup could not make test-01 the teacher PC (classroom-teacher.txt)"
    sleep 5
    vm_ssh "test -e /run/goldfish-classroom/teacher && test ! -e /run/goldfish-classroom/pupil" ||
        fail "the teacher PC has no teacher mark or still the pupil mark"
    [ "$(vm_ssh systemctl is-active goldfish-classroomd.service)" != active ] || fail "the pupil side still runs on the teacher PC"
    [ "$(vm_root "stat -c '%U %a' ${cr_teacher_rule}")" = "root 644" ] ||
        fail "the teacher PC has no polkit rule ${cr_teacher_rule} (root, 0644)"
    [ "$(polkit_check io.github.wi_wissen.GoldfishOS.classroom)" = yes ] ||
        fail "polkit asks for a password on the teacher PC"
    vm_root "rm -f ${cr_state}"
    in_session goldfish-test-classroom --setenv=GOLDFISH_CLASSROOM_TEST_STATE=${cr_state} /usr/libexec/goldfish-classroom/goldfish-classroom
    # Not announced itself (the pupil side is off) and no other device: the
    # empty room, which the app shows only once its root helper runs, here
    # without a password dialog that nobody answers.
    cr_app_state "$cr_state" 20 "s['ready'] and s['room'] == 'test' and s['page'] == 'status' and not s['devices']" classroom-app-teacher.json ||
        teacher_app=no
    screenshot classroom-app-teacher.png
    vm_root "systemctl --user --machine=guest@.host stop goldfish-test-classroom" || true
    [ -z "${teacher_app:-}" ] ||
        fail "the app on the teacher PC does not open the empty overview of room test without a password (classroom-app-teacher.json, classroom-app-teacher.png)"
    apply_json '{"device": {"version": 1, "room": "test", "number": "01", "role": "pupil"}}' >> "$artifacts/classroom-teacher.txt" 2>&1 ||
        fail "Device setup could not make test-01 a pupil device again"
    sleep 5
    [ "$(vm_ssh systemctl is-active goldfish-classroomd.service)" = active ] || fail "the pupil side does not run again after role pupil"
    vm_root "test ! -e ${cr_teacher_rule}" || fail "the teacher PC's polkit rule is still there after role pupil (Device setup)"
    [ "$(polkit_check io.github.wi_wissen.GoldfishOS.classroom)" = no ] || fail "polkit still opens the app without a password after role pupil"
    vm_root "test ! -e /run/goldfish-classroom/key" || fail "the usable school key is still there after role pupil"
    # Teacher PC again, then back to pupil with "reading the stick" and a stick
    # whose device.json sets the role.
    apply_json '{"device": {"version": 1, "room": "test", "number": "01", "role": "teacher"}, "current_admin_password": "'"$admin_password"'"}' >> "$artifacts/classroom-teacher.txt" 2>&1 ||
        fail "Device setup could not make test-01 the teacher PC again"
    sleep 5
    vm_root "test -e ${cr_teacher_rule}" || fail "the teacher PC has no polkit rule the second time"
    stick_from_config
    vm_root "printf '%s\n' '{\"version\": 1, \"room\": \"test\", \"number\": \"01\", \"role\": \"pupil\"}' > /root/stick/device.json"
    read_stick read-stick-classroom-role.txt || fail "reading the stick with role pupil failed"
    vm_root "rm -rf /root/stick"
    sleep 5
    [ "$(vm_ssh systemctl is-active goldfish-classroomd.service)" = active ] || fail "the pupil side does not run again after reading the stick with role pupil"
    vm_root "test ! -e ${cr_teacher_rule}" || fail "the teacher PC's polkit rule is still there after reading the stick with role pupil"
    [ "$(polkit_check io.github.wi_wissen.GoldfishOS.classroom)" = no ] || fail "polkit still opens the app without a password after reading the stick with role pupil"
    vm_root "test ! -e /run/goldfish-classroom/key" || fail "the usable school key is still there after reading the stick with role pupil"
    pass "check 32f: as teacher PC (Device setup) the polkit rule is there, the app opens the room overview without a password and the pupil side is off; as pupil device again, by Device setup and by reading the stick with role pupil, the rule and the usable key are gone and the pupil side runs (classroom-app-teacher.png, classroom-teacher.txt, read-stick-classroom-role.txt)"
}

cr_32g() {
    log "check 32g: without classroom.json nothing runs (reset of the topic)"
    # "reading the stick" keeps a topic that has no file on the stick; the
    # topic is removed with goldfish-apply-setup --reset.
    vm_root "/usr/libexec/goldfish/goldfish-apply-setup --reset classroom 2>&1" | tee "$artifacts/read-stick-classroom.txt" ||
        fail "Reset of classroom.json failed"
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
    vm_ssh "busctl status io.github.wi_wissen.GoldfishOS.Classroom" > /dev/null 2>&1 &&
        fail "the classroom state is still on the system bus without classroom.json"
    vm_ssh "pgrep -f goldfish-classroom-capture" > /dev/null && fail "the capture agent runs without classroom.json"
    [ "$(vm_root "firewall-cmd --policy goldfish-classroom-nointernet --query-disable")" = yes ] ||
        fail "the internet block is on without classroom.json"
    # A controlling device tries anyway: nothing answers, nothing shows.
    cr_peer classroom-off-peer wait:4 lock wait:2 || true
    wake_screen
    screenshot classroom-off.png
    shown=$(ocr classroom-off.png)
    grep -q "Fernansicht\|Fernsteuerung\|gesperrt" <<< "$shown" &&
        fail "the screen shows a classroom indicator or the cover without classroom.json (classroom-off.png)"
    grep -q '"type": "state"' "$artifacts/classroom-off-peer.txt" && fail "the device answered a controlling device without classroom.json (classroom-off-peer.txt)"
    pass "check 32g: without classroom.json no service, nothing on port 47100, no announcement, no key, no menu entry, nothing on the system bus, no capture agent, no block; a controlling device gets no answer and the screen shows no indicator (classroom-off.txt, classroom-off.png)"
}

# The large view and Steuern (32l, 32m), both feature sets together (32n)
# and stage 2 (power, internet block, drive lock, signs: 32h-32k), while the
# device is still a pupil device with classroom.json.
# shellcheck source=classroom-view-test.sh
source "$here/classroom-view-test.sh"
# shellcheck source=classroom-stage2-test.sh
source "$here/classroom-stage2-test.sh"
# The blocks for removable storage and media devices (32o-32q).
# shellcheck source=classroom-blocks-test.sh
# A blanked screen: GNOME Shell's screen shield takes over (session mode
# unlock-dialog, also without a lock screen) and turns extensions off that
# do not declare that mode; ours stays undeclared (the shield hides
# everything anyway). The lock, the blocks and the showing live in the root
# service and in processes of their own, so they take effect while the screen
# is dark, and the extension shows them again as soon as it wakes.
cr_saver() { as_guest "gdbus call --session --dest org.gnome.ScreenSaver --object-path /org/gnome/ScreenSaver --method org.gnome.ScreenSaver.GetActive" 2> /dev/null | grep -o -E 'true|false' || echo unknown; }
cr_32r() {
    log "check 32r: lock and blocks while the screen is blank from idle"
    local idle blanked=no
    idle=$(as_guest "gsettings get org.gnome.desktop.session idle-delay" | awk '{print $NF}')
    as_guest "gsettings set org.gnome.desktop.session idle-delay 30" || fail "idle-delay cannot be set for the test"
    for _ in $(seq 40); do
        [ "$(cr_saver)" = true ] && { blanked=yes; break; }
        sleep 3
    done
    [ "$blanked" = yes ] || fail "the screen did not blank 30 s after the last input (screen shield $(cr_saver))"
    state=$(as_guest "env LC_ALL=C.UTF-8 gnome-extensions info ${cr_uuid}" 2>&1 | grep -o 'State: [A-Z]*' || true)
    echo "while blank: ${state}" > "$artifacts/classroom-idle.txt"
    cr_peer classroom-idle-lock wait:1 lock 'send:{"cmd":"storage","on":true}' wait:4
    [ "$(cr_locked)" = "b true" ] || fail "the lock sent while the screen was blank is not in force"
    [ "$(cr_prop StorageBlocked)" = "b true" ] || fail "the USB block sent while the screen was blank is not in force"
    as_guest "gsettings set org.gnome.desktop.session idle-delay ${idle:-300}" || true
    press shift
    sleep 3
    screenshot classroom-idle-woken.png
    ocr classroom-idle-woken.png | grep -q "ist gesperrt" || fail "right after waking the screen shows no lock cover (classroom-idle-woken.png)"
    info=$(as_guest "env LC_ALL=C.UTF-8 gnome-extensions info ${cr_uuid}" 2>&1 | grep -o 'State: [A-Z]*' || true)
    echo "after waking: ${info}" >> "$artifacts/classroom-idle.txt"
    cr_peer classroom-idle-unlock wait:1 unlock 'send:{"cmd":"storage","on":false}' wait:4
    [ "$(cr_locked)" = "b false" ] || fail "the device is still locked after unlocking"
    pass "check 32r: the screen blanked from idle (extension ${state#State: } meanwhile); a lock and the USB block sent then were in force at once, and on waking the cover Bildschirm ist gesperrt was there within 3 s (extension ${info#State: }) (classroom-idle-woken.png, classroom-idle.txt)"
}

source "$here/classroom-blocks-test.sh"
# GOLDFISH_CLASSROOM_CHECKS: only these checks (classroom-blocks-fast-test.sh).
for cr_check in ${GOLDFISH_CLASSROOM_CHECKS:-a b c d e l m n h i j o p q r k f g}; do
    run_check "classroom-32${cr_check}" "cr_32${cr_check}" cr_recover
done
# The checks after this section expect the update check of the current boot
# (2 to 5 minutes after boot) to have run; check 32k restarted the VM.
for _ in $(seq 40); do
    vm_root "journalctl -b --no-pager -o cat -u goldfish-update-check.service | grep -q '^Check only:'" && break
    sleep 10
done
true
