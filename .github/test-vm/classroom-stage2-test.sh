# shellcheck shell=bash disable=SC2154 # artifacts, here, work: set by run-test.sh; cr_*: classroom-test.sh
# VM test of stage 2 of the classroom management (classroom/): what only a
# real system shows. Sourced by classroom-test.sh, which runs these checks
# with run_check after 32e and before 32f (the device is still a pupil device
# with classroom.json). The container test (classroom/tests/stage2-checks.sh)
# checks the rest: messages, the app, signs, Wake-on-LAN packets, the menu.
#
#   check 32h internet block: firewalld's policy in the runtime only; the
#             internet (IPv4 and IPv6) is rejected, the network of the room
#             (the controlling device, DNS of the network) still works;
#             schule cannot lift it; a reload of firewalld does not lift it;
#             the pupil sees "Internet gesperrt" in Quick Settings
#   check 32i drive lock: a drive of "Meine Dateien" (Samba of check 30)
#             mounted as schule is disconnected; the sign-in window says
#             "Die Laufwerke sind gerade gesperrt." (only with section netdrives)
#   check 32j signs: schule raises a sign, the controlling device gets it;
#             the user of "Meine Dateien" (SetUser, only schule) too
#   check 32k restart from the controlling device while a program of schule
#             blocks shutting down (inhibitor): the device restarts at once;
#             afterwards no block and no lock (runtime only); Wake-on-LAN is
#             configured for wired connections (NetworkManager); the VM's
#             virtio network card itself has no Wake-on-LAN.
# Switching off is not tried here (it would end the run): the container test
# checks the command, the spike (C5) the effect.

cr_policy=goldfish-classroom-nointernet
cr_prop() { vm_ssh "busctl get-property ${cr_bus} $1"; }
cr_curl() { # url [-6]
    vm_ssh "curl ${2:-} -s -o /dev/null -w '%{http_code}' --max-time 10 '$1'" || true
}

