#!/usr/bin/env bash
# VM test of Goldfish OS, stage 2 (system behaviour). Called by
# .github/workflows/test-vm.yml on a GitHub-hosted runner with KVM.
#
#   run-test.sh IMAGE WORKDIR
#
# What it does:
#   1. Copies IMAGE into a local registry and installs it with
#      "bootc install to-disk" into a disk image, the way the installer will.
#      Like the installer, it leaves goldfish.env (room, number, admin password,
#      Wi-Fi, bookmarks) in /var/lib/goldfish/setup/ for the first boot.
#   2. Boots the disk in QEMU and checks, over SSH as admin:
#        check 1  schule is logged in automatically into a graphical session
#        check 2  a file created as schule is gone after a restart, a file of
#                 admin stays
#        check 3  a newer image in the registry is staged by goldfish-update
#                 and is active after the next restart
#        check 4  Device Info shows the right version before and after
#        check 5  root is locked, schule has no sudo, bootc's timer is off
#   Screenshots, the serial console and the journals end up in
#   WORKDIR/artifacts.
#
# Test-only changes to the installed system, all made from outside:
#   - kernel arguments console=ttyS0 (serial log) and systemd.wants=sshd.service
#     (SSH for the test; sshd is off on Goldfish OS),
#   - the local registry is allowed without TLS, and the device follows it
#     instead of ghcr.io (/etc/goldfish/update-image).
# The admin password is generated here and exists only for this run.
set -euo pipefail

image=$1
work=$2
artifacts=$work/artifacts
mkdir -p "$artifacts"
here=$(cd "$(dirname "$0")" && pwd)

registry_host=localhost:5000          # the registry as the runner sees it
registry_guest=10.0.2.2:5000          # the same registry as the VM sees it (QEMU user network)
repo=goldfish-os

admin_password=$(openssl rand -hex 16)
echo "::add-mask::${admin_password}"

log() { echo "==> $*"; }
pass() { echo "PASS: $*"; }
fail() {
    echo "::error::FAIL: $*"
    exit 1
}

# --- Helpers for the VM ---------------------------------------------------

vm_ssh() {
    sshpass -p "$admin_password" ssh -p 2222 \
        -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        -o LogLevel=ERROR -o ConnectTimeout=5 -o ServerAliveInterval=5 \
        admin@127.0.0.1 "$@"
}

# Runs a command line as root in the VM (admin uses sudo with its password).
vm_root() {
    printf '%s\n' "$admin_password" | vm_ssh "sudo -S -p '' bash -c $(printf '%q' "$1")"
}

boot_id() {
    vm_ssh cat /proc/sys/kernel/random/boot_id 2> /dev/null || true
}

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

screenshot() {
    echo "screendump ${artifacts}/$1 -f png" | sudo socat - "UNIX-CONNECT:${work}/monitor.sock" > /dev/null
    sleep 1
    sudo chown "$(id -u):$(id -g)" "$artifacts/$1"
    log "screenshot $1"
}

# Waits until schule has an active graphical session with a running GNOME Shell.
wait_for_desktop() {
    local deadline=$((SECONDS + 300)) session
    while [ $SECONDS -lt $deadline ]; do
        session=$(vm_ssh "loginctl list-sessions --no-legend | awk '\$3 == \"schule\" {print \$1}' | head -n 1" || true)
        if [ -n "$session" ] &&
            [ "$(vm_ssh loginctl show-session "$session" --property=Type --value)" = wayland ] &&
            [ "$(vm_ssh loginctl show-session "$session" --property=Active --value)" = yes ] &&
            vm_ssh pgrep -u schule -x gnome-shell > /dev/null; then
            vm_ssh loginctl show-session "$session"
            return 0
        fi
        sleep 5
    done
    fail "schule did not reach a graphical session within 5 minutes"
}

# Opens Device Info in the session of schule, takes a screenshot, closes it.
device_info_screenshot() {
    vm_root "systemd-run --quiet --user --machine=schule@.host --unit=goldfish-test-device-info goldfish-device-info"
    sleep 8
    screenshot "$1"
    vm_root "systemctl --user --machine=schule@.host stop goldfish-test-device-info" || true
}

