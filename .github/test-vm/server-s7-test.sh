# shellcheck shell=bash
# shellcheck disable=SC2154 # ip, net, work, artifacts, admin_password: set by server-test.sh
# shellcheck disable=SC2015 # "A && B || fail": fail ends the test
# VM test of the school server, stage S7 of docs/SPEC.md: backup and
# restore. Sourced by server-test.sh after the checks of the earlier stages
# (or after those of stage S1 alone, SERVER_STAGES=s7); uses its VMs,
# variables and helpers. Three VMs: r12-01 the school server, r12-02 the
# device, and r14-01, a new school server that was never used (switch
# Schulserver on, server.json without a name, installed like the others),
# which takes over. The third VM of the earlier stages is shut down first.
#
# Checks "S7 check N" (PASS/FAIL lines; the first FAIL ends the test;
# artifacts start with s7-):
#   1. preparation on r12-01: two accounts (a Schüler:in and a Lehrer:in)
#      with their own passwords and a group, files written over SMB by both
#      (own folder, group folder with a subfolder and a name with an umlaut,
#      Schule; one large file); the device paired with r12-01
#   2. backup in Device setup (Mit Dateien): the busy dialog, then "Sicherung
#      gespeichert"; the file is the admin's with mode 0600; the archive
#      starts with its manifest, holds settings, device list, accounts and
#      every file, no server.json, no key or certificate of the server and
#      no plain password; a backup without files (command line) holds no
#      file of the folders
#   3. refusals: a file that is no backup is refused in Device setup and by
#      the helper and changes nothing; a device without the role Schulserver
#      refuses a restore
#   4. restore on r14-01: first the backup without files (accounts, groups
#      and settings arrive, the folders are empty), then the one with files
#      in Device setup (the confirmation names server, time and what is
#      replaced); r14-01 keeps its name and certificate and then has the
#      same accounts and groups (store and Samba configuration), the same
#      settings (the same ETag of /v1/settings) and the admin password of
#      r12-01, and every file and folder with its owner, mode, time and
#      content
#   5. r14-01 serves them over SMB: the Schüler:in and the Lehrer:in read
#      their files with their own passwords, write in their own folders, the
#      Schüler:in does not reach the Lehrer:in's folder
#   6. the change announced on r12-01: the device moves to r14-01, which
#      accepts its token and has its report; both accounts sign in on the
#      device through r14-01 with their own passwords and get their drives
#      there

s7_vms_running() { sudo kill -0 "$(sudo cat "$work/qemu-$1.pid" 2> /dev/null)" 2> /dev/null; }
# Without S2 every VM still has the password of the installation, and "r14-01
# takes over the admin password of r12-01" would compare two that are the same:
# a new one, and a Wi-Fi for the settings, as S2 sets them.
if [ -z "${old_password:-}" ]; then
    old_password=$admin_password
    s7_password="Neu-$(openssl rand -hex 12)"
    s7_wifi=$(openssl rand -hex 10)
    echo "::add-mask::${s7_password}"
    echo "::add-mask::${s7_wifi}"
    s7_new="\"admin\": {\"version\": 1, \"password\": \"${s7_password}\"}"
    printf '%s\n%s\n' "$admin_password" "{\"network\": {\"version\": 1, \"wifi\": {\"ssid\": \"Schule-S7\", \"hidden\": false, \"password\": \"${s7_wifi}\"}}, ${s7_new}}" |
        vm_ssh server "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -" > "$artifacts/s7-0-server-setup.txt" 2>&1 ||
        fail "Device setup's changes failed on r12-01 (s7-0-server-setup.txt)"
    printf '%s\n%s\n' "$admin_password" "{${s7_new}}" |
        vm_ssh device "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -" > "$artifacts/s7-0-device-setup.txt" 2>&1 ||
        fail "the admin password of r12-02 could not be changed (s7-0-device-setup.txt)"
    admin_password=$s7_password
