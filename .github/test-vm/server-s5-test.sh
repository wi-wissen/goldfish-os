# shellcheck shell=bash
# shellcheck disable=SC2154 # ip, mac, net, work, artifacts, admin_password: set by server-test.sh
# shellcheck disable=SC2015 # "A && B || fail": fail ends the test
# VM test of the school server, stage S5 of docs/SPEC.md: teacher permission
# and power. Sourced by server-test.sh after the checks of the earlier
# stages (or after those of stage S1 alone, SERVER_STAGES=s5); uses its VMs,
# variables and helpers. Three VMs: r12-01 the school server (role switched
# on again), r12-02 the teacher's device, and the third VM, r13-01 so far,
# renamed to r12-03 and with the role switched off: a pupil device in the
# same room.
#
# Checks "S5 check N" (PASS/FAIL lines; the first FAIL ends the test;
# artifacts start with s5-):
#   1. the school key stays on every device as in version 3: after their
#      report r12-02 and r12-03 still hold classroom.json and the key in /run
#      (root only, schule cannot read them); the pupil device accepts the key
#      and certificates of it (authorized_keys with restrict and the
#      principal, sshd accepts the certificate type) and shows a host
#      certificate it signed itself with the school key for its name
#   2. a Schüler:in signed in on r12-02 gets no certificate (the device holds
#      none, the server refuses the request with the pupil's session), the
#      request without a session and from a device that is not paired is
#      refused
#   3. a Lehrer:in signed in on r12-02 gets the permission: throw-away key
#      root only, certificate with the principal goldfish-classroom valid
#      until midnight, polkit rule in /run; before, polkit asks
#   4. the app Klassenraum on r12-02, opened without the admin password,
#      shows r12-03 and locks it (a click on Bildschirme in the pane) through the
#      certificate; the cover is on r12-03's screen; unlocked again
#   5. sign-out ends the permission: key, certificate and rule are gone, the
#      app's connection to r12-03 ends, polkit asks again
#   6. the pupil side refuses an expired certificate and one with another
#      principal, and accepts a valid one (made on the server for the check)
#   7. a teacher PC (role teacher) works as in version 3: no certificate, it
#      locks r12-03 with the school key; from the server power only: the
#      school key itself and a teacher's certificate are refused, lock and
#      view reach nothing; the server restarts it and switches it off, each
#      with the notice; back to a normal device
#   8. the server VM switched off: Klassenraum on r12-02 asks for the admin
#      password in GNOME's polkit dialog; a wrong one opens nothing, the
#      right one opens the app, which locks r12-03 with the school key; the
#      next start asks again
#   9. power from Geräte on r12-01: the row menu, "Update jetzt laden" starts
#      the update check on r12-03, "Neu starten" shows the notice for 60
#      seconds (screenshot) and restarts it after them, "Ausschalten"
#      switches it off after 60 seconds, "Einschalten" sends the magic packet
#      for its MAC address (received on the virtual network; QEMU cannot be
#      woken by it, so the test then starts the VM as the firmware would)
#  10. no boot of any of the three VMs had a systemd ordering cycle

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
pupil=r12-03
classroom_bus="io.github.wi_wissen.GoldfishOS.Classroom /io/github/wi_wissen/GoldfishOS/Classroom io.github.wi_wissen.GoldfishOS.Classroom1"

s5_admin() {
    vm_root server "printf '%s\n' $(printf '%q' "$1") | /usr/libexec/goldfish-server/goldfish-server-admin | tail -n 1"
}
s5_helper() {
    { printf '%s\n' "$admin_password"; printf '%s\n' "$1"; } |
        vm_ssh device "sudo -S -p '' python3 /root/server-session-probe.py helper"
}
s5_api() {
    { printf '%s\n' "$admin_password"; printf '%s\n' "$2"; } |
        vm_ssh device "sudo -S -p '' python3 /root/server-session-probe.py api $1"
}
s5_apply() { # VM JSON
    printf '%s\n%s\n' "$admin_password" "$2" | vm_ssh "$1" "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -"
}
s5_stick() { # VM: reading the stick with classroom.json
    printf '%s' "$classroom_json" | vm_ssh "$1" "cat > /tmp/goldfish-test-classroom.json"
    vm_root "$1" "rm -rf /root/stick && install -d -m 0700 /root/stick &&
        install -m 0600 /tmp/goldfish-test-classroom.json /root/stick/classroom.json && rm /tmp/goldfish-test-classroom.json &&
        /usr/libexec/goldfish/goldfish-apply-setup --package /root/stick 2>&1; status=\$?; rm -rf /root/stick; exit \$status"
}
s5_as_schule() { # VM COMMAND
    vm_root "$1" "runuser -u schule -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus bash -c $(printf '%q' "$2")"
}
s5_locked() { vm_ssh second "busctl get-property ${classroom_bus} Locked"; }
s5_connected() { vm_ssh second "busctl get-property ${classroom_bus} Connected"; }
# Whether polkit lets schule's graphical session start the app's root helper without a password.
s5_polkit() {
    vm_root device "pkcheck --action-id io.github.wi_wissen.GoldfishOS.classroom --process \$(pgrep -u schule -x gnome-shell | head -n 1) > /dev/null 2>&1 && echo yes || echo no"
}
# Waits until schule's GNOME Shell on VM serves notifications (owns
# org.freedesktop.Notifications on the session bus). wait_for_desktop returns
# as soon as gnome-shell runs, a few seconds before the Shell takes the name;
# a notice sent before is refused ("The name is not activatable"). Fails
# after 90 s.
s5_wait_notifications() { # VM
    local _
    for _ in $(seq 45); do
        s5_as_schule "$1" "busctl --user status org.freedesktop.Notifications" > /dev/null 2>&1 && return 0
        sleep 2
    done
    fail "schule's GNOME Shell on $1 does not serve notifications 90 s after the desktop appeared"
}
s5_wake() { # VM: shift on its keyboard, so that the screen is on
    echo "sendkey shift" | sudo socat - "UNIX-CONNECT:${work}/monitor-$1.sock" > /dev/null
    sleep 2
}
s5_click_text() { # VM WORD SCREENSHOT
    local xy
    s5_wake "$1"
    screenshot "$1" "$3"
    xy=$(python3 "$here/netdrives-tool.py" text "$artifacts/$3" "$2") || return 1
    # shellcheck disable=SC2086 # x and y
    sudo python3 "$here/netdrives-tool.py" click "$work/qmp-$1.sock" $xy
}
s5_no_staged() { # VM: drop an image the update check staged: the restart must boot the image under test
    vm_root "$1" "rpm-ostree cleanup --pending > /dev/null 2>&1 || true; bootc status --json | python3 -c 'import json, sys; sys.exit(0 if json.load(sys.stdin)[\"status\"][\"staged\"] is None else 1)'"
}
s5_boot_id() { vm_ssh second cat /proc/sys/kernel/random/boot_id 2> /dev/null || true; }
# The app Schulserver on r12-01 with options; its report in s5-REPORT.json.
s5_server_app() { # OPTIONS REPORT SCREENSHOT [SECONDS]
    vm_root server "rm -f /root/s5-report.json"
    gui server goldfish-test-s5 "/usr/libexec/goldfish-server/goldfish-server-app --report /root/s5-report.json $1"
    for _ in $(seq 60); do vm_root server "test -s /root/s5-report.json" && break; sleep 2; done
    s5_wake server
    sleep "${4:-1}"
    screenshot server "$3"
    case "$3" in app-*) site_shot server "${3%.png}" ;; esac
    vm_root server "cat /root/s5-report.json" > "$artifacts/s5-$2.json" 2> /dev/null || fail "the app wrote no report ($3)"
    gui_stop server goldfish-test-s5
}

