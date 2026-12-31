# shellcheck shell=bash
# shellcheck disable=SC2154 # ip, work, artifacts, admin_password: set by server-test.sh
# VM test of the school server, stage S4 of docs/SPEC.md: accounts, groups,
# folders, files, passwords. Sourced by server-test.sh after the checks of
# stages S1 and S2; uses its VMs (r12-01 the server, r12-02 the device),
# variables and helpers. r13-01 (a second server since S1 check 8, the
# device's server since S2 check 12) is shut down first.
#
# Checks 9 to 23, "S4 check N" (PASS/FAIL lines; the first FAIL ends the test;
# artifacts start with s4-):
#   9.  Samba runs in the Samba project's container (pinned digest), port 445
#       (open only on the server: runtime rules, not on the device),
#       the account store and the Samba configuration are root only
#   10. CSV import: preview first (app and server), nothing changed before
#       "Übernehmen"; a second import with a changed last name keeps the
#       username; an account missing in the source can be locked
#   11. password list of the whole school as CSV (app): group column, one
#       line per account with its first password (one German noun)
#   12. a Schüler:in signs in through Meine Dateien with the first password,
#       must set a new one (Samba knows the account only after that) and gets
#       own, group and school folders; the first password does not work again
#   13. the same for a Lehrer:in
#   14. teacher mode on the device: the app lists the Schüler:innen and resets
#       a password; the server refuses the same teacher session for a
#       teacher's account, for deleting and every other call; the reset is
#       in the log; the pupil signs in with the new first password; a pupil
#       session is refused entirely
#   15. "Passwort ändern" in the menu next to the clock: new works, old not,
#       the account's other connections end
#   16. permission matrix over SMB (write per folder, no foreign own folder);
#       without signing in Samba shows no names (16b); only SMB 3.1.1,
#       encrypted (16c)
#   17. five wrong passwords block an account on that device for five
#       minutes; a reset lifts the block at once; a reset password expires
#       at midnight
#   18. Speicher names the account that wrote a large file
#   19. below the free-space limit all shares are read-only (also open
#       connections) and the app says so; above it writable again
#   20. a deleted account cannot sign in at once, its files are kept; the
#       admin may open a pupil's folder (logged), never a teacher's
#   21. no password in journals, logs or process lists; the session is root
#       only on the device
#   22. "Mit Ordnern abgleichen": folders removed by hand come back, copied
#       files get the folder's owner and mode, nothing is deleted
#   23. the role switched off: server and Samba stop, 445/tcp closed
#
# Needs on the runner: smbclient (with rpcclient), tesseract-ocr(-deu), python3-pil (text on
# screenshots and clicks, netdrives-tool.py) and the USB tablet and QMP socket
# start_vm gives each VM.

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
nd_bus="--session --dest io.github.wi_wissen.GoldfishOS.NetDrives --object-path /io/github/wi_wissen/GoldfishOS/NetDrives"
nd_iface=io.github.wi_wissen.GoldfishOS.NetDrives1
server_ip=${ip[server]}
secrets=()   # every random password of this test, checked against the logs in check 21
nouns=()     # every first password (a German noun), checked as a whole word in check 21

keep_secret() { echo "::add-mask::$1"; secrets+=("$1"); }
keep_noun() { echo "::add-mask::$1"; nouns+=("$1"); }
# What the school server, Samba, Meine Dateien, sudo and sshd logged on a VM,
# with the audit log and the process list (check 21).
our_logs() {
    vm_root "$1" "journalctl -b --no-pager -o cat -u 'goldfish-*'; journalctl -b --no-pager -o cat -t sudo -t sshd -t sshd-session; journalctl -b --no-pager -o cat _SYSTEMD_USER_UNIT=goldfish-netdrives.service; podman logs goldfish-samba 2>&1; cat /var/lib/goldfish-server/audit.log 2> /dev/null; ps axww -o args"
}
# admin JSON: a command of the app's root helper on the server; prints its answer.
admin() {
    vm_root server "printf '%s\n' $(printf '%q' "$1") | /usr/libexec/goldfish-server/goldfish-server-admin | tail -n 1"
}
account_id() { admin '{"command": "accounts"}' | jq -r --arg u "$1" '.accounts[] | select(.username == $u) | .id'; }
share_of() { vm_root server "jq -r --arg n '$1' '.groups[] | select(.name == \$n) | .share' /var/lib/goldfish-server/accounts.json"; }
samba_users() { vm_root server "podman exec goldfish-samba pdbedit -L" 2> /dev/null | cut -d: -f1; }
# helper LINES: requests to the device's sign-in helper, as Meine Dateien sends
# them (server-session-probe.py); passwords only on stdin.
helper() {
    { printf '%s\n' "$admin_password"; printf '%s\n' "$1"; } |
        vm_ssh device "sudo -S -p '' python3 /root/server-session-probe.py helper"
}
# api PATH JSON: a request straight to the server with the device's token and
# the session the helper keeps.
api() {
    { printf '%s\n' "$admin_password"; printf '%s\n' "$2"; } |
        vm_ssh device "sudo -S -p '' python3 /root/server-session-probe.py api $1"
}
# smb USER PASSWORD SHARE COMMANDS: smbclient from the runner.
smb() {
    printf 'username = %s\npassword = %s\n' "$1" "$2" > "$work/smb-auth"
    chmod 600 "$work/smb-auth"
    timeout 60 smbclient "//${server_ip}/$3" -A "$work/smb-auth" -m SMB3 -c "$4" 2>&1
    rm -f "$work/smb-auth"
}
smb_reads() { ! smb "$1" "$2" "$3" "ls" | grep -q 'NT_STATUS_'; }
smb_writes() {
    local out
    out=$(smb "$1" "$2" "$3" "put /etc/hostname s4-probe-$1.txt; rm s4-probe-$1.txt")
    ! grep -q 'NT_STATUS_' <<< "$out"
}
press() {
    local key
    for key in "$@"; do
        echo "sendkey ${key}" | sudo socat - "UNIX-CONNECT:${work}/monitor-device.sock" > /dev/null
        sleep 0.3
    done
}
# Types text on the device's keyboard (German layout: y and z are swapped).
type_text() {
    local i c keys=()
    for ((i = 0; i < ${#1}; i++)); do
        c=${1:i:1}
        case "$c" in
            y) keys+=(z) ;;
            z) keys+=(y) ;;
            [a-z0-9]) keys+=("$c") ;;
            [A-Z])
                c=${c,,}
                case "$c" in y) c=z ;; z) c=y ;; esac
                keys+=("shift-$c")
                ;;
            .) keys+=(dot) ;;
            -) keys+=(slash) ;;
            *) fail "type_text cannot type '${c}'" ;;
        esac
    done
    press "${keys[@]}"
}
as_guest() {
    vm_root device "runuser -u guest -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus bash -c $(printf '%q' "$1")"
}
close_overview() {
    as_guest "gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.freedesktop.DBus.Properties.Set org.gnome.Shell OverviewActive '<false>'" > /dev/null 2>&1 || true
    sleep 1
}
shot() { # FILE: a screenshot of the device, on the desktop
    press shift
    close_overview
    screenshot device "$1"
    case "$1" in meine-dateien-* | app-*) site_shot device "${1%.png}" ;; esac
}
find_text() { python3 "$here/netdrives-tool.py" text "$artifacts/$1" "$2" "${@:3}"; }
click() {
    sudo python3 "$here/netdrives-tool.py" click "$work/qmp-device.sock" "$1" "$2" || fail "the click at $1 $2 through QMP failed"
    sleep 1
}
click_text() { # WORD SCREENSHOT [box]: clicks a word on a fresh screenshot
    local xy
    shot "$2"
    xy=$(find_text "$2" "$1" "${@:3}") || return 1
    # shellcheck disable=SC2086 # x and y
    click $xy
}
nd_journal() { vm_root device "journalctl --no-pager -o cat --since=@$1 _SYSTEMD_USER_UNIT=goldfish-netdrives.service" || true; }
nd_mounts() { as_guest "gio mount -l 2> /dev/null | grep -F -- '-> smb://'" || true; }
# The app Schulserver on the server's screen: a page, its report and a screenshot.
server_app() { # PAGE SCREENSHOT [OPTIONS]
    vm_root server "rm -f /root/s4-report.json"
    gui server goldfish-test-s4 "/usr/libexec/goldfish-server/goldfish-server-app --page $1 --report /root/s4-report.json ${3:-}"
    for _ in $(seq 30); do vm_root server "test -s /root/s4-report.json" && break; sleep 2; done
    # The server's screen may have gone dark meanwhile.
    echo "sendkey shift" | sudo socat - "UNIX-CONNECT:${work}/monitor-server.sock" > /dev/null
    sleep 3
    screenshot server "$2"
    site_shot server "${2%.png}"
    vm_root server "cat /root/s4-report.json" > "$artifacts/s4-$1.json" 2> /dev/null || fail "the app wrote no report of the page $1 ($2)"
}
server_app_stop() { gui_stop server goldfish-test-s4; }