fi
# The admin password of r14-01: the one of its installation until it took
# r12-01's settings over (S2 changed r12-01's and the device's).
fresh_password=${old_password:-$admin_password}
[ "$fresh_password" != "$admin_password" ] || fail "r12-01 and the new r14-01 have the same admin password, so its restore would prove nothing"
fresh_root() { local admin_password=$fresh_password; vm_root fresh "$1"; }
fresh_ssh() { local admin_password=$fresh_password; vm_ssh fresh "$@"; }
s7_admin() { # VM JSON: a command of the app's root helper on VM
    vm_root "$1" "printf '%s\n' $(printf '%q' "$2") | /usr/libexec/goldfish-server/goldfish-server-admin | tail -n 1"
}
s7_helper() {
    { printf '%s\n' "$admin_password"; printf '%s\n' "$1"; } |
        vm_ssh device "sudo -S -p '' python3 /root/server-session-probe.py helper"
}
s7_smb() { # ADDRESS USER PASSWORD SHARE COMMANDS
    printf 'username = %s\npassword = %s\n' "$2" "$3" > "$work/s7-smb-auth"
    chmod 600 "$work/s7-smb-auth"
    timeout 120 smbclient "//$1/$4" -A "$work/s7-smb-auth" -m SMB3 -c "$5" 2>&1
    rm -f "$work/s7-smb-auth"
}
# Every file and folder below /var/srv/goldfish: folders with owner and
# mode, files also with size, time and SHA-256.
s7_tree() { # VM ROOT-FUNCTION
    "$2" "cd /var/srv/goldfish && find . -mindepth 1 -type d -printf 'd %P %U:%G %m\n' | LC_ALL=C sort &&
        find . -type f -printf '%P\0' | LC_ALL=C sort -z | while IFS= read -r -d '' f; do
            printf 'f %s %s %s\n' \"\$f\" \"\$(stat -c '%u:%g %a %s %Y' -- \"\$f\")\" \"\$(sha256sum < \"\$f\" | cut -c1-64)\"; done"
}
s7_etag() { # ROOT-FUNCTION: the ETag of the settings the server hands out
    "$1" "python3 -c 'import sys; sys.path.insert(0, \"/usr/lib/goldfish\"); import goldfish_config as c, goldfish_server as s; f, w = s.school_settings(c); print(s.settings_index(f, w)[1])'"
}
server_root() { vm_root server "$1"; }
s7_wake() { echo "sendkey shift" | sudo socat - "UNIX-CONNECT:${work}/monitor-$1.sock" > /dev/null; sleep 2; }
s7_text() { python3 "$here/netdrives-tool.py" text "$artifacts/$1" "$2" > /dev/null; }

# --- 1. Preparation ----------------------------------------------------------------------

log "S7 check 1: preparation"
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# The third VM of the earlier stages is not needed any more; r14-01 starts now
# (its first start pulls the Samba image meanwhile).
if s7_vms_running second; then
    sudo kill "$(sudo cat "$work/qemu-second.pid")" 2> /dev/null || true
fi
start_vm fresh

# r12-01 runs the school server with Samba (the role may have been switched off).
if [ "$(vm_ssh server "jq -r .server /var/lib/goldfish/server-roles.json")" != true ]; then
    printf '%s\n%s\n' "$admin_password" '{"device": {"version": 1, "room": "r12", "number": "01", "server": true}}' |
        vm_ssh server "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -" > "$artifacts/s7-1-role.txt" 2>&1 ||
        fail "the role Schulserver could not be switched on on r12-01 (s7-1-role.txt)"
fi
for _ in $(seq 120); do
    vm_ssh server "systemctl is-active goldfish-samba.service" > /dev/null 2>&1 && vm_ssh server "ss -ltn | grep -q ':445 '" && break
    sleep 10
done
vm_ssh server "ss -ltn | grep -q ':445 '" || fail "Samba does not run on r12-01"
server_fp=$(vm_ssh server cat /var/lib/goldfish-server/fingerprint)
# The device: paired with r12-01 by the admin password (r14-01 announces the
# role Schulserver too, so the pairing by the key would find two servers).
vm_root device "rm -rf /var/lib/goldfish/server /var/lib/goldfish/server-status.json"
printf '%s\n%s\n' "$admin_password" "$admin_password" |
    vm_ssh device "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup --pair-server ${ip[server]} ${server_fp}" > "$artifacts/s7-1-pair.txt" 2>&1 ||
    fail "the device could not pair with r12-01 (s7-1-pair.txt)"
jq -e --arg fp "$server_fp" '.fingerprint == $fp' <<< "$(pairing)" > /dev/null || fail "the device is not paired with r12-01 (s7-1-pair.txt)"
vm_root device "base64 -d > /root/server-session-probe.py <<< $(base64 -w0 "$here/server-session-probe.py")"