# --- Preparation ---------------------------------------------------------------------

log "S5: preparation (school key, roles, the pupil device r12-03)"
ssh-keygen -q -t ed25519 -N "" -C "" -f "$work/school-key"
classroom_json=$(jq -n --rawfile key "$work/school-key" '{version: 1, private_key: $key}')
school_public=$(cut -d' ' -f1-2 "$work/school-key.pub")
school_fp=$(ssh-keygen -l -E sha256 -f "$work/school-key.pub" | cut -d' ' -f2)
# A distinctive line of the private key, looked for on the devices.
key_line=$(sed -n 3p "$work/school-key")
echo "::add-mask::${key_line}"

s5_apply server '{"device": {"version": 1, "room": "r12", "number": "01", "server": true}}' > "$artifacts/s5-0-server-role.txt" 2>&1 ||
    fail "the server role could not be switched on again (s5-0-server-role.txt)"
s5_stick server >> "$artifacts/s5-0-server-role.txt" 2>&1 || fail "reading the stick failed on r12-01 (s5-0-server-role.txt)"
for _ in $(seq 60); do vm_ssh server "ss -ltn | grep -q ':47110 '" && break; sleep 2; done
vm_ssh server "systemctl is-active goldfish-server.service" > /dev/null || fail "goldfish-server does not run on r12-01"

# The device: automatic login (S2 set the login screen, and the restarts
# below must end at the desktop), and a schule session.
s5_apply device '{"device": {"version": 1, "room": "r12", "number": "02", "role": "pupil", "login": "automatic"}}' > "$artifacts/s5-0-login.txt" 2>&1 ||
    fail "the login of r12-02 could not be set to automatic (s5-0-login.txt)"
if ! vm_ssh device "loginctl list-sessions --no-legend | awk '\$3 == \"schule\"' | grep -q ."; then
    vm_root device "systemctl reboot" > /dev/null 2>&1 || true
    sleep 30
    wait_for_ssh device
fi
wait_for_desktop device
s5_stick device > "$artifacts/s5-0-stick-device.txt" 2>&1 || fail "reading the stick failed on r12-02 (s5-0-stick-device.txt)"
vm_root device "test -s /run/goldfish-classroom/key" ||
    fail "the stick's classroom.json did not arrive on r12-02 (s5-0-stick-device.txt)"
vm_root device "base64 -d > /root/server-session-probe.py <<< $(base64 -w0 "$here/server-session-probe.py")"
vm_root device "base64 -d > /root/classroom-probe.py <<< $(base64 -w0 "$here/classroom-probe.py")"

# The third VM: the role off, renamed to r12-03, the school key from the stick.
if ! sudo kill -0 "$(sudo cat "$work/qemu-second.pid" 2> /dev/null)" 2> /dev/null; then
    start_vm second
fi
wait_for_ssh second
s5_apply second '{"device": {"version": 1, "room": "r12", "number": "03", "server": false}}' > "$artifacts/s5-0-pupil.txt" 2>&1 ||
    fail "r13-01 could not be set up as r12-03 (s5-0-pupil.txt)"
s5_stick second >> "$artifacts/s5-0-pupil.txt" 2>&1 || fail "reading the stick failed on r12-03 (s5-0-pupil.txt)"
vm_root second "test -s /run/goldfish-classroom/key" ||
    fail "the stick's classroom.json did not arrive on r12-03 (s5-0-pupil.txt)"
vm_root second "rm -rf /var/lib/goldfish/server /var/lib/goldfish/server-status.json; systemctl reboot" > /dev/null 2>&1 || true
sleep 30
wait_for_ssh second
[ "$(vm_ssh second hostname)" = "$pupil" ] || fail "the third VM is not ${pupil} ($(vm_ssh second hostname))"
wait_for_desktop second

# --- 1. The school key stays on every device -------------------------------------------

log "S5 check 1: every device keeps the school key"
for vm in device second; do
    [ "$vm" = device ] && unpair_device
    vm_root "$vm" "/usr/libexec/goldfish-server/goldfish-server-client report" > "$artifacts/s5-1-report-$vm.txt" 2>&1 ||
        fail "the report of ${vm} failed (s5-1-report-$vm.txt)"
    vm_root "$vm" "jq -r .name /var/lib/goldfish/server/pairing.json" | grep -qx r12-01 || fail "${vm} is not paired with r12-01 (s5-1-report-$vm.txt)"
    vm_root "$vm" "ls /etc/goldfish/config/classroom.json* > /dev/null && grep -qF -- $(printf '%q' "$key_line") /run/goldfish-classroom/key" ||
        fail "${vm} does not hold the school key after its report (s5-1-report-$vm.txt)"
    [ "$(vm_root "$vm" "stat -c '%U %a' /run/goldfish-classroom/key /etc/goldfish/config/classroom.json*" | tr '\n' ' ')" = "root 600 root 600 " ] ||
        fail "the school key on ${vm} is not root only"
    vm_root "$vm" "runuser -u schule -- cat /run/goldfish-classroom/key" > /dev/null 2>&1 && fail "schule reads the school key on ${vm}"
    vm_root "$vm" "runuser -u schule -- cat /etc/goldfish/config/classroom.json*" > /dev/null 2>&1 && fail "schule reads classroom.json on ${vm}"
    vm_root "$vm" "test ! -e /var/lib/goldfish/server/classroom.json" || fail "${vm} keeps something issued by the server for the classroom"
    [ "$(vm_ssh "$vm" "cut -d' ' -f1-2 /etc/goldfish/classroom/school.pub")" = "$school_public" ] ||
        fail "the classroom management of ${vm} does not use the school's public key"
done
vm_root server "test -s /run/goldfish-classroom/key" || fail "the server does not hold the school key"
[ "$(vm_ssh second cat /etc/goldfish/classroom/authorized_keys)" = "restrict ${school_public} goldfish-classroom
cert-authority,restrict,principals=\"goldfish-classroom\" ${school_public} goldfish-classroom" ] ||
    fail "authorized_keys of r12-03 is not the key line and the cert-authority line ($(vm_ssh second cat /etc/goldfish/classroom/authorized_keys))"
vm_ssh second "grep -qx 'PubkeyAcceptedAlgorithms ssh-ed25519,ssh-ed25519-cert-v01@openssh.com' /usr/share/goldfish-classroom/sshd_config" ||
    fail "the pupil side's sshd does not accept the certificate type"
vm_ssh second "ssh-keygen -L -f /etc/goldfish/classroom/host_ed25519_key-cert.pub" > "$artifacts/s5-1-host-cert.txt" 2>&1 ||
    fail "r12-03 has no host certificate (s5-1-host-cert.txt)"
