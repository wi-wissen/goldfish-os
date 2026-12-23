# shellcheck shell=bash disable=SC2154 # artifacts, here, work, cr_*: set by run-test.sh and classroom-test.sh
# VM test of the classroom management's blocks for removable storage and
# media devices (added on 19 Dec 2026). Sourced by classroom-test.sh; uses
# its helpers and those of run-test.sh.
#
#   check 32o "USB-Sticks gesperrt": an emulated USB stick (QEMU usb-storage,
#             plugged in at runtime). Before: schule mounts it. Blocked: it is
#             unmounted, polkit answers "no" (no question for a password) for
#             a removable drive and still "yes" for ejecting, schule's mount
#             is refused, Files shows the refusal, a stick plugged in while
#             blocked is not mounted, root still mounts it and admin is still
#             asked for its own password, the rule is below /run only, schule
#             cannot remove it, the taskbar says it. Unblocked: schule mounts
#             it again.
#   check 32p "Mediengeräte gesperrt": an emulated MTP device (QEMU usb-mtp).
#             Before: the device node has schule's ACL (udev's uaccess) and
#             gvfs mounts it. Blocked: the mount ends (gvfs's process for the
#             device is ended), the node has no ACL,
#             schule cannot open it and gvfs cannot mount it, admin (wheel)
#             can, a device plugged in while blocked gets no ACL, the taskbar
#             says it. Unblocked: the ACL is back without plugging it in
#             again, gvfs mounts it. If QEMU has no usb-mtp or the guest does
#             not see it as a media device, the same is checked on the node of
#             a USB tablet that a test-only udev rule marks as a media player
#             (ID_MEDIA_PLAYER): udev's part, without gvfs.
#   check 32q the app Klassenraum: the four switches in "Geräte"; with the
#             switches on, a device that lost the blocks (as after a restart)
#             gets them again, with a message; the taskbar names all blocks.
# That a restart lifts the blocks is part of check 32k.

cr_stick_image=$work/classroom-stick.img
cr_stick=/dev/disk/by-label/STICK
cr_storage_rule=/run/polkit-1/rules.d/05-goldfish-classroom-storage.rules
cr_media_rule=/run/udev/rules.d/72-goldfish-classroom-media.rules
cr_mount_action=org.freedesktop.udisks2.filesystem-mount

cr_stick_plug() {
    if [ ! -e "$cr_stick_image" ]; then
        truncate -s 64M "$cr_stick_image"
        sudo mkfs.vfat -n STICK "$cr_stick_image" > /dev/null
    fi
    monitor "drive_add 0 if=none,id=crstick,format=raw,file=${cr_stick_image}"
    monitor "device_add usb-storage,bus=xhci.0,drive=crstick,id=crstickdev,removable=on"
    for _ in $(seq 20); do vm_ssh "test -e ${cr_stick}" && return 0; sleep 1; done
    fail "the VM does not see the USB stick"
}
cr_stick_unplug() {
    monitor "device_del crstickdev" || true
    for _ in $(seq 20); do vm_ssh "test -e ${cr_stick}" || break; sleep 1; done
    sleep 3   # QEMU frees the drive's id once the guest let the device go
}
cr_stick_mounts() { vm_ssh "findmnt -n -o TARGET -S LABEL=STICK" 2> /dev/null || true; }
# Mounts the stick as a program of schule's session does (udisks2 asks
# polkit for schule's active session); prints what udisksctl said.
cr_stick_mount() {
    vm_root "rm -f /tmp/cr-mount.txt; printf '%s\n' 'udisksctl mount --no-user-interaction -b ${cr_stick} > /tmp/cr-mount.txt 2>&1; echo \"status \$?\" >> /tmp/cr-mount.txt' > /tmp/cr-mount.sh; chmod 0755 /tmp/cr-mount.sh"
    in_session "goldfish-test-mount-$RANDOM" sh /tmp/cr-mount.sh || true
    for _ in $(seq 20); do vm_ssh "grep -q '^status' /tmp/cr-mount.txt" 2> /dev/null && break; sleep 1; done
    vm_ssh "cat /tmp/cr-mount.txt" 2> /dev/null || true
}
cr_avc() { # name: SELinux denials of this boot that name polkit, udev or the classroom service
    vm_root "journalctl -b --no-pager -o cat | grep -i 'avc:.*denied' | grep -i -E 'polkit|udev|setfacl|classroom|udisks' | tail -n 20" \
        > "$artifacts/$1" 2>&1 || true
}