# Signs in through Meine Dateien with a first password and sets a new one.
gui_first_sign_in() { # USERNAME FIRST NEW TAG
    local user=$1 first=$2 new=$3 tag=$4 since journal
    as_guest "gdbus call ${nd_bus} --method ${nd_iface}.ShowSignIn" > /dev/null 2>&1 ||
        vm_root device "systemctl --user --machine=guest@.host start goldfish-netdrives.service"
    sleep 6
    # For the website: the window before anything is typed.
    [ "$tag" != schueler ] || site_shot device meine-dateien-anmelden
    click_text Benutzername "s4-${tag}-window.png" 0 0 1920 1040 ||
        echo "the label 'Benutzername' was not read on s4-${tag}-window.png; typing into the field with the focus"
    since=$(vm_ssh device date +%s)
    type_text "$user"
    press ret
    type_text "$first"
    press ret
    sleep 8
    shot "meine-dateien-neues-passwort-${tag}.png"
    [ "$(helper '{"command": "state"}' | jq -r .result)" = change ] ||
        fail "after the first password the device is not asked for a new one (meine-dateien-neues-passwort-${tag}.png)"
    find_text "meine-dateien-neues-passwort-${tag}.png" Wiederholen > /dev/null ||
        fail "Meine Dateien does not ask for the new password twice (meine-dateien-neues-passwort-${tag}.png)"
    samba_users | grep -qx "$user" && fail "Samba knows ${user} before the first password was changed"
    type_text "$new"
    press ret
    type_text "$new"
    press ret
    for _ in $(seq 30); do
        journal=$(nd_journal "$since")
        grep -q "signed in to Schulserver" <<< "$journal" && break
        sleep 2
    done
    echo "$journal" > "$artifacts/s4-${tag}-journal.txt"
    sleep 3
    shot "meine-dateien-angemeldet-${tag}.png"
    grep -Eq "signed in to Schulserver: ([0-9]+) of \1 drive" <<< "$journal" ||
        fail "${user} did not get all drives after the new password (s4-${tag}-journal.txt, meine-dateien-angemeldet-${tag}.png)"
    samba_users | grep -qx "$user" || fail "Samba does not know ${user} after the new password"
}

# --- 9. Samba in its container -----------------------------------------------------------

log "S4 check 9: Samba in the Samba project's container"
# S2 set the device's login to the login screen; the checks below need
# guest's session on it.
if ! vm_ssh device "loginctl list-sessions --no-legend | awk '\$3 == \"guest\"' | grep -q ."; then
    log "the device has no session of guest: login back to the default, restart"
    printf '%s\n%s\n' "$admin_password" '{"device": {"version": 1, "room": "r12", "number": "02"}}' |
        vm_ssh device "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -" > "$artifacts/s4-9-login.txt" 2>&1 ||
        fail "the device's login could not be set back (s4-9-login.txt)"
    vm_root device "systemctl reboot" > /dev/null 2>&1 || true
    sleep 30
    wait_for_ssh device
fi
wait_for_desktop device
sudo kill "$(sudo cat "$work/qemu-second.pid")" 2> /dev/null || true
unpair_device
vm_root device "/usr/libexec/goldfish-server/goldfish-server-client report" > "$artifacts/s4-9-pair.txt" 2>&1 || true
jq -e '.name == "r12-01"' <<< "$(pairing)" > /dev/null || fail "the device did not pair with r12-01 again (s4-9-pair.txt)"
vm_root device "base64 -d > /root/server-session-probe.py <<< $(base64 -w0 "$here/server-session-probe.py")"
# The first start pulls the image.
for _ in $(seq 120); do
    vm_ssh server "systemctl is-active goldfish-samba.service" > /dev/null 2>&1 && vm_ssh server "ss -ltn | grep -q ':445 '" && break
    sleep 10
done
vm_root server "systemctl status --no-pager goldfish-samba.service; podman ps -a; podman image ls --digests; ls -la /var/lib/goldfish-server /var/lib/goldfish-server/samba /var/srv/goldfish; journalctl --no-pager -u goldfish-samba.service | tail -n 40" > "$artifacts/s4-9-samba.txt" 2>&1 || true
vm_ssh server "systemctl is-active goldfish-samba.service" > /dev/null || fail "goldfish-samba.service does not run (s4-9-samba.txt)"
vm_ssh server "ss -ltn | grep -q ':445 '" || fail "nothing listens on 445 on the server (s4-9-samba.txt)"
pinned=$(vm_ssh server "sed -n 's/^samba=//p' /usr/share/goldfish-server/containers.lock")
[[ "$pinned" == *@sha256:* ]] || fail "the image names no Samba version (containers.lock)"
[ "$(vm_root server "podman inspect --format '{{.ImageDigest}}' goldfish-samba")" = "${pinned##*@}" ] ||
    fail "the container does not run the pinned image ${pinned} (s4-9-samba.txt)"