grep -q "Type: ssh-ed25519-cert-v01@openssh.com host certificate" "$artifacts/s5-1-host-cert.txt" &&
    grep -q "Signing CA: ED25519 ${school_fp}" "$artifacts/s5-1-host-cert.txt" &&
    grep -A1 "Principals:" "$artifacts/s5-1-host-cert.txt" | grep -q "${pupil}" ||
    fail "the host certificate of r12-03 is not signed by the school key for ${pupil} (s5-1-host-cert.txt)"
vm_root server "journalctl -u goldfish-server.service --no-pager -o cat | grep -c 'Report from ${pupil}'" > /dev/null ||
    fail "the server has no report of r12-03"
vm_ssh second "systemctl is-active goldfish-classroomd.service goldfish-classroom-ssh.socket" > /dev/null ||
    fail "the pupil side does not run on r12-03"
pass "the school key stays on every device: after their report r12-02 and r12-03 hold classroom.json and the key in /run (root 0600, not readable by schule); r12-03 accepts the key and certificates of it (cert-authority, restrict, principal goldfish-classroom) and shows a host certificate it signed with the school key for ${pupil} (s5-1-host-cert.txt)"

# --- 2. A pupil gets no certificate ------------------------------------------------------

log "S5 check 2: a Schüler:in gets no certificate"
new_account() { # FIRST LAST ROLE -> "username first-password"
    s5_admin "$(jq -nc --arg f "$1" --arg l "$2" --arg r "$3" '{command: "create_account", first_name: $f, last_name: $l, role: $r, groups: []}')" |
        jq -r '"\(.account.username) \(.password)"'
}
read -r s5_pupil s5_pupil_first <<< "$(new_account Sina Fuenf pupil)"
read -r s5_teacher s5_teacher_first <<< "$(new_account Tom Fuenf teacher)"
[ -n "$s5_pupil_first" ] && [ -n "$s5_teacher_first" ] || fail "the accounts of S5 could not be made"
echo "::add-mask::${s5_pupil_first}"
echo "::add-mask::${s5_teacher_first}"
s5_pupil_pw="Sina$(openssl rand -hex 5)" s5_teacher_pw="Tom$(openssl rand -hex 5)"
echo "::add-mask::${s5_pupil_pw}"
echo "::add-mask::${s5_teacher_pw}"
rm -f "$work/probe-key" "$work/probe-key.pub"
ssh-keygen -q -t ed25519 -N "" -C "" -f "$work/probe-key"
throwaway=$(cut -d' ' -f1-2 "$work/probe-key.pub")
answers=$(s5_helper "$(jq -nc --arg u "$s5_pupil" --arg p "$s5_pupil_first" '{command: "signin", username: $u, password: $p}')
$(jq -nc --arg p "$s5_pupil_pw" '{command: "set_password", new_password: $p}')")
echo "$answers" > "$artifacts/s5-2-pupil-signin.txt"
tail -n 1 <<< "$answers" | jq -e '.result == "ok" and .role == "pupil" and .classroom == false' > /dev/null ||
    fail "the Schüler:in did not sign in, or got the classroom permission (s5-2-pupil-signin.txt)"
vm_root device "test ! -e /run/goldfish-classroom-teacher && test ! -e /run/polkit-1/rules.d/09-goldfish-classroom-teacher.rules" ||
    fail "the device holds a teacher permission for a Schüler:in"
refused_pupil=$(s5_api /v1/classroom/certificate "$(jq -nc --arg k "$throwaway" '{public_key: $k}')")
refused_none=$(s5_api /v1/classroom/certificate "$(jq -nc --arg k "$throwaway" '{public_key: $k, session: ""}')")
refused_unpaired=$(s5_api /v1/classroom/certificate "$(jq -nc --arg k "$throwaway" '{public_key: $k, _token: "not-a-token"}')")
printf '%s\n' "pupil session: $refused_pupil" "no session: $refused_none" "not paired: $refused_unpaired" > "$artifacts/s5-2-refused.txt"
[ "$(jq -r .status <<< "$refused_pupil")" = 403 ] && ! jq -e '.answer.certificate' <<< "$refused_pupil" > /dev/null ||
    fail "the server did not refuse the certificate for the Schüler:in's session (s5-2-refused.txt)"
[ "$(jq -r .status <<< "$refused_none")" = 401 ] || fail "the server did not refuse the certificate without a session (s5-2-refused.txt)"
[ "$(jq -r .status <<< "$refused_unpaired")" = 401 ] || fail "the server did not refuse a device that is not paired (s5-2-refused.txt)"
s5_helper '{"command": "signout"}' > /dev/null
pass "a Schüler:in signed in on r12-02 gets no certificate (nothing on the device, 403 for the request with the pupil's session); without a session 401, from a device that is not paired 401 (s5-2-refused.txt)"

# --- 3. A teacher gets the permission ------------------------------------------------------

log "S5 check 3: a Lehrer:in gets the classroom permission"
[ "$(s5_polkit)" = no ] || fail "polkit does not ask for the admin password on r12-02 before a Lehrer:in signed in"
answers=$(s5_helper "$(jq -nc --arg u "$s5_teacher" --arg p "$s5_teacher_first" '{command: "signin", username: $u, password: $p}')
$(jq -nc --arg p "$s5_teacher_pw" '{command: "set_password", new_password: $p}')")
echo "$answers" > "$artifacts/s5-3-teacher-signin.txt"
tail -n 1 <<< "$answers" | jq -e '.result == "ok" and .role == "teacher" and .classroom == true' > /dev/null ||
    fail "the Lehrer:in did not get the classroom permission (s5-3-teacher-signin.txt)"
vm_root device "stat -c '%U %a' /run/goldfish-classroom-teacher /run/goldfish-classroom-teacher/key; ssh-keygen -L -f /run/goldfish-classroom-teacher/key-cert.pub; cat /run/polkit-1/rules.d/09-goldfish-classroom-teacher.rules" > "$artifacts/s5-3-permission.txt" 2>&1 ||
    fail "the permission's files are not complete (s5-3-permission.txt)"
[ "$(sed -n 1,2p "$artifacts/s5-3-permission.txt" | tr '\n' ' ')" = "root 700 root 600 " ] || fail "the throw-away key is not root only (s5-3-permission.txt)"
midnight=$(vm_ssh device "date -d tomorrow +%Y-%m-%dT00:00:00")
grep -q "user certificate" "$artifacts/s5-3-permission.txt" && grep -q "Signing CA: ED25519 ${school_fp}" "$artifacts/s5-3-permission.txt" &&
    grep -q "to ${midnight}" "$artifacts/s5-3-permission.txt" && grep -A1 "Principals:" "$artifacts/s5-3-permission.txt" | grep -q goldfish-classroom ||
    fail "the certificate is not a user certificate of the school key for goldfish-classroom until ${midnight} (s5-3-permission.txt)"
vm_root device "runuser -u schule -- cat /run/goldfish-classroom-teacher/key" > /dev/null 2>&1 && fail "schule can read the throw-away key"
if [ "$(s5_polkit)" != yes ]; then
    vm_root device "ls -la /run/polkit-1/rules.d; rpm -q polkit; journalctl -b --no-pager -o cat -u polkit | tail -n 30" >> "$artifacts/s5-3-permission.txt" 2>&1 || true
    fail "polkit does not let schule's session use the app while the Lehrer:in is signed in (s5-3-permission.txt)"
fi
vm_root server "grep -q 'classroom permission for ${s5_teacher} (Lehrer:in) on device r12-02' /var/lib/goldfish-server/audit.log" ||
    fail "the permission is not in the server's log"
pass "Lehrer:in ${s5_teacher} on r12-02: throw-away key root 0700/0600 (not readable by schule), user certificate of the school key for goldfish-classroom until ${midnight}, polkit rule in /run (before, polkit asked for the admin password); logged on the server (s5-3-permission.txt)"

# --- 4. Klassenraum without the admin password locks r12-03 -------------------------------

log "S5 check 4: Klassenraum on r12-02 locks r12-03"
vm_root device "systemd-run --quiet --user --machine=schule@.host --collect --unit=goldfish-test-classroom /usr/libexec/goldfish-classroom/goldfish-classroom"
for _ in $(seq 30); do [ "$(s5_connected)" = "b true" ] && break; sleep 2; done
sleep 5
s5_wake device
screenshot device klassenraum-lehrerin.png
# For the website: the image's wallpaper on the screens in the overview too.
site_wallpaper server image
site_wallpaper second image
sleep 15
site_shot device klassenraum-lehrerin
site_wallpaper server device
site_wallpaper second device
[ "$(s5_connected)" = "b true" ] || fail "the app on r12-02 did not connect to r12-03 (klassenraum-lehrerin.png)"
# The row Bildschirme in the pane Alle Geräte switches the lock of the room.
s5_click_text device Bildschirme s5-4-before-lock.png || fail "the row Bildschirme of the pane Alle Geräte was not found (s5-4-before-lock.png)"
for _ in $(seq 15); do [ "$(s5_locked)" = "b true" ] && break; sleep 1; done
[ "$(s5_locked)" = "b true" ] || fail "r12-03 is not locked after the switch Bildschirme in the app"
sleep 3
s5_wake second
screenshot second pupil-gesperrt.png
site_shot second pupil-gesperrt
s5_click_text device Bildschirme s5-4-before-unlock.png || fail "the row Bildschirme was not found to unlock (s5-4-before-unlock.png)"
for _ in $(seq 15); do [ "$(s5_locked)" = "b false" ] && break; sleep 1; done
[ "$(s5_locked)" = "b false" ] || fail "r12-03 is not unlocked again"
vm_root second "journalctl -b --no-pager -o cat | grep 'Accepted publickey for goldfish-classroo[m]'" > "$artifacts/s5-4-pupil-ssh.txt" 2>&1 || true
grep -q "ED25519-CERT.*CA ED25519 ${school_fp}" "$artifacts/s5-4-pupil-ssh.txt" ||
    vm_root second "journalctl --disk-usage; journalctl --list-boots --no-pager | tail -n 3; journalctl -b --no-pager -o short-monotonic | grep -i 'ssh\|classroom' | tail -n 60" >> "$artifacts/s5-4-pupil-ssh.txt" 2>&1 || true
grep -q "ED25519-CERT.*CA ED25519 ${school_fp}" "$artifacts/s5-4-pupil-ssh.txt" || fail "r12-03 did not accept the app's connection with the certificate (s5-4-pupil-ssh.txt)"
pass "Klassenraum on r12-02, started without the admin password, connected to r12-03 with the certificate and locked it with the switch Bildschirme (cover on r12-03), then unlocked it (klassenraum-lehrerin.png, pupil-gesperrt.png, s5-4-pupil-ssh.txt)"

# --- 5. Sign-out ends the permission --------------------------------------------------------

log "S5 check 5: sign-out ends the permission"
s5_helper '{"command": "signout"}' > "$artifacts/s5-5-signout.txt"
sleep 3
vm_root device "test ! -e /run/goldfish-classroom-teacher && test ! -e /run/polkit-1/rules.d/09-goldfish-classroom-teacher.rules" ||
    fail "key or rule are still there after the sign-out"
for _ in $(seq 15); do [ "$(s5_connected)" = "b false" ] && break; sleep 1; done
[ "$(s5_connected)" = "b false" ] || fail "the app's connection to r12-03 did not end at the sign-out"
[ "$(s5_polkit)" = no ] || fail "polkit does not ask for the admin password again after the sign-out"
vm_root device "systemctl --user --machine=schule@.host stop goldfish-test-classroom" > /dev/null 2>&1 || true
pass "sign-out: throw-away key, certificate and polkit rule are gone, the app's connection to r12-03 ended, polkit asks for the admin password again"

# --- 6. Expired certificates are refused -------------------------------------------------

log "S5 check 6: the pupil side refuses an expired certificate"
vm_root device "rm -rf /root/s5 && install -d -m 0700 /root/s5 && ssh-keygen -q -t ed25519 -N '' -f /root/s5/key && cat /root/s5/key.pub" > "$work/s5-key.pub"
sign_on_server() { # VALIDITY PRINCIPAL -> certificate text
    vm_root server "d=\$(mktemp -d) && printf '%s\n' $(printf '%q' "$(cat "$work/s5-key.pub")") > \$d/key.pub && ssh-keygen -q -s /run/goldfish-classroom/key -I s5-test -n $2 -V $1 \$d/key.pub && cat \$d/key-cert.pub; rm -rf \$d"
}
try_cert() { # CERTIFICATE -> the device's answer (empty if refused)
    vm_root device "printf '%s\n' $(printf '%q' "$1") > /root/s5/key-cert.pub && timeout 30 ssh -F none -T -i /root/s5/key -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/run/goldfish-classroom/known_hosts -o GlobalKnownHostsFile=/dev/null -o HostKeyAlias=${pupil} -o LogLevel=ERROR -p 47100 goldfish-classroom@${ip[second]} 2>&1 < <(sleep 3) | head -c 300" || true
}
expired=$(try_cert "$(sign_on_server 20200101:20200102 goldfish-classroom)")
other=$(try_cert "$(sign_on_server -5m:+1h someone-else)")
valid=$(try_cert "$(sign_on_server -5m:+1h goldfish-classroom)")
printf 'expired: %s\nother principal: %s\nvalid: %s\n' "$expired" "$other" "$valid" > "$artifacts/s5-6-certificates.txt"
vm_root second "journalctl -b --no-pager -o cat | grep -i 'sshd\|certificate\|publickey' | tail -n 40" >> "$artifacts/s5-6-certificates.txt" 2>&1 || true
grep -q '"type":"state"' <<< "$expired" && fail "r12-03 accepted an expired certificate (s5-6-certificates.txt)"
grep -q '"type":"state"' <<< "$other" && fail "r12-03 accepted a certificate for another principal (s5-6-certificates.txt)"
grep -q '"type":"state"' <<< "$valid" || fail "r12-03 refused a valid certificate (s5-6-certificates.txt)"
grep -qi "expired" "$artifacts/s5-6-certificates.txt" || fail "r12-03's log does not name the expired certificate (s5-6-certificates.txt)"
vm_root device "rm -rf /root/s5"
pass "r12-03 refuses an expired certificate of the school key (logged as expired) and one for another principal, and accepts a valid one (s5-6-certificates.txt)"

# --- 7. A teacher PC --------------------------------------------------------------------

log "S5 check 7: a teacher PC works with the school key; from the server power only"
s5_apply device '{"device": {"version": 1, "room": "r12", "number": "02", "role": "teacher", "login": "automatic"}}' > "$artifacts/s5-7-teacher-pc.txt" 2>&1 ||
    fail "r12-02 could not be made a teacher PC (s5-7-teacher-pc.txt)"
vm_root device "/usr/libexec/goldfish-server/goldfish-server-client report" >> "$artifacts/s5-7-teacher-pc.txt" 2>&1 || fail "the teacher PC's report failed (s5-7-teacher-pc.txt)"
vm_root device "test -s /run/goldfish-classroom/key && test -s /etc/polkit-1/rules.d/09-goldfish-classroom-teacher.rules && test ! -e /run/goldfish-classroom-teacher" ||
    fail "the teacher PC has no school key or no rule, or holds a certificate (s5-7-teacher-pc.txt)"
[ "$(s5_polkit)" = yes ] || fail "polkit asks for a password on the teacher PC"
summary=$(vm_root device "python3 /root/classroom-probe.py link ${pupil} ${ip[second]} /root/s5-link wait:4 lock wait:2 unlock wait:2" | tail -n 1)
echo "$summary" >> "$artifacts/s5-7-teacher-pc.txt"
python3 -c "import json, sys; s = json.loads(sys.argv[1])['summary']; sys.exit(0 if 'connected' in s['types'] and True in s['locked'] and s['locked'][-1] is False else 1)" "$summary" ||
    fail "the teacher PC did not lock and unlock r12-03 with the school key (s5-7-teacher-pc.txt)"
vm_root second "journalctl -b --no-pager -o cat | grep 'Accepted publickey for goldfish-classroo[m]' | tail -n 1" >> "$artifacts/s5-7-teacher-pc.txt" 2>&1 || true
tail -n 1 "$artifacts/s5-7-teacher-pc.txt" | grep -q "ssh2: ED25519 ${school_fp}" || fail "r12-03 did not accept the teacher PC with the school key itself (s5-7-teacher-pc.txt)"
# Power only on the teacher PC: the server's certificate for goldfish-power,
# nothing of the pupil side, no teacher permission.
vm_root device "systemctl is-active goldfish-classroom-power.socket goldfish-classroom-ssh.socket; systemctl is-active goldfish-classroomd.service; cat /etc/goldfish/classroom/authorized_keys" > "$artifacts/s5-7-power-only.txt" 2>&1 || true
[ "$(sed -n 1,3p "$artifacts/s5-7-power-only.txt" | tr '\n' ' ')" = "active active inactive " ] && grep -qx "cert-authority,restrict,principals=\"goldfish-power\" ${school_public} goldfish-classroom" "$artifacts/s5-7-power-only.txt" ||
    fail "the teacher PC is not power only: sockets, pupil side or authorized_keys (s5-7-power-only.txt)"
vm_ssh server "cat > /tmp/s5-power-probe.py" < "$here/s5-power-probe.py"
probe() { vm_root server "python3 /tmp/s5-power-probe.py ${ip[device]} $1 $2"; }
{ echo "school key:"; probe none lock; echo "teacher permission:"; probe goldfish-classroom lock; echo "power, lock and view messages:"; probe goldfish-power lock
  echo "power, view command:"; probe goldfish-power view; } >> "$artifacts/s5-7-power-only.txt" 2>&1
grep -A2 "^school key:" "$artifacts/s5-7-power-only.txt" | grep -q "Permission denied" ||
    fail "the teacher PC accepted the school key itself (s5-7-power-only.txt)"
grep -A2 "^teacher permission:" "$artifacts/s5-7-power-only.txt" | grep -q "Permission denied" ||
    fail "the teacher PC accepted a teacher's classroom certificate (s5-7-power-only.txt)"
grep -A2 "^power, view command:" "$artifacts/s5-7-power-only.txt" | grep -q "command refused" ||
    fail "the teacher PC did not refuse the view command (s5-7-power-only.txt)"
sleep 2
vm_root device "journalctl -b --no-pager -o cat -u 'goldfish-classroom-power@*'" > "$artifacts/s5-7-powerd.txt" 2>&1 || true
grep -q "ignored on a teacher PC (power only): lock" "$artifacts/s5-7-powerd.txt" && grep -q "ignored on a teacher PC (power only): view" "$artifacts/s5-7-powerd.txt" ||
    fail "lock and view reached more than the power service on the teacher PC (s5-7-powerd.txt)"
s5_no_staged device || fail "an image staged on r12-02 could not be dropped before its restart"
teacher_boot=$(vm_ssh device cat /proc/sys/kernel/random/boot_id)
s5_admin '{"command": "power", "action": "reboot", "names": ["r12-02"]}' > "$artifacts/s5-7-reboot.json"
jq -e '.results["r12-02"] == "ok"' "$artifacts/s5-7-reboot.json" > /dev/null || fail "the server could not restart the teacher PC (s5-7-reboot.json)"
sleep 3
s5_wake device
screenshot device lehrerrechner-neustart-hinweis.png
python3 "$here/netdrives-tool.py" text "$artifacts/lehrerrechner-neustart-hinweis.png" Neustart > /dev/null ||
    fail "the teacher PC shows no notice of the restart (lehrerrechner-neustart-hinweis.png)"
sleep 40
[ "$(vm_ssh device cat /proc/sys/kernel/random/boot_id 2> /dev/null || true)" = "$teacher_boot" ] || fail "the teacher PC restarted before the 60 seconds were over"
for _ in $(seq 60); do
    now_id=$(vm_ssh device cat /proc/sys/kernel/random/boot_id 2> /dev/null || true)
    [ -n "$now_id" ] && [ "$now_id" != "$teacher_boot" ] && break
    sleep 5
done
[ -n "$now_id" ] && [ "$now_id" != "$teacher_boot" ] || fail "the teacher PC did not restart"
vm_root device "journalctl -b -1 --no-pager -o cat -u 'goldfish-classroom-power@*'" >> "$artifacts/s5-7-powerd.txt" 2>&1 || true
grep -q "notice shown to schule" "$artifacts/s5-7-powerd.txt" || fail "the teacher PC did not log the notice (s5-7-powerd.txt)"
wait_for_ssh device
wait_for_desktop device
# After its restart the teacher PC is power only again, and the server switches it off.
for _ in $(seq 40); do
    vm_root device "test -e /run/goldfish-classroom/power && systemctl is-active --quiet goldfish-classroom-ssh.socket && ss -ltn | grep -q ':47100 '" 2> /dev/null && break
    sleep 3
done
vm_root device "test -e /run/goldfish-classroom/power && ss -ltn | grep -q ':47100 '" || fail "the teacher PC does not listen for the server's power commands after its restart"
# The power command right after the desktop appears, before GNOME Shell owns
# org.freedesktop.Notifications: the notice is retried and must still show.
s5_no_staged device || fail "an image staged on r12-02 could not be dropped before the early switch-off"
# The precondition of any power command: the server reaches r12-02 on port 47100.
s5_early_reach=
for _ in $(seq 60); do
    vm_root server "timeout 3 bash -c 'exec 3<>/dev/tcp/${ip[device]}/47100'" > /dev/null 2>&1 && { s5_early_reach=yes; break; }
    sleep 2
done
[ -n "$s5_early_reach" ] || fail "the server does not reach r12-02 on port 47100 after its restart (s5-7-early-poweroff.json)"
if s5_as_schule device "busctl --user status org.freedesktop.Notifications" > /dev/null 2>&1; then
    echo "early power command: the Shell already owned org.freedesktop.Notifications" > "$artifacts/s5-7-early-poweroff.json"
else
    echo "early power command: the Shell did not own org.freedesktop.Notifications yet" > "$artifacts/s5-7-early-poweroff.json"
fi
s5_admin '{"command": "power", "action": "poweroff", "names": ["r12-02"]}' >> "$artifacts/s5-7-early-poweroff.json"
tail -n 1 "$artifacts/s5-7-early-poweroff.json" | jq -e '.results["r12-02"] == "ok"' > /dev/null ||
    fail "the server could not switch off the teacher PC right after its desktop appeared (s5-7-early-poweroff.json)"
s5_wait_notifications device
sleep 3
s5_wake device
screenshot device lehrerrechner-frueher-hinweis.png
python3 "$here/netdrives-tool.py" text "$artifacts/lehrerrechner-frueher-hinweis.png" Ausschalten > /dev/null ||
    fail "the teacher PC shows no notice when the power command came before the notification name was owned (lehrerrechner-frueher-hinweis.png)"
# The early switch-off runs its 60 seconds; then the regular case below starts from a fresh boot.
for _ in $(seq 60); do
    sudo kill -0 "$(sudo cat "$work/qemu-device.pid")" 2> /dev/null || break
    sleep 3
done
sudo kill -0 "$(sudo cat "$work/qemu-device.pid")" 2> /dev/null && fail "the teacher PC did not switch off after the early command"
start_vm device
wait_for_ssh device
wait_for_desktop device
# After its restart the teacher PC is power only again, and the server switches it off.
for _ in $(seq 40); do
    vm_root device "test -e /run/goldfish-classroom/power && systemctl is-active --quiet goldfish-classroom-ssh.socket && ss -ltn | grep -q ':47100 '" 2> /dev/null && break
    sleep 3
done
vm_root device "test -e /run/goldfish-classroom/power && ss -ltn | grep -q ':47100 '" || fail "the teacher PC does not listen for the server's power commands after its restart"
# A person at the teacher PC sees the notice once the Shell has started.
s5_wait_notifications device
s5_no_staged device || fail "an image staged on r12-02 could not be dropped before it is switched off"
s5_admin '{"command": "power", "action": "poweroff", "names": ["r12-02"]}' > "$artifacts/s5-7-poweroff.json"
jq -e '.results["r12-02"] == "ok"' "$artifacts/s5-7-poweroff.json" > /dev/null || fail "the server could not switch off the teacher PC (s5-7-poweroff.json)"
teacher_off_start=$SECONDS
sleep 3
s5_wake device
screenshot device lehrerrechner-ausschalten-hinweis.png
python3 "$here/netdrives-tool.py" text "$artifacts/lehrerrechner-ausschalten-hinweis.png" Ausschalten > /dev/null ||
    fail "the teacher PC shows no notice of the switching off (lehrerrechner-ausschalten-hinweis.png)"
sleep 37
sudo kill -0 "$(sudo cat "$work/qemu-device.pid")" 2> /dev/null || fail "the teacher PC switched off before the 60 seconds were over"
for _ in $(seq 60); do
    sudo kill -0 "$(sudo cat "$work/qemu-device.pid")" 2> /dev/null || break
    sleep 3
done
sudo kill -0 "$(sudo cat "$work/qemu-device.pid")" 2> /dev/null && fail "the teacher PC did not switch off"
teacher_off_after=$((SECONDS - teacher_off_start))
start_vm device
wait_for_ssh device
wait_for_desktop device
s5_apply device '{"device": {"version": 1, "room": "r12", "number": "02", "role": "pupil", "login": "automatic"}}' >> "$artifacts/s5-7-teacher-pc.txt" 2>&1 || fail "r12-02 could not be made a normal device again"
vm_root device "/usr/libexec/goldfish-server/goldfish-server-client report" >> "$artifacts/s5-7-teacher-pc.txt" 2>&1 || true
vm_root device "test ! -e /run/goldfish-classroom-teacher && test ! -e /etc/polkit-1/rules.d/09-goldfish-classroom-teacher.rules && test ! -e /run/goldfish-classroom/power && test -s /run/goldfish-classroom/key" ||
    fail "a normal device keeps something of the teacher PC, or lost the school key (s5-7-teacher-pc.txt)"
[ "$(s5_polkit)" = no ] || fail "polkit does not ask for the admin password on r12-02 as a normal device again"
pass "teacher PC (role teacher): no certificate, locks and unlocks r12-03 with the school key; from the server power only: the school key itself and a teacher's certificate are refused, lock and view reach nothing (s5-7-power-only.txt, s5-7-powerd.txt); the server's Neu starten shows the notice (lehrerrechner-neustart-hinweis.png) and restarts it after 60 seconds, its Ausschalten shows the notice (lehrerrechner-ausschalten-hinweis.png) and switches it off after ${teacher_off_after} seconds, not before 40 (s5-7-teacher-pc.txt)"

# --- 8. The admin password, with the server VM off ---------------------------------------------

log "S5 check 8: the server VM off; the admin password opens Klassenraum on r12-02 through polkit"
cr_state=/var/tmp/s5-classroom.json
s5_app_start() {
    vm_root device "rm -f ${cr_state} ${cr_state}.cmd; systemd-run --quiet --user --machine=schule@.host --collect --unit=goldfish-test-classroom-admin --setenv=GOLDFISH_CLASSROOM_TEST_STATE=${cr_state} /usr/libexec/goldfish-classroom/goldfish-classroom"
}
s5_app_stop() { vm_root device "systemctl --user --machine=schule@.host stop goldfish-test-classroom-admin" > /dev/null 2>&1 || true; }
s5_app_state() { vm_root device "cat ${cr_state} 2> /dev/null" || true; }
s5_app_wait() { # JQ-CONDITION: true once the app's state matches within 60 s
    local _
    for _ in $(seq 60); do s5_app_state | jq -e "$1" > /dev/null 2>&1 && return 0; sleep 1; done
    return 1
}
s5_type() { # TEXT and Enter on r12-02's keyboard (German layout: y and z swapped, - on the key of /)
    local i c key
    for ((i = 0; i < ${#1}; i++)); do
        c=${1:i:1}
        case "$c" in y) key=z ;; z) key=y ;; Y) key=shift-z ;; Z) key=shift-y ;; [A-Z]) key="shift-${c,,}" ;;
            .) key="dot" ;; -) key="slash" ;; *) key=$c ;; esac
        echo "sendkey ${key}" | sudo socat - "UNIX-CONNECT:${work}/monitor-device.sock" > /dev/null
        sleep 0.2
    done
    echo "sendkey ret" | sudo socat - "UNIX-CONNECT:${work}/monitor-device.sock" > /dev/null
}
# First, with the server: the Lehrer:in signs in through Meine Dateien (the
# window, typed) and has the permission.
vm_root device "runuser -u schule -- env DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/\$(id -u schule)/bus gdbus call --session --dest io.github.wi_wissen.GoldfishOS.NetDrives --object-path /io/github/wi_wissen/GoldfishOS/NetDrives --method io.github.wi_wissen.GoldfishOS.NetDrives1.ShowSignIn" > /dev/null 2>&1 ||
    vm_root device "systemctl --user --machine=schule@.host start goldfish-netdrives.service"