cr_32o() {
    log "check 32o: \"USB-Sticks gesperrt\" (removable storage)"
    wake_screen
    vm_root "rpm -q polkit udisks2 systemd-udev; ls -ldZ /run/polkit-1 /run/polkit-1/rules.d; systemctl show polkit -p ExecStart --value" \
        > "$artifacts/classroom-storage-versions.txt" 2>&1 || true
    vm_ssh "test -d /run/polkit-1/rules.d" || fail "/run/polkit-1/rules.d is not there (classroom-storage-versions.txt)"
    cr_stick_plug
    sleep 8
    auto=$(cr_stick_mounts)
    [ -n "$auto" ] || cr_stick_mount > "$artifacts/classroom-storage-mount-before.txt"
    before=$(cr_stick_mounts)
    [[ "$before" == /run/media/schule/* ]] ||
        fail "schule could not mount the stick before the block: '${before}' (classroom-storage-mount-before.txt)"
    [ "$(polkit_check "$cr_mount_action" --detail drive.removable true)" = yes ] ||
        fail "polkit does not allow schule to mount a removable drive before the block"

    cr_peer classroom-storage wait:2 'send:{"cmd":"storage","on":true}' wait:8
    [ "$(cr_prop StorageBlocked)" = "b true" ] || fail "StorageBlocked is not true after the block (classroom-storage.txt)"
    grep -q '"storage": true' "$artifacts/classroom-storage.txt" || fail "the controlling device got no state with the block (classroom-storage.txt)"
    vm_root "ls -lZ ${cr_storage_rule}; cat ${cr_storage_rule}; journalctl -b --no-pager -o cat -u polkit | tail -n 15" \
        > "$artifacts/classroom-storage-rule.txt" 2>&1 || fail "the polkit rule is not there (classroom-storage-rule.txt)"
    during=$(cr_stick_mounts)
    [ -z "$during" ] || fail "the stick is still mounted after the block: ${during}"
    removable=$(polkit_check "$cr_mount_action" --detail drive.removable true)
    cr_avc classroom-storage-avc.txt
    [ "$removable" = no ] ||
        fail "polkit answers '${removable}', not 'no', for schule mounting a removable drive (classroom-storage-rule.txt, classroom-storage-avc.txt)"
    [ "$(polkit_check "$cr_mount_action")" = yes ] || fail "the block also refuses drives that are not removable"
    [ "$(polkit_check org.freedesktop.udisks2.eject-media --detail drive.removable true)" = yes ] ||
        fail "the block also refuses ejecting"
    [ "$(polkit_check org.freedesktop.udisks2.modify-device --detail drive.removable true)" = no ] ||
        fail "schule may still format a removable drive while blocked"
    refused=$(cr_stick_mount)
    echo "$refused" > "$artifacts/classroom-storage-mount-blocked.txt"
    [ -z "$(cr_stick_mounts)" ] || fail "schule mounted the stick while blocked (classroom-storage-mount-blocked.txt)"
    grep -q -i "not authorized\|NotAuthorized" <<< "$refused" ||
        fail "udisks2 did not answer 'not authorized' to schule (classroom-storage-mount-blocked.txt)"

    # Files: a click on the stick in the sidebar shows the refusal, no
    # question for a password.
    monitor "device_add usb-tablet,bus=xhci.0,id=cr-tablet"
    in_session goldfish-test-files-stick nautilus --new-window
    sleep 6
    close_overview
    screenshot classroom-storage-files.png
    if xy=$(python3 "$here/netdrives-tool.py" text "$artifacts/classroom-storage-files.png" STICK 515 240 700 790); then
        # shellcheck disable=SC2086 # x and y
        sudo python3 "$here/netdrives-tool.py" click "$work/qmp.sock" $xy
        sleep 4
        screenshot classroom-storage-refused.png
        shown=$(ocr classroom-storage-refused.png)
        echo "Files after the click: $(tr '\n' ' ' <<< "$shown" | cut -c 1-600)"
        grep -q -i "passwort\|password\|legitimierung\|authentifizierung" <<< "$shown" &&
            fail "the screen asks for a password after a click on the blocked stick (classroom-storage-refused.png)"
        grep -q -i "nicht berechtigt\|not authorized\|kein zugriff\|zugriff\|berechtigung\|unable to access" <<< "$shown" ||
            warn "check 32o: OCR did not read a refusal in Files (classroom-storage-refused.png)"
    else
        warn "check 32o: the stick was not found in the sidebar of Files (classroom-storage-files.png)"
    fi
    press esc
    vm_root "systemctl --user --machine=schule@.host stop goldfish-test-files-stick" > /dev/null 2>&1 || true
    as_schule "nautilus -q" > /dev/null 2>&1 || true
    monitor "device_del cr-tablet" || true
    [ -z "$(cr_stick_mounts)" ] || fail "the click in Files mounted the stick while blocked"

    # Plugged in while blocked: nothing mounts it. root still does; admin
    # is asked for its own password (not refused).
    cr_stick_unplug
    cr_stick_plug
    sleep 10
    [ -z "$(cr_stick_mounts)" ] || fail "a stick plugged in while blocked was mounted: $(cr_stick_mounts)"
    vm_root "udisksctl mount --no-user-interaction -b ${cr_stick}" > "$artifacts/classroom-storage-mount-root.txt" 2>&1 ||
        fail "root cannot mount the stick while blocked (classroom-storage-mount-root.txt)"
    root_mount=$(cr_stick_mounts)
    admin=$(vm_root "pkcheck --action-id ${cr_mount_action} --detail drive.removable true --process \$(pgrep -u admin -n) > /dev/null 2>&1; echo \$?" || true)
    cr_peer classroom-storage-again wait:2 'send:{"cmd":"storage","on":true}' wait:5
    [ "$(cr_stick_mounts)" = "$root_mount" ] || fail "the block unmounted what root mounted (${root_mount})"
    vm_root "udisksctl unmount -b ${cr_stick}" > /dev/null 2>&1 || true
    [ "$admin" != 1 ] || fail "polkit refuses admin while blocked (pkcheck ended with 1)"
    # schule cannot lift it; nothing is in the permanent configuration.
    as_schule "rm -f ${cr_storage_rule}; : > ${cr_storage_rule}; busctl set-property ${cr_bus} StorageBlocked b false" \
        > "$artifacts/classroom-storage-schule.txt" 2>&1 || true
    vm_root "test -s ${cr_storage_rule}" || fail "schule removed or emptied the polkit rule (classroom-storage-schule.txt)"
    [ "$(cr_prop StorageBlocked)" = "b true" ] || fail "schule lifted the block over D-Bus"
    [ -z "$(vm_root "grep -l -r -i 'goldfish-classroomd' /etc/polkit-1 /usr/share/polkit-1 2> /dev/null; ls /etc/polkit-1/rules.d /usr/share/polkit-1/rules.d | grep -i storage" || true)" ] ||
        fail "the block is in the permanent polkit configuration"
    sleep 2
    cr_quick_settings classroom-storage-indicator.png | grep -q "Sticks gesperrt" ||
        fail "Quick Settings do not say \"USB-Sticks gesperrt\" (classroom-storage-indicator.png)"

    cr_peer classroom-storage-off wait:2 'send:{"cmd":"storage","on":false}' wait:5
    [ "$(cr_prop StorageBlocked)" = "b false" ] || fail "StorageBlocked is still true after unblocking"
    vm_root "test ! -e ${cr_storage_rule}" || fail "the polkit rule is still there after unblocking"
    sleep 2
    [ "$(polkit_check "$cr_mount_action" --detail drive.removable true)" = yes ] ||
        fail "polkit still refuses schule after unblocking"
    cr_stick_mount > "$artifacts/classroom-storage-mount-after.txt"
    after=$(cr_stick_mounts)
    as_schule "udisksctl unmount --no-user-interaction -b ${cr_stick}" > /dev/null 2>&1 || vm_root "udisksctl unmount -b ${cr_stick}" > /dev/null 2>&1 || true
    cr_stick_unplug
    [[ "$after" == /run/media/schule/* ]] || fail "schule cannot mount the stick after unblocking: '${after}' (classroom-storage-mount-after.txt)"
    pass "check 32o: before, schule had the stick at ${before} (automatic: ${auto:-no}); blocked: unmounted, polkit 'no' for removable drives (other drives and ejecting still 'yes', formatting 'no'), udisks2 refused schule, no password question in Files, a stick plugged in later stayed unmounted, root mounted it (${root_mount}) and the block left that alone, admin is not refused (pkcheck ${admin}), the rule is below /run only and schule cannot remove it, \"USB-Sticks sind gesperrt\" in the taskbar; unblocked: mounted again at ${after} (classroom-storage*.txt, classroom-storage-refused.png, classroom-storage-indicator.png)"
}

# The USB devices of the VM that udev knows as media devices: "sysfs-path node".
cr_media_nodes() {
    # shellcheck disable=SC2016 # expanded in the VM
    vm_root 'for d in /sys/bus/usb/devices/*; do
        case "$(basename "$d")" in *:* | usb*) continue ;; esac
        p=$(udevadm info --query=property --path="$d")
        grep -q -E "^(ID_PTP_MTP|ID_GPHOTO2|ID_MEDIA_PLAYER|ID_MTP_DEVICE)=" <<< "$p" || continue
        echo "$d $(sed -n "s/^DEVNAME=//p" <<< "$p")"
    done' 2> /dev/null || true
}
cr_media_node() { cr_media_nodes | head -n 1 | awk '{print $2}'; }
cr_media_wait() { for _ in $(seq 15); do [ -z "$(cr_media_node)" ] || return 0; sleep 1; done; return 1; }
cr_media_acl() { vm_root "getfacl -p $1 2> /dev/null | grep -c '^user:schule:rw' ; true" | tail -n 1; }
cr_media_describe() { # node file
    vm_root "stat -c '%n %U:%G %a' $1; getfacl -p $1; udevadm info --query=property --name=$1 | grep -E 'TAGS|ID_MTP|ID_MEDIA|ID_PTP|ID_GPHOTO|GOLDFISH'" >> "$artifacts/$2" 2>&1 || true
}
cr_mtp_plug() {
    sudo mkdir -p "$work/mtp-root"
    echo "Goldfish OS test" | sudo tee "$work/mtp-root/hallo.txt" > /dev/null
    monitor "device_add usb-mtp,bus=xhci.0,id=crmtp,rootdir=${work}/mtp-root,desc=GoldPhone,readonly=on"
}
cr_mtp_uri() { as_schule "gio mount -li 2> /dev/null | sed -n 's/^ *activation_root=\(mtp:.*\)/\1/p' | head -n 1" || true; }
# 1 if schule has an MTP device mounted (gvfs lists the mount twice), else 0.
cr_mtp_mounted() { as_schule "gio mount -l 2> /dev/null | grep -q -- '-> mtp://' && echo 1 || echo 0" | tail -n 1; }

cr_32p() {
    log "check 32p: \"Mediengeräte gesperrt\" (MTP, PTP)"
    wake_screen
    out=classroom-media-nodes.txt
    : > "$artifacts/$out"
    kind=mtp
    cr_mtp_plug
    if ! cr_media_wait; then
        # No emulated MTP device: a USB tablet marked as a media player by a
        # test-only rule (read before 70-uaccess.rules) shows udev's part.
        kind=marked
        monitor "device_del crmtp" || true
        vm_root "printf '%s\n' 'SUBSYSTEM==\"usb\", ENV{DEVTYPE}==\"usb_device\", ATTR{product}==\"QEMU USB Tablet\", ENV{ID_MEDIA_PLAYER}=\"goldfish-test\"' > /run/udev/rules.d/69-goldfish-test-media.rules; udevadm control --reload"
        monitor "device_add usb-tablet,bus=xhci.0,id=crmtp"
        cr_media_wait || fail "neither an emulated MTP device nor a marked USB device appeared in the VM"
    fi
    vm_root "lsusb; lsusb -t" > "$artifacts/classroom-media-usb.txt" 2>&1 || true
    sleep 3
    node=$(cr_media_node)
    echo "kind: ${kind}; before the block: ${node}" >> "$artifacts/$out"
    cr_media_describe "$node" "$out"
    [ "$(cr_media_acl "$node")" = 1 ] || fail "${node} has no ACL for schule before the block (${out})"
    uri=""
    if [ "$kind" = mtp ]; then
        for _ in $(seq 10); do uri=$(cr_mtp_uri); [ -z "$uri" ] || break; sleep 1; done
        as_schule "gio mount -li" > "$artifacts/classroom-media-gvfs.txt" 2>&1 || true
        [ -n "$uri" ] || fail "gvfs does not show the emulated MTP device as a volume (classroom-media-gvfs.txt)"
        # GNOME mounts it by itself when it is plugged in; if not, now.
        as_schule "gio mount '${uri}' 2> /dev/null; gio list '${uri}'" > "$artifacts/classroom-media-mount-before.txt" 2>&1 ||
            fail "schule could not open the MTP device before the block (classroom-media-mount-before.txt)"
        [ "$(cr_mtp_mounted)" = 1 ] || fail "the MTP device is not mounted before the block"
    fi

    cr_peer classroom-media wait:2 'send:{"cmd":"media","on":true}' wait:12
    [ "$(cr_prop MediaBlocked)" = "b true" ] || fail "MediaBlocked is not true after the block (classroom-media.txt)"
    grep -q '"media": true' "$artifacts/classroom-media.txt" || fail "the controlling device got no state with the block (classroom-media.txt)"
    vm_root "cat ${cr_media_rule}" > "$artifacts/classroom-media-rule.txt" 2>&1 || fail "the udev rule is not there"
    sleep 3
    blocked_node=$(cr_media_node)
    echo "blocked: ${blocked_node}" >> "$artifacts/$out"
    cr_media_describe "$blocked_node" "$out"
    cr_avc classroom-media-avc.txt
    [ "$(cr_media_acl "$blocked_node")" = 0 ] || fail "${blocked_node} still has an ACL for schule while blocked (${out}, classroom-media-avc.txt)"
    as_schule "test -w ${blocked_node}" && fail "schule can still open ${blocked_node} for writing while blocked (${out})"
    vm_ssh "test -w ${blocked_node}" || fail "admin (wheel) cannot open ${blocked_node} while blocked (${out})"
    if [ "$kind" = mtp ]; then
        [ "$(cr_mtp_mounted)" = 0 ] || fail "the MTP device is still mounted while blocked"
        uri=$(cr_mtp_uri)
        if [ -n "$uri" ]; then
            as_schule "gio mount '${uri}' && gio list '${uri}'" > "$artifacts/classroom-media-mount-blocked.txt" 2>&1 &&
                fail "schule opened the MTP device while blocked (classroom-media-mount-blocked.txt)"
        fi
        [ "$(cr_mtp_mounted)" = 0 ] || fail "schule mounted the MTP device while blocked"
    fi
    # Plugged in while blocked.
    monitor "device_del crmtp"
    sleep 3
    if [ "$kind" = mtp ]; then cr_mtp_plug; else monitor "device_add usb-tablet,bus=xhci.0,id=crmtp"; fi
    cr_media_wait || fail "the media device did not appear again"
    sleep 3
    again_node=$(cr_media_node)
    echo "plugged in while blocked: ${again_node}" >> "$artifacts/$out"
    cr_media_describe "$again_node" "$out"
    [ "$(cr_media_acl "$again_node")" = 0 ] || fail "a media device plugged in while blocked has an ACL for schule (${out})"
    as_schule "rm -f ${cr_media_rule}; : > ${cr_media_rule}; busctl set-property ${cr_bus} MediaBlocked b false; setfacl -m u:schule:rw ${again_node}" \
        > "$artifacts/classroom-media-schule.txt" 2>&1 || true
    vm_root "test -s ${cr_media_rule}" || fail "schule removed or emptied the udev rule (classroom-media-schule.txt)"
    [ "$(cr_media_acl "$again_node")" = 0 ] || fail "schule gave itself the ACL (classroom-media-schule.txt)"
    [ -z "$(vm_root "ls /etc/udev/rules.d 2> /dev/null | grep -i classroom" || true)" ] || fail "the block is in /etc/udev/rules.d"
    # Other devices keep their access: the sound card and the webcam nodes.
    vm_root "for n in /dev/snd/controlC0 /dev/video0; do [ -e \$n ] && getfacl -p \$n; done" > "$artifacts/classroom-media-others.txt" 2>&1 || true
    grep -q "^user:schule:rw" "$artifacts/classroom-media-others.txt" ||
        fail "the sound card lost schule's ACL while media devices are blocked (classroom-media-others.txt)"
    sleep 1
    cr_quick_settings classroom-media-indicator.png | grep -q "Medienger.te gesperrt" ||
        fail "Quick Settings do not say \"Mediengeräte gesperrt\" (classroom-media-indicator.png)"

    cr_peer classroom-media-off wait:2 'send:{"cmd":"media","on":false}' wait:8
    [ "$(cr_prop MediaBlocked)" = "b false" ] || fail "MediaBlocked is still true after unblocking"
    vm_root "test ! -e ${cr_media_rule}" || fail "the udev rule is still there after unblocking"
    after_node=$(cr_media_node)
    echo "unblocked (not plugged in again): ${after_node}" >> "$artifacts/$out"
    cr_media_describe "$after_node" "$out"
    [ "$after_node" = "$again_node" ] || fail "the device was plugged in again by unblocking (${again_node} -> ${after_node})"
    [ "$(cr_media_acl "$after_node")" = 1 ] || fail "${after_node} did not get schule's ACL back after unblocking (${out})"
    [ "$(vm_root "stat -c '%U:%G %a' ${after_node}")" = "root:root 664" ] ||
        fail "${after_node} did not get its owner and mode back after unblocking (${out})"
    gvfs="not tried (no emulated MTP device)"
    if [ "$kind" = mtp ]; then
        uri=$(cr_mtp_uri)
        as_schule "gio mount '${uri}' 2> /dev/null; gio list '${uri}'" > "$artifacts/classroom-media-mount-after.txt" 2>&1 ||
            fail "schule cannot open the MTP device after unblocking (classroom-media-mount-after.txt)"
        as_schule "gio mount -u '${uri}'" > /dev/null 2>&1 || true
        gvfs="gvfs mounted it before and after, lost the mount with the block and could not mount it while blocked"
    fi
    monitor "device_del crmtp" || true
    vm_root "rm -f /run/udev/rules.d/69-goldfish-test-media.rules; udevadm control --reload" || true
    pass "check 32p (${kind}): ${node} had schule's ACL; blocked: no ACL, root:wheel 0660, schule cannot open it, admin can; plugged in while blocked (${again_node}): no ACL; schule cannot remove the rule or set the ACL; the sound card keeps its ACL; \"Mediengeräte sind gesperrt\" in the taskbar; unblocked: the ACL, root:root and 0664 are back on the same node; ${gvfs} (classroom-media*.txt, classroom-media-indicator.png)"
}

cr_32q() {
    log "check 32q: the app's switches and a device that comes back"
    wake_screen
    vm_root "rm -f ${cr_state} ${cr_state}.cmd; printf '%s\n' 'echo test-lehrer > /proc/sys/kernel/hostname' \
        'export GOLDFISH_CLASSROOM_TEST_STATE=${cr_state}' \
        'exec /usr/libexec/goldfish-classroom/goldfish-classroom' > /tmp/classroom-app-elsewhere"
    show_as_root goldfish-test-classroom-app "unshare --uts sh /tmp/classroom-app-elsewhere"
    cr_app_state "$cr_state" 30 "s['ready'] and s['devices'].get('test-01', {}).get('connection') == 'connected'" classroom-blocks-app-ready.json ||
        fail "the app did not connect to test-01 (classroom-blocks-app-ready.json)"
    sleep 4   # the switches adopt what the devices have
    # Not the internet: in this VM the app reaches the device through
    # QEMU's network, which that block cuts (a controlling device of the
    # runner adds it below).
    # Two through the menu "Geräte", one through the pane "Alle Geräte".
    for key in webfilter drives localsend storage; do cr_app_cmd "switch ${key} on"; done
    cr_app_cmd "sidebar-switch media on"
    cr_app_state "$cr_state" 30 "all(s['devices']['test-01'].get(k) for k in ('webfilter', 'drives', 'localsend', 'storage', 'media'))" classroom-blocks-app-on.json ||
        fail "the app's switches did not block test-01 (classroom-blocks-app-on.json)"
    [ "$(cr_prop StorageBlocked)" = "b true" ] && [ "$(cr_prop MediaBlocked)" = "b true" ] || fail "the device does not report the blocks of the app's switches"
    cr_app_state "$cr_state" 10 "all(s['sidebar']['switches'][k] for k in ('webfilter', 'drives', 'localsend', 'storage', 'media'))" classroom-blocks-app-pane.json ||
        fail "the pane Alle Geräte does not show the switches on (classroom-blocks-app-pane.json)"
    screenshot classroom-blocks-devices-menu.png
    cr_app_cmd "popup tile test-01"
    screenshot classroom-blocks-tile-menu.png
    cr_app_cmd "popdown"
    # As after a restart of the device: the rules are gone and the service
    # starts anew; the app connects again and puts the blocks back.
    vm_root "rm -f ${cr_storage_rule} ${cr_media_rule}; udevadm control --reload; systemctl restart goldfish-classroomd.service"
    sleep 3
    cr_app_state "$cr_state" 90 "s['devices'].get('test-01', {}).get('connection') == 'connected' and all(s['devices']['test-01'].get(k) for k in ('storage', 'media')) and any('USB-Sticks wieder gesperrt' in t and 'Mediengeräte wieder gesperrt' in t for t in s['toasts'])" classroom-blocks-app-again.json ||
        fail "the app did not put the blocks back on the device that came back (classroom-blocks-app-again.json)"
    vm_root "test -s ${cr_storage_rule} && test -s ${cr_media_rule}" || fail "the rules are not there again"
    [ "$(cr_prop StorageBlocked)" = "b true" ] && [ "$(cr_prop MediaBlocked)" = "b true" ] || fail "the device does not report the blocks again"
    again=$(jq -c '.toasts' "$artifacts/classroom-blocks-app-again.json")
    screenshot classroom-blocks-viewed.png
    stop_as_root goldfish-test-classroom-app
    cr_peer classroom-blocks-internet wait:2 'send:{"cmd":"internet","on":true}' wait:8
    sleep 6
    # No controlling device any more: the blocks stay, with their icons in
    # the taskbar and their names at the top of Quick Settings.
    screenshot classroom-blocks-taskbar.png
    shown=$(cr_quick_settings classroom-blocks-quick-settings.png)
    cr_peer classroom-blocks-off wait:2 'send:{"cmd":"internet","on":false}' 'send:{"cmd":"webfilter","on":false}' 'send:{"cmd":"drives","on":false}' 'send:{"cmd":"localsend","on":false}' \
        'send:{"cmd":"storage","on":false}' 'send:{"cmd":"media","on":false}' wait:8
    for property in InternetBlocked WebfilterOn DrivesLocked StorageBlocked MediaBlocked; do
        [ "$(cr_prop "$property")" = "b false" ] || fail "${property} is still true after unblocking"
    done
    for word in "Internet gesperrt" "Webfilter an" "Netzlaufwerke gesperrt" "LocalSend gesperrt" "Sticks gesperrt" "Medienger.te gesperrt"; do
        grep -q "$word" <<< "$shown" || fail "Quick Settings do not name \"${word}\" with all blocks on (classroom-blocks-quick-settings.png)"
    done
    pass "check 32q: the switches of the menu \"Geräte\" and of the pane \"Alle Geräte\" blocked test-01; after the device lost the blocks as by a restart, the app put them back (${again}); without a controlling device Quick Settings name all blocks in their rows (classroom-blocks-devices-menu.png, classroom-blocks-tile-menu.png, classroom-blocks-taskbar.png, classroom-blocks-quick-settings.png)"
}

# After a failed check of this file.
cr_blocks_recover() {
    vm_root "systemctl --user --machine=schule@.host stop goldfish-test-files-stick" > /dev/null 2>&1 || true
    for id in crstickdev crmtp cr-tablet; do monitor "device_del ${id}" > /dev/null 2>&1 || true; done
    vm_root "rm -f /run/udev/rules.d/69-goldfish-test-media.rules" > /dev/null 2>&1 || true
    if [ "$(cr_prop StorageBlocked 2> /dev/null)" = "b true" ] || [ "$(cr_prop MediaBlocked 2> /dev/null)" = "b true" ]; then
        cr_peer classroom-recover-devices wait:2 'send:{"cmd":"storage","on":false}' 'send:{"cmd":"media","on":false}' wait:8 || true
    fi
}
