#!/usr/bin/env bash
# VM test of the update of an installed device to the image under test, for
# the one-time migration of the device settings of version 1
# (/etc/goldfish/device.env and /etc/goldfish/wallpaper.jpg) to the
# configuration package in /etc/goldfish/config. Called by
# .github/workflows/test-vm.yml (job "migration") on a runner with KVM.
#
#   migration-test.sh OLD_IMAGE NEW_IMAGE WORKDIR
#
# 1. Installs OLD_IMAGE (an image from before the configuration package)
#    into a disk image with bootc install to-disk, with the installer's
#    goldfish.env of version 1 (room, number, admin password, hidden Wi-Fi
#    with password, bookmarks) and a wallpaper.jpg (plain orange) in
#    /var/lib/goldfish/setup, boots it and records the device's state: name,
#    Wi-Fi connection, bookmarks, wallpaper, boot menu password.
# 2. Puts NEW_IMAGE into the local registry as :latest, lets goldfish-update
#    stage it, as on a device at a school, and restarts.
# 3. Checks that nothing the device does changed: the same name, the same
#    Wi-Fi connection (password, hidden), bookmarks, wallpaper, admin
#    password and boot menu password, schule logged in; and that the
#    settings are now device.json, network.json and desktop.json in
#    /etc/goldfish/config (device.env kept as device.env.migrated). After
#    another restart the migration does not run again and nothing changes.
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
mkdir -p "$artifacts"

registry_host=localhost:5000
registry_guest=10.0.2.2:5000
repo=goldfish-os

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
        session=$(vm_ssh "loginctl list-sessions --no-legend | awk '\$3 == \"schule\" {print \$1}' | head -n 1" || true)
        if [ -n "$session" ] &&
            [ "$(vm_ssh loginctl show-session "$session" --property=Active --value)" = yes ] &&
            vm_ssh pgrep -u schule -x gnome-shell > /dev/null; then
            return 0
        fi
        sleep 5
    done
    fail "schule did not reach a graphical session within 5 minutes"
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
    fail "${old_image} already has the configuration package: nothing to migrate from"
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
# The installer of version 1 left goldfish.env and wallpaper.jpg.
put_file "$stateroot_var/lib/goldfish/setup/goldfish.env" 0600 var_lib_t "ROOM=mig
NUMBER=01
ADMIN_PASSWORD=${admin_password}
WIFI_SSID=\"Goldfish Test\"
WIFI_PASSWORD=test-wifi-password
WIFI_HIDDEN=yes
BOOKMARKS=\"LernSax|https://www.lernsax.de;Example|https://example.org\"
"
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
[ "$(vm_ssh hostname)" = mig-01 ] || fail "the previous image did not apply goldfish.env (name $(vm_ssh hostname))"
vm_root "cat /etc/goldfish/device.env; ls -la /etc/goldfish" | tee "$artifacts/before-etc-goldfish.txt"
vm_root "test -f /etc/goldfish/wallpaper.jpg" || fail "the previous image did not keep the wallpaper"
wait_for_desktop
sleep 20
screenshot before-desktop.png
before=$(device_state)
echo "$before" | tee "$artifacts/before-state.txt"
grep -qx 'hidden=true' <<< "$before" || fail "the previous image did not mark the Wi-Fi hidden"
pass "installed with ${old_version} from goldfish.env: mig-01, hidden Wi-Fi, 2 bookmarks, own wallpaper, device.env (before-state.txt)"

# --- 2. The automatic update to the image under test -------------------------------

log "the image under test appears as :latest"
skopeo copy --preserve-digests --dest-tls-verify=false "docker://${new_image}" "docker://${registry_host}/${repo}:latest"
vm_ssh systemctl start goldfish-update.service || fail "goldfish-update.service failed"
vm_root "journalctl -b --no-pager -o cat -u goldfish-update.service | tail -n 20" | tee "$artifacts/goldfish-update.log"
staged=$(vm_root "bootc status --format json" | jq -r '.status.staged.image.version // empty')
[ -n "$staged" ] && [ "$staged" != "$old_version" ] || fail "goldfish-update did not stage the image under test"
reboot_vm
new_version=$(version_of)
[ "$new_version" = "$staged" ] || fail "after the restart ${new_version} runs, not ${staged}"
log "running ${new_version}"

# --- 3. Checks ------------------------------------------------------------------------

wait_for_desktop
sleep 20
screenshot after-desktop.png
after=$(device_state)
echo "$after" | tee "$artifacts/after-state.txt"
diff <(echo "$before") <(echo "$after") || fail "the update changed the device's state (before-state.txt, after-state.txt)"
pass "after the update to ${new_version}: the same name, Wi-Fi connection (file checksum, hidden), bookmarks, wallpaper, boot menu password and admin groups; admin logs in with its password; schule is logged in"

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
vm_root "test ! -e /etc/goldfish/config/secrets.json && ! grep -r -q -F -e ${admin_password} -e test-wifi-password /etc/goldfish" ||
    fail "a password is stored in /etc/goldfish"
pass "the migration wrote device.json (mig, 01), network.json (Goldfish Test, hidden), desktop.json (2 bookmarks, wallpaper.jpg) and kept device.env as device.env.migrated; no password in /etc/goldfish (migration.log, after-etc-goldfish.txt)"

# Device setup shows the migrated settings (as root on schule's screen).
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
echo "All migration checks passed (${old_version} -> ${new_version})."