sleep 6
s5_click_text device Benutzername s5-8-signin-window.png || true
s5_type "$s5_teacher"
s5_type "$s5_teacher_pw"
for _ in $(seq 30); do [ "$(s5_helper '{"command": "state"}' | jq -r .classroom)" = true ] && break; sleep 2; done
[ "$(s5_polkit)" = yes ] || fail "the Lehrer:in signed in through the window of Meine Dateien has no classroom permission (s5-8-signin-window.png)"
s5_helper '{"command": "signout"}' > /dev/null
sleep 3
vm_root device "test ! -e /run/goldfish-classroom-teacher" || fail "r12-02 still holds a permission before the check"

# The server VM must start the image under test again, not one its update check staged.
s5_no_staged server || fail "an image staged on r12-01 could not be dropped before it is switched off"
vm_root server "systemctl poweroff" > /dev/null 2>&1 || true
for _ in $(seq 60); do
    sudo kill -0 "$(sudo cat "$work/qemu-server.pid" 2> /dev/null)" 2> /dev/null || break
    sleep 2
done
sudo kill -0 "$(sudo cat "$work/qemu-server.pid" 2> /dev/null)" 2> /dev/null && fail "the server VM did not switch off"
[ "$(s5_polkit)" = no ] || fail "polkit does not ask for the admin password on r12-02"
s5_app_start
sleep 10
s5_wake device
screenshot device klassenraum-polkit-dialog.png
site_shot device klassenraum-polkit-dialog
s5_app_state | jq -e '.ready != true' > /dev/null || fail "Klassenraum opened on r12-02 without the admin password ($(s5_app_state))"
dialog=no
for word in erforderlich Anmeldung Admin Passwort; do
    python3 "$here/netdrives-tool.py" text "$artifacts/klassenraum-polkit-dialog.png" "$word" > /dev/null 2>&1 && dialog=yes && break
