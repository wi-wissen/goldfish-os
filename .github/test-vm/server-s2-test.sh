# shellcheck shell=bash
# VM checks of stage S2 of the school server (docs/SPEC.md): settings
# distribution and server change. Sourced by server-test.sh after its
# checks of stage S1, with its VMs, variables and helpers (vm_ssh, vm_root,
# pairing, device_status, gui, screenshot, pass, fail, ...).
#
# State at the start: r12-01 is the school server (switch on, server.json
# without a name), r13-01 a second switched-on school server with the key,
# the device r12-02 is not paired.
#
#   9. distribution: with the switch off the device gets nothing; with it on,
#      a bookmark, a wallpaper, a Wi-Fi name and password and a new admin
#      password set on r12-01 reach the device at its next update check;
#      device name, room, role and login of the device stay; the admin
#      password works on the device (account and boot menu hash) and the
#      plain password is in no file and no journal of either VM
#  10. a second check transfers nothing (304 by the ETag)
#  11. a server change announced for an unreachable address, for a wrong
#      fingerprint and for a server that does not know the device (no
#      restore yet) leaves the device with r12-01
#  12. backup on r12-01 (settings and device list), restore on r13-01, the
#      change announced on r12-01: the device moves to r13-01 and keeps its
#      settings
#  13. the device removed on r13-01 as lost: refused at once, the steps with
#      the school's secrets begin, a restore of the older backup does not
#      bring its access back; paired again by hand it reports again
# shellcheck disable=SC2154 # the variables come from server-test.sh

old_password=$admin_password
new_password="Neu-$(openssl rand -hex 12)"
echo "::add-mask::${new_password}"
new_main="Haupt-$(openssl rand -hex 12)"
echo "::add-mask::${new_main}"
wifi_password=$(openssl rand -hex 10)
echo "::add-mask::${wifi_password}"
# vm_root with another admin password (r13-01 keeps the old one until check 12).
vm_root_as() { # PASSWORD VM SCRIPT
    local admin_password=$1
    vm_root "$2" "$3"
}
# What a VM holds: the admin hash, the boot menu hash.
admin_hash() { vm_root "$1" "getent shadow admin | cut -d: -f2"; }
boot_hash() { vm_root "$1" "sed -n 's/^GRUB2_PASSWORD=//p' /boot/grub2/user.cfg"; }
client_report() { vm_root device "/usr/libexec/goldfish-server/goldfish-server-client report" 2>&1; }
# The device's update check, with the pairing, report and settings in its
# ExecStopPost; FILE gets the journal of the update checks and the device
# side since SINCE (the device's own timer may have run one meanwhile).
update_check() { # FILE [SINCE]
    local since=${2:-}
    [ -n "$since" ] || since=$(vm_ssh device "date '+%Y-%m-%d %H:%M:%S'")
    vm_root device "timeout 900 systemctl start goldfish-update-check.service" > "$artifacts/$1" 2>&1 || true
    local admin_password
    admin_password=$(device_password)
    # goldfish-update.service too: the device's own timer may run it meanwhile
    # (it downloads nothing in this test, see server-test.sh), and its run
    # asks the server the same way (goldfish-server-client).
    vm_root device "journalctl --no-pager -o cat -u goldfish-update-check.service -u goldfish-update.service -u goldfish-server-client.service --since '$since'" >> "$artifacts/$1" 2>&1 || true
}
# The admin password the device has now: r12-01's new one once a check
# brought it (check 9; the device's own timer may run a check at any time).
device_password() {
    if sshpass -p "$new_password" ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        -o LogLevel=ERROR -o ConnectTimeout=5 "admin@${ip[device]}" true 2> /dev/null; then
        echo "$new_password"
    else
        echo "$old_password"
    fi
}
update_check_as() { # PASSWORD FILE [SINCE]
    local admin_password=$1
    update_check "$2" "${3:-}"
}
# No file below these folders and no journal of VM holds SECRET.
secret_nowhere() { # VM PASSWORD SECRET
    printf '%s\n%s\n' "$2" "$3" | vm_ssh "$1" "sudo -S -p '' bash -c 'read -r secret
        grep -rsFl -a --exclude-dir=flatpak --exclude-dir=containers --exclude-dir=ostree -e \"\$secret\" \
            /etc /var/lib /var/log /var/home /var/roothome /var/tmp /var/cache /run /tmp /boot 2> /dev/null
        journalctl --no-pager -o cat | grep -cF -e \"\$secret\" > /dev/null && echo journal; true'"
}

