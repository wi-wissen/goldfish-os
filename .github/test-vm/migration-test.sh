#!/usr/bin/env bash
# VM test of the automatic update of an installed device to the image under
# test. Called by .github/workflows/test-vm.yml (job "migration", once per
# previous image) on a runner with KVM.
#
#   migration-test.sh OLD_IMAGE NEW_IMAGE WORKDIR
#
# OLD_IMAGE of version 1 (before the configuration package): the one-time
# migration of /etc/goldfish/device.env and /etc/goldfish/wallpaper.jpg to
# /etc/goldfish/config is checked. OLD_IMAGE with the configuration package
# (the current release): the files in /etc/goldfish/config stay as they
# are, including a netdrives.json in the bare-list form of that release.
# Both: the classroom management of the new image is off while the device
# has no classroom.json, and comes on with "reading the stick".
#
# 1. Installs OLD_IMAGE into a disk image with bootc install to-disk, with
#    what its installer leaves in /var/lib/goldfish/setup: goldfish.env of
#    version 1 (room, number, admin password, hidden Wi-Fi with password,
#    bookmarks) and a wallpaper.jpg (plain orange), or the same as the files
#    of the configuration package; boots it and records the device's state:
#    name, Wi-Fi connection, bookmarks, wallpaper, boot menu password.
# 2. Puts NEW_IMAGE into the local registry as :latest, lets goldfish-update
#    stage it, as on a device at a school, and restarts.
# 3. Checks that nothing the device does changed: the same name, the same
#    Wi-Fi connection (password, hidden), bookmarks, wallpaper, admin
#    password and boot menu password, guest logged in, admin without the
#    group wheel; version 1: the
#    settings are now device.json, network.json and desktop.json in
#    /etc/goldfish/config (device.env kept as device.env.migrated); current
#    release: /etc/goldfish/config is unchanged. After another restart the
#    migration does not run again and nothing changes.
# 4. The classroom management: without classroom.json no service, no port
#    47100, nothing on the system bus, no menu entry; "reading the stick" with
#    the device's files and a classroom.json switches the pupil side on;
#    the switch "Lehrerrechner" (Device setup) makes it the teacher PC.
#
# The apps are not installed (goldfish-apps is masked by the test): they
# have nothing to do with the migration and take long to download.
# Test-only changes as in run-test.sh: serial console, SSH, the local
# registry without TLS. Screenshots and journals end up in WORKDIR/artifacts.
set -euo pipefail

old_image=$1
new_image=$2
work=$3
artifacts=$work/artifacts
# shellcheck source=shell-crash.sh
source "$(dirname "$0")/shell-crash.sh"
# shellcheck source=no-desktop.sh
source "$(dirname "$0")/no-desktop.sh"
mkdir -p "$artifacts"

registry_host=localhost:5000
registry_guest=10.0.2.2:5000
repo=goldfish-os

# The shared account: "schule" in images before 2027; the update renames it.
account=schule

admin_password=$(openssl rand -hex 16)
echo "::add-mask::${admin_password}"

log() { echo "==> $*"; }
pass() { echo "PASS: $*"; }
fail() {
    echo "::error::FAIL: $*"
    exit 1
}