cr_32h() {
    log "check 32h: internet block"
    wake_screen
    before=$(cr_curl https://example.org)
    cr_peer classroom-block wait:2 'send:{"cmd":"internet","on":true}' wait:9
    [ "$(cr_prop InternetBlocked)" = "b true" ] || fail "InternetBlocked is not true after the block (classroom-block.txt)"
    v4=$(cr_curl https://example.org)
    v6=$(cr_curl https://example.org -6)
    dns=$(vm_ssh "getent hosts example.org | head -n 1" || true)
    vm_root "firewall-cmd --info-policy ${cr_policy}; firewall-cmd --permanent --policy ${cr_policy} --query-disable;
        ls -la /etc/firewalld/policies; nft list ruleset | grep -n -A12 'nointernet' | head -n 60" \
        > "$artifacts/classroom-block-firewall.txt" 2>&1 || true
    echo "before: ${before}; blocked: IPv4 ${v4}, IPv6 ${v6}; DNS: ${dns}" | tee "$artifacts/classroom-block.txt.summary"
    [ "$before" = 200 ] || echo "(the VM reached example.org with ${before} before the block)"
    [ "$v4" = 000 ] || fail "with the block the VM still reaches https://example.org over IPv4 (${v4})"
    [ "$v6" = 000 ] || fail "with the block the VM still reaches https://example.org over IPv6 (${v6})"
    # The room's network keeps working: the controlling device's connection
    # holds and reports the block, and a large view comes through.
    grep -q '"internet": true' "$artifacts/classroom-block.txt" ||
        fail "the controlling device got no state with the block (the room's network must keep working; classroom-block.txt)"
    view=$(cr_view classroom-block-view watch 4)
    cr_view_ok "$view" "s['width'] > 0 and s['updates'] >= 1" ||
        fail "no large view while the internet is blocked (classroom-block-view.txt)"
    [ "$(vm_root "firewall-cmd --permanent --policy ${cr_policy} --query-disable")" = yes ] ||
        fail "the block is in the permanent configuration"
    [ -z "$(vm_root "ls /etc/firewalld/policies")" ] || fail "/etc/firewalld/policies has files after the block"
    refused=$(as_schule "firewall-cmd --policy ${cr_policy} --add-disable 2>&1; busctl set-property ${cr_bus} InternetBlocked b false 2>&1" || true)
    echo "$refused" > "$artifacts/classroom-block-schule.txt"
    [ "$(vm_root "firewall-cmd --policy ${cr_policy} --query-disable")" = no ] || fail "schule lifted the block (classroom-block-schule.txt)"
    vm_root "firewall-cmd -q --reload"
    sleep 6
    [ "$(vm_root "firewall-cmd --policy ${cr_policy} --query-disable")" = no ] ||
        fail "a reload of firewalld lifted the block (goldfish-classroomd did not put it back)"
    sleep 2
    cr_quick_settings classroom-blocked-indicator.png | grep -q "Internet gesperrt" ||
        fail "Quick Settings do not say \"Internet gesperrt\" (classroom-blocked-indicator.png)"
    cr_peer classroom-unblock wait:2 'send:{"cmd":"internet","on":false}' wait:4
    [ "$(cr_prop InternetBlocked)" = "b false" ] || fail "InternetBlocked is still true after unblocking"
    after=$(cr_curl https://example.org)
    [ "$after" = "$before" ] || fail "after unblocking https://example.org answers ${after}, before it was ${before}"
    pass "check 32h: block in firewalld's runtime only; internet rejected (IPv4 ${v4}, IPv6 ${v6}), the controlling device's connection and a large view still worked, DNS: ${dns:-none}; schule cannot lift it, a reload does not; \"Internet ist gesperrt\" in the taskbar; unblocked: ${after} (classroom-block*.txt, classroom-blocked-indicator.png)"
}

# My files with the test servers of the section netdrives, and without again.
cr_drives_on() {
    sudo systemctl start smbd
    vm_root "grep -q ' schulserver\$' /etc/hosts || echo '10.0.2.2 schulserver' >> /etc/hosts
        printf '%s\n' '${nd_config}' > /etc/goldfish/config/netdrives.json
        systemctl --user --machine=schule@.host start goldfish-netdrives.service"
    for _ in $(seq 20); do
        vm_root "systemctl --user --machine=schule@.host is-active goldfish-netdrives.service" > /dev/null && return 0
        sleep 1
    done
    vm_root "systemctl --user --machine=schule@.host status goldfish-netdrives.service" > "$artifacts/classroom-drives-service.txt" 2>&1 || true
    return 1
}
cr_drives_off() {
    as_schule "gio mount -u smb://schulserver/tausch" > /dev/null 2>&1 || true
    vm_root "rm -f /etc/goldfish/config/netdrives.json && sed -i '/ schulserver\$/d' /etc/hosts &&
        systemctl --user --machine=schule@.host stop goldfish-netdrives.service" > /dev/null 2>&1 || true
    sudo systemctl stop smbd > /dev/null 2>&1 || true
}

cr_32i() {
    log "check 32i: drive lock (\"Meine Dateien\")"
    if ! section netdrives; then
        echo "section netdrives did not run (no Samba server): only the property is checked"
        cr_peer classroom-drives wait:2 'send:{"cmd":"drives","on":true}' wait:2
        [ "$(cr_prop DrivesLocked)" = "b true" ] || fail "DrivesLocked is not true"
        cr_peer classroom-drives-off wait:2 'send:{"cmd":"drives","on":false}' wait:2
        pass "check 32i: DrivesLocked follows the controlling device (no Samba server in this run)"
        return 0
    fi
    # The section netdrives ended as a device without the file and stopped
    # the Samba server: both come back for this check, and go again after it.
    cr_drives_on || fail "goldfish-netdrives.service did not start for the drive lock (classroom-drives-service.txt)"
    # A drive mounted by schule as Files would do it (not through the window).
    as_schule "python3 -I - <<'PY'
from gi.repository import Gio, GLib
loop = GLib.MainLoop()
op = Gio.MountOperation()
op.set_username('${nd_user}'); op.set_domain('GOLDTEST'); op.set_password('${nd_password}')
op.set_password_save(Gio.PasswordSave.NEVER)
op.connect('ask-password', lambda o, *a: o.reply(Gio.MountOperationResult.HANDLED))
f = Gio.File.new_for_uri('smb://schulserver/tausch')
def done(src, res):
    try:
        src.mount_enclosing_volume_finish(res); print('mounted')
    except GLib.Error as e:
        print('not mounted:', e.message)
    loop.quit()
f.mount_enclosing_volume(Gio.MountMountFlags.NONE, op, None, done)
GLib.timeout_add_seconds(30, loop.quit)
loop.run()
PY" > "$artifacts/classroom-drives-mount.txt" 2>&1 || true
    mounted_before=$(nd_mounts)
    cr_peer classroom-drives wait:2 'send:{"cmd":"drives","on":true}' wait:6
    mounted_locked=$(nd_mounts)
    as_schule "gdbus call ${nd_bus} --method ${nd_iface}.ShowSignIn" > /dev/null 2>&1 || true
    sleep 3
    screenshot classroom-drives-locked.png
    # Read above the taskbar as well: on the whole screen the nine dots of
    # the start button can throw tesseract's page layout off, and then it
    # reads nothing of the window (run 50708978969, attempt 2). A file of
    # its own: ocr() writes its enlarged whole screen to $work/ocr.png.
    shown=$(ocr classroom-drives-locked.png)
    image_tool enlarge-box "$artifacts/classroom-drives-locked.png" "$work/ocr-above-taskbar.png" 0 0 1920 1032
    shown+=$'\n'$(tesseract "$work/ocr-above-taskbar.png" - -l deu+eng 2> /dev/null | tee "$artifacts/classroom-drives-locked-above-taskbar.txt")
    press esc
    cr_peer classroom-drives-off wait:2 'send:{"cmd":"drives","on":false}' wait:3
    cr_drives_off
    echo "mounted before: ${mounted_before:-none}; while locked: ${mounted_locked:-none}" | tee "$artifacts/classroom-drives.txt"
    [ -n "$mounted_before" ] || fail "the test could not mount smb://schulserver/tausch as schule (classroom-drives-mount.txt)"
    [ -z "$mounted_locked" ] || fail "the drive is still mounted while locked (classroom-drives.txt)"
    grep -q "gesperrt" <<< "$shown" || fail "the sign-in window does not say that the drives are locked (classroom-drives-locked.png)"
    [ "$(cr_prop DrivesLocked)" = "b false" ] || fail "DrivesLocked is still true after unlocking"
    pass "check 32i: locked, the drive mounted by schule was disconnected and the sign-in window says \"Die Laufwerke sind gerade gesperrt.\"; unlocked again (classroom-drives.txt, classroom-drives-locked.png)"
}

cr_32j() {
    log "check 32j: signs"
    cr_peer classroom-signs wait:4 wait:4 &
    peer=$!
    sleep 3
    as_schule "busctl call ${cr_bus} SetSign s question" > "$artifacts/classroom-signs-schule.txt" 2>&1 ||
        fail "schule could not raise a sign (classroom-signs-schule.txt)"
    wait "$peer" || true
    grep -q '"sign": "question"' "$artifacts/classroom-signs.txt" || fail "the controlling device did not get the sign (classroom-signs.txt)"
    sleep 2
    [ "$(cr_prop Sign)" = 's ""' ] || fail "the sign stayed after the controlling device went away"
    # Who is signed in to "Meine Dateien" (netdrives calls SetUser), for
    # the tile in the teacher's overview; only schule may say it.
    as_schule "busctl call ${cr_bus} SetUser s anna" > "$artifacts/classroom-user-schule.txt" 2>&1 ||
        fail "schule could not set the user (classroom-user-schule.txt)"
    vm_root "busctl call ${cr_bus} SetUser s mallory" >> "$artifacts/classroom-user-schule.txt" 2>&1 &&
        fail "root (not schule) could set the user"
    cr_peer classroom-user wait:3 || true
    as_schule "busctl call ${cr_bus} SetUser s ''" > /dev/null 2>&1 || true
    grep -q '"user": "anna"' "$artifacts/classroom-user.txt" || fail "the controlling device did not get the user (classroom-user.txt)"
    pass "check 32j: schule raised \"Frage\", the controlling device got it; gone when it disconnected; the user of \"Meine Dateien\" reaches the controlling device, only schule can set it (classroom-signs.txt, classroom-user.txt)"
}

cr_32k() {
    log "check 32k: restart from the controlling device despite an inhibitor; nothing survives it"
    cr_peer classroom-before-restart wait:2 'send:{"cmd":"internet","on":true}' 'send:{"cmd":"drives","on":true}' \
        'send:{"cmd":"storage","on":true}' 'send:{"cmd":"media","on":true}' wait:8
    [ "$(cr_prop InternetBlocked)" = "b true" ] && [ "$(cr_prop DrivesLocked)" = "b true" ] &&
        [ "$(cr_prop StorageBlocked)" = "b true" ] && [ "$(cr_prop MediaBlocked)" = "b true" ] ||
        fail "the blocks were not on before the restart"
    # In schule's user manager, so that polkit sees schule's active seat
    # session (a shell started over SSH may not take a shutdown inhibitor).
    in_session goldfish-test-inhibit systemd-inhibit --what=shutdown --mode=block --who=test --why=test sleep 900
    for _ in $(seq 10); do vm_root "systemd-inhibit --list" | grep -q "test" && break; sleep 1; done
    vm_root "systemd-inhibit --list" > "$artifacts/classroom-inhibitors.txt" 2>&1 || true
    grep -q "test" "$artifacts/classroom-inhibitors.txt" || fail "the test's inhibitor is not there (classroom-inhibitors.txt)"
    old=$(boot_id)
    started=$SECONDS
    cr_peer classroom-restart wait:1 'send:{"cmd":"power","action":"reboot"}' wait:3 || true
    grep -q '"type": "power"' "$artifacts/classroom-restart.txt" || fail "the device did not answer the restart (classroom-restart.txt)"
    wait_for_ssh "$old"
    wait_for_desktop
    took=$((SECONDS - started))
    # /tmp of the VM is empty after the restart: the probes for the checks after this one.
    vm_ssh "cat > /tmp/classroom-probe.py" < "$here/classroom-probe.py"
    vm_ssh "cat > /tmp/rfb-probe.py" < "$here/../../classroom/tests/rfb-probe.py"
    vm_ssh "cat > /tmp/typing-window.py" < "$here/../../classroom/tests/typing-window.py"
    sleep 10
    {
        vm_root "firewall-cmd --policy ${cr_policy} --query-disable; busctl get-property ${cr_bus} InternetBlocked; busctl get-property ${cr_bus} DrivesLocked;
            busctl get-property ${cr_bus} StorageBlocked; busctl get-property ${cr_bus} MediaBlocked; ls -la /run/polkit-1/rules.d /run/udev/rules.d"
        vm_root "NetworkManager --print-config | grep -A2 goldfish-classroom-wol"
        vm_root "for c in \$(nmcli -t -f UUID,TYPE connection show | awk -F: '\$2==\"802-3-ethernet\" {print \$1}'); do nmcli -f connection.id,802-3-ethernet.wake-on-lan connection show \$c; done"
        vm_root "for d in /sys/class/net/e*; do echo \$d; ethtool \$(basename \$d) 2>&1 | grep -i wake; done"
    } > "$artifacts/classroom-after-restart.txt" 2>&1 || true
    [ "$(vm_root "firewall-cmd --policy ${cr_policy} --query-disable")" = yes ] || fail "the internet block survived the restart"
    [ "$(cr_prop InternetBlocked)" = "b false" ] && [ "$(cr_prop DrivesLocked)" = "b false" ] ||
        fail "block or lock reported after the restart (classroom-after-restart.txt)"
    [ "$(cr_prop StorageBlocked)" = "b false" ] && [ "$(cr_prop MediaBlocked)" = "b false" ] &&
        vm_root "test ! -e ${cr_storage_rule} && test ! -e ${cr_media_rule}" ||
        fail "the block for removable storage or media devices survived the restart (classroom-after-restart.txt)"
    [ "$(polkit_check org.freedesktop.udisks2.filesystem-mount --detail drive.removable true)" = yes ] ||
        fail "polkit still refuses schule a removable drive after the restart"
    grep -q "ethernet.wake-on-lan=64" "$artifacts/classroom-after-restart.txt" ||
        fail "NetworkManager has no Wake-on-LAN default for wired connections (classroom-after-restart.txt)"
    pass "check 32k: the device restarted at once despite schule's inhibitor (back after ${took} s); no block (internet, network drives, removable storage, media devices) and no lock afterwards; NetworkManager's default for wired connections is Wake-on-LAN magic (classroom-after-restart.txt)"
}