# --- Preparation: the device paired with r12-01, login screen -----------------------------

log "S2: pair the device with r12-01 again, set its login to the login screen"
printf '%s\n%s\n' "$admin_password" "$main_password" |
    vm_ssh device "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup --pair-server ${ip[server]} ${server_fp}" > "$artifacts/9-pair.txt" 2>&1 ||
    fail "the device could not pair with r12-01 again (9-pair.txt)"
printf '%s\n%s\n' "$admin_password" '{"device": {"version": 1, "room": "r12", "number": "02", "role": "pupil", "login": "screen"}}' |
    vm_ssh device "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -" >> "$artifacts/9-pair.txt" 2>&1 ||
    fail "the device's login setting could not be changed (9-pair.txt)"
device_json_before=$(vm_ssh device "sha256sum < /etc/goldfish/config/device.json")
roles_before=$(vm_ssh device "cat /var/lib/goldfish/server-roles.json")
second_fp=$(vm_ssh second cat /var/lib/goldfish-server/fingerprint)

# --- 9. Distribution --------------------------------------------------------------------

log "S2 check 9: distribution switched off"
client_report > "$artifacts/9-off.txt" || true
device_status | jq -e '.settings == "off"' > /dev/null || fail "with distribution off the device did not record it (9-off.txt)"
[ -z "$(vm_root device "ls /etc/goldfish/config/desktop.json 2> /dev/null")" ] || fail "the device has a desktop.json before distribution"

log "S2 check 9: settings changed on r12-01, distribution on"
python3 - "$work/wallpaper.png" << 'EOF'
import struct, sys, zlib
width, height = 64, 40
raw = b"".join(b"\0" + bytes((0xF5, 0x82, 0x1F)) * width for _ in range(height))
def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
with open(sys.argv[1], "wb") as f:
    f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
EOF
vm_ssh server "cat > /tmp/goldfish-test-wallpaper.png" < "$work/wallpaper.png"
desktop_json='{"version": 1, "bookmarks": [{"title": "Schulportal", "url": "https://portal.schule.example/"}], "wallpaper": "wallpaper.png"}'
printf '%s\n' "$desktop_json" | vm_ssh server "cat > /tmp/goldfish-test-desktop.json"
vm_root server "rm -rf /root/stick && install -d -m 0700 /root/stick &&
    install -m 0600 /tmp/goldfish-test-desktop.json /root/stick/desktop.json &&
    install -m 0600 /tmp/goldfish-test-wallpaper.png /root/stick/wallpaper.png &&
    rm /tmp/goldfish-test-desktop.json /tmp/goldfish-test-wallpaper.png &&
    /usr/libexec/goldfish/goldfish-apply-setup --package /root/stick 2>&1; rm -rf /root/stick" > "$artifacts/9-server-stick.txt" 2>&1 ||
    fail "reading the stick with desktop.json failed on r12-01 (9-server-stick.txt)"
# Wi-Fi and both passwords as Device setup sends them (on stdin, never in a file).
printf '%s\n%s\n' "$admin_password" "{\"network\": {\"version\": 1, \"wifi\": {\"ssid\": \"Schule-S2\", \"hidden\": false, \"password\": \"${wifi_password}\"}}, \"admin\": {\"version\": 1, \"password\": \"${new_password}\", \"root_password\": \"${new_main}\"}}" |
    vm_ssh server "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -" > "$artifacts/9-server-setup.txt" 2>&1 ||
    fail "Device setup's changes failed on r12-01 (9-server-setup.txt)"
# From here r12-01 has the new admin password; the device gets it at its next check.
distributed_since=$(vm_ssh device "date '+%Y-%m-%d %H:%M:%S'")
admin_password=$new_password
main_password=$new_main
vm_root server "/usr/libexec/goldfish/goldfish-apply-setup --server distribute on" >> "$artifacts/9-server-setup.txt" 2>&1 ||
    fail "distribution could not be switched on (9-server-setup.txt)"