[ "$(vm_root server "stat -c '%U %a' /var/lib/goldfish-server/accounts.json /var/lib/goldfish-server/samba/config.json | sort -u")" = "root 600" ] ||
    fail "the account store or the Samba configuration is not root's with mode 0600 (s4-9-samba.txt)"
vm_root server "runuser -u guest -- cat /var/lib/goldfish-server/accounts.json" > /dev/null 2>&1 && fail "guest can read the account store"
rules445() { vm_root "$1" "firewall-cmd --zone=goldfish --list-rich-rules | grep -c 'port=\"445\"' || true"; }
[ "$(rules445 server)" = 5 ] || fail "the server does not open 445/tcp for the five private networks ($(rules445 server) rules)"
[ "$(rules445 device)" = 0 ] || fail "the device (no server role) opens 445/tcp"
vm_root device "grep -q 'port=\"445\"' /usr/lib/firewalld/zones/goldfish.xml /etc/firewalld/zones/goldfish.xml" && fail "445 is in the zone goldfish of the image"
pass "Samba runs in the Samba project's container (${pinned##*@}), port 445 open on the server only (5 runtime rules, none on the device, not in the image's zone); accounts.json and the Samba configuration root 0600, not readable by guest"

# --- 10. CSV import -------------------------------------------------------------------------

# What the programs of check 21 had logged before the first account (and so
# the first password) existed: a first password is a common noun, and a line
# that was there already ("Server listening on ..." of sshd) is no leak.
for vm in server device; do
    our_logs "$vm" > "$work/s4-before-$vm.txt" 2>&1 || true
done

log "S4 check 10: CSV import with preview"
csv1='id;vorname;nachname;rolle;klasse;gruppen
s1;Ali;Beispiel;Schüler:in;7a;Chor
s2;Bea;Muster;Schüler:in;7a;
s3;Cem;Probe;Schüler:in;7b;
t1;Dora;Lehrbeispiel;Lehrer:in;7a;Chor
t2;Emil;Testlehrer;Lehrer:in;7b;'
vm_root server "base64 -d > /root/s4-import.csv <<< $(base64 -w0 <<< "$csv1")"
preview=$(admin "$(jq -nc --arg csv "$csv1" '{command: "import_preview", csv: $csv}')")
echo "$preview" | jq . > "$artifacts/s4-10-preview.json"
jq -e '(.preview.new | length) == 5 and (.preview.changed | length) == 0' <<< "$preview" > /dev/null ||
    fail "the preview of the import does not show 5 new accounts (s4-10-preview.json)"
server_app konten app-konten-import.png "--import /root/s4-import.csv"
server_app_stop
[ "$(admin '{"command": "accounts"}' | jq '.accounts | length')" = 0 ] || fail "the preview changed accounts before Übernehmen"
admin "$(jq -nc --arg csv "$csv1" '{command: "import_apply", csv: $csv}')" > "$artifacts/s4-10-apply.json"
accounts=$(admin '{"command": "accounts"}')
for u in ali.beispiel bea.muster cem.probe dora.lehrbeispiel emil.testlehrer; do
    jq -e --arg u "$u" '.accounts[] | select(.username == $u and .password == "first")' <<< "$accounts" > /dev/null ||
        fail "the import did not create ${u} with a first password (s4-10-apply.json)"
done
csv2=${csv1/Ali;Beispiel/Ali;Beispielmann}
preview=$(admin "$(jq -nc --arg csv "$csv2" '{command: "import_preview", csv: $csv}')")
echo "$preview" | jq . > "$artifacts/s4-10-preview-2.json"
jq -e '(.preview.changed | length) == 1 and .preview.changed[0].username == "ali.beispiel" and (.preview.new | length) == 0' <<< "$preview" > /dev/null ||
    fail "the second import does not show the changed last name as a change of ali.beispiel (s4-10-preview-2.json)"
admin "$(jq -nc --arg csv "$csv2" '{command: "import_apply", csv: $csv}')" > /dev/null
jq -e '.accounts[] | select(.username == "ali.beispiel" and .last_name == "Beispielmann")' <<< "$(admin '{"command": "accounts"}')" > /dev/null ||
    fail "after the second import ali.beispiel is gone or has the old last name"
chor=$(admin '{"command": "accounts"}' | jq -r '.groups[] | select(.name == "Chor") | .id')
admin "$(jq -nc --arg id "$chor" '{command: "update_group", id: $id, write: "teachers"}')" > /dev/null
admin '{"command": "set_school_write", "write": "teachers"}' > /dev/null
# Accounts no longer in the source: kept by default, or locked.
csv3=$(grep -v '^t2;' <<< "$csv2")
vm_root server "base64 -d > /root/s4-import-3.csv <<< $(base64 -w0 <<< "$csv3")"
server_app konten app-konten-import-fehlend.png "--import /root/s4-import-3.csv"
server_app_stop
admin "$(jq -nc --arg csv "$csv3" '{command: "import_apply", csv: $csv, missing: "lock"}')" > "$artifacts/s4-10-lock.json"
jq -e '.result.locked == ["emil.testlehrer"]' "$artifacts/s4-10-lock.json" > /dev/null || fail "the import did not lock emil.testlehrer (s4-10-lock.json)"
emil_first=$(admin '{"command": "password_list"}' | jq -r '.rows[] | select(.username == "emil.testlehrer") | .password')
echo "::add-mask::${emil_first}"
[ "$(helper "$(jq -nc --arg p "$emil_first" '{command: "signin", username: "emil.testlehrer", password: $p}')" | jq -r .result)" = wrong ] ||
    fail "the locked account emil.testlehrer can sign in"
vm_root server "test -d /var/srv/goldfish/eigene/emil.testlehrer" || fail "the folder of the locked account is gone"
server_app konten app-konten-gesperrt.png
server_app_stop
admin "$(jq -nc --arg csv "$csv2" '{command: "import_apply", csv: $csv}')" > /dev/null
jq -e '.accounts[] | select(.username == "emil.testlehrer" and .locked == false)' <<< "$(admin '{"command": "accounts"}')" > /dev/null ||
    fail "emil.testlehrer is still locked after he is back in the source"
pass "CSV import: the server and the app (app-konten-import.png) show 5 new accounts before anything changes; a second import with a changed last name keeps the username ali.beispiel; an account missing in a third import is offered behalten/sperren/löschen (app-konten-import-fehlend.png), locked it cannot sign in and keeps its folder (app-konten-gesperrt.png), back in the source it is unlocked (s4-10-*.json)"