done
[ "$dialog" = yes ] || fail "GNOME's password dialog of polkit is not on r12-02's screen (klassenraum-polkit-dialog.png)"
s5_type "falsch${RANDOM}"
sleep 8
s5_wake device
screenshot device klassenraum-polkit-falsch.png
s5_app_state | jq -e '.ready != true' > /dev/null || fail "a wrong admin password opened Klassenraum ($(s5_app_state))"
[ "$(s5_connected)" = "b false" ] || fail "r12-03 has a controlling device after a wrong admin password"
s5_type "$admin_password"
s5_app_wait '.ready == true' || fail "the admin password did not open Klassenraum while the server VM is off ($(s5_app_state), klassenraum-polkit-falsch.png)"
for _ in $(seq 30); do [ "$(s5_connected)" = "b true" ] && break; sleep 2; done
[ "$(s5_connected)" = "b true" ] || fail "Klassenraum opened with the admin password did not connect to r12-03"
sleep 5
s5_click_text device Bildschirme klassenraum-admin-server-aus.png || fail "the row Bildschirme of the pane Alle Geräte was not found (klassenraum-admin-server-aus.png)"
for _ in $(seq 15); do [ "$(s5_locked)" = "b true" ] && break; sleep 1; done
[ "$(s5_locked)" = "b true" ] || fail "r12-03 is not locked by the app opened with the admin password"
sleep 3
s5_wake second
screenshot second pupil-gesperrt-server-aus.png
s5_click_text device Bildschirme s5-8-before-unlock.png || fail "the row Bildschirme was not found to unlock (s5-8-before-unlock.png)"
for _ in $(seq 15); do [ "$(s5_locked)" = "b false" ] && break; sleep 1; done
[ "$(s5_locked)" = "b false" ] || fail "r12-03 is not unlocked again"
vm_root second "journalctl -b --no-pager -o cat | grep 'Accepted publickey for goldfish-classroo[m]' | tail -n 3" > "$artifacts/s5-8-pupil-ssh.txt" 2>&1 || true
tail -n 1 "$artifacts/s5-8-pupil-ssh.txt" | grep -q "ssh2: ED25519 ${school_fp}" || fail "r12-03 did not accept the app with the school key itself (s5-8-pupil-ssh.txt)"
vm_root device "test ! -e /run/goldfish-classroom-teacher && test ! -e /run/polkit-1/rules.d/09-goldfish-classroom-teacher.rules" || fail "the admin password left a permission on r12-02"
s5_app_stop
# Nothing is remembered: the next start asks again.
[ "$(s5_polkit)" = no ] || fail "polkit remembers the admin password"
s5_app_start
sleep 10
s5_app_state | jq -e '.ready != true' > /dev/null || fail "Klassenraum opened the second time without the admin password ($(s5_app_state))"
echo "sendkey esc" | sudo socat - "UNIX-CONNECT:${work}/monitor-device.sock" > /dev/null
s5_app_wait '.status == "Nicht berechtigt" or .status == "Not authorised"' || fail "Klassenraum does not say \"Nicht berechtigt\" after the dialog was cancelled ($(s5_app_state))"
s5_app_stop
vm_root device "rm -f ${cr_state} ${cr_state}.cmd"
start_vm server
wait_for_ssh server
for _ in $(seq 60); do vm_ssh server "ss -ltn | grep -q ':47110 '" && break; sleep 2; done
vm_ssh server "systemctl is-active goldfish-server.service" > /dev/null || fail "goldfish-server does not run on r12-01 after its start"
vm_ssh server "grep -q -- --power /usr/libexec/goldfish-server/goldfish-server-app" || fail "r12-01 started another image than the one under test"
pass "the Lehrer:in signed in through the window of Meine Dateien has the permission; with the server VM switched off Klassenraum on r12-02 asks for the admin password in GNOME's dialog (klassenraum-polkit-dialog.png), a wrong one opens nothing (klassenraum-polkit-falsch.png), the right one opens the app, which connects to r12-03 with the school key and locks it (klassenraum-admin-server-aus.png, pupil-gesperrt-server-aus.png, s5-8-pupil-ssh.txt); the next start asks again"