# Shows a tool as root on the screen of schule's session, for screenshots of
# the admin tools, which schule itself cannot start. The tool runs in root's
# own user manager (kept running with linger), so it has its own D-Bus
# session bus, and draws on schule's Wayland display.
show_as_root() { # unit command
    vm_root "loginctl enable-linger root && systemctl start user@0.service &&
        systemd-run --quiet --user --machine=root@.host --unit=$1 --setenv=WAYLAND_DISPLAY=/run/user/1000/wayland-0 $2"
}

stop_as_root() { # unit
    vm_root "systemctl --user --machine=root@.host stop $1; journalctl -b --no-pager -o cat USER_UNIT=$1.service" \
        > "$artifacts/$1.log" 2>&1 || true
}

json_value() { jq -r "$1" <<< "$2"; }

# At the end, also after a failure: save the journals of the Goldfish units
# and make the artifacts readable for the upload step (QEMU runs as root).
finish() {
    vm_root "journalctl --no-pager -o short-monotonic -u 'goldfish-*' -u gdm.service -u bootc-fetch-apply-updates.timer" \
        > "$artifacts/journal-goldfish.log" 2>&1 || true
    sudo chown -R "$(id -u):$(id -g)" "$artifacts" || true
}
trap finish EXIT

reboot_vm() {
    local old
    old=$(boot_id)
    log "restarting the VM"
    vm_root "systemctl reboot" || true
    sleep 10
    wait_for_ssh "$old"
}

# --- 1. Registry, update image and disk -----------------------------------

log "local registry"
sudo podman run --detach --name registry --publish 5000:5000 docker.io/library/registry:2
for _ in $(seq 30); do curl -sf "http://${registry_host}/v2/" > /dev/null && break; sleep 1; done

log "copying ${image} into the local registry (digests unchanged)"
skopeo copy --preserve-digests --dest-tls-verify=false \
    "docker://${image}" "docker://${registry_host}/${repo}:latest"
sudo podman pull --tls-verify=false "${registry_host}/${repo}:latest"
installed_image="${registry_host}/${repo}:latest"

version=$(sudo podman image inspect --format '{{ index .Labels "org.opencontainers.image.version" }}' "$installed_image")
next_version="${version}-next"
log "version under test: ${version}; update for the test: ${next_version}"

log "building the newer image ${next_version}"
sudo podman build --file "$here/Containerfile.next" \
    --build-arg BASE="$installed_image" --build-arg NEXT_VERSION="$next_version" \
    --tag "${registry_host}/${repo}:next" "$here"

log "installing into a disk image with bootc install to-disk"
truncate -s 30G "$work/disk.raw"
sudo podman run --rm --privileged --pid=host \
    --security-opt label=type:unconfined_t \
    -v /dev:/dev -v /var/lib/containers:/var/lib/containers -v "$work:/output" \
    "$installed_image" \
    bootc install to-disk --via-loopback --generic-image --wipe --filesystem xfs \
    --target-imgref "${registry_guest}/${repo}:latest" \
    --karg console=ttyS0,115200 --karg systemd.wants=sshd.service \
    /output/disk.raw