# --- 11. Password list ----------------------------------------------------------------------

log "S4 check 11: the password list of the whole school as CSV"
list=$(admin '{"command": "password_list"}')
declare -A first
for u in ali.beispiel bea.muster cem.probe dora.lehrbeispiel emil.testlehrer; do
    first[$u]=$(jq -r --arg u "$u" '.rows[] | select(.username == $u) | .password' <<< "$list")
    keep_noun "${first[$u]}"
    [[ "${first[$u]}" =~ ^[A-Z][a-z]{3,7}$ ]] || fail "the first password of ${u} is not one German noun"
done
vm_root server "rm -f /root/s4-passwords.csv"
server_app konten app-passwortliste.png "--export-passwords /root/s4-passwords.csv"
server_app_stop
vm_root server "cat /root/s4-passwords.csv" > "$work/s4-passwords.csv" 2> /dev/null || fail "the app wrote no password list"
vm_root server "rm -f /root/s4-passwords.csv"
python3 - "$work/s4-passwords.csv" "$list" << 'EOF' || fail "the password list CSV is not one line per account with group and first password"
import csv, json, sys
text = open(sys.argv[1], encoding="utf-8-sig").read()
rows = list(csv.DictReader(text.splitlines(), delimiter=";"))
expected = {r["username"]: r for r in json.loads(sys.argv[2])["rows"]}
assert list(rows[0].keys()) == ["Gruppe", "Name", "Benutzername", "Erstpasswort"], rows[0].keys()
assert len(rows) == len(expected) == 5, (len(rows), len(expected))
for row in rows:
    want = expected[row["Benutzername"]]
    assert row["Erstpasswort"] == want["password"] and row["Gruppe"] == want["group"] and row["Gruppe"], row["Benutzername"]
print("password list:", len(rows), "lines, groups", sorted({r["Gruppe"] for r in rows}))
EOF
rm -f "$work/s4-passwords.csv"
server_app konten app-konten.png
server_app_stop
server_app gruppen app-gruppen.png
server_app_stop
server_app ordner app-ordner.png
server_app_stop
pass "password list of the whole school (app, CSV): columns Gruppe, Name, Benutzername, Erstpasswort, one line per account with its first password, one German noun each (app-passwortliste.png, app-konten.png, app-gruppen.png, app-ordner.png)"

# --- 12./13. First sign-in through Meine Dateien -----------------------------------------

log "S4 check 12: a Schüler:in signs in through Meine Dateien"
own_ali="Ali$(openssl rand -hex 4)x"
own_dora="Dora$(openssl rand -hex 4)x"
keep_secret "$own_ali"
keep_secret "$own_dora"
samba_users | grep -Eqx 'ali.beispiel|bea.muster' && fail "Samba knows accounts that still have their first password"
gui_first_sign_in ali.beispiel "${first[ali.beispiel]}" "$own_ali" schueler
mounts=$(nd_mounts)
echo "$mounts" > "$artifacts/s4-12-mounts.txt"
for share in ali.beispiel "$(share_of 7a)" "$(share_of Chor)" schule; do
    grep -q "/${share}\$\|/${share} \|/${share}/" <<< "$mounts" || fail "the drive ${share} is not mounted for ali.beispiel (s4-12-mounts.txt)"
done
[ "$(helper "$(jq -nc --arg p "${first[ali.beispiel]}" '{command: "signin", username: "ali.beispiel", password: $p}')" | jq -r .result)" = wrong ] ||
    fail "the first password of ali.beispiel works a second time"
pass "Schüler:in ali.beispiel: first password in Meine Dateien, asked for a new one (Samba did not know the account before), then own, group (7a, Chor) and school folders mounted; the first password does not work again (meine-dateien-neues-passwort-schueler.png, meine-dateien-angemeldet-schueler.png)"
as_guest "gdbus call ${nd_bus} --method ${nd_iface}.SignOut" > /dev/null 2>&1 || true
sleep 5

log "S4 check 13: a Lehrer:in signs in through Meine Dateien"
gui_first_sign_in dora.lehrbeispiel "${first[dora.lehrbeispiel]}" "$own_dora" lehrer
mounts=$(nd_mounts)
echo "$mounts" > "$artifacts/s4-13-mounts.txt"
for share in dora.lehrbeispiel "$(share_of Chor)" schule; do
    grep -q "/${share}" <<< "$mounts" || fail "the drive ${share} is not mounted for dora.lehrbeispiel (s4-13-mounts.txt)"
done
pass "Lehrer:in dora.lehrbeispiel: first password in Meine Dateien, new password, then own, group and school folders mounted (meine-dateien-neues-passwort-lehrer.png, meine-dateien-angemeldet-lehrer.png)"

# --- 14. Teacher mode -----------------------------------------------------------------------

log "S4 check 14: teacher mode on the device"
vm_root device "test -f /home/guest/.local/share/applications/io.github.wi_wissen.GoldfishOS.Server.Teacher.desktop" ||
    fail "the signed-in Lehrer:in has no menu entry of Schulserver (teacher mode)"
vm_root device "rm -f /run/user/1000/s4-teacher.json"
vm_root device "systemd-run --quiet --user --machine=guest@.host --collect --unit=goldfish-test-teacher /usr/libexec/goldfish-server/goldfish-server-app --teacher --reset ali.beispiel --report /run/user/1000/s4-teacher.json"
for _ in $(seq 30); do vm_root device "test -s /run/user/1000/s4-teacher.json" && break; sleep 2; done
sleep 3
shot app-lehrermodus.png
teacher=$(vm_root device "cat /run/user/1000/s4-teacher.json; rm -f /run/user/1000/s4-teacher.json" 2> /dev/null || true)
vm_root device "systemctl --user --machine=guest@.host stop goldfish-test-teacher" > /dev/null 2>&1 || true
reset_pw=$(jq -r '.reset.password // empty' <<< "$teacher")
[ -n "$reset_pw" ] && keep_noun "$reset_pw"
jq 'del(.reset.password)' <<< "$teacher" > "$artifacts/s4-14-teacher.json" 2> /dev/null || true
jq -e '.result == "ok" and ([.pupils[].username] | sort) == ["ali.beispiel", "bea.muster", "cem.probe"] and .reset.username == "ali.beispiel" and .scope == "own" and (.shown | sort) == ["ali.beispiel", "bea.muster"]' <<< "$teacher" > /dev/null ||
    fail "teacher mode did not list exactly the Schüler:innen (own groups 7a and Chor shown first) and reset ali.beispiel (s4-14-teacher.json, app-lehrermodus.png)"