# --- 9. Power from Geräte ---------------------------------------------------------------

log "S5 check 9: power from the page Geräte"
wait_for_desktop server
s5_server_app "--menu ${pupil}" menu app-geraete-menue.png 3
log "Neu starten"
vm_root second "ls -la --time-style=+%T /var/lib/goldfish/server; findmnt -T /var/lib/goldfish/server" > "$artifacts/s5-8-before-restart.txt" 2>&1 || true
boot_before=$(s5_boot_id)
s5_wake second
started=$SECONDS
s5_server_app "--power reboot ${pupil}" reboot app-geraete-neustart.png
jq -e --arg n "$pupil" '.answer.results[$n] == "ok"' "$artifacts/s5-reboot.json" > /dev/null || fail "Neu starten did not reach r12-03 (s5-reboot.json)"
sleep 3
screenshot second pupil-neustart-hinweis.png
site_shot second pupil-neustart-hinweis
python3 "$here/netdrives-tool.py" text "$artifacts/pupil-neustart-hinweis.png" Neustart > /dev/null ||
    fail "r12-03 shows no notice of the restart (pupil-neustart-hinweis.png)"
wait_s=$((started + 45 - SECONDS))
[ "$wait_s" -gt 0 ] && sleep "$wait_s"
[ "$(s5_boot_id)" = "$boot_before" ] || fail "r12-03 restarted before the 60 seconds were over"
for _ in $(seq 60); do
    now_id=$(s5_boot_id)
    [ -n "$now_id" ] && [ "$now_id" != "$boot_before" ] && break
    sleep 5