vm_ssh() {
    sshpass -p "$admin_password" ssh -p 2222 \
        -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        -o LogLevel=ERROR -o ConnectTimeout=5 -o ServerAliveInterval=5 \
        admin@127.0.0.1 "$@"
}
vm_root() {
    printf '%s\n' "$admin_password" | vm_ssh "sudo -S -p '' bash -c $(printf '%q' "$1")"
}
boot_id() { vm_ssh cat /proc/sys/kernel/random/boot_id 2> /dev/null || true; }
wait_for_ssh() {
    local old_boot=${1:-} deadline=$((SECONDS + 600)) id
    while [ $SECONDS -lt $deadline ]; do
        id=$(boot_id)
        if [ -n "$id" ] && [ "$id" != "$old_boot" ]; then
            log "VM is up (boot ${id})"
            # admin's user manager stays between the test's many short sessions: it
            # ends with the last one (logind.conf.d/50-goldfish-guest.conf), and a
            # session that starts in the same moment would end with it.
            vm_root "loginctl enable-linger admin" > /dev/null 2>&1 || true
            return 0
        fi
        sleep 5
    done
    tail -n 50 "$artifacts/serial.log" || true
    fail "the VM did not come up over SSH within 10 minutes"
}
monitor() { echo "$1" | sudo socat - "UNIX-CONNECT:${work}/monitor.sock" > /dev/null; }
screenshot() {
    monitor "screendump ${artifacts}/$1 -f png"
    sleep 1
    sudo chown "$(id -u):$(id -g)" "$artifacts/$1"
    log "screenshot $1"
}
wait_for_desktop() {
    local deadline=$((SECONDS + 300)) session
    while [ $SECONDS -lt $deadline ]; do
        session=$(vm_ssh "loginctl list-sessions --no-legend | awk '\$3 == \"${account}\" {print \$1}' | head -n 1" || true)
        if [ -n "$session" ] &&
            [ "$(vm_ssh loginctl show-session "$session" --property=Active --value)" = yes ] &&
            vm_ssh pgrep -u "$account" -x gnome-shell > /dev/null; then
            check_shell_crash
            return 0
        fi
        sleep 5
    done
    screenshot no-desktop.png || true
    fail "${account} did not reach a graphical session within 5 minutes: $(no_desktop_report "" vm_root) (no-desktop.png)"
}
reboot_vm() {
    local old
    old=$(boot_id)
    log "restarting the VM"
    vm_root "systemctl reboot" || true
    sleep 10
    wait_for_ssh "$old"
}
version_of() { vm_ssh ". /usr/lib/os-release && echo \$GOLDFISH_VERSION"; }
# The device's state as far as the migration must keep it (no secrets in
# clear text: checksums only).
device_state() {
    vm_root "hostname
        sha256sum /etc/NetworkManager/system-connections/goldfish-wifi.nmconnection | cut -d ' ' -f 1
        grep -x -e 'hidden=true' -e 'ssid=.*' /etc/NetworkManager/system-connections/goldfish-wifi.nmconnection
        jq -c '[.policies.Bookmarks[] | .URL]' /var/lib/flatpak/extension/org.mozilla.firefox.systemconfig/x86_64/stable/policies/policies.json
        sha256sum \$(readlink /run/goldfish/wallpaper.jpg) | cut -d ' ' -f 1
        sha256sum /boot/grub2/user.cfg | cut -d ' ' -f 1
        id -nG admin"
}
finish() {
    vm_root "journalctl --no-pager -o short-monotonic -u 'goldfish-*'" > "$artifacts/journal-goldfish.log" 2>&1 || true
    sudo chown -R "$(id -u):$(id -g)" "$artifacts" || true
}
trap finish EXIT

# --- 1. The device as installed with the previous image ---------------------------

log "local registry"
sudo podman run --detach --name registry --publish 5000:5000 docker.io/library/registry:2
for _ in $(seq 30); do curl -sf "http://${registry_host}/v2/" > /dev/null && break; sleep 1; done
skopeo copy --preserve-digests --dest-tls-verify=false "docker://${old_image}" "docker://${registry_host}/${repo}:latest"
sudo podman pull --tls-verify=false "${registry_host}/${repo}:latest"
old_version=$(sudo podman image inspect --format '{{ index .Labels "org.opencontainers.image.version" }}' "${registry_host}/${repo}:latest")
log "previous image: ${old_image} (${old_version})"
if sudo podman run --rm "${registry_host}/${repo}:latest" test -e /usr/lib/goldfish/goldfish_config.py; then
    from_v1=no
    log "${old_version} has the configuration package: the update keeps /etc/goldfish/config"
else
    from_v1=yes
    log "${old_version} is of version 1: the update migrates device.env"
fi