[[ "$reset_pw" =~ ^[A-Z][a-z]{3,7}$ ]] || fail "the reset password is not one German noun"
vm_root server "cat /var/lib/goldfish-server/audit.log" > "$artifacts/s4-14-audit.log"
grep -q "password reset by dora.lehrbeispiel (Lehrer:in, device r12-02) for ali.beispiel" "$artifacts/s4-14-audit.log" ||
    fail "the reset by the Lehrer:in is not in the log (s4-14-audit.log)"
[ "$(vm_root device "stat -c '%U %a' /run/goldfish/server-session.json")" = "root 600" ] || fail "the device keeps the session not root only"
vm_root device "runuser -u guest -- cat /run/goldfish/server-session.json" > /dev/null 2>&1 && fail "guest can read the session at the server"
emil=$(account_id emil.testlehrer)
refused=()
for call in "/v1/teacher/reset {\"account\": \"${emil}\"}" "/v1/teacher/delete {\"account\": \"$(account_id bea.muster)\"}" \
    '/v1/admin/accounts {}' "/v1/admin/delete_account {\"id\": \"$(account_id bea.muster)\"}" \
    '/v1/admin/password_list {}' '/v1/teacher/password_list {}' '/v1/admin/import_apply {"csv": "x"}'; do
    answer=$(api "${call%% *}" "${call#* }")
    echo "${call%% *}: ${answer}" >> "$artifacts/s4-14-teacher-refused.txt"
    [ "$(jq -r .status <<< "$answer")" = 403 ] || fail "the server did not refuse ${call%% *} to the teacher session (s4-14-teacher-refused.txt)"
    refused+=("${call%% *}")
done
[ "$(jq -r .status <<< "$(api /v1/teacher/pupils '{}')")" = 200 ] || fail "the teacher session cannot list the Schüler:innen"
jq -e '.accounts[] | select(.username == "bea.muster")' <<< "$(admin '{"command": "accounts"}')" > /dev/null || fail "bea.muster is gone"
pass "teacher mode: the app lists the three Schüler:innen, by default only those of the teacher's groups (ali.beispiel, bea.muster), and resets ali.beispiel (app-lehrermodus.png), logged with teacher and device; the same session is refused (403) for ${refused[*]}"

# --- 15. Passwort ändern next to the clock -----------------------------------------------

log "S4 check 15: Passwort ändern in the menu next to the clock"
new_dora="Dora$(openssl rand -hex 4)z"
keep_secret "$new_dora"
# The same account signed in elsewhere (here: the runner) with the old password.
printf 'username=dora.lehrbeispiel\npassword=%s\n' "$own_dora" > "$work/smb-elsewhere"
chmod 600 "$work/smb-elsewhere"
{ echo ls; sleep 180; } | timeout 200 smbclient "//${server_ip}/schule" -A "$work/smb-elsewhere" -m SMB3 > "$artifacts/s4-15-elsewhere.txt" 2>&1 &
elsewhere=$!
dora_connections() { # the addresses dora.lehrbeispiel is connected from
    vm_root server "podman exec goldfish-samba smbstatus --processes --json" |
        jq -r '.sessions[] | select(.username == "dora.lehrbeispiel") | .remote_machine' | sort -u
}
for _ in $(seq 10); do [ "$(dora_connections | wc -l)" -ge 2 ] && break; sleep 1; done
dora_connections > "$artifacts/s4-15-connections.txt"
[ "$(wc -l < "$artifacts/s4-15-connections.txt")" -ge 2 ] || fail "dora.lehrbeispiel is not connected from two places (s4-15-connections.txt)"
since=$(vm_ssh device date +%s)
shot s4-indicator.png
if xy=$(python3 "$here/netdrives-tool.py" dot "$artifacts/s4-indicator.png" green); then
    # shellcheck disable=SC2086 # x and y
    click $xy
    sleep 2
    shot meine-dateien-menu.png
    click_text Passwort meine-dateien-menu-2.png 0 0 1920 1040 || fail "the menu next to the clock has no 'Passwort ändern' (meine-dateien-menu.png)"
else
    echo "no green dot read on s4-indicator.png; opening the window through D-Bus"
    as_guest "gdbus call ${nd_bus} --method ${nd_iface}.ChangePassword" > /dev/null
fi
sleep 4
shot meine-dateien-passwort-aendern.png
# The field labels are small for the text recognition: any of the words.
{ find_text meine-dateien-passwort-aendern.png Altes || find_text meine-dateien-passwort-aendern.png Neues ||
    find_text meine-dateien-passwort-aendern.png wiederholen; } > /dev/null || fail "the window 'Passwort ändern' did not open (meine-dateien-passwort-aendern.png)"
click_text Altes s4-change-2.png 0 0 1920 1040 || true
type_text "$own_dora"
press ret
type_text "$new_dora"
press ret
type_text "$new_dora"
press ret
for _ in $(seq 20); do nd_journal "$since" | grep -q "password changed at Schulserver" && break; sleep 2; done
nd_journal "$since" > "$artifacts/s4-15-journal.txt"
grep -q "password changed at Schulserver" "$artifacts/s4-15-journal.txt" || fail "the password was not changed (s4-15-journal.txt)"
smb_reads dora.lehrbeispiel "$new_dora" dora.lehrbeispiel || fail "the new password of dora.lehrbeispiel does not work over SMB"
smb dora.lehrbeispiel "$own_dora" dora.lehrbeispiel ls | grep -q NT_STATUS_LOGON_FAILURE || fail "the old password of dora.lehrbeispiel still works over SMB"
dora_connections > "$artifacts/s4-15-connections-after.txt"
[ "$(cat "$artifacts/s4-15-connections-after.txt")" = "${ip[device]}" ] ||
    fail "after the password change dora.lehrbeispiel is not connected from the device alone (s4-15-connections-after.txt)"
kill "$elsewhere" 2> /dev/null || true
rm -f "$work/smb-elsewhere"
own_dora=$new_dora
pass "Passwort ändern in the menu next to the clock (meine-dateien-menu.png, meine-dateien-passwort-aendern.png): the new password works over SMB, the old one not, and only the device it was changed on stays connected"