[ "$(vm_ssh server "jq -r .distribute /var/lib/goldfish-server/settings.json")" = true ] || fail "distribution is not on (9-server-setup.txt)"
gui server goldfish-test-setup "goldfish-device-setup --page server"
sleep 10
screenshot server device-setup-server-s2.png
site_shot server distribute-on
gui_stop server goldfish-test-setup
gui server goldfish-test-change "goldfish-device-setup --page server --change ${ip[second]}"
sleep 12
screenshot server device-setup-change-dialog.png
site_shot server change-dialog
gui_stop server goldfish-test-change

log "S2 check 9: the device's next update check"
update_check_as "$(device_password)" 9-update-check.txt "$distributed_since"
vm_root device "jq -c . /var/lib/goldfish/server-status.json; cat /etc/goldfish/config/desktop.json /etc/goldfish/config/network.json /etc/goldfish/config/device.json" >> "$artifacts/9-update-check.txt" 2>&1 || true
grep -q "Settings of the server applied" "$artifacts/9-update-check.txt" || fail "the update check did not apply the server's settings (9-update-check.txt)"
# For the website: the device's page Server after it took the settings over.
# admin_password is already the new one here, which the device has now too.
gui device goldfish-test-setup "goldfish-device-setup --page server"
sleep 10
site_shot device settings-applied
gui_stop device goldfish-test-setup
vm_ssh device "jq -e '.bookmarks[0].title == \"Schulportal\"' /etc/goldfish/config/desktop.json" > /dev/null ||
    fail "the bookmark did not reach the device (9-update-check.txt)"
vm_ssh device "grep -q 'portal.schule.example' /var/lib/flatpak/extension/org.mozilla.firefox.systemconfig/x86_64/stable/policies/policies.json" ||
    fail "the bookmark is not in the device's Firefox policy"
[ "$(vm_ssh device "sha256sum < /etc/goldfish/config/wallpaper.jpg")" = "$(sha256sum < "$work/wallpaper.png")" ] ||
    fail "the wallpaper did not reach the device"
vm_root device "grep -qx 'ssid=Schule-S2' /etc/NetworkManager/system-connections/goldfish-wifi.nmconnection" ||
    fail "the Wi-Fi name did not reach the device"
printf '%s\n%s\n' "$admin_password" "$wifi_password" | vm_ssh device "sudo -S -p '' bash -c 'read -r p; grep -qxF \"psk=\$p\" /etc/NetworkManager/system-connections/goldfish-wifi.nmconnection'" ||
    fail "the Wi-Fi password of r12-01's connection did not reach the device"
[ "$(vm_ssh device hostname)" = r12-02 ] || fail "the device lost its name"
[ "$(vm_ssh device "sha256sum < /etc/goldfish/config/device.json")" = "$device_json_before" ] || fail "the device's device.json changed (9-update-check.txt)"
[ "$(vm_ssh device "cat /var/lib/goldfish/server-roles.json")" = "$roles_before" ] || fail "the device's roles changed"
vm_ssh device "jq -e '.login == \"screen\" and .role == \"pupil\" and .room == \"r12\" and .number == \"02\" and (has(\"server\") | not)' /etc/goldfish/config/device.json" > /dev/null ||
    fail "the device's room, role or login changed (9-update-check.txt)"