truncate -s 30G "$work/disk.raw"
sudo podman run --rm --privileged --pid=host --security-opt label=type:unconfined_t \
    -v /dev:/dev -v /var/lib/containers:/var/lib/containers -v "$work:/output" \
    "${registry_host}/${repo}:latest" \
    bootc install to-disk --via-loopback --generic-image --wipe --filesystem xfs \
    --target-imgref "${registry_guest}/${repo}:latest" --karg console=ttyS0,115200 /output/disk.raw
sudo podman rmi "${registry_host}/${repo}:latest" > /dev/null || true

loop=$(sudo losetup --find --partscan --show "$work/disk.raw")
sudo udevadm settle
root_part=$(sudo blkid --match-token TYPE=xfs --output device "${loop}"p* | head -n 1)
sudo mkdir -p /mnt/goldfish
sudo mount "$root_part" /mnt/goldfish
deploy=$(echo /mnt/goldfish/ostree/deploy/default/deploy/*.0)
deploy_etc=$deploy/etc
stateroot_var=/mnt/goldfish/ostree/deploy/default/var
put_file() { # path mode label content
    sudo install -d "$(dirname "$1")"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$(dirname "$1")"
    printf '%s' "$4" | sudo tee "$1" > /dev/null
    sudo chmod "$2" "$1"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$1"
}
if [ "$from_v1" = yes ]; then
    # The installer of version 1 left goldfish.env and wallpaper.jpg.
    put_file "$stateroot_var/lib/goldfish/setup/goldfish.env" 0600 var_lib_t "ROOM=mig
NUMBER=01
ADMIN_PASSWORD=${admin_password}
WIFI_SSID=\"Goldfish Test\"
WIFI_PASSWORD=test-wifi-password
WIFI_HIDDEN=yes
BOOKMARKS=\"LernSax|https://www.lernsax.de;Example|https://example.org\"
"
else
    # The installer of the current release leaves the files of the
    # configuration package; netdrives.json in that release's bare-list form.
    put_file "$stateroot_var/lib/goldfish/setup/device.json" 0600 var_lib_t '{"version": 1, "room": "mig", "number": "01"}
'
    put_file "$stateroot_var/lib/goldfish/setup/admin.json" 0600 var_lib_t "{\"version\": 1, \"password\": \"${admin_password}\"}
"
    put_file "$stateroot_var/lib/goldfish/setup/network.json" 0600 var_lib_t '{"version": 1, "wifi": {"ssid": "Goldfish Test", "password": "test-wifi-password", "hidden": true}}
'
    put_file "$stateroot_var/lib/goldfish/setup/desktop.json" 0600 var_lib_t '{"version": 1, "bookmarks": [{"title": "LernSax", "url": "https://www.lernsax.de"}, {"title": "Example", "url": "https://example.org"}], "wallpaper": "wallpaper.jpg"}
'
    put_file "$stateroot_var/lib/goldfish/setup/netdrives.json" 0600 var_lib_t '[{"name": "Schulserver", "domain": "SCHULE", "drives": [{"name": "Tausch", "url": "smb://schulserver/tausch"}]}]
'
fi
python3 -c 'from PIL import Image; Image.new("RGB", (1920, 1080), (245, 130, 31)).save("'"$work"'/wallpaper.jpg", quality=95)'
sudo install -m 0600 "$work/wallpaper.jpg" "$stateroot_var/lib/goldfish/setup/wallpaper.jpg"
sudo setfattr -n security.selinux -v system_u:object_r:var_lib_t:s0 "$stateroot_var/lib/goldfish/setup/wallpaper.jpg"
sudo chmod 0700 "$stateroot_var/lib/goldfish/setup"
sudo setfattr -n security.selinux -v system_u:object_r:var_lib_t:s0 "$stateroot_var/lib/goldfish"
sudo ln -s /usr/lib/systemd/system/sshd.service "$deploy_etc/systemd/system/multi-user.target.wants/sshd.service"
sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy_etc/systemd/system/multi-user.target.wants/sshd.service"
for unit in goldfish-apps.service goldfish-apps-update.service; do
    sudo ln -s /dev/null "$deploy_etc/systemd/system/$unit"
    sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy_etc/systemd/system/$unit"
done
zone_with_ssh=$(sudo sed 's|</zone>|  <service name="ssh"/>\n</zone>|' "$deploy/usr/lib/firewalld/zones/goldfish.xml")
# sudo for admin, for the test only: on a device admin has no root rights.
put_file "$deploy_etc/sudoers.d/goldfish-test" 0440 etc_t "admin ALL=(ALL) ALL
"
put_file "$deploy_etc/firewalld/zones/goldfish.xml" 0644 firewalld_etc_rw_t "$zone_with_ssh"
put_file "$deploy_etc/containers/registries.conf.d/90-goldfish-test.conf" 0644 etc_t "[[registry]]
location = \"${registry_guest}\"
insecure = true
"
put_file "$deploy_etc/goldfish/update-image" 0644 etc_t "${registry_guest}/${repo}:latest
"
sudo umount /mnt/goldfish
sudo losetup --detach "$loop"

log "starting the VM with ${old_version}"
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$work/vars.fd"
sudo qemu-system-x86_64 \
    -name goldfish-migration -machine q35,accel=kvm -cpu host -smp 4 -m 6144 \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive if=pflash,format=raw,file="$work/vars.fd" \
    -drive file="$work/disk.raw",format=raw,if=virtio,cache=unsafe \
    -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=net0 \
    -device virtio-vga,xres=1920,yres=1080 -display none \
    -serial file:"$artifacts/serial.log" \
    -monitor unix:"$work/monitor.sock",server,nowait \
    -pidfile "$work/qemu.pid" -daemonize
wait_for_ssh
[ "$(version_of)" = "$old_version" ] || fail "the VM does not run ${old_version}"
[ "$(vm_ssh hostname)" = mig-01 ] || fail "the previous image did not apply its settings (name $(vm_ssh hostname))"
if [ "$from_v1" = yes ]; then
    vm_root "cat /etc/goldfish/device.env; ls -la /etc/goldfish" | tee "$artifacts/before-etc-goldfish.txt"
    vm_root "test -f /etc/goldfish/wallpaper.jpg" || fail "the previous image did not keep the wallpaper"
else
    vm_root "ls -la /etc/goldfish /etc/goldfish/config" | tee "$artifacts/before-etc-goldfish.txt"
    config_before=$(vm_root "cd /etc/goldfish/config && sha256sum *")
    echo "$config_before" > "$artifacts/before-config-sums.txt"
    grep -q 'netdrives.json' <<< "$config_before" || fail "the previous image did not keep netdrives.json"
fi
wait_for_desktop
sleep 20
screenshot before-desktop.png
before=$(device_state)
echo "$before" | tee "$artifacts/before-state.txt"
grep -qx 'hidden=true' <<< "$before" || fail "the previous image did not mark the Wi-Fi hidden"
pass "installed with ${old_version}: mig-01, hidden Wi-Fi, 2 bookmarks, own wallpaper (before-state.txt)"

# --- 2. The automatic update to the image under test -------------------------------

log "the image under test appears as :latest"
if [[ "$new_image" == localhost/* ]]; then
    # An image that was not published (choose-image.sh), from root's storage.
    sudo skopeo copy --dest-tls-verify=false "containers-storage:${new_image}" "docker://${registry_host}/${repo}:latest"
else
    skopeo copy --preserve-digests --dest-tls-verify=false "docker://${new_image}" "docker://${registry_host}/${repo}:latest"
fi
vm_ssh systemctl start goldfish-update.service || fail "goldfish-update.service failed"
vm_root "journalctl -b --no-pager -o cat -u goldfish-update.service | tail -n 20" | tee "$artifacts/goldfish-update.log"
staged=$(vm_root "bootc status --format json" | jq -r '.status.staged.image.version // empty')
[ -n "$staged" ] && [ "$staged" != "$old_version" ] || fail "goldfish-update did not stage the image under test"
account=guest
reboot_vm
new_version=$(version_of)
[ "$new_version" = "$staged" ] || fail "after the restart ${new_version} runs, not ${staged}"
log "running ${new_version}"
[ "$(vm_root "getent -s files passwd | awk -F: '\$3 == 1000 {print \$1 \":\" \$6}'")" = guest:/var/home/guest ] ||
    fail "the shared account was not renamed to guest (exactly one account with the user ID 1000)"
vm_root "! getent -s files passwd schule && ! getent -s files group schule && test ! -e /var/home/schule" ||
    fail "something of the account schule is left after the update"
pass "the shared account schule is guest after the update, with the same user ID"

# --- 3. Checks ------------------------------------------------------------------------

wait_for_desktop
sleep 20
screenshot after-desktop.png
# The one change that is meant: admin has no root rights any more.
grep -qx 'admin wheel' <<< "$before" || fail "admin was not in the group wheel before the update (before-state.txt)"
before=$(sed 's/^admin wheel$/admin/' <<< "$before")
after=$(device_state)
echo "$after" | tee "$artifacts/after-state.txt"
diff <(echo "$before") <(echo "$after") || fail "the update changed the device's state (before-state.txt, after-state.txt)"
pass "after the update to ${new_version}: the same name, Wi-Fi connection (file checksum, hidden), bookmarks, wallpaper and boot menu password; admin is no longer in the group wheel and logs in with its password; guest is logged in"

if [ "$from_v1" = yes ]; then
    vm_root "ls -la /etc/goldfish /etc/goldfish/config; cat /etc/goldfish/config/*.json" | tee "$artifacts/after-etc-goldfish.txt"
    vm_root "journalctl -b --no-pager -o cat -u goldfish-device-config.service" | tee "$artifacts/migration.log"
    grep -q '^Migration from version 1 done' "$artifacts/migration.log" || fail "goldfish-device-config did not log the migration"
    [ "$(vm_ssh "jq -c '{room, number}' /etc/goldfish/config/device.json")" = '{"room":"mig","number":"01"}' ] ||
        fail "device.json is not room mig, number 01"
    [ "$(vm_ssh "jq -c .wifi /etc/goldfish/config/network.json")" = '{"ssid":"Goldfish Test","hidden":true}' ] ||
        fail "network.json does not hold the hidden Wi-Fi Goldfish Test"
    [ "$(vm_ssh "jq -c '[.bookmarks[].url], .wallpaper' /etc/goldfish/config/desktop.json | tr -d '\n'")" = '["https://www.lernsax.de","https://example.org"]"wallpaper.jpg"' ] ||
        fail "desktop.json does not hold the bookmarks and the wallpaper"
    [ "$(vm_ssh readlink /run/goldfish/wallpaper.jpg)" = /etc/goldfish/config/wallpaper.jpg ] || fail "the wallpaper is not used from /etc/goldfish/config"
    [ "$(vm_root "sha256sum /etc/goldfish/config/wallpaper.jpg" | cut -d ' ' -f 1)" = "$(sha256sum "$work/wallpaper.jpg" | cut -d ' ' -f 1)" ] ||
        fail "/etc/goldfish/config/wallpaper.jpg is not the installer's wallpaper"
    vm_root "test ! -e /etc/goldfish/device.env && test -f /etc/goldfish/device.env.migrated && test ! -e /etc/goldfish/wallpaper.jpg" ||
        fail "device.env was not renamed to device.env.migrated, or the old wallpaper is left"
    vm_root "test ! -e /etc/goldfish/config/admin.json && ! grep -r -q -F -e ${admin_password} -e test-wifi-password /etc/goldfish" ||
        fail "a password is stored in /etc/goldfish"
    pass "the migration wrote device.json (mig, 01), network.json (Goldfish Test, hidden), desktop.json (2 bookmarks, wallpaper.jpg) and kept device.env as device.env.migrated; no password in /etc/goldfish (migration.log, after-etc-goldfish.txt)"
else
    vm_root "ls -la /etc/goldfish /etc/goldfish/config" | tee "$artifacts/after-etc-goldfish.txt"
    [ "$(vm_root "cd /etc/goldfish/config && sha256sum *")" = "$config_before" ] ||
        fail "the update changed files in /etc/goldfish/config (before-config-sums.txt, after-etc-goldfish.txt)"
    vm_root "journalctl -b --no-pager -o cat -u goldfish-device-config.service" | tee "$artifacts/migration.log"
    grep -q Migration "$artifacts/migration.log" && fail "a migration ran although the device has the configuration package"
    vm_ssh "/usr/libexec/goldfish-netdrives/goldfish-netdrives --check /etc/goldfish/config/netdrives.json" \
        > "$artifacts/after-netdrives-check.txt" 2>&1 ||
        fail "\"Meine Dateien\" of the new image refuses the device's netdrives.json in the bare-list form (after-netdrives-check.txt)"
    vm_root "test ! -e /etc/goldfish/config/admin.json && ! grep -r -q -F -e ${admin_password} -e test-wifi-password /etc/goldfish" ||
        fail "a password is stored in /etc/goldfish"
    pass "the update kept /etc/goldfish/config as it was (no migration), \"Meine Dateien\" accepts its netdrives.json of the previous form, no password in /etc/goldfish (after-etc-goldfish.txt, after-netdrives-check.txt)"
fi

# Device setup shows the migrated settings (as root on guest's screen).
vm_root "loginctl enable-linger root && systemctl start user@0.service" || true
for page in device network desktop; do
    vm_root "systemd-run --quiet --user --machine=root@.host --unit=goldfish-test-setup-${page} --setenv=WAYLAND_DISPLAY=/run/user/1000/wayland-0 goldfish-device-setup --page ${page}" || true
    sleep 8
    screenshot "after-device-setup-${page}.png"
    vm_root "systemctl --user --machine=root@.host stop goldfish-test-setup-${page}" || true
done

log "another restart: no second migration"
config_sum=$(vm_root "cd /etc/goldfish/config && sha256sum *")
reboot_vm
wait_for_desktop
vm_root "journalctl -b --no-pager -o cat -u goldfish-device-config.service" > "$artifacts/second-boot.log"
grep -q Migration "$artifacts/second-boot.log" && fail "the migration ran again"
[ "$(vm_root "cd /etc/goldfish/config && sha256sum *")" = "$config_sum" ] || fail "the files in /etc/goldfish/config changed at the second boot"
diff <(echo "$before") <(device_state) || fail "the device's state changed at the second boot"
pass "at the next boot the migration did not run again and nothing changed"

# --- 4. The classroom management of the new image ----------------------------------

log "classroom management: off without classroom.json, on after reading the stick"
classroom_bus=io.github.wi_wissen.GoldfishOS.Classroom
as_guest() {
    vm_root "runuser -u guest -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus bash -c $(printf '%q' "$1")"
}
menu_entry() {
    as_guest "python3 -c 'from gi.repository import Gio; print(any(a.get_id() == \"io.github.wi_wissen.GoldfishOS.Classroom.desktop\" for a in Gio.AppInfo.get_all()))'"
}
classroom_units() {
    vm_root "systemctl is-active goldfish-classroomd.service goldfish-classroom-ssh.socket goldfish-classroom-prepare.service; ss -ltn; ls -la /run/goldfish-classroom /etc/goldfish/classroom 2>&1; busctl status ${classroom_bus} 2>&1 | head -n 3" 2>&1 || true
}
classroom_units > "$artifacts/classroom-without.txt"
screenshot classroom-without.png
[ "$(vm_ssh systemctl is-active goldfish-classroomd.service)" != active ] || fail "goldfish-classroomd runs without classroom.json (classroom-without.txt)"
[ "$(vm_ssh systemctl is-active goldfish-classroom-ssh.socket)" != active ] || fail "port 47100 is open without classroom.json (classroom-without.txt)"
vm_ssh "ss -ltn" | grep -q ":47100 " && fail "something listens on 47100 without classroom.json"
vm_ssh "busctl status ${classroom_bus}" > /dev/null 2>&1 && fail "the classroom state is on the system bus without classroom.json: the extension would show it"
[ "$(menu_entry)" = False ] || fail "the app Klassenraum is in the menu without classroom.json"
vm_ssh "pgrep -f goldfish-classroom" > /dev/null && fail "a classroom program runs without classroom.json"
pass "after the update, without classroom.json: no classroom service, nothing on 47100, nothing on the system bus (so no indicator), no menu entry (classroom-without.txt, classroom-without.png)"

# "reading the stick" with the device's files and the school's classroom.json
# (without network.json, which holds no password on the device: without it
# the device keeps its Wi-Fi).
ssh-keygen -q -t ed25519 -N "" -C goldfish-migration-test -f "$work/school-key"
python3 -c 'import json, sys; print(json.dumps({"version": 1, "private_key": open(sys.argv[1]).read()}))' "$work/school-key" \
    | vm_ssh "cat > /tmp/goldfish-test-classroom.json"
vm_root "rm -rf /root/stick && install -d -m 0700 /root/stick && cp /etc/goldfish/config/*.json /root/stick/ &&
    rm -f /root/stick/device.json /root/stick/network.json &&
    if [ -f /etc/goldfish/config/wallpaper.jpg ]; then cp /etc/goldfish/config/wallpaper.jpg /root/stick/; fi &&
    install -m 0600 /tmp/goldfish-test-classroom.json /root/stick/classroom.json && rm /tmp/goldfish-test-classroom.json"
vm_root "/usr/libexec/goldfish/goldfish-apply-setup --package /root/stick 2>&1" | tee "$artifacts/read-stick-classroom.txt"
vm_root "rm -rf /root/stick"
for _ in $(seq 30); do [ "$(vm_ssh systemctl is-active goldfish-classroomd.service)" = active ] && break; sleep 2; done
sleep 5
classroom_units > "$artifacts/classroom-with.txt"
[ "$(vm_ssh systemctl is-active goldfish-classroomd.service)" = active ] || fail "goldfish-classroomd does not run after reading the stick with classroom.json (classroom-with.txt)"
[ "$(vm_ssh systemctl is-active goldfish-classroom-ssh.socket)" = active ] || fail "port 47100 is not open after reading the stick (classroom-with.txt)"
vm_ssh "busctl status ${classroom_bus}" > /dev/null 2>&1 || fail "the classroom state is not on the system bus after reading the stick"
[ "$(vm_ssh "busctl get-property ${classroom_bus} /io/github/wi_wissen/GoldfishOS/Classroom io.github.wi_wissen.GoldfishOS.Classroom1 Viewed")" = "b false" ] ||
    fail "the device reports being viewed with nobody connected"
[ "$(menu_entry)" = True ] || fail "the app Klassenraum is not in the menu after reading the stick"
[ "$(vm_root "stat -c '%U %a' /etc/goldfish/config/classroom.json")" = "root 600" ] || fail "classroom.json is not root's with mode 0600"
diff <(echo "$before") <(device_state) || fail "reading the stick changed the device's state"
pass "reading the stick with classroom.json: the pupil side runs (service, socket on 47100, state on the system bus), the app is in the menu, classroom.json is root's (0600), the rest of the device is unchanged (classroom-with.txt, read-stick-classroom.txt)"

# The switch "Lehrerrechner" of Device setup.
printf '%s\n%s\n' "$admin_password" '{"device": {"version": 1, "room": "mig", "number": "01", "role": "teacher"}, "current_admin_password": "'"$admin_password"'"}' |
    vm_ssh "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -" > "$artifacts/classroom-teacher.txt" 2>&1 ||
    fail "Device setup could not make mig-01 the teacher PC (classroom-teacher.txt)"
sleep 5
vm_root "test -e /run/goldfish-classroom/teacher && test -f /etc/polkit-1/rules.d/09-goldfish-classroom-teacher.rules" ||
    fail "the teacher PC has no teacher mark or no polkit rule (classroom-teacher.txt)"
[ "$(vm_ssh systemctl is-active goldfish-classroomd.service)" != active ] || fail "the pupil side still runs on the teacher PC"
pass "\"Lehrerrechner\" in Device setup: teacher mark and polkit rule, the pupil side is off"
echo "All migration checks passed (${old_version} -> ${new_version})."