done
[ "$(s5_boot_id)" != "$boot_before" ] || fail "r12-03 did not restart"
vm_root second "journalctl -b -1 --no-pager -o short-monotonic -u goldfish-classroomd.service | tail -n 20" > "$artifacts/s5-8-reboot.txt" 2>&1 || true
grep -q "notice shown to schule" "$artifacts/s5-8-reboot.txt" || fail "r12-03 did not log the notice (s5-8-reboot.txt)"
wait_for_ssh second
vm_root second "ls -la --time-style=+%T /var/lib/goldfish/server; journalctl -b --no-pager -o short-monotonic -u goldfish-classroom-prepare.service -u goldfish-server-client.service" > "$artifacts/s5-8-after-restart.txt" 2>&1 || true
# The pupil side listens again only once the prepare service has run.
for _ in $(seq 40); do
    vm_root second "systemctl is-active --quiet goldfish-classroom-ssh.socket && ss -ltn | grep -q ':47100 '" 2> /dev/null && break
    sleep 3
done
vm_root second "ss -ltn | grep -q ':47100 '" || fail "r12-03 does not listen for the classroom after the restart"

log "Ausschalten"
s5_server_app "--power poweroff ${pupil}" poweroff app-geraete-ausschalten.png
jq -e --arg n "$pupil" '.answer.results[$n] == "ok"' "$artifacts/s5-poweroff.json" > /dev/null || fail "Ausschalten did not reach r12-03 (s5-poweroff.json)"
off_start=$SECONDS
sleep 40
sudo kill -0 "$(sudo cat "$work/qemu-second.pid")" 2> /dev/null || fail "r12-03 switched off before the 60 seconds were over"
for _ in $(seq 60); do
    sudo kill -0 "$(sudo cat "$work/qemu-second.pid")" 2> /dev/null || break
    sleep 3