log "adding the installer's settings and the test registry to the disk"
loop=$(sudo losetup --find --partscan --show "$work/disk.raw")
sudo udevadm settle
root_part=$(sudo blkid --match-token TYPE=xfs --output device "${loop}"p* | head -n 1)
sudo mkdir -p /mnt/goldfish
sudo mount "$root_part" /mnt/goldfish
deploy_etc=$(echo /mnt/goldfish/ostree/deploy/default/deploy/*.0/etc)
stateroot_var=/mnt/goldfish/ostree/deploy/default/var

# Writes a file into the installed system with the SELinux label it would get
# there (the runner has no SELinux, so the label is set by hand).
put_file() { # path mode label content
    sudo install -d "$(dirname "$1")"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$(dirname "$1")"
    printf '%s' "$4" | sudo tee "$1" > /dev/null
    sudo chmod "$2" "$1"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$1"
}

# What the installer will leave for the first boot (see goldfish-apply-setup).
put_file "$stateroot_var/lib/goldfish/setup/goldfish.env" 0600 var_lib_t "ROOM=Test
NUMBER=01
ADMIN_PASSWORD=${admin_password}
WIFI_SSID=\"Goldfish Test\"
WIFI_PASSWORD=test-wifi-password
BOOKMARKS=\"LernSax|https://www.lernsax.de;Example|https://example.org\"
"
sudo setfattr -n security.selinux -v system_u:object_r:var_lib_t:s0 "$stateroot_var/lib/goldfish"
put_file "$deploy_etc/containers/registries.conf.d/90-goldfish-test.conf" 0644 etc_t "[[registry]]
location = \"${registry_guest}\"
insecure = true
"
put_file "$deploy_etc/goldfish/update-image" 0644 etc_t "${registry_guest}/${repo}:latest
"
sudo umount /mnt/goldfish
sudo losetup --detach "$loop"

# --- 2. Boot and check -----------------------------------------------------

log "starting the VM (UEFI)"
ovmf_code=/usr/share/OVMF/OVMF_CODE_4M.fd
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$work/vars.fd"
sudo qemu-system-x86_64 \
    -name goldfish-test -machine q35,accel=kvm -cpu host -smp 4 -m 6144 \
    -drive if=pflash,format=raw,readonly=on,file="$ovmf_code" \
    -drive if=pflash,format=raw,file="$work/vars.fd" \
    -drive file="$work/disk.raw",format=raw,if=virtio,cache=unsafe \
    -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 \
    -device virtio-net-pci,netdev=net0 \
    -device virtio-vga -display none \
    -serial file:"$artifacts/serial.log" \
    -monitor unix:"$work/monitor.sock",server,nowait \
    -pidfile "$work/qemu.pid" -daemonize
wait_for_ssh

log "first boot: the installer's settings"
vm_ssh "hostname; id admin; cat /etc/os-release | grep -E '^(NAME|PRETTY_NAME|GOLDFISH_VERSION)='"
[ "$(vm_ssh hostname)" = test-01 ] || fail "device name is not test-01"
vm_ssh id -nG admin | grep -qw wheel || fail "admin is not in wheel"
vm_root "test ! -e /var/lib/goldfish/setup" || fail "the setup directory with the passwords was not removed"
vm_root "nmcli --get-values connection.id,802-11-wireless.ssid connection show goldfish-wifi" ||
    fail "the Wi-Fi connection is missing"
vm_ssh "jq -e '.policies.Bookmarks | length == 2' /etc/firefox/policies/policies.json" > /dev/null ||
    fail "the Firefox bookmarks policy is missing"
pass "device setup from the installer's goldfish.env applied (name test-01, admin in wheel, Wi-Fi, 2 bookmarks)"

log "check 1: automatic login of schule"
wait_for_desktop
sleep 20
screenshot desktop-1.png
pass "check 1: schule is logged in automatically into a graphical (Wayland) session"

log "check 5: accounts and timers"
root_password=$(vm_root "getent shadow root | cut -d: -f2")
case "$root_password" in
    '!'* | '*'*) pass "check 5: root is locked (password field '${root_password}')" ;;
    *) fail "root has a usable password" ;;
esac
sudo_schule=$(vm_root "sudo -l -U schule" || true)
echo "$sudo_schule"
grep -q "not allowed" <<< "$sudo_schule" || fail "schule may use sudo"
! vm_ssh id -nG schule | grep -qw wheel || fail "schule is in wheel"
pass "check 5: schule has no sudo and is not in wheel"
vm_root "runuser -u schule -- test -x /usr/bin/goldfish-update-now" && fail "schule can run the admin tools"
pass "check 5: schule cannot run the admin tools"
[ "$(vm_ssh systemctl is-enabled bootc-fetch-apply-updates.timer || true)" = masked ] ||
    fail "bootc-fetch-apply-updates.timer is not masked"
[ "$(vm_ssh systemctl is-active bootc-fetch-apply-updates.timer || true)" != active ] ||
    fail "bootc-fetch-apply-updates.timer is active"
[ "$(vm_ssh systemctl is-active goldfish-update.timer)" = active ] || fail "goldfish-update.timer is not active"
vm_ssh systemctl list-timers goldfish-update.timer bootc-fetch-apply-updates.timer --all
timers=$(vm_ssh systemctl show goldfish-update.timer --property=TimersMonotonic --value)
echo "$timers"
grep -q "OnBootUSec=2min" <<< "$timers" || fail "goldfish-update.timer does not run 2 minutes after boot"
grep -q "OnUnitActiveUSec=3h" <<< "$timers" || fail "goldfish-update.timer does not repeat every 3h (UPDATE_INTERVAL)"
pass "check 5: bootc-fetch-apply-updates.timer masked and inactive, goldfish-update.timer active (2min after boot, then every 3h)"

log "check 3a: the timer's first check two minutes after boot"
deadline=$((SECONDS + 300))
until vm_ssh test -s /var/lib/goldfish/update-state.json; do
    [ $SECONDS -lt $deadline ] || fail "goldfish-update did not run within 5 minutes after boot"
    sleep 10
done
state=$(vm_ssh cat /var/lib/goldfish/update-state.json)
echo "$state"
[ "$(json_value .result "$state")" = ok ] || fail "the first update check failed"
[ "$(json_value .update_staged "$state")" = false ] || fail "an update was staged although none exists"
pass "check 3: the timer ran goldfish-update after boot; no update available yet"

log "check 4a: Device Info before the update"
info=$(vm_ssh goldfish-device-info --json)
echo "$info"
vm_ssh goldfish-device-info --text
[ "$(json_value .version "$info")" = "$version" ] || fail "Device Info shows version $(json_value .version "$info"), expected ${version}"
[ "$(json_value .device_name "$info")" = test-01 ] || fail "Device Info shows the wrong device name"
pass "check 4: Device Info shows version ${version} and device name test-01"

log "check 2a: files before the restart"
vm_root "runuser -u schule -- bash -c 'echo test > /var/home/schule/created-by-schule.txt; mkdir -p /var/home/schule/Downloads; echo test > /var/home/schule/Downloads/download.txt; echo test > /var/tmp/schule-was-here.txt'"
vm_ssh "echo keep > ~/created-by-admin.txt"
vm_root "ls -la /var/home/schule /var/home/schule/Downloads /var/tmp/schule-was-here.txt /var/home/admin/created-by-admin.txt"

log "check 3b: a newer image appears in the registry; Update now starts goldfish-update"
sudo podman push --tls-verify=false "${registry_host}/${repo}:next" "docker://${registry_host}/${repo}:latest"
# As admin, without sudo: the polkit rule lets wheel start the service (this
# is what the "Update now" tool does).
vm_ssh systemctl start goldfish-update.service || fail "goldfish-update.service failed"
sleep 3
screenshot update-notification.png
state=$(vm_ssh cat /var/lib/goldfish/update-state.json)
echo "$state"
[ "$(json_value .update_staged "$state")" = true ] || fail "no update staged"
[ "$(json_value .staged_version "$state")" = "$next_version" ] || fail "the staged version is not ${next_version}"
bootc_status=$(vm_root "bootc status --format json")
[ "$(json_value .status.staged.image.version "$bootc_status")" = "$next_version" ] ||
    fail "bootc status shows no staged ${next_version}"
vm_root "bootc status"
vm_root "journalctl -b -u goldfish-update.service --no-pager" | tee "$artifacts/goldfish-update.log"
grep -q "Notifying schule" "$artifacts/goldfish-update.log" || fail "schule was not notified"
pass "check 3: goldfish-update staged ${next_version} with bootc upgrade and notified schule; no restart"

info=$(vm_ssh goldfish-device-info --json)
echo "$info"
[ "$(json_value .update_staged "$info")" = true ] && [ "$(json_value .staged_version "$info")" = "$next_version" ] ||
    fail "Device Info does not show the staged update"
pass "check 4: Device Info shows that ${next_version} waits for a restart"
device_info_screenshot device-info-1.png

reboot_vm

log "after the restart"
wait_for_desktop
sleep 20
screenshot desktop-2.png

log "check 2b: reset"
vm_root "ls -laZ /var/home/schule; ls -la /var/home/admin"
vm_root "test ! -e /var/home/schule/created-by-schule.txt" || fail "the file of schule survived the restart"
vm_root "test ! -e /var/home/schule/Downloads/download.txt" || fail "the download of schule survived the restart"
vm_root "test ! -e /var/tmp/schule-was-here.txt" || fail "the file of schule in /var/tmp survived the restart"
vm_root "test -f /var/home/admin/created-by-admin.txt" || fail "the file of admin is gone"
[ "$(vm_root "stat -c '%U %a' /var/home/schule")" = "schule 700" ] || fail "the new home of schule has the wrong owner or mode"
vm_root "ls -Zd /var/home/schule" | grep -q user_home_dir_t || fail "the new home of schule has the wrong SELinux label"
vm_root "journalctl -b -u goldfish-reset-home.service --no-pager" | tee "$artifacts/goldfish-reset-home.log"
pass "check 2: the files of schule are gone after the restart, the file of admin stays; new home owned by schule, mode 700, labelled user_home_dir_t"

log "check 3c / 4b: the new version is active"
bootc_status=$(vm_root "bootc status --format json")
vm_root "bootc status"
[ "$(json_value .status.booted.image.version "$bootc_status")" = "$next_version" ] || fail "the booted version is not ${next_version}"
[ "$(json_value .status.rollback.image.version "$bootc_status")" = "$version" ] || fail "the previous version is not kept for rollback"
pass "check 3: ${next_version} is active after the restart; ${version} is kept as rollback"
info=$(vm_ssh goldfish-device-info --json)
echo "$info"
vm_ssh goldfish-device-info --text
vm_ssh "LANG=de_DE.UTF-8 goldfish-device-info --text"
[ "$(json_value .version "$info")" = "$next_version" ] || fail "Device Info shows version $(json_value .version "$info"), expected ${next_version}"
[ "$(json_value .update_staged "$info")" = false ] || fail "Device Info still shows a waiting update"
vm_ssh "grep '^PRETTY_NAME=' /usr/lib/os-release" | grep -q "$next_version" || fail "PRETTY_NAME does not show the version"
pass "check 4: Device Info shows version ${next_version} and no waiting update"
device_info_screenshot device-info-2.png

log "Settings -> About (OS name and version from os-release)"
vm_root "systemd-run --quiet --user --machine=schule@.host --unit=goldfish-test-about gnome-control-center system about"
sleep 10
screenshot settings-about.png
vm_root "systemctl --user --machine=schule@.host stop goldfish-test-about" || true

log "German texts"
vm_root "systemd-run --quiet --user --machine=schule@.host --unit=goldfish-test-de --setenv=LANG=de_DE.UTF-8 goldfish-device-info"
sleep 8
screenshot device-info-de.png
vm_root "systemctl --user --machine=schule@.host stop goldfish-test-de" || true

log "admin tools (shown as root on the session screen)"
show_as_root goldfish-test-update-now goldfish-update-now
sleep 25
screenshot update-now.png
stop_as_root goldfish-test-update-now
show_as_root goldfish-test-device-setup goldfish-device-setup
sleep 8
screenshot device-setup.png
stop_as_root goldfish-test-device-setup

log "Device setup applies new answers (same script and stdin interface as the tool)"
printf '%s\n' "$admin_password" 'ROOM=Test' 'NUMBER=02' 'BOOKMARKS=""' |
    vm_ssh "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -"
[ "$(vm_ssh hostname)" = test-02 ] || fail "Device setup did not rename the device to test-02"
vm_ssh "jq -e '(.policies.Bookmarks == null) and .policies.DisplayBookmarksToolbar == \"never\"' /etc/firefox/policies/policies.json" > /dev/null ||
    fail "Device setup did not remove the bookmarks"
vm_ssh cat /etc/goldfish/device.env
pass "Device setup: device renamed to test-02, bookmarks removed, toolbar hidden"

echo
echo "All checks passed."
