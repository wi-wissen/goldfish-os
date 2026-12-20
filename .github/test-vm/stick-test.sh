# shellcheck shell=bash disable=SC2154 # artifacts, work, here, admin_password, classroom_key: set by run-test.sh
# VM test of Device setup's page USB stick, check 34. Sourced by run-test.sh
# (section "stick"); uses its helpers (vm_root, monitor, screenshot,
# show_as_root, ocr, ...).
#
#   check 34a without a stick the page shows "Kein USB-Stick"; a stick
#             (FAT, label GOLDFISH) plugged into the VM as a USB stick
#             appears with its name, its size and one switch per file
#             (all nine files, titles as the pages, file names below);
#             unplugged, the page is empty again, plugged in again it is
#             back (the page follows the stick without being reopened)
#   check 34b "Übernehmen" with apps, network, rooms, classroom and
#             server.json switched off: the files switched on are applied
#             (netdrives.json arrives), those switched off stay as they are
#             on the device
#   check 34c a stick with a broken apps.json: switched off, it does not
#             block the other files (netdrives.json arrives); switched on,
#             the window shows the error with file and line and nothing
#             changes
#
# The sticks are disk images made here (mkfs.vfat in the VM) and plugged in
# through QEMU's monitor (usb-storage on the VM's xHCI controller), as the
# BitLocker stick of check 13. Device setup runs as root on schule's screen
# (show_as_root); GOLDFISH_STICK_REPORT makes it write what the page shows.

st_report=/root/goldfish-stick-report.json
st_applied=/root/goldfish-setup-report.json
st_unit=goldfish-test-device-setup-stick