# Two accounts with a group; their first sign-in on the device sets their own passwords.
s7_admin server '{"command": "create_group", "name": "Theater"}' > "$artifacts/s7-1-group.json"
jq -e '.group.share' "$artifacts/s7-1-group.json" > /dev/null || fail "the group Theater could not be made (s7-1-group.json)"
theater=$(jq -r .group.share "$artifacts/s7-1-group.json")
declare -A s7_user s7_pw
for role in pupil teacher; do
    if [ "$role" = pupil ]; then first=Mia; else first=Leo; fi
    s7_admin server "$(jq -nc --arg f "$first" --arg r "$role" '{command: "create_account", first_name: $f, last_name: "Sieben", role: $r, groups: ["Theater"]}')" > "$artifacts/s7-1-$role.json"
    s7_user[$role]=$(jq -r .account.username "$artifacts/s7-1-$role.json")
    first_password=$(jq -r .password "$artifacts/s7-1-$role.json")
    [ -n "${s7_user[$role]}" ] && [ "$first_password" != null ] || fail "the account of the ${role} could not be made (s7-1-$role.json)"
    echo "::add-mask::${first_password}"
    s7_pw[$role]="${first}-$(openssl rand -hex 6)"
    echo "::add-mask::${s7_pw[$role]}"
    answers=$(s7_helper "$(jq -nc --arg u "${s7_user[$role]}" --arg p "$first_password" '{command: "signin", username: $u, password: $p}')
$(jq -nc --arg p "${s7_pw[$role]}" '{command: "set_password", new_password: $p}')
{\"command\": \"signout\"}")
    echo "$answers" > "$artifacts/s7-1-signin-$role.txt"
    sed -n 2p <<< "$answers" | jq -e '.result == "ok"' > /dev/null || fail "the ${role} could not set an own password (s7-1-signin-$role.txt)"
done
pupil_user=${s7_user[pupil]} teacher_user=${s7_user[teacher]}

# Files over SMB: own folders, the group folder (a subfolder, a name with an
# umlaut), Schule (Lehrer:innen write) and one large file that does not compress.
for name in Referat Rollen Szene Elternbrief Notizen; do
    printf '%s %s\n' "$name" "$(openssl rand -hex 16)" > "$work/s7-$name.txt"
done
head -c 500M /dev/urandom > "$work/s7-video.bin"
{
    s7_smb "${ip[server]}" "$pupil_user" "${s7_pw[pupil]}" "$pupil_user" "put $work/s7-Referat.txt Referat.txt; put $work/s7-video.bin Video.mp4"
    s7_smb "${ip[server]}" "$pupil_user" "${s7_pw[pupil]}" "$theater" "put \"$work/s7-Rollen.txt\" \"Rollen Übersicht.txt\"; mkdir Proben; put $work/s7-Szene.txt Proben/Szene1.txt"
    s7_smb "${ip[server]}" "$teacher_user" "${s7_pw[teacher]}" schule "put $work/s7-Elternbrief.txt Elternbrief.txt"
    s7_smb "${ip[server]}" "$teacher_user" "${s7_pw[teacher]}" "$teacher_user" "put $work/s7-Notizen.txt Notizen.txt"
} > "$artifacts/s7-1-smb.txt" 2>&1
! grep -q NT_STATUS_ "$artifacts/s7-1-smb.txt" || fail "writing the test files over SMB failed (s7-1-smb.txt)"
rm -f "$work/s7-video.bin"
s7_tree server server_root > "$artifacts/s7-1-tree-r12-01.txt" || fail "the folders of r12-01 could not be listed"
for path in "eigene/${pupil_user}/Referat.txt" "eigene/${pupil_user}/Video.mp4" "eigene/${teacher_user}/Notizen.txt" \
    "schule/Elternbrief.txt" "gruppen/Theater/Rollen Übersicht.txt" "gruppen/Theater/Proben/Szene1.txt"; do
    grep -q "^f ${path} " "$artifacts/s7-1-tree-r12-01.txt" || fail "${path} is not on r12-01 (s7-1-tree-r12-01.txt)"
done
pass "r12-01: ${pupil_user} (Schüler:in) and ${teacher_user} (Lehrer:in) in the group Theater with their own passwords; their files written over SMB in the own folders, Theater (subfolder, umlaut) and Schule, $(grep -c '^f ' "$artifacts/s7-1-tree-r12-01.txt") files in all (s7-1-tree-r12-01.txt)"

# --- 2. Backup ------------------------------------------------------------------------------

log "S7 check 2: backup in Device setup, with files"
vm_root server "rm -f /root/s7-backup.tar.gz"
gui server goldfish-test-s7 "goldfish-device-setup --page server"
sleep 10
s7_wake server
screenshot server device-setup-backup.png
site_shot server backup-group
gui_stop server goldfish-test-s7
gui server goldfish-test-s7 "goldfish-device-setup --page server --backup /root/s7-backup.tar.gz"
# The large file takes the archive some seconds to compress.
sleep 7
screenshot server device-setup-backup-busy.png
# For the website the same picture (the cut shows only the window, so the
# wallpaper does not matter): the toast at the end lasts only 8 seconds.
mkdir -p "$artifacts/site-shots"
cp "$artifacts/device-setup-backup-busy.png" "$artifacts/site-shots/backup-busy.png"
for _ in $(seq 120); do
    vm_root server "pgrep -f '[g]oldfish-server-admin backup' > /dev/null" || break
    sleep 1
done
screenshot server device-setup-backup-saved.png
gui_stop server goldfish-test-s7
s7_text device-setup-backup-busy.png erstellt || fail "Device setup did not show that the backup is being made (device-setup-backup-busy.png)"
s7_text device-setup-backup-saved.png gespeichert || fail "Device setup did not say that the backup was saved (device-setup-backup-saved.png)"
[ "$(vm_root server "stat -c '%a' /root/s7-backup.tar.gz")" = 600 ] || fail "the backup file does not have the mode 0600"
vm_root server "cat /root/s7-backup.tar.gz" > "$work/s7-backup.tar.gz"
vm_root server "/usr/libexec/goldfish/goldfish-apply-setup --server backup" > "$work/s7-backup-no-files.tar.gz" 2> "$artifacts/s7-2-backup-no-files.txt" ||
    fail "the backup without files failed (s7-2-backup-no-files.txt)"
tar -tvzf "$work/s7-backup.tar.gz" > "$artifacts/s7-2-listing.txt" || fail "the backup cannot be read with tar (s7-2-listing.txt)"
tar -tvzf "$work/s7-backup-no-files.tar.gz" > "$artifacts/s7-2-listing-no-files.txt" || fail "the backup without files cannot be read with tar"
listing=$(tar -tzf "$work/s7-backup.tar.gz")
[ "$(head -n 1 <<< "$listing")" = goldfish-backup.json ] || fail "the archive does not start with its manifest (s7-2-listing.txt)"
tar -xzOf "$work/s7-backup.tar.gz" goldfish-backup.json > "$artifacts/s7-2-manifest.json"
jq -e '.version == 2 and .contents == ["settings", "devices", "accounts", "files"] and .server == "r12-01"' "$artifacts/s7-2-manifest.json" > /dev/null ||
    fail "the manifest does not name settings, devices, accounts and files (s7-2-manifest.json)"
for member in server/devices.json settings/admin.json accounts/accounts.json "goldfish/eigene/${pupil_user}/Video.mp4" \
    "goldfish/eigene/${teacher_user}/Notizen.txt" goldfish/gruppen/Theater/Proben/Szene1.txt goldfish/schule/Elternbrief.txt; do
    grep -qxF "$member" <<< "$listing" || fail "the backup lacks ${member} (s7-2-listing.txt)"
done
for member in "goldfish/eigene/${pupil_user}/Video.mp4" goldfish/schule/Elternbrief.txt; do
    grep -F " ${member}" "$artifacts/s7-2-listing.txt" | grep -qE '^-rw' || fail "${member} is not a file in the archive (s7-2-listing.txt)"
done
! grep -E 'server\.json|device\.json|\.key$|\.crt$|tls/|sessions\.json' <<< "$listing" ||
    fail "the backup holds server.json, device.json, a key, a certificate or sessions (s7-2-listing.txt)"
! grep -q ' goldfish/' "$artifacts/s7-2-listing-no-files.txt" || fail "the backup without files holds files of the folders (s7-2-listing-no-files.txt)"
grep -qx accounts/accounts.json <<< "$(tar -tzf "$work/s7-backup-no-files.tar.gz")" || fail "the backup without files has no accounts"
# grep counts (reads everything): with -q tar would end by SIGPIPE.
for secret in "${s7_pw[pupil]}" "${s7_pw[teacher]}" "$admin_password" "$pairing_key"; do
    [ "$(tar -xzOf "$work/s7-backup.tar.gz" | grep -caF -e "$secret")" = 0 ] || fail "the backup holds a plain password or the pairing key"
done
pass "backup in Device setup with Mit Dateien (device-setup-backup.png, device-setup-backup-busy.png, device-setup-backup-saved.png): file mode 0600, $(du -h "$work/s7-backup.tar.gz" | cut -f1); manifest first, settings, device list, accounts and all $(grep -c '^f ' "$artifacts/s7-1-tree-r12-01.txt") files with owners and modes; no server.json, key, certificate, session or plain password; the backup without files holds none of the folders (s7-2-*.txt)"

# --- 3. Refusals ----------------------------------------------------------------------------

log "S7 check 3: refusals"
wait_for_ssh_as() { local admin_password=$1; wait_for_ssh "$2"; }
wait_for_ssh_as "$fresh_password" fresh
for _ in $(seq 120); do fresh_ssh "ss -ltn | grep -q ':47110 '" && break; sleep 5; done
[ "$(fresh_ssh hostname)" = r14-01 ] || fail "the new server VM is not r14-01"
[ "$(fresh_ssh "jq -r .server /var/lib/goldfish/server-roles.json")" = true ] || fail "r14-01 does not have the role Schulserver"
fresh_fp=$(fresh_ssh cat /var/lib/goldfish-server/fingerprint)
head -c 4096 /dev/urandom > "$work/s7-not-a-backup.tar.gz"
fresh_ssh "cat > /tmp/s7-not-a-backup.tar.gz" < "$work/s7-not-a-backup.tar.gz"
fresh_root "install -m 0600 /tmp/s7-not-a-backup.tar.gz /root/s7-not-a-backup.tar.gz"
fresh_state() {
    fresh_root "cd /var/lib/goldfish-server && sha256sum accounts.json settings.json 2> /dev/null; ls -A /var/srv/goldfish /etc/goldfish/config
        jq -S 'map_values(del(.last_seen, .inventory))' devices.json"
}
before=$(fresh_state)
fresh_root "/usr/libexec/goldfish/goldfish-apply-setup --server restore < /root/s7-not-a-backup.tar.gz" > "$artifacts/s7-3-not-a-backup.txt" 2>&1 &&
    fail "r14-01 restored a file that is no backup (s7-3-not-a-backup.txt)"
grep -q "Error: This is not a backup of a school server" "$artifacts/s7-3-not-a-backup.txt" || fail "the refusal does not say that it is no backup (s7-3-not-a-backup.txt)"
for _ in $(seq 30); do fresh_ssh "ss -ltn | grep -q ':47110 '" && break; sleep 2; done
[ "$(fresh_state)" = "$before" ] ||
    fail "the refused restore changed something on r14-01"
wait_for_desktop_as() { local admin_password=$1; wait_for_desktop "$2"; }
wait_for_desktop_as "$fresh_password" fresh
gui_as() { local admin_password=$1; gui "${@:2}"; }
gui_stop_as() { local admin_password=$1; gui_stop "${@:2}"; }
gui_as "$fresh_password" fresh goldfish-test-s7 "goldfish-device-setup --page server --restore /root/s7-not-a-backup.tar.gz"
# The refusal is a toast of 8 seconds.
sleep 5
screenshot fresh device-setup-restore-refused.png
gui_stop_as "$fresh_password" fresh goldfish-test-s7
s7_text device-setup-restore-refused.png Schulservers || fail "Device setup did not refuse the file that is no backup (device-setup-restore-refused.png)"
vm_ssh device "cat > /tmp/s7-backup.tar.gz" < "$work/s7-backup-no-files.tar.gz"
vm_root device "/usr/libexec/goldfish/goldfish-apply-setup --server restore < /tmp/s7-backup.tar.gz; status=\$?; rm -f /tmp/s7-backup.tar.gz; exit \$status" > "$artifacts/s7-3-device.txt" 2>&1 &&
    fail "the device without the role Schulserver restored a backup (s7-3-device.txt)"
grep -q "not the school server" "$artifacts/s7-3-device.txt" || fail "the device does not say that it is not the school server (s7-3-device.txt)"
pass "a file that is no backup is refused by the helper (\"$(grep -m1 Error: "$artifacts/s7-3-not-a-backup.txt")\") and in Device setup (device-setup-restore-refused.png), nothing on r14-01 changed; the device without the role Schulserver refuses a restore"

# --- 4. Restore on r14-01 ---------------------------------------------------------------------

log "S7 check 4: restore on r14-01"
# Samba on r14-01 (its first start pulls the image).
for _ in $(seq 120); do
    fresh_ssh "systemctl is-active goldfish-samba.service" > /dev/null 2>&1 && fresh_ssh "ss -ltn | grep -q ':445 '" && break
    sleep 10
done
fresh_ssh "ss -ltn | grep -q ':445 '" || fail "Samba does not run on r14-01"
log "the backup without files"
fresh_ssh "cat > /tmp/s7-backup-no-files.tar.gz" < "$work/s7-backup-no-files.tar.gz"
fresh_root "/usr/libexec/goldfish/goldfish-apply-setup --server restore < /tmp/s7-backup-no-files.tar.gz; status=\$?; rm -f /tmp/s7-backup-no-files.tar.gz; exit \$status" > "$artifacts/s7-4-restore-no-files.txt" 2>&1 ||
    fail "the restore without files failed on r14-01 (s7-4-restore-no-files.txt)"
# From here r14-01 has r12-01's admin password.
fresh_password=$admin_password
grep -q "without files" "$artifacts/s7-4-restore-no-files.txt" || fail "the restore does not say that it had no files (s7-4-restore-no-files.txt)"
for _ in $(seq 60); do fresh_ssh "test -d /var/srv/goldfish/eigene/${pupil_user}" && break; sleep 2; done
[ "$(fresh_root "find /var/srv/goldfish/eigene/${pupil_user} /var/srv/goldfish/gruppen/Theater -type f | wc -l")" = 0 ] ||
    fail "after the restore without files r14-01 has files in the folders"
fresh_root "stat -c '%U %a' /var/srv/goldfish/eigene/${pupil_user}" | grep -q " 700$" || fail "the own folder of ${pupil_user} is missing on r14-01"
log "the backup with files, in Device setup"
fresh_ssh "cat > /tmp/s7-backup.tar.gz" < "$work/s7-backup.tar.gz"
fresh_root "install -m 0600 /tmp/s7-backup.tar.gz /root/s7-backup.tar.gz && rm /tmp/s7-backup.tar.gz"
gui fresh goldfish-test-s7 "goldfish-device-setup --page server --restore /root/s7-backup.tar.gz"
sleep 12
s7_wake fresh
screenshot fresh device-setup-restore-confirm.png
site_shot fresh restore-confirm
gui_stop fresh goldfish-test-s7
s7_text device-setup-restore-confirm.png r12-01 && s7_text device-setup-restore-confirm.png Dateien ||
    fail "the confirmation does not name the server of the backup and the files (device-setup-restore-confirm.png)"
gui fresh goldfish-test-s7 "goldfish-device-setup --page server --restore /root/s7-backup.tar.gz --confirm"
sleep 5
for _ in $(seq 180); do
    fresh_root "pgrep -f '[g]oldfish-server-admin restore' > /dev/null" || break
    sleep 1
done
screenshot fresh device-setup-restored.png
gui_stop fresh goldfish-test-s7
s7_text device-setup-restored.png wiederhergestellt || fail "Device setup did not say that it restored the backup (device-setup-restored.png)"
for _ in $(seq 60); do fresh_ssh "ss -ltn | grep -q ':47110 '" && fresh_ssh "ss -ltn | grep -q ':445 '" && break; sleep 3; done
fresh_root "ls -la /var/srv/goldfish; journalctl --no-pager -o cat -u goldfish-server.service | tail -n 40" > "$artifacts/s7-4-restore.txt" 2>&1 || true
[ "$(fresh_ssh hostname)" = r14-01 ] || fail "r14-01 lost its name in the restore"
[ "$(fresh_ssh cat /var/lib/goldfish-server/fingerprint)" = "$fresh_fp" ] || fail "r14-01's certificate changed in the restore"
fresh_root "ls -a /var/srv/goldfish" | grep -q '^\.goldfish-restore' && fail "the restore left its unpacked copy behind"
# The same accounts and groups, also in Samba's configuration.
store_of() { "$1" "jq -S . /var/lib/goldfish-server/accounts.json"; }
fresh_root_fn() { fresh_root "$1"; }
store_of server_root > "$artifacts/s7-4-store-r12-01.json"
store_of fresh_root_fn > "$artifacts/s7-4-store-r14-01.json"
cmp -s "$artifacts/s7-4-store-r12-01.json" "$artifacts/s7-4-store-r14-01.json" ||
    fail "r14-01 does not have the accounts and groups of r12-01 (s7-4-store-*.json)"
[ "$(vm_root server "jq -S 'del(.globals)' /var/lib/goldfish-server/samba/config.json")" = "$(fresh_root "jq -S 'del(.globals)' /var/lib/goldfish-server/samba/config.json")" ] ||
    fail "Samba on r14-01 has other users, groups or shares than on r12-01"
s7_admin fresh '{"command": "accounts"}' > "$artifacts/s7-4-accounts-r14-01.json"
s7_admin server '{"command": "accounts"}' > "$artifacts/s7-4-accounts-r12-01.json"
[ "$(jq -c '[.accounts[].username] | sort' "$artifacts/s7-4-accounts-r14-01.json")" = "$(jq -c '[.accounts[].username] | sort' "$artifacts/s7-4-accounts-r12-01.json")" ] &&
    [ "$(jq -c '[.groups[].name] | sort' "$artifacts/s7-4-accounts-r14-01.json")" = "$(jq -c '[.groups[].name] | sort' "$artifacts/s7-4-accounts-r12-01.json")" ] ||
    fail "the app on r14-01 does not show the accounts and groups of r12-01 (s7-4-accounts-*.json)"
# The same settings and admin password.
[ "$(s7_etag fresh_root_fn)" = "$(s7_etag server_root)" ] || fail "r14-01 hands out other settings than r12-01 (ETag)"
[ "$(fresh_root "getent shadow admin | cut -d: -f2")" = "$(vm_root server "getent shadow admin | cut -d: -f2")" ] ||
    fail "r14-01 does not have the admin password of r12-01"
# Every file and folder.
s7_tree fresh fresh_root_fn > "$artifacts/s7-4-tree-r14-01.txt" || fail "the folders of r14-01 could not be listed"
s7_tree server server_root > "$artifacts/s7-4-tree-r12-01.txt"
diff "$artifacts/s7-4-tree-r12-01.txt" "$artifacts/s7-4-tree-r14-01.txt" > "$artifacts/s7-4-tree-diff.txt" ||
    fail "the folders of r14-01 differ from r12-01's (s7-4-tree-diff.txt)"
pass "restore on r14-01: without files first (accounts and empty folders), then with files in Device setup (device-setup-restore-confirm.png, device-setup-restored.png); r14-01 keeps its name and certificate and has the same $(jq '.accounts | length' "$artifacts/s7-4-accounts-r14-01.json") accounts and $(jq '.groups | length' "$artifacts/s7-4-accounts-r14-01.json") groups (store and Samba configuration), the same settings (ETag) and admin password, and all $(grep -c '^f ' "$artifacts/s7-4-tree-r14-01.txt") files and $(grep -c '^d ' "$artifacts/s7-4-tree-r14-01.txt") folders with owner, mode, time and SHA-256 (s7-4-*.txt)"

# --- 5. r14-01 serves them over SMB ------------------------------------------------------------

log "S7 check 5: SMB on r14-01"
rm -f "$work"/s7-got-*
{
    s7_smb "${ip[fresh]}" "$pupil_user" "${s7_pw[pupil]}" "$pupil_user" "get Referat.txt $work/s7-got-Referat.txt; put $work/s7-Referat.txt Neu.txt"
    s7_smb "${ip[fresh]}" "$pupil_user" "${s7_pw[pupil]}" "$theater" "get \"Rollen Übersicht.txt\" \"$work/s7-got-Rollen.txt\"; get Proben/Szene1.txt $work/s7-got-Szene.txt"
    s7_smb "${ip[fresh]}" "$teacher_user" "${s7_pw[teacher]}" schule "get Elternbrief.txt $work/s7-got-Elternbrief.txt"
    s7_smb "${ip[fresh]}" "$teacher_user" "${s7_pw[teacher]}" "$teacher_user" "get Notizen.txt $work/s7-got-Notizen.txt; put $work/s7-Notizen.txt Neu.txt"
} > "$artifacts/s7-5-smb.txt" 2>&1
! grep -q NT_STATUS_ "$artifacts/s7-5-smb.txt" || fail "reading or writing over SMB on r14-01 failed (s7-5-smb.txt)"
for name in Referat Rollen Szene Elternbrief Notizen; do
    cmp -s "$work/s7-$name.txt" "$work/s7-got-$name.txt" || fail "${name} from r14-01 is not the file written on r12-01 (s7-5-smb.txt)"
done
s7_smb "${ip[fresh]}" "$pupil_user" "${s7_pw[pupil]}" "$teacher_user" "ls" > "$artifacts/s7-5-foreign.txt" 2>&1 || true
grep -q NT_STATUS_ "$artifacts/s7-5-foreign.txt" || fail "on r14-01 the Schüler:in reaches the Lehrer:in's own folder (s7-5-foreign.txt)"
s7_smb "${ip[fresh]}" "$pupil_user" "wrong-$(openssl rand -hex 4)" "$pupil_user" "ls" > "$artifacts/s7-5-wrong.txt" 2>&1 || true
grep -q NT_STATUS_LOGON_FAILURE "$artifacts/s7-5-wrong.txt" || fail "r14-01 lets a wrong password in (s7-5-wrong.txt)"
pass "r14-01 over SMB: ${pupil_user} and ${teacher_user} read their files (own folder, Theater with umlaut and subfolder, Schule) with their own passwords, the same content, and write in their own folders; the Schüler:in does not reach the Lehrer:in's folder; a wrong password is refused (s7-5-*.txt)"

# --- 6. The change: the device follows, accounts sign in through r14-01 ----------------------

log "S7 check 6: the change announced on r12-01"
vm_root server "/usr/libexec/goldfish/goldfish-apply-setup --server change ${ip[fresh]} ${fresh_fp}" > "$artifacts/s7-6-change.txt" 2>&1 ||
    fail "the change could not be announced (s7-6-change.txt)"
vm_root device "/usr/libexec/goldfish-server/goldfish-server-client report" >> "$artifacts/s7-6-change.txt" 2>&1 || true
paired=$(pairing)
echo "$paired" >> "$artifacts/s7-6-change.txt"
jq -e --arg fp "$fresh_fp" --arg a "${ip[fresh]}" '.name == "r14-01" and .fingerprint == $fp and .address == $a' <<< "$paired" > /dev/null ||
    fail "the device did not move to r14-01 (s7-6-change.txt)"
vm_root device "/usr/libexec/goldfish-server/goldfish-server-client report" > "$artifacts/s7-6-report.txt" 2>&1 ||
    fail "the device's report to r14-01 failed (s7-6-report.txt)"
grep -q "Reported to ${ip[fresh]}" "$artifacts/s7-6-report.txt" || fail "the device does not report to r14-01 (s7-6-report.txt)"
s7_admin fresh '{"command": "devices"}' > "$artifacts/s7-6-devices.json"
jq -e '.devices[] | select(.name == "r12-02" and (.last_seen | length > 0))' "$artifacts/s7-6-devices.json" > /dev/null ||
    fail "r14-01 has no report of the device (s7-6-devices.json)"
for role in pupil teacher; do
    answers=$(s7_helper "$(jq -nc --arg u "${s7_user[$role]}" --arg p "${s7_pw[$role]}" '{command: "signin", username: $u, password: $p}')
{\"command\": \"signout\"}")
    echo "$answers" > "$artifacts/s7-6-signin-$role.txt"
    head -n 1 <<< "$answers" | jq -e --arg a "${ip[fresh]}" --arg u "${s7_user[$role]}" \
        '.result == "ok" and .username == $u and (.drives | length >= 3) and all(.drives[]; .url | contains($a))' > /dev/null ||
        fail "${s7_user[$role]} did not sign in on the device through r14-01 with the own password (s7-6-signin-$role.txt)"
done
gui device goldfish-test-s7 "goldfish-device-setup --page server"
sleep 10
screenshot device device-setup-after-restore.png
gui_stop device goldfish-test-s7
pass "the change announced on r12-01: the device moved to r14-01, which accepted its token and has its report (s7-6-devices.json); ${pupil_user} and ${teacher_user} signed in on the device through r14-01 with their own passwords and got their drives there (s7-6-signin-*.txt, device-setup-after-restore.png)"