# The admin password: the server's hashes, and it works on the device.
[ "$(admin_hash device)" = "$(admin_hash server)" ] || fail "the device does not have the server's admin password hash"
[ "$(boot_hash device)" = "$(boot_hash server)" ] || fail "the device does not have the server's boot menu hash"
vm_ssh device true || fail "the new admin password does not work for SSH on the device"
[ "$(vm_root device "id -un")" = root ] || fail "the new admin password does not work for sudo on the device"
python3 - "$(boot_hash device)" "$new_main" << 'EOF' || fail "the boot menu hash on the device does not take the new main password"
import hashlib, hmac, sys
_, _, _, rounds, salt, digest = sys.argv[1].split(".")
key = hashlib.pbkdf2_hmac("sha512", sys.argv[2].encode(), bytes.fromhex(salt), int(rounds), len(digest) // 2)
assert hmac.compare_digest(key.hex().upper(), digest.upper()), "the PBKDF2 hash does not match"
print(f"boot menu hash: PBKDF2-SHA512, {rounds} rounds, matches the new main password")
EOF
for vm in server device; do
    found=$(secret_nowhere "$vm" "$new_password" "$new_password")
    [ -z "$found" ] || fail "the plain admin password is in ${found//$'\n'/, } on the $vm VM"
    found=$(secret_nowhere "$vm" "$new_password" "$new_main")
    [ -z "$found" ] || fail "the plain main password is in ${found//$'\n'/, } on the $vm VM"
done
pass "distribution: with the switch off the device got nothing; with it on, bookmark, wallpaper, Wi-Fi name and password and both passwords set on r12-01 reached the device at its update check; its name, room, role and login (screen) stayed; the admin password works on the device for SSH and sudo, its boot menu hash takes the main password; the plain passwords are in no file and no journal of either VM"

# --- 10. A second check transfers nothing --------------------------------------------

log "S2 check 10: a second check"
settings_log="journalctl -u goldfish-server.service --no-pager -o cat | grep -E '^(::ffff:)?${ip[device]} \"GET /v1/settings'"
answers_before=$(vm_root server "$settings_log | wc -l")
mtimes_before=$(vm_ssh device "stat -c '%n %Y' /etc/goldfish/config/*.json /etc/goldfish/config/wallpaper.jpg")
sleep 2
update_check 10-update-check.txt
grep -q "Settings unchanged (ETag" "$artifacts/10-update-check.txt" || fail "the second check did not get 304 (10-update-check.txt)"
vm_root server "$settings_log" > "$artifacts/10-server-log.txt" || true
tail -n +"$((answers_before + 1))" "$artifacts/10-server-log.txt" | grep -q '" 304 ' || fail "the server did not answer 304 (10-server-log.txt)"
! tail -n +"$((answers_before + 1))" "$artifacts/10-server-log.txt" | grep -q '" 200 ' || fail "the server sent the settings again (10-server-log.txt)"
[ "$(vm_ssh device "stat -c '%n %Y' /etc/goldfish/config/*.json /etc/goldfish/config/wallpaper.jpg")" = "$mtimes_before" ] ||
    fail "the second check changed files on the device"
pass "a second check: the server answered 304 (ETag), nothing was transferred or applied (10-server-log.txt)"

# --- 11. Server change that the device does not follow ---------------------------------

announce() { # ADDRESS FINGERPRINT FILE
    vm_root server "/usr/libexec/goldfish/goldfish-apply-setup --server change $1 $2" > "$artifacts/$3" 2>&1 ||
        fail "the change could not be announced ($3)"
    client_report >> "$artifacts/$3" || true
    device_status >> "$artifacts/$3"
}
log "S2 check 11: change to an unreachable server"
announce "${net}.99" "$second_fp" 11-unreachable.txt
[ "$(pairing | jq -r .fingerprint)" = "$server_fp" ] || fail "the device left r12-01 for an unreachable server (11-unreachable.txt)"
device_status | jq -e --arg a "${net}.99" '.change_address == $a and (.change_error | length > 0)' > /dev/null ||
    fail "the device does not record the failed change (11-unreachable.txt)"
log "S2 check 11: change with a wrong fingerprint"
wrong_fp=$(openssl rand -hex 32)
announce "${ip[second]}" "$wrong_fp" 11-wrong-fingerprint.txt
[ "$(pairing | jq -r .fingerprint)" = "$server_fp" ] || fail "the device followed a change with a wrong fingerprint (11-wrong-fingerprint.txt)"
device_status | jq -e '.change_error | test("anderes Zertifikat|another certificate")' > /dev/null ||
    fail "the device does not say that the certificate differs (11-wrong-fingerprint.txt)"
log "S2 check 11: change to r13-01 before it restored the backup"
announce "${ip[second]}" "$second_fp" 11-not-restored.txt
[ "$(pairing | jq -r .fingerprint)" = "$server_fp" ] || fail "the device moved to a server that does not know it (11-not-restored.txt)"
device_status | jq -e '.change_error | test("kennt dieses Gerät nicht|does not know this device")' > /dev/null ||
    fail "the device does not say that the new server does not know it (11-not-restored.txt)"
gui device goldfish-test-setup "goldfish-device-setup --page server"
sleep 10
screenshot device device-setup-change-pending.png
site_shot device change-pending
gui_stop device goldfish-test-setup
gui server goldfish-test-setup "goldfish-device-setup --page server"
sleep 10
screenshot server device-setup-change-announced.png
site_shot server change-announced
gui_stop server goldfish-test-setup
pass "a change announced for an unreachable address, for a wrong fingerprint and for r13-01 before its restore: the device stays with r12-01 and says why (11-*.txt, device-setup-change-pending.png)"

# --- 12. Backup, restore on r13-01, the device moves -------------------------------------

log "S2 check 12: backup on r12-01, restore on r13-01"
vm_root server "/usr/libexec/goldfish/goldfish-apply-setup --server backup" > "$work/backup.tar.gz" 2> "$artifacts/12-backup.txt" ||
    fail "the backup failed (12-backup.txt)"
tar -tzvf "$work/backup.tar.gz" | tee -a "$artifacts/12-backup.txt"
# The listing goes into a variable first: grep -q ends at its match, and tar
# writing on into the closed pipe failed the pipeline (pipefail) although the
# device list was there (build 50507535470).
backup_listing=$(tar -tzf "$work/backup.tar.gz") || fail "the backup cannot be listed (12-backup.txt)"
grep -qx server/devices.json <<< "$backup_listing" || fail "the backup has no device list (12-backup.txt)"
tar -tzf "$work/backup.tar.gz" | grep -qx settings/desktop.json || fail "the backup has no settings (12-backup.txt)"
! tar -tzf "$work/backup.tar.gz" | grep -E 'server\.json|device\.json|\.key|\.crt' || fail "the backup holds server.json, device.json or a key (12-backup.txt)"
! tar -xzOf "$work/backup.tar.gz" | grep -qF -e "$new_password" -e "$new_main" || fail "the backup holds a plain password"
! tar -xzOf "$work/backup.tar.gz" | grep -qF -e "$pairing_key" || fail "the backup holds the pairing key"
vm_ssh_old() { local admin_password=$old_password; vm_ssh "$@"; }
vm_ssh_old second "cat > /tmp/goldfish-backup.tar.gz" < "$work/backup.tar.gz"
vm_root_as "$old_password" second "/usr/libexec/goldfish/goldfish-apply-setup --server restore < /tmp/goldfish-backup.tar.gz; status=\$?; rm -f /tmp/goldfish-backup.tar.gz; exit \$status" > "$artifacts/12-restore.txt" 2>&1 ||
    fail "the restore on r13-01 failed (12-restore.txt)"
for _ in $(seq 30); do vm_ssh second "ss -ltn | grep -q ':47110 '" && break; sleep 2; done
[ "$(vm_ssh second hostname)" = r13-01 ] || fail "r13-01 lost its name in the restore"
[ "$(vm_ssh second cat /var/lib/goldfish-server/fingerprint)" = "$second_fp" ] || fail "r13-01's certificate changed in the restore"
[ "$(admin_hash second)" = "$(admin_hash server)" ] || fail "r13-01 does not have the admin password of the backup"
dev_id=$(vm_root device "python3 -c 'import sys; sys.path.insert(0, \"/usr/lib/goldfish\"); import goldfish_server as s; print(s.device_id())'")
vm_root second "jq -e --arg id '$dev_id' '.[\$id].token_sha256 | length == 64' /var/lib/goldfish-server/devices.json" > /dev/null ||
    fail "r13-01 does not have the device's token after the restore (12-restore.txt)"
vm_ssh second "jq -e '.bookmarks[0].title == \"Schulportal\"' /etc/goldfish/config/desktop.json && jq -e '.distribute == true' /var/lib/goldfish-server/settings.json" > /dev/null ||
    fail "r13-01 does not have the settings of the backup (12-restore.txt)"
log "S2 check 12: the change announced again"
announce "${ip[second]}" "$second_fp" 12-change.txt
paired=$(pairing)
echo "$paired" >> "$artifacts/12-change.txt"
jq -e --arg fp "$second_fp" --arg a "${ip[second]}" '.name == "r13-01" and .fingerprint == $fp and .address == $a' <<< "$paired" > /dev/null ||
    fail "the device did not move to r13-01 (12-change.txt)"
vm_root second "printf '%s\n' '{\"command\": \"devices\"}' | /usr/libexec/goldfish-server/goldfish-server-admin | tail -n 1" > "$artifacts/12-second-devices.json"
jq -e '.devices[] | select(.name == "r12-02" and (.last_seen | length > 0))' "$artifacts/12-second-devices.json" > /dev/null ||
    fail "r13-01 has no report of the device (12-second-devices.json)"
client_report > "$artifacts/12-after.txt" || fail "the device's report to r13-01 failed (12-after.txt)"
grep -q "Reported to ${ip[second]}" "$artifacts/12-after.txt" || fail "the device does not report to r13-01 (12-after.txt)"
grep -q "Settings of the server: nothing changed\|Settings unchanged" "$artifacts/12-after.txt" ||
    fail "the same settings of r13-01 were applied again (12-after.txt)"
gui device goldfish-test-setup "goldfish-device-setup --page server"
sleep 10
screenshot device device-setup-after-change.png
site_shot device after-change
gui_stop device goldfish-test-setup
pass "backup on r12-01 (settings and device list, without server.json, keys and plain passwords), restore on r13-01 (keeps its name and certificate), change announced: the device moved to r13-01, reports there and keeps its settings (12-*.txt, device-setup-after-change.png)"

# --- 13. The device removed on r13-01 ----------------------------------------------------

log "S2 check 13: the device removed on r13-01 as lost"
second_admin() { # JSON: one command of the app Schulserver on r13-01
    vm_root second "printf '%s\n' '$1' | /usr/libexec/goldfish-server/goldfish-server-admin | tail -n 1"
}
second_admin "{\"command\": \"remove_device\", \"id\": \"${dev_id}\", \"lost\": true}" > "$artifacts/13-remove.json"
jq -e '.ok and .name == "r12-02"' "$artifacts/13-remove.json" > /dev/null || fail "the device could not be removed (13-remove.json)"
second_admin '{"command": "devices"}' | jq -e '[.devices[].name] | index("r12-02") == null' > /dev/null || fail "the removed device is still listed"
second_admin '{"command": "rekey"}' > "$artifacts/13-steps.json"
jq -e '.active and .devices == ["r12-02"] and (.steps | length > 0) and all(.steps[]; .done == false)' "$artifacts/13-steps.json" > /dev/null ||
    fail "the steps after a lost device do not begin (13-steps.json)"
client_report > "$artifacts/13-refused.txt" || true
! grep -q "Reported to ${ip[second]}" "$artifacts/13-refused.txt" || fail "the removed device still reports to r13-01 (13-refused.txt)"
vm_ssh second "cat > /tmp/goldfish-backup.tar.gz" < "$work/backup.tar.gz"
vm_root second "/usr/libexec/goldfish/goldfish-apply-setup --server restore < /tmp/goldfish-backup.tar.gz; status=\$?; rm -f /tmp/goldfish-backup.tar.gz; exit \$status" > "$artifacts/13-restore.txt" 2>&1 ||
    fail "the restore after the removal failed (13-restore.txt)"
for _ in $(seq 30); do vm_ssh second "ss -ltn | grep -q ':47110 '" && break; sleep 2; done
vm_root second "jq -e --arg id '$dev_id' 'has(\$id) | not' /var/lib/goldfish-server/devices.json" > /dev/null ||
    fail "the restore brought the removed device back (13-restore.txt)"
second_admin '{"command": "rekey_finish"}' | jq -e .ok > /dev/null || fail "the steps could not be ended"
printf '%s\n%s\n' "$admin_password" "$main_password" |
    vm_ssh device "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup --pair-server ${ip[second]} ${second_fp}" > "$artifacts/13-pair.txt" 2>&1 ||
    fail "the removed device could not be paired again (13-pair.txt)"
client_report > "$artifacts/13-again.txt" || fail "the device paired again does not report (13-again.txt)"
grep -q "Reported to ${ip[second]}" "$artifacts/13-again.txt" || fail "the device paired again does not report to r13-01 (13-again.txt)"
pass "a removed device is refused at once, the steps with the school's secrets begin, an older backup does not bring it back, paired again it reports (13-*)"