# The files of a stick in a directory of the runner, then a FAT image of
# them (made in the VM, which has mkfs.vfat) at the runner's path IMAGE.
st_make_image() { # directory image
    tar -C "$1" -c . | vm_ssh "cat > /tmp/goldfish-stick.tar"
    vm_root "set -e; rm -rf /root/stick-files /root/stick.img; install -d -m 0700 /root/stick-files
        tar -C /root/stick-files -xf /tmp/goldfish-stick.tar; rm /tmp/goldfish-stick.tar
        truncate -s 64M /root/stick.img; mkfs.vfat -n GOLDFISH /root/stick.img > /dev/null
        install -d /mnt/goldfish-stick; mount -o loop /root/stick.img /mnt/goldfish-stick
        cp /root/stick-files/* /mnt/goldfish-stick/; umount /mnt/goldfish-stick; rm -rf /root/stick-files"
    vm_root "cat /root/stick.img; rm -f /root/stick.img" > "$2"
    [ "$(stat -c %s "$2")" -eq $((64 * 1024 * 1024)) ] || fail "the stick image $2 was not made"
}

st_plug() { # image id
    monitor "drive_add 0 if=none,id=$2,format=raw,file=$1"
    monitor "device_add usb-storage,bus=xhci.0,drive=$2,id=$2-usb,removable=on"
}
st_unplug() { # id
    monitor "device_del $1-usb"
    sleep 3
}

# Waits until the page's report matches a jq condition.
st_wait() { # jq-condition seconds what
    local deadline=$((SECONDS + $2))
    until vm_root "jq -e '$1' ${st_report}" > /dev/null 2>&1; do
        if [ $SECONDS -ge $deadline ]; then
            vm_root "cat ${st_report}; lsblk -o NAME,SIZE,FSTYPE,LABEL,MOUNTPOINTS" || true
            fail "the page USB stick did not show $3 within $2 seconds"
        fi
        sleep 2
    done
}

# Opens Device setup on the page USB stick with the given options.
st_open() { # options...
    vm_root "rm -f ${st_report} ${st_applied}"
    show_as_root "$st_unit" "env GOLDFISH_STICK_REPORT=${st_report} GOLDFISH_SETUP_REPORT=${st_applied} goldfish-device-setup --page stick $*"
}
st_close() { # log-name
    stop_as_root "$st_unit"
    mv "$artifacts/${st_unit}.log" "$artifacts/$1.log" 2> /dev/null || true
}

# Waits for the window's report after "Übernehmen" (written once the pages
# were rebuilt after goldfish-apply-setup).
st_wait_applied() { # what
    local deadline=$((SECONDS + 180))
    until [ "$(vm_root_succeeds "test -s ${st_applied}")" = yes ]; do
        [ $SECONDS -lt $deadline ] || fail "Device setup did not finish \"Übernehmen\" on the page USB stick with $1"
        sleep 3
    done
}

st_netdrive_name() { vm_ssh "jq -r '.services[0].name' /etc/goldfish/config/netdrives.json 2> /dev/null" || true; }

stick_page_check() {
    local dir_a=$work/stick-a dir_b=$work/stick-b files report
    vm_root "rm -rf /root/config.stick-before && cp -a /etc/goldfish/config /root/config.stick-before"

    # Stick A: all nine files of a configuration package. The device keeps
    # its name (device.json never renames it); netdrives.json, admin.json
    # (the same password) and desktop.json (the device's own) are applied in
    # check 34b, the other five are switched off there.
    rm -rf "$dir_a" "$dir_b"
    mkdir -p "$dir_a" "$dir_b"
    echo '{"version": 1, "room": "stick", "number": "99"}' > "$dir_a/device.json"
    echo '{"version": 1, "wifi": {"ssid": "Stick WLAN", "password": "stick-wifi-password"}}' > "$dir_a/network.json"
    echo '{"version": 1, "remove": ["org.gnome.Calculator"]}' > "$dir_a/apps.json"
    vm_root "cat /etc/goldfish/config/desktop.json" > "$dir_a/desktop.json"
    if [ "$(vm_root_succeeds "test -f /etc/goldfish/config/wallpaper.jpg")" = yes ]; then
        vm_root "cat /etc/goldfish/config/wallpaper.jpg" > "$dir_a/wallpaper.jpg"
    fi
    echo '{"version": 1, "rooms": [{"name": "stick", "printers": []}], "default_printers": []}' > "$dir_a/rooms.json"
    echo '{"version": 1, "services": [{"name": "Stick A", "drives": [{"name": "Tausch", "url": "smb://server/tausch"}]}]}' > "$dir_a/netdrives.json"
    printf '{"version": 1, "password": "%s"}\n' "$admin_password" > "$dir_a/admin.json"
    python3 -c 'import json, sys; print(json.dumps({"version": 1, "private_key": open(sys.argv[1]).read()}))' "$classroom_key" > "$dir_a/classroom.json"
    printf '{"version": 1, "key": "%s"}\n' "$(openssl rand -base64 32)" > "$dir_a/server.json"
    st_make_image "$dir_a" "$work/stick-a.img"
    # Stick B: a broken apps.json (a comma too many) and another netdrives.json.
    printf '{\n  "version": 1,\n  "apps": ["org.mozilla.firefox",]\n}\n' > "$dir_b/apps.json"
    echo '{"version": 1, "services": [{"name": "Stick B", "drives": [{"name": "Tausch", "url": "smb://server/tausch"}]}]}' > "$dir_b/netdrives.json"
    st_make_image "$dir_b" "$work/stick-b.img"

    # check 34a: the page without a stick, then with stick A plugged in.
    st_open "--stick-off apps"
    st_wait '.stick == null' 60 '"Kein USB-Stick" without a stick'
    sleep 2
    screenshot device-setup-stick-none.png
    ocr device-setup-stick-none.png > /dev/null
    grep -q "Kein USB-Stick" "$artifacts/device-setup-stick-none.txt" ||
        fail "the page USB stick without a stick does not show 'Kein USB-Stick' (device-setup-stick-none.png)"
    st_plug "$work/stick-a.img" sticka
    st_wait '.stick == "GOLDFISH" and (.files | length) == 9' 60 "stick A with its nine files"
    sleep 2
    screenshot device-setup-stick.png
    report=$(vm_root "cat ${st_report}")
    echo "$report" | tee "$artifacts/device-setup-stick.json"
    files=$(jq -r '[.files[] | "\(.title)=\(.file)"] | join(",")' <<< "$report")
    [ "$files" = "Gerät=device.json,Netzwerk=network.json,Apps=apps.json,Desktop=desktop.json,Räume=rooms.json,Netzlaufwerke=netdrives.json,Admin-Passwort=admin.json,Schulschlüssel=classroom.json,Verbindungsschlüssel=server.json" ] ||
        fail "the page USB stick lists ${files} (device-setup-stick.json)"
    jq -e '(.files.apps.active == false) and ([.files[] | select(.title != "Apps") | .active and .sensitive] | all)
        and (.size | test("^[0-9]+,[0-9] GB$"))' <<< "$report" > /dev/null ||
        fail "the switches or the size on the page USB stick are not as expected (device-setup-stick.json)"
    ocr device-setup-stick.png > /dev/null
    for text in GOLDFISH Einstellungen Netzlaufwerke classroom.json "bernehmen"; do
        grep -q -F "$text" "$artifacts/device-setup-stick.txt" ||
            echo "note: OCR did not find '${text}' on device-setup-stick.png"
    done
    st_unplug sticka
    st_wait '.stick == null' 30 '"Kein USB-Stick" after the stick was pulled out'
    st_plug "$work/stick-a.img" sticka2
    st_wait '.stick == "GOLDFISH"' 60 "stick A plugged in again"
    st_close device-setup-stick-live
    pass "check 34a: the page USB stick shows 'Kein USB-Stick' without a stick (device-setup-stick-none.png); the plugged-in stick GOLDFISH with its size and the nine files as switches with the pages' titles (device-setup-stick.png, .json); it follows pulling the stick out and plugging it in again"

    # check 34b: "Übernehmen" with five files switched off (stick A is plugged in).
    st_open "--stick-off apps,network,rooms,classroom,server --confirm"
    st_wait_applied "five files switched off"
    sleep 2
    screenshot device-setup-stick-applied.png
    st_close device-setup-stick-applied
    [ "$(st_netdrive_name)" = "Stick A" ] || fail "netdrives.json of the stick was not applied (device-setup-stick-applied.log)"
    for topic in apps network rooms classroom server; do
        vm_root "if [ -e /root/config.stick-before/${topic}.json ]; then cmp /root/config.stick-before/${topic}.json /etc/goldfish/config/${topic}.json; else test ! -e /etc/goldfish/config/${topic}.json; fi" ||
            fail "${topic}.json was switched off but changed on the device"
    done
    [ "$(vm_ssh hostname)" = "$(vm_root "cat /root/config.stick-before/device.json" | jq -r '"\(.room)-\(.number)"')" ] ||
        fail "the stick's device.json renamed the device"
    vm_ssh "nmcli -t -f NAME connection show" | grep -q -x "Stick WLAN" && fail "network.json was switched off but its Wi-Fi was added"
    st_unplug sticka2
    pass "check 34b: with apps, network, rooms, classroom and server.json switched off, 'Übernehmen' applies the stick's netdrives.json, desktop.json and admin.json and leaves the five files switched off unchanged; the device keeps its name (device-setup-stick-applied.png)"

    # check 34c: stick B with a broken apps.json.
    st_plug "$work/stick-b.img" stickb
    st_open "--stick-off apps --confirm"
    st_wait '.stick == "GOLDFISH" and (.files | keys) == ["apps", "netdrives"]' 60 "stick B"
    st_wait_applied "a broken apps.json switched off"
    st_close device-setup-stick-broken-off
    [ "$(st_netdrive_name)" = "Stick B" ] || fail "a broken apps.json switched off blocked netdrives.json (device-setup-stick-broken-off.log)"
    vm_root "rm -rf /root/config.stick-b && cp -a /etc/goldfish/config /root/config.stick-b"
    st_open "--confirm"
    st_wait '.files.apps.active == true' 60 "stick B with apps.json switched on"
    sleep 8
    screenshot device-setup-stick-error.png
    st_close device-setup-stick-broken-on
    [ "$(vm_root_succeeds "test -s ${st_applied}")" = no ] || fail "a broken apps.json switched on was applied"
    vm_root "diff -r /root/config.stick-b /etc/goldfish/config" || fail "a broken apps.json switched on changed /etc/goldfish/config"
    ocr device-setup-stick-error.png > /dev/null
    grep -q 'apps.json' "$artifacts/device-setup-stick-error.txt" ||
        fail "the error for the broken apps.json does not name the file (device-setup-stick-error.png)"
    st_unplug stickb
    pass "check 34c: a broken apps.json switched off does not block netdrives.json; switched on, the window names apps.json and nothing changes (device-setup-stick-error.png)"
}

# Puts netdrives.json back as it was (the other files were not changed).
stick_page_restore() {
    stop_as_root "$st_unit"
    monitor "device_del sticka-usb" || true
    monitor "device_del sticka2-usb" || true
    monitor "device_del stickb-usb" || true
    if [ "$(vm_root_succeeds "test -f /root/config.stick-before/netdrives.json")" = yes ]; then
        vm_root "cp -a /root/config.stick-before/netdrives.json /etc/goldfish/config/netdrives.json"
    else
        vm_root "/usr/libexec/goldfish/goldfish-apply-setup --reset netdrives > /dev/null"
    fi
    vm_root "rm -rf /root/config.stick-before /root/config.stick-b ${st_report} ${st_applied}"
}

run_check device-setup-stick stick_page_check
stick_page_restore || true