done
sudo kill -0 "$(sudo cat "$work/qemu-second.pid")" 2> /dev/null && fail "r12-03 did not switch off"
off_after=$((SECONDS - off_start))

log "Einschalten"
# A listener on the runner's side of the virtual network for the magic packet.
sudo python3 - "$work/wol-packets.txt" > /dev/null 2>&1 << 'EOF' &
import socket, sys
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("0.0.0.0", 9))
s.settimeout(120)
with open(sys.argv[1], "w") as f:
    try:
        while True:
            data, peer = s.recvfrom(2048)
            f.write(f"{peer[0]} {data.hex()}\n")
            f.flush()
    except socket.timeout:
        pass
EOF
listener=$!
sleep 2
s5_server_app "--power wake ${pupil}" wake app-geraete-einschalten.png
sleep 3
sudo kill "$listener" 2> /dev/null || true
expected="ffffffffffff$(printf '%s' "${mac[second]//:/}" | sed 's/.*/&&&&&&&&&&&&&&&&/')"
# shellcheck disable=SC2024 # sudo reads the root-owned file; the copy is the runner's
sudo cat "$work/wol-packets.txt" > "$artifacts/s5-8-wol.txt" 2> /dev/null || true
jq -e --arg n "$pupil" '.answer.results[$n] == "ok"' "$artifacts/s5-wake.json" > /dev/null || fail "Einschalten found nothing to send (s5-wake.json)"
grep -q "^${ip[server]} ${expected}\$" "$artifacts/s5-8-wol.txt" || fail "no magic packet for ${mac[second]} from r12-01 arrived (s5-8-wol.txt)"
start_vm second
wait_for_ssh second
# Last: the update check stages the published image (without this test's
# changes), which a restart would boot.
log "Update jetzt laden"
since=$(vm_ssh second date +%s)
s5_server_app "--power update ${pupil}" update app-geraete-update.png
jq -e --arg n "$pupil" '.answer.results[$n] == "ok"' "$artifacts/s5-update.json" > /dev/null || fail "Update jetzt laden did not reach r12-03 (s5-update.json)"
for _ in $(seq 20); do
    vm_root second "journalctl --since=@${since} --no-pager -o cat -u goldfish-classroomd.service -u 'goldfish-check-now@*'" > "$artifacts/s5-8-update.txt" 2>&1
    grep -q "Request from root\|update check finished" "$artifacts/s5-8-update.txt" && break
    sleep 3
done
# "Request from root": a check started for the request; "update check
# finished": the request joined the check the device runs after its start.
grep -q "update check requested by the school server" "$artifacts/s5-8-update.txt" && grep -q "Request from root\|update check finished" "$artifacts/s5-8-update.txt" ||
    fail "r12-03 did not start the update check (s5-8-update.txt)"

pass "power from Geräte: the row menu (app-geraete-menue.png); Update jetzt laden started the update check on r12-03; Neu starten showed the notice (pupil-neustart-hinweis.png) and restarted r12-03 after 60 seconds, not before 45; Ausschalten switched it off after ${off_after}+40 seconds; Einschalten sent the magic packet for ${mac[second]} from r12-01 (s5-8-wol.txt), and the VM came up (app-geraete-*.png)"

# --- 10. No ordering cycle in any boot ----------------------------------------------------

log "S5 check 10: no systemd ordering cycle in any boot"
for vm in server device second; do
    # Only systemd's own messages (system and user managers): the journal also
    # holds sudo's record of this very command line.
    vm_root "$vm" "journalctl --no-pager -o short-monotonic -t systemd | grep -i 'ordering cycle'" > "$artifacts/s5-10-cycles-$vm.txt" 2>&1 || true
    [ ! -s "$artifacts/s5-10-cycles-$vm.txt" ] || fail "systemd found an ordering cycle on ${vm} (s5-10-cycles-$vm.txt)"
    boots=$(vm_root "$vm" "journalctl --list-boots --no-pager -q | wc -l")
    log "${vm}: ${boots} boots, no ordering cycle"
done
pass "no systemd ordering cycle in any boot of r12-01, r12-02 and r12-03 (s5-10-cycles-*.txt)"