log "S4 check 15b: the pupil signs in with the new first password; a pupil session is refused"
own_ali2="Neu$(openssl rand -hex 4)y"
keep_secret "$own_ali2"
answers=$(helper "$(jq -nc --arg p "$reset_pw" '{command: "signin", username: "ali.beispiel", password: $p}')
$(jq -nc --arg p "$own_ali2" '{command: "set_password", new_password: $p}')")
[ "$(sed -n 1p <<< "$answers" | jq -r .result)" = change ] || fail "ali.beispiel cannot sign in with the reset password ($(sed -n 1p <<< "$answers" | jq -c 'del(.password)'))"
[ "$(sed -n 2p <<< "$answers" | jq -r .result)" = ok ] || fail "ali.beispiel cannot set a new password after the reset"
for call in /v1/teacher/pupils "/v1/teacher/reset" /v1/admin/accounts; do
    answer=$(api "$call" "{\"account\": \"$(account_id bea.muster)\"}")
    echo "${call}: ${answer}" >> "$artifacts/s4-14-pupil-refused.txt"
    [ "$(jq -r .status <<< "$answer")" = 403 ] || fail "the server did not refuse ${call} to a pupil session (s4-14-pupil-refused.txt)"
done
[ "$(helper "$(jq -nc --arg p "$reset_pw" '{command: "signin", username: "ali.beispiel", password: $p}')" | jq -r .result)" = wrong ] ||
    fail "the reset password works a second time"
pass "ali.beispiel signed in with the new first password and set an own one; the reset password does not work again; a pupil session is refused (403) for the teacher and admin calls (s4-14-pupil-refused.txt)"

# --- 16. Permission matrix ------------------------------------------------------------------

log "S4 check 16: permission matrix over SMB"
s7a=$(share_of 7a) s7b=$(share_of 7b) schor=$(share_of Chor)
matrix=""
check_cell() { # USER PASSWORD SHARE EXPECTED(rw|r|-)
    local got=-
    if smb_reads "$1" "$2" "$3"; then got=r; smb_writes "$1" "$2" "$3" && got=rw; fi
    matrix+="$1 $3 ${got} (expected $4)"$'\n'
    [ "$got" = "$4" ] || { echo "$matrix" > "$artifacts/s4-16-matrix.txt"; fail "$1 on $3: ${got}, expected $4 (s4-16-matrix.txt)"; }
}
check_cell ali.beispiel "$own_ali2" ali.beispiel rw
check_cell ali.beispiel "$own_ali2" dora.lehrbeispiel -
check_cell ali.beispiel "$own_ali2" "$s7a" rw
check_cell ali.beispiel "$own_ali2" "$s7b" -
check_cell ali.beispiel "$own_ali2" "$schor" r
check_cell ali.beispiel "$own_ali2" schule r
check_cell dora.lehrbeispiel "$own_dora" dora.lehrbeispiel rw
check_cell dora.lehrbeispiel "$own_dora" ali.beispiel -
check_cell dora.lehrbeispiel "$own_dora" "$schor" rw
check_cell dora.lehrbeispiel "$own_dora" "$s7a" rw
check_cell dora.lehrbeispiel "$own_dora" "$s7b" -
check_cell dora.lehrbeispiel "$own_dora" schule rw
echo "$matrix" > "$artifacts/s4-16-matrix.txt"
pass "permission matrix over SMB (s4-16-matrix.txt): own folder rw, foreign own folder none, class 7a rw for its members, 7b none, Chor (Lehrer:innen write) r for the Schüler:in and rw for the Lehrer:in, Schule r and rw"

log "S4 check 16b: no names over SMB without signing in"
{
    for command in enumdomusers querydispinfo enumdomgroups netshareenumall "lookupnames ali.beispiel" "lookupsids S-1-22-1-200000"; do
        echo "\$ ${command%% *}"
        timeout 60 rpcclient -U % -c "$command" "$server_ip" || true
    done
    echo "\$ list"
    timeout 60 smbclient -N -L "//${server_ip}" || true
} > "$artifacts/s4-16b-anonymous.txt" 2>&1
grep -q 'NT_STATUS_' "$artifacts/s4-16b-anonymous.txt" || fail "rpcclient got no answer of Samba (s4-16b-anonymous.txt)"
grep -i 'beispiel\|muster\|probe\|gf-\|Unix User\|netname:\|Sharename' "$artifacts/s4-16b-anonymous.txt" &&
    fail "Samba shows names without signing in (s4-16b-anonymous.txt)"
pass "without signing in, Samba's container shows no name of an account, group or share (s4-16b-anonymous.txt)"

log "S4 check 16c: only SMB 3.1.1, encrypted"
printf 'username = %s\npassword = %s\n' ali.beispiel "$own_ali2" > "$work/smb-auth"
chmod 600 "$work/smb-auth"
for dialect in SMB2_10 SMB3_02; do
    timeout 60 smbclient "//${server_ip}/schule" -A "$work/smb-auth" -m "$dialect" -c ls > "$artifacts/s4-16c-${dialect}.txt" 2>&1 &&
        fail "Samba speaks ${dialect} (s4-16c-${dialect}.txt)"
    grep -q NT_STATUS_ "$artifacts/s4-16c-${dialect}.txt" || fail "no answer of Samba to ${dialect} (s4-16c-${dialect}.txt)"
done
# Kept open while the container says what it serves.
{ echo ls; sleep 15; } | timeout 60 smbclient "//${server_ip}/schule" -A "$work/smb-auth" > "$artifacts/s4-16c-open.txt" 2>&1 &
open_client=$!
sleep 5
vm_root server "podman exec goldfish-samba smbstatus --json" > "$artifacts/s4-16c-smbstatus.json" 2> /dev/null || true
wait "$open_client" || true
rm -f "$work/smb-auth"
jq -e '[.sessions[] | select(.username == "ali.beispiel")] | length > 0 and all(.[]; .session_dialect == "SMB3_11" and .encryption.degree == "full")' \
    "$artifacts/s4-16c-smbstatus.json" > /dev/null || fail "a connection is not SMB 3.1.1 with full encryption (s4-16c-smbstatus.json)"
pass "Samba refuses SMB 2.1 and 3.0.2; open connections are SMB 3.1.1, fully encrypted (s4-16c-*); the checks of Meine Dateien above and below use the same Samba"

# --- 17. Lock and expiry --------------------------------------------------------------------

log "S4 check 17: five wrong passwords"
requests=""
for _ in 1 2 3 4 5; do requests+='{"command": "signin", "username": "cem.probe", "password": "Falsch2026"}'$'\n'; done
requests+=$(jq -nc --arg p "${first[cem.probe]}" '{command: "signin", username: "cem.probe", password: $p}')
answers=$(helper "$requests")
echo "$answers" > "$artifacts/s4-17-lock.txt"
locked_at=$SECONDS
# The fifth wrong password already answers "locked" (the block starts with it).
[ "$(jq -r .result <<< "$answers" | tr '\n' ' ')" = "wrong wrong wrong wrong locked locked " ] ||
    fail "five wrong passwords did not block cem.probe (s4-17-lock.txt)"
# A reset lifts the block at once: bea.muster, blocked on this device, signs in with the reset password.
requests=""
for _ in 1 2 3 4 5; do requests+='{"command": "signin", "username": "bea.muster", "password": "Falsch2026"}'$'\n'; done
[ "$(helper "$requests" | jq -r .result | tr '\n' ' ')" = "wrong wrong wrong wrong locked " ] ||
    fail "five wrong passwords did not block bea.muster"
bea=$(account_id bea.muster)
reset=$(admin "$(jq -nc --arg id "$bea" '{command: "reset_password", id: $id}')")
keep_noun "$(jq -r .password <<< "$reset")"
[ "$(helper "$(jq -nc --arg p "$(jq -r .password <<< "$reset")" '{command: "signin", username: "bea.muster", password: $p}')" | jq -r .result)" = change ] ||
    fail "bea.muster, blocked on the device, cannot sign in at once with the reset password"
expires=$(jq -r .expires <<< "$reset")
midnight=$(vm_ssh server "date -d 'tomorrow 00:00' +%s")
[ "$(date -d "$expires" +%s)" = "$midnight" ] || fail "the reset password expires ${expires}, not at the server's next midnight"
pass "five wrong passwords block cem.probe (the right first password then answers 'locked'); bea.muster, blocked on the device, signs in there at once with the password the admin reset; a reset password expires at the server's midnight (${expires})"

# --- 18. Speicher names who wrote a large file ------------------------------------------

log "S4 check 18: a large file in Speicher"
head -c 300M /dev/zero > "$work/gross.bin"
smb ali.beispiel "$own_ali2" "$s7a" "put $work/gross.bin Film.mp4" > "$artifacts/s4-18-put.txt"
rm -f "$work/gross.bin"
admin '{"command": "usage", "rescan": true}' > "$artifacts/s4-18-usage.json"
server_app speicher app-speicher.png
server_app_stop
jq -e '.rows[] | select(.kind == "group" and .name == "7a" and (.subtitle | test("Film.mp4.*ali.beispiel")))' "$artifacts/s4-speicher.json" > /dev/null ||
    fail "Speicher does not name ali.beispiel for the large file in 7a (s4-speicher.json, app-speicher.png)"
jq -e '[.rows[] | [-.bytes, (.name | ascii_downcase)]] as $k | $k == ($k | sort) and .rows[0].name == "7a"' "$artifacts/s4-speicher.json" > /dev/null ||
    fail "Speicher is not sorted by used space, largest first, ties by name (s4-speicher.json)"
pass "Speicher, sorted by used space (largest first, ties by name), names the large file in 7a and ali.beispiel, who wrote it (app-speicher.png): $(jq -r '.rows[] | select(.name == "7a") | .subtitle' "$artifacts/s4-speicher.json")"

# --- 19. Below the free-space limit -----------------------------------------------------

log "S4 check 19: below the free-space limit"
free=$(vm_ssh server "df -B1 --output=avail /var/srv/goldfish | tail -n 1")
vm_root server "fallocate -l $((free - 4 * 1024 ** 3)) /var/lib/goldfish-s4-filler"
for _ in $(seq 30); do [ "$(admin '{"command": "status"}' | jq -r .read_only)" = true ] && break; sleep 3; done
[ "$(admin '{"command": "status"}' | jq -r .read_only)" = true ] || fail "the server did not notice that less than 5 GiB are free"
smb_writes ali.beispiel "$own_ali2" ali.beispiel && fail "below the limit a new connection can still write"
mount_uri=$(nd_mounts | grep -o 'smb://[^ ]*/dora.lehrbeispiel/\?' | head -n 1)
as_guest "echo test | gio save '${mount_uri%/}/s4-voll.txt'" > "$artifacts/s4-19-open.txt" 2>&1 &&
    fail "below the limit the open connection of the device can still write (s4-19-open.txt)"
server_app speicher app-speicher-voll.png
server_app_stop
jq -e '.banner == true and .read_only == true' "$artifacts/s4-speicher.json" > /dev/null || fail "the app does not say that the folders are read-only (app-speicher-voll.png)"
smb_reads ali.beispiel "$own_ali2" ali.beispiel || fail "below the limit the folders cannot even be read"
vm_root server "rm -f /var/lib/goldfish-s4-filler"
for _ in $(seq 30); do [ "$(admin '{"command": "status"}' | jq -r .read_only)" = false ] && break; sleep 3; done
smb_writes ali.beispiel "$own_ali2" ali.beispiel || fail "above the limit the folders are not writable again"
as_guest "echo test | gio save '${mount_uri%/}/s4-wieder.txt'" > "$artifacts/s4-19-open-again.txt" 2>&1 ||
    fail "above the limit the open connection of the device cannot write again (s4-19-open-again.txt)"
pass "below 5 GiB free all shares are read-only, also for the open connection of the device, and the app says so (app-speicher-voll.png); with space again writable"

# --- 20. Deleting, admin access -------------------------------------------------------------

log "S4 check 20: deleting an account; the admin opens folders"
ali=$(account_id ali.beispiel)
admin "$(jq -nc --arg id "$ali" '{command: "delete_account", id: $id}')" > /dev/null
smb ali.beispiel "$own_ali2" ali.beispiel ls | grep -q 'NT_STATUS_LOGON_FAILURE\|NT_STATUS_BAD_NETWORK_NAME' ||
    fail "the deleted account ali.beispiel can still sign in over SMB"
[ "$(helper "$(jq -nc --arg p "$own_ali2" '{command: "signin", username: "ali.beispiel", password: $p}')" | jq -r .result)" = wrong ] ||
    fail "the deleted account ali.beispiel can still sign in at the server"
vm_root server "test -d /var/srv/goldfish/eigene/ali.beispiel" || fail "the files of the deleted account are gone at once"
[ "$(admin "$(jq -nc --arg id "$(account_id dora.lehrbeispiel)" '{command: "open_folder", id: $id}')" | jq -r '.error // empty')" != "" ] ||
    fail "the admin may open the folder of a Lehrer:in"
admin "$(jq -nc --arg id "$bea" '{command: "open_folder", id: $id}')" | jq -e '.path == "/var/srv/goldfish/eigene/bea.muster"' > /dev/null ||
    fail "the admin cannot open the folder of a Schüler:in"
vm_root server "cat /var/lib/goldfish-server/audit.log" > "$artifacts/s4-20-audit.log"
grep -q "folder of bea.muster opened by the admin" "$artifacts/s4-20-audit.log" || fail "opening a pupil's folder is not logged (s4-20-audit.log)"
grep -q "account ali.beispiel deleted" "$artifacts/s4-20-audit.log" || fail "the deletion is not logged (s4-20-audit.log)"
[ $((SECONDS - locked_at)) -ge 305 ] || sleep $((305 - (SECONDS - locked_at)))
[ "$(helper "$(jq -nc --arg p "${first[cem.probe]}" '{command: "signin", username: "cem.probe", password: $p}')" | jq -r .result)" = change ] ||
    fail "cem.probe is still blocked after five minutes"
pass "the deleted account cannot sign in at once (SMB and server), its folder is kept; the admin opens a pupil's folder (logged) but not a teacher's; cem.probe signs in again after five minutes"

# --- 21. Secrets ------------------------------------------------------------------------------

log "S4 check 21: no password in logs"
helper '{"command": "signout"}' > /dev/null || true
# Random passwords: nowhere in the whole journal, /var/log (text files), the
# audit log and the process list. First passwords are common nouns that other
# programs may log by chance: not as a word in what the school server, Samba,
# Meine Dateien, sudo and sshd logged, except in lines that were there, letter
# for letter, before the first account was made (s4-before-*.txt).
for vm in server device; do
    vm_root "$vm" "journalctl -b --no-pager -o cat; cat /var/lib/goldfish-server/audit.log 2> /dev/null; ps axww -o args; find /var/log -path /var/log/journal -prune -o -type f -exec cat {} + 2> /dev/null" > "$work/s4-logs-$vm.txt" 2>&1 || true
    our_logs "$vm" > "$work/s4-ours-$vm.txt" 2>&1 || true
    for secret in "${secrets[@]}"; do
        [ -n "$secret" ] || continue
        if grep -F -- "$secret" "$work/s4-logs-$vm.txt" | sed "s/${secret}/***/g" > "$artifacts/s4-21-found-$vm.txt"; then
            fail "a password of this test is in the journal, a log or a process list of the ${vm} VM (s4-21-found-$vm.txt, the password masked)"
        fi
    done
    # Leave out what this test itself put there: the commands it runs as
    # root over ssh (sudo logs them with the CSV names and group names of the
    # test, such as Chor, Beispiel, Muster, Probe, which are nouns of the
    # list too), and the role labels the server names (Lehrer:in). A first
    # password that is one of these words would be found there by chance.
    for f in ours before; do
        grep -v -E '^ *admin : (TTY=[^;]* ; )?PWD=[^;]* ; USER=root ; COMMAND=' "$work/s4-$f-$vm.txt" |
            sed -E 's/Lehrer:in(nen)?//g' > "$work/s4-$f-$vm.filtered" || true
    done
    for secret in "${nouns[@]}"; do
        [ -n "$secret" ] || continue
        if grep -w -F -- "$secret" "$work/s4-ours-$vm.filtered" | grep -v -x -F -f "$work/s4-before-$vm.filtered" | sed "s/${secret}/***/g" > "$artifacts/s4-21-found-$vm.txt"; then
            fail "a first password of this test is in a log of the ${vm} VM (s4-21-found-$vm.txt, the password masked)"
        fi
    done
    rm -f "$work/s4-logs-$vm.txt" "$work/s4-ours-$vm.txt" "$work/s4-before-$vm.txt" "$work/s4-ours-$vm.filtered" "$work/s4-before-$vm.filtered" "$artifacts/s4-21-found-$vm.txt"
done
[ "$(vm_root device "stat -c '%U %a' /run/goldfish-server-session.sock")" = "root 660" ] || fail "the sign-in helper's socket is not root's with mode 0660"
pass "no password of this test in the logs of both VMs: ${#secrets[@]} random ones nowhere in the journal, /var/log, the audit log or the process list; ${#nouns[@]} first passwords not in what the school server, Samba, Meine Dateien, sudo and sshd logged"

# --- 22. Mit Ordnern abgleichen ----------------------------------------------------------

log "S4 check 22: Mit Ordnern abgleichen"
g7b=/var/srv/goldfish/gruppen/$(share_of 7b)
vm_root server "rm -rf '$g7b'; mkdir -p /var/srv/goldfish/gruppen/fremd; echo x > /var/srv/goldfish/gruppen/fremd/datei.txt; head -c 3M /dev/zero > /var/srv/goldfish/schule/kopiert.bin; chown root:root /var/srv/goldfish/schule/kopiert.bin; chmod 600 /var/srv/goldfish/schule/kopiert.bin"
admin '{"command": "fix_folders"}' > "$artifacts/s4-22-fix.json"
vm_root server "stat -c '%n %u:%g %a' '$g7b' /var/srv/goldfish/schule/kopiert.bin /var/srv/goldfish/gruppen/fremd/datei.txt" > "$artifacts/s4-22-stat.txt" 2>&1 ||
    fail "after Mit Ordnern abgleichen a folder is missing on disk (s4-22-stat.txt)"
grep -Eq "^$g7b 0:3[0-9]{5} 2770\$" "$artifacts/s4-22-stat.txt" || fail "the removed folder of 7b was not made again with mode 2770 (s4-22-stat.txt)"
grep -q "kopiert.bin 0:300000 660\$" "$artifacts/s4-22-stat.txt" ||
    fail "the file copied into Schule did not get the group gf-alle and mode 660 of the folder (s4-22-stat.txt)"
server_app ordner app-ordner-abgeglichen.png
server_app_stop
jq -e '([.rows[].title] | index("7b")) and (.rows[] | select(.title == "Schule") | .subtitle | test("MB"))' "$artifacts/s4-ordner.json" > /dev/null ||
    fail "the page Ordner does not match the folders after Mit Ordnern abgleichen (s4-ordner.json, app-ordner-abgeglichen.png)"
pass "Mit Ordnern abgleichen: a group folder removed by hand is there again (2770), a file copied into Schule got the folder's group and mode, a folder made by hand (gruppen/fremd) stays; the page Ordner shows the groups and the new size of Schule (app-ordner-abgeglichen.png)"

# Stage S6 (import from beste.schule) needs the role on: before check 23.
# shellcheck source=server-bestschule-test.sh
source "$here/server-bestschule-test.sh"

# --- 23. The role switched off ----------------------------------------------------------

log "S4 check 23: the role Schulserver switched off"
printf '%s\n%s\n' "$admin_password" '{"device": {"version": 1, "room": "r12", "number": "01", "server": false}}' |
    vm_ssh server "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -" > "$artifacts/s4-23-off.txt" 2>&1 ||
    fail "the role could not be switched off (s4-23-off.txt)"
for _ in $(seq 30); do vm_ssh server "systemctl is-active goldfish-server.service" > /dev/null 2>&1 || break; sleep 2; done
for _ in $(seq 30); do vm_ssh server "systemctl is-active goldfish-samba.service" > /dev/null 2>&1 || break; sleep 2; done
vm_ssh server "systemctl is-active goldfish-server.service goldfish-samba.service" >> "$artifacts/s4-23-off.txt" 2>&1 && fail "the school server or Samba still runs with the role off (s4-23-off.txt)"
[ "$(rules445 server)" = 0 ] || fail "445/tcp stays open with the role off ($(rules445 server) rules)"
vm_ssh server "ss -ltn | grep -q ':445 '" && fail "something still listens on 445 with the role off"
pass "role Schulserver switched off: the school server and Samba stop, 445/tcp is closed again"

