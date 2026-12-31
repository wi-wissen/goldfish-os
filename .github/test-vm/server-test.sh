#!/usr/bin/env bash
# VM test of the school server (server/), stage S1 of docs/SPEC.md: roles,
# pairing, inventory; the checks of later stages are sourced from their own
# files (server-s2-test.sh: settings distribution and server change;
# server-accounts-test.sh: accounts, folders, passwords). Called by .github/workflows/test-vm.yml (job
# "server") on a runner with KVM.
#
#   server-test.sh IMAGE WORKDIR
#
# Also run by .github/workflows/test-server.yml on the published image with
# the branch's parts laid over it (overlay.Containerfile), without an image build.
#
# Installs IMAGE once with bootc install to-disk and copies the disk for
# four VMs on one virtual network: a bridge on the runner (gfbr0, 192.168.77.1)
# with DHCP (dnsmasq) and NAT to the internet. Both VMs get the same
# server.json (a pairing key made here for this run, "server": "r12-01").
#
#   r12-01  the server VM: its name equals "server", so it takes the role by
#           itself
#   r12-02  the device VM: started first, before the server VM is there
#   r13-01  a second school server (switch Schulserver on, server.json
#           without a name), started only for check 8
#   r14-01  a new school server set up like r13-01, started only for the
#           checks of stage S7 (backup and restore), see server-s7-test.sh
#
# Checks (PASS/FAIL lines; the first FAIL ends the test):
#   1. the device VM, alone, is not paired and retries
#   2. the server VM takes the role by its name: service, port 47110,
#      announcement (mDNS) with name and roles, code in Device setup
#   3. the device pairs by itself at its next update check (the server came
#      later), by the key; its report arrives
#   4. a server VM with the right name but without the key: the device
#      refuses it and sends it no report
#   5. reading the stick with server.json pairs the device again by the key
#   6. Device setup's "Mit Server verbinden": the same code on both sides,
#      a wrong admin password pairs nothing, the right one pairs
#   7. the app Schulserver, page Geraete: name, room, seat, MAC, model,
#      image version, last seen of the device; the CSV export has the same
#      values
#   8. server.json without "server": the device pairs with the VM where
#      Schulserver is switched on; with a second such VM (r13-01) it pairs
#      with neither and Device setup says so
#   C1.-C2. update channels without and with the school server, see
#      server-channel-test.sh
#   9.-23. accounts, groups, folders, files and passwords (stage S4), see
#      server-accounts-test.sh
#   S5 1.-8. teacher permission and power (stage S5, a third VM as pupil
#      device), see server-s5-test.sh
#   Look 1.-8. Darstellung: style, accent colour, wallpaper and pointer
#      speeds of a signed-in person in .goldfish.json on the own drive, on
#      both devices, after Abmelden and a restart, hostile files, a
#      read-only share, a drive of netdrives.json marked personal, kept by
#      backup and restore with the files; the window's own icon; the
#      device's default from desktop.json; Device setup's page Desktop with
#      its pickers, see server-appearance-test.sh
#   S7 1.-6. backup and restore with accounts, groups, settings and files
#      on the new server r14-01, the device follows the change, see
#      server-s7-test.sh
#
# Test-only changes as in migration-test.sh: serial console, SSH, the apps
# are not installed. Screenshots and logs end up in WORKDIR/artifacts.
set -euo pipefail

image=$1
work=$2
artifacts=$work/artifacts
mkdir -p "$artifacts"

# shellcheck source=shell-crash.sh
source "$(dirname "$0")/shell-crash.sh"
# shellcheck source=no-desktop.sh
source "$(dirname "$0")/no-desktop.sh"

admin_password=$(openssl rand -hex 16)
echo "::add-mask::${admin_password}"
# r12-01's main password: the devices get only the admin password, which is both
# until server-s2-test.sh changes them.
main_password=$admin_password
pairing_key=$(openssl rand -base64 32)
echo "::add-mask::${pairing_key}"

bridge=gfbr0
net=192.168.77
declare -A ip=([server]=$net.11 [device]=$net.12 [second]=$net.13 [fresh]=$net.14)
declare -A mac=([server]=52:54:00:77:00:11 [device]=52:54:00:77:00:12 [second]=52:54:00:77:00:13 [fresh]=52:54:00:77:00:14)
declare -A name=([server]=r12-01 [device]=r12-02 [second]=r13-01 [fresh]=r14-01)

log() { echo "==> $*"; }
passes=0
pass() {
    passes=$((passes + 1))
    echo "PASS: $*"
}
fail() {
    echo "::error::FAIL: $*"
    exit 1
}

# vm_ssh VM COMMAND..., vm_root VM SCRIPT
vm_ssh() {
    local vm=$1
    shift
    sshpass -p "$admin_password" ssh \
        -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        -o LogLevel=ERROR -o ConnectTimeout=5 -o ServerAliveInterval=5 \
        "admin@${ip[$vm]}" "$@"
}
vm_root() {
    printf '%s\n' "$admin_password" | vm_ssh "$1" "sudo -S -p '' bash -c $(printf '%q' "$2")"
}
wait_for_ssh() {
    local deadline=$((SECONDS + 600))
    while [ $SECONDS -lt $deadline ]; do
        if vm_ssh "$1" true 2> /dev/null; then
            log "$1 VM is up"
            # admin's user manager stays between the test's many short sessions: it
            # ends with the last one (logind.conf.d/50-goldfish-guest.conf), and a
            # session that starts in the same moment would end with it.
            vm_root "$1" "loginctl enable-linger admin" > /dev/null 2>&1 || true
            return 0
        fi
        sleep 5
    done
    tail -n 50 "$artifacts/serial-$1.log" || true
    fail "the $1 VM did not come up over SSH within 10 minutes"
}
# Waits for guest's graphical session on a VM. An ordering cycle of the units
# fails at once (check_ordering_cycle); a timeout saves the state of the VM
# and names the cause as far as the journal shows it (no_desktop_report).
wait_for_desktop() {
    local deadline=$((SECONDS + 300)) session
    check_ordering_cycle "$1" vm_root "$1"
    while [ $SECONDS -lt $deadline ]; do
        session=$(vm_ssh "$1" "loginctl list-sessions --no-legend | awk '\$3 == \"guest\" {print \$1}' | head -n 1" || true)
        if [ -n "$session" ] &&
            [ "$(vm_ssh "$1" loginctl show-session "$session" --property=Active --value)" = yes ] &&
            vm_ssh "$1" pgrep -u guest -x gnome-shell > /dev/null; then
            return 0
        fi
        sleep 5
    done
    screenshot "$1" "no-desktop-$1.png" || true
    fail "guest did not reach a graphical session on the $1 VM within 5 minutes: $(no_desktop_report "$1" vm_root "$1") (no-desktop-$1.png)"
}
screenshot() { # VM FILE
    # Wakes the display first: after a long check the screen is blanked.
    sudo python3 "$(dirname "$0")/vm-shot.py" "$work/monitor-$1.sock" "$artifacts/$2"
    sudo chown "$(id -u):$(id -g)" "$artifacts/$2"
    log "screenshot $2"
}
# gui VM UNIT COMMAND: runs COMMAND as root on guest's screen.
gui() {
    vm_root "$1" "loginctl enable-linger root && systemctl start user@0.service" > /dev/null 2>&1 || true
    vm_root "$1" "systemd-run --quiet --user --machine=root@.host --unit=$2 --setenv=WAYLAND_DISPLAY=/run/user/1000/wayland-0 $3"
}
gui_stop() { vm_root "$1" "systemctl --user --machine=root@.host stop $2" > /dev/null 2>&1 || true; }
# The paired server's data on the device ("" if not paired).
pairing() { vm_root device "test -f /var/lib/goldfish/server/pairing.json && jq -c '{name, by, kind, fingerprint, address}' /var/lib/goldfish/server/pairing.json || true"; }
device_status() { vm_ssh device "cat /var/lib/goldfish/server-status.json 2> /dev/null || echo '{}'"; }
# Waits until the device sees r12-01 announced again by mDNS. A restart of
# goldfish-server withdraws the announcement (avahi's goodbye) and publishes
# it again about a second later; the client's search (avahi-browse
# --terminate) only reads what is known at that moment, so a device that
# searches in between finds nothing and tries again only at its next start
# or update check (runs 50783660854 check 4, 50790922841 check 5).
wait_announced() { # WHAT
    for _ in $(seq 30); do
        vm_ssh device "/usr/libexec/goldfish-server/goldfish-server-client discover 3" | jq -e 'any(.[]; .name == "r12-01")' > /dev/null 2>&1 && return 0
        sleep 2
    done
    fail "$1: the device does not see r12-01 announced by mDNS"
}
# The server's devices, as the app gets them (its root helper).
server_devices() {
    vm_root server "printf '%s\n' '{\"command\": \"devices\"}' | /usr/libexec/goldfish-server/goldfish-server-admin | tail -n 1"
}
unpair_device() {
    vm_root device "rm -rf /var/lib/goldfish/server /var/lib/goldfish/server-status.json"
}
# shellcheck source=.github/test-vm/server-site-shots.sh
. "$(dirname "$0")/server-site-shots.sh"
finish() {
    for vm in server device second fresh; do
        vm_root "$vm" "journalctl --no-pager -o short-monotonic -u 'goldfish-*' -u avahi-daemon" > "$artifacts/journal-$vm.log" 2>&1 || true
        # Why a connection of the test ended: sign-ins, sign-outs, the network.
        vm_root "$vm" "journalctl -b --no-pager -o short-monotonic -u systemd-logind -u 'user@*' -u 'user-runtime-dir@*' -u sshd -u NetworkManager | tail -n 600; uptime" > "$artifacts/journal-sessions-$vm.log" 2>&1 || true
        vm_root "$vm" "cat /var/lib/goldfish-server/devices.json 2> /dev/null | jq 'map_values(del(.token_sha256))'" > "$artifacts/devices-$vm.json" 2>&1 || true
    done
    # shellcheck disable=SC2024 # sudo reads the root-owned log; the copy is the runner's
    sudo cat "$work/dnsmasq.log" > "$artifacts/dnsmasq.log" 2> /dev/null || true
    sudo chown -R "$(id -u):$(id -g)" "$artifacts" || true
}
trap finish EXIT

# --- The virtual network ------------------------------------------------------------------

log "bridge ${bridge} with DHCP and NAT"
sudo ip link add "$bridge" type bridge
sudo ip addr add "$net.1/24" dev "$bridge"
sudo ip link set "$bridge" up
for vm in server device second fresh; do
    sudo ip tuntap add dev "gftap-$vm" mode tap
    sudo ip link set "gftap-$vm" master "$bridge"
    sudo ip link set "gftap-$vm" up
done
# Frames between the VMs stay on the bridge: not through iptables, where
# Docker's FORWARD policy drops them.
if sudo modprobe br_netfilter 2> /dev/null; then
    sudo sysctl -q -w net.bridge.bridge-nf-call-iptables=0 net.bridge.bridge-nf-call-ip6tables=0
fi
sudo sysctl -q -w net.ipv4.ip_forward=1
sudo iptables -t nat -A POSTROUTING -s "$net.0/24" ! -o "$bridge" -j MASQUERADE
sudo iptables -I FORWARD -i "$bridge" -j ACCEPT
sudo iptables -I FORWARD -o "$bridge" -j ACCEPT
dns=$(resolvectl dns 2> /dev/null | grep -oE '([0-9]+\.){3}[0-9]+' | grep -v '^127\.' | head -n 1 || true)
sudo dnsmasq --interface="$bridge" --bind-interfaces --except-interface=lo --port=0 \
    --dhcp-range="$net.100,$net.200,12h" \
    --dhcp-host="${mac[server]},${ip[server]}" --dhcp-host="${mac[device]},${ip[device]}" \
    --dhcp-host="${mac[second]},${ip[second]}" --dhcp-host="${mac[fresh]},${ip[fresh]}" \
    --dhcp-option="option:dns-server,${dns:-8.8.8.8}" \
    --pid-file="$work/dnsmasq.pid" --log-dhcp --log-facility="$work/dnsmasq.log"

# --- Installation -------------------------------------------------------------------------

log "installing ${image} into a disk image"
# A local image (the fast test, test-server.yml) is not pulled.
sudo podman image exists "$image" || sudo podman pull "$image"
version=$(sudo podman image inspect --format '{{ index .Labels "org.opencontainers.image.version" }}' "$image")
# shellcheck source=.github/test-vm/thin-disks.sh
. "$(dirname "$0")/thin-disks.sh"
disks=$work/disks
thin_disks "$disks"
truncate -s 30G "$disks/disk.raw"
sudo podman run --rm --privileged --pid=host --security-opt label=type:unconfined_t \
    -v /dev:/dev -v /var/lib/containers:/var/lib/containers -v "$disks:/output" \
    "$image" \
    bootc install to-disk --via-loopback --generic-image --wipe --filesystem xfs \
    --target-imgref "$image" --karg console=ttyS0,115200 /output/disk.raw

put_file() { # path mode label content
    sudo install -d "$(dirname "$1")"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$(dirname "$1")"
    printf '%s' "$4" | sudo tee "$1" > /dev/null
    sudo chmod "$2" "$1"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$1"
}
server_json="{\"version\": 1, \"key\": \"${pairing_key}\", \"server\": \"r12-01\"}
"
for vm in server device second fresh; do
    mv -f "$disks/disk.raw" "$disks/disk-$vm.raw" 2> /dev/null || copy_disk "$disks/disk-server.raw" "$disks/disk-$vm.raw"
done
for vm in server device second fresh; do
    loop=$(sudo losetup --find --partscan --show "$disks/disk-$vm.raw")
    sudo udevadm settle
    root_part=$(sudo blkid --match-token TYPE=xfs --output device "${loop}"p* | head -n 1)
    sudo mkdir -p /mnt/goldfish
    sudo mount -o nouuid "$root_part" /mnt/goldfish
    deploy=$(echo /mnt/goldfish/ostree/deploy/default/deploy/*.0)
    setup=/mnt/goldfish/ostree/deploy/default/var/lib/goldfish/setup
    room=${name[$vm]%-*} number=${name[$vm]#*-}
    # r13-01 and r14-01: the switch Schulserver turned on (explicit in device.json), server.json without a name.
    switch="" this_server_json=$server_json
    if [ "$vm" = second ] || [ "$vm" = fresh ]; then
        switch=', "server": true' this_server_json="{\"version\": 1, \"key\": \"${pairing_key}\"}
"
    fi
    put_file "$setup/device.json" 0600 var_lib_t "{\"version\": 1, \"room\": \"${room}\", \"number\": \"${number}\"${switch}}
"
    put_file "$setup/admin.json" 0600 var_lib_t "{\"version\": 1, \"password\": \"${admin_password}\"}
"
    put_file "$setup/server.json" 0600 var_lib_t "$this_server_json"
    sudo chmod 0700 "$setup"
    sudo setfattr -n security.selinux -v system_u:object_r:var_lib_t:s0 "$(dirname "$setup")"
    sudo ln -s /usr/lib/systemd/system/sshd.service "$deploy/etc/systemd/system/multi-user.target.wants/sshd.service"
    sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy/etc/systemd/system/multi-user.target.wants/sshd.service"
    for unit in goldfish-apps.service goldfish-apps-update.service; do
        sudo ln -s /dev/null "$deploy/etc/systemd/system/$unit"
        sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy/etc/systemd/system/$unit"
    done
    # No system image download: the VMs follow IMAGE:latest of school.env
    # (channel stable), and goldfish-update.service (its timer, the catch-up
    # of the check after boot, "Update jetzt laden" of S5) would stage the
    # published image, which the next restart boots instead of the image
    # under test (run 50751547206 attempt 2: r12-03 staged :latest 437 s
    # after boot, and the restart of look check 4 booted 2026.12.20.1, without
    # wallpapers.json). Only the download is replaced: the service still
    # starts and succeeds, with the report to the school server before it,
    # and the check without download (goldfish-update-check) runs unchanged.
    put_file "$deploy/etc/systemd/system/goldfish-update.service.d/90-vm-test.conf" 0644 systemd_unit_file_t "[Service]
ExecStart=
ExecStart=/usr/bin/echo 'VM test: no system image download, the VM keeps the image under test'
"
    zone_with_ssh=$(sudo sed 's|</zone>|  <service name="ssh"/>\n</zone>|' "$deploy/usr/lib/firewalld/zones/goldfish.xml")
    # sudo for admin, for the test only: on a device admin has no root rights.
    put_file "$deploy/etc/sudoers.d/goldfish-test" 0440 etc_t "admin ALL=(ALL) ALL
"
    put_file "$deploy/etc/firewalld/zones/goldfish.xml" 0644 firewalld_etc_rw_t "$zone_with_ssh"
    sudo umount /mnt/goldfish
    sudo losetup --detach "$loop"
done

start_vm() {
    cp /usr/share/OVMF/OVMF_VARS_4M.fd "$work/vars-$1.fd"
    sudo qemu-system-x86_64 \
        -name "goldfish-$1" -machine q35,accel=kvm -cpu host -smp 2 -m 3584 \
        -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
        -drive if=pflash,format=raw,file="$work/vars-$1.fd" \
        -drive file="$disks/disk-$1.raw",format=raw,if=virtio,cache=unsafe \
        -netdev tap,id=net0,ifname="gftap-$1",script=no,downscript=no \
        -device virtio-net-pci,netdev=net0,mac="${mac[$1]}" \
        -device virtio-vga,xres=1920,yres=1080 -display none \
        -serial file:"$artifacts/serial-$1.log" \
        -monitor unix:"$work/monitor-$1.sock",server,nowait \
        -qmp unix:"$work/qmp-$1.sock",server,nowait \
        -device qemu-xhci,id=xhci -device usb-tablet,bus=xhci.0 \
        -pidfile "$work/qemu-$1.pid" -daemonize
}

# --- 1. The device VM alone ---------------------------------------------------------------

log "starting the device VM (r12-02) before the server VM"
start_vm device
wait_for_ssh device
[ "$(vm_ssh device hostname)" = r12-02 ] || fail "the device VM is not r12-02 ($(vm_ssh device hostname))"
for _ in $(seq 60); do
    [ "$(vm_ssh device systemctl show -p ActiveState --value goldfish-server-client.service)" != activating ] && break
    sleep 5
done
device_status | tee "$artifacts/1-device-status.json"
[ -z "$(pairing)" ] || fail "the device is paired although there is no server"
[ "$(vm_root device "stat -c '%U %a' /etc/goldfish/config/server.json")" = "root 600" ] || fail "server.json is not root's with mode 0600 on the device"
[ "$(vm_ssh device "jq -r .server /var/lib/goldfish/server-roles.json")" = false ] || fail "the device VM took the server role"
[ "$(vm_ssh device systemctl is-active goldfish-server.service)" != active ] || fail "goldfish-server runs on the device VM"
device_status | jq -e '.last_result == "not paired" and (.last_error | length > 0)' > /dev/null ||
    fail "the device did not record that it found no server (1-device-status.json)"
pass "device VM alone (server.json from its first boot): not the server, not paired, \"$(device_status | jq -r .last_error)\" recorded; server.json root 0600"

# --- 2. The server VM takes the role by its name ------------------------------------------

log "starting the server VM (r12-01)"
start_vm server
wait_for_ssh server
[ "$(vm_ssh server hostname)" = r12-01 ] || fail "the server VM is not r12-01"
for _ in $(seq 60); do
    vm_ssh server "ss -ltn | grep -q ':47110 '" && break
    sleep 2
done
vm_root server "systemctl status --no-pager goldfish-server.service; ss -ltnp; cat /var/lib/goldfish/server-roles.json; cat /etc/avahi/services/goldfish-server.service; ls -la /var/lib/goldfish-server /var/lib/goldfish-server/tls" > "$artifacts/2-server.txt" 2>&1 || true
[ "$(vm_ssh server systemctl is-active goldfish-server.service)" = active ] || fail "goldfish-server does not run on r12-01 (2-server.txt)"
[ "$(vm_ssh server "jq -c . /var/lib/goldfish/server-roles.json")" = '{"rule_server":true,"server":true,"cache":false}' ] ||
    fail "r12-01 did not take the role by the name in server.json (2-server.txt)"
vm_ssh server "ss -ltn | grep -q ':47110 '" || fail "nothing listens on 47110 on the server (2-server.txt)"
[ "$(vm_root server "stat -c '%a' /var/lib/goldfish-server/tls")" = 700 ] || fail "the server's key folder is not root only"
server_fp=$(vm_ssh server cat /var/lib/goldfish-server/fingerprint)
announced=$(vm_ssh device "/usr/libexec/goldfish-server/goldfish-server-client discover 8")
echo "$announced" | jq . > "$artifacts/2-discover.json"
echo "$announced" | jq -e '.[] | select(.name == "r12-01" and .host == "r12-01.local" and (.roles | index("server")) and .fingerprint == "'"$server_fp"'")' > /dev/null ||
    fail "the device does not find r12-01 by mDNS as r12-01.local with the role server and its certificate (2-discover.json)"
server_code=$(vm_root server "python3 -c 'import sys; sys.path.insert(0, \"/usr/lib/goldfish\"); import goldfish_server as s; print(s.short_code(open(s.FINGERPRINT_FILE).read().strip()))'")
[[ "$server_code" =~ ^[A-Z2-7]{4}\ [A-Z2-7]{4}\ [A-Z2-7]{4}\ [A-Z2-7]{4}$ ]] || fail "the server's code ${server_code} is not four groups of four characters"
pass "r12-01 took the server role by itself (name in server.json): service, port 47110, key folder 0700, mDNS with name, roles and certificate, code ${server_code}"

wait_for_desktop server

# SERVER_STAGES: "all" (one after the other), or one of the parts that run
# side by side as jobs of their own:
#   accounts  stage S1, update channels, S2, S4 and S6 (server-accounts-only.sh).
#             Together, because S4 goes on with what S2 left behind.
#   s5        teacher permission and power (server-s5-only.sh)
#   look      Darstellung, then S7 for its backup (server-look-only.sh)
# or, to try them faster, channel (S1 and the update channels) or s7.
# s5, look and s7 bring their VMs into the state they need, so they begin after
# checks 1 and 2 of S1, without the rest of S1.
stages=${SERVER_STAGES:-all}
s1_checks() {
# The taskbar draws an app's icon at the same size and place whether the app
# is not running, focused, or running behind another window. Files, pinned
# to the taskbar, in all three states: the box around the icon's coloured
# pixels must not change (image-tool.py icon-box).
log "taskbar: the icon of Files not running, focused, running without focus"
tools=$(cd "$(dirname "$0")" && pwd)
pointer() { sudo python3 "$tools/netdrives-tool.py" "$1" "$work/qmp-server.sock" "$2" "$3" || fail "the pointer ($1 $2 $3) through QMP failed"; }
sleep 10
screenshot server taskbar-files-idle.png
# The first icon is the start button, the second Files (the other pinned
# apps are not installed in this test).
read -r slot_left slot_right <<< "$(python3 "$tools/image-tool.py" taskbar-icons "$artifacts/taskbar-files-idle.png" | sed -n 2p)"
[ -n "${slot_right:-}" ] || fail "no app icon next to the start button in the taskbar (taskbar-files-idle.png)"
icon_box() { python3 "$tools/image-tool.py" icon-box "$artifacts/$1" "$slot_left" "$slot_right" || echo none; }
read -r -a idle <<< "$(icon_box taskbar-files-idle.png)"
pointer click $(((slot_left + slot_right) / 2)) 1056
for _ in $(seq 20); do vm_ssh server "pgrep -u guest -x nautilus > /dev/null" && break; sleep 1; done
vm_ssh server "pgrep -u guest -x nautilus > /dev/null" || fail "the click on the second taskbar icon did not start Files (taskbar-files-idle.png)"
pointer move 960 400
sleep 6
screenshot server taskbar-files-focused.png
read -r -a focused <<< "$(icon_box taskbar-files-focused.png)"
# Another window takes the focus; Files keeps running behind it.
gui server goldfish-test-taskbar "goldfish-device-setup"
sleep 10
screenshot server taskbar-files-running.png
read -r -a running <<< "$(icon_box taskbar-files-running.png)"
gui_stop server goldfish-test-taskbar
vm_root server "pkill -u guest -x nautilus" || true
sleep 3
{
    echo "state: left top right bottom, brightness beside the icon, lit pixels in the dot rows"
    echo "not running: ${idle[*]}"
    echo "focused: ${focused[*]}"
    echo "running without focus: ${running[*]}"
} | tee "$artifacts/taskbar-icon-states.txt"
[ "${#idle[@]}" = 6 ] && [ "${#focused[@]}" = 6 ] && [ "${#running[@]}" = 6 ] ||
    fail "the icon of Files was not found in every state (taskbar-icon-states.txt, taskbar-files-*.png)"
# The states really were the three: no dot and no highlight; dot and
# highlight; dot without highlight.
[ "${idle[5]}" = 0 ] && [ "${idle[4]}" -lt 20 ] || fail "Files looks running before it was started (taskbar-icon-states.txt, taskbar-files-idle.png)"
[ "${focused[5]}" -gt 0 ] && [ "${focused[4]}" -ge $((idle[4] + 20)) ] ||
    fail "Files is not shown as the focused app after the click on its icon (taskbar-icon-states.txt, taskbar-files-focused.png)"
[ "${running[5]}" -gt 0 ] && [ "${running[4]}" -lt $((idle[4] + 20)) ] ||
    fail "Files is not shown as running without focus behind another window (taskbar-icon-states.txt, taskbar-files-running.png)"
[ "${idle[*]:0:4}" = "${focused[*]:0:4}" ] && [ "${idle[*]:0:4}" = "${running[*]:0:4}" ] ||
    fail "the icon of Files changes its size or place with the app's state (taskbar-icon-states.txt, taskbar-files-*.png)"
pass "taskbar: the icon of Files has the same box (${idle[*]:0:4}) not running, focused and running without focus (taskbar-icon-states.txt, taskbar-files-idle.png, taskbar-files-focused.png, taskbar-files-running.png)"

gui server goldfish-test-setup "goldfish-device-setup --page server"
sleep 10
screenshot server device-setup-server-on-server.png
site_shot server server-role
gui_stop server goldfish-test-setup

# --- 3. The device pairs by itself at its next update check -------------------------------

log "the device's update check (the server started later)"
vm_root device "timeout 600 systemctl start goldfish-update-check.service" > "$artifacts/3-update-check.txt" 2>&1 || true
for _ in $(seq 30); do [ -n "$(pairing)" ] && break; sleep 2; done
vm_root device "journalctl -b --no-pager -o cat -u goldfish-update-check.service -u goldfish-server-client.service | tail -n 30" >> "$artifacts/3-update-check.txt" 2>&1 || true
paired=$(pairing)
echo "$paired" > "$artifacts/3-pairing.json"
jq -e '.name == "r12-01" and .by == "key" and .kind == "server" and .fingerprint == "'"$server_fp"'" and .address == "r12-01.local"' <<< "$paired" > /dev/null ||
    fail "the device did not pair with r12-01 by the key at its update check (3-pairing.json, 3-update-check.txt)"
devices=$(server_devices)
echo "$devices" | jq 'del(.devices[].token_sha256)' > "$artifacts/3-server-devices.json"
jq -e '.devices[] | select(.name == "r12-02" and (.last_seen | length > 0))' <<< "$devices" > /dev/null ||
    fail "the server has no report of r12-02 (3-server-devices.json)"
pass "the device paired by itself with r12-01 (kept as r12-01.local) by the key at its update check after the server came up, and reported (3-pairing.json, 3-server-devices.json)"

log "a stale address in the pairing"
vm_root device "jq '.address = \"${net}.99\"' /var/lib/goldfish/server/pairing.json > /root/p.json && install -m 0600 /root/p.json /var/lib/goldfish/server/pairing.json && rm /root/p.json"
seen_before=$(server_devices | jq -r '.devices[] | select(.name == "r12-02") | .last_seen')
sleep 2
vm_root device "/usr/libexec/goldfish-server/goldfish-server-client report" > "$artifacts/3-stale-address.txt" 2>&1 ||
    fail "with a stale address the device did not report (3-stale-address.txt)"
[ "$(pairing | jq -r .address)" != "${net}.99" ] || fail "the device kept the stale address (3-stale-address.txt)"
[ "$(server_devices | jq -r '.devices[] | select(.name == "r12-02") | .last_seen')" != "$seen_before" ] ||
    fail "the report with a stale address did not arrive"
pass "a stale address (${net}.99) in the pairing: the device found r12-01 again by mDNS and its pinned certificate ($(pairing | jq -r .address)) and reported"

# The boot unit, the update check and Device setup may start the client at the same moment
# (the update check's timer once ran right after a manual check, while the test reported).
log "two reports at once, with a stale address"
vm_root device "jq '.address = \"${net}.99\"' /var/lib/goldfish/server/pairing.json > /root/p.json && install -m 0600 /root/p.json /var/lib/goldfish/server/pairing.json && rm /root/p.json"
vm_root device "c=/usr/libexec/goldfish-server/goldfish-server-client; \$c report > /root/r1.txt 2>&1 & p1=\$!; \$c report > /root/r2.txt 2>&1 & p2=\$!; r=0; wait \$p1 || r=1; wait \$p2 || r=1; cat /root/r1.txt /root/r2.txt; rm /root/r1.txt /root/r2.txt; exit \$r" > "$artifacts/3-two-reports.txt" 2>&1 ||
    fail "two reports at once did not both succeed (3-two-reports.txt)"
[ "$(pairing | jq -r .address)" != "${net}.99" ] || fail "after two reports at once the device kept the stale address (3-two-reports.txt)"
vm_root device "ls /var/lib/goldfish/server /var/lib/goldfish" | grep -Eq '\.new$|\.json\.[A-Za-z0-9_]{8}$' && fail "temporary files were left behind (3-two-reports.txt)"
pass "two reports at once with a stale address: both succeeded, one after the other, and the pairing has r12-01's address again"

# --- 4. A server with the right name but without the key ----------------------------------

log "r12-01 without the key"
vm_root server "rm /etc/goldfish/config/server.json" # the role stays by device.json below
printf '%s\n%s\n' "$admin_password" '{"device": {"version": 1, "room": "r12", "number": "01", "server": true}}' |
    vm_ssh server "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -" > "$artifacts/4-server-without-key.txt" 2>&1 ||
    fail "Device setup could not keep the server role without server.json (4-server-without-key.txt)"
for _ in $(seq 30); do vm_ssh server "ss -ltn | grep -q ':47110 '" && break; sleep 2; done
wait_announced "r12-01 without the key"
# The other devices' entries (the server's own entry is refreshed when it starts).
others() { vm_root server "jq -c 'map_values(select(.self != true))' /var/lib/goldfish-server/devices.json"; }
devices_before=$(others)
unpair_device
vm_root device "/usr/libexec/goldfish-server/goldfish-server-client report" > "$artifacts/4-device-report.txt" 2>&1 || true
device_status | tee -a "$artifacts/4-device-report.txt"
[ -z "$(pairing)" ] || fail "the device paired with a server that does not have the key (4-device-report.txt)"
device_status | jq -e '.last_result == "not paired" and (.last_error | test("Verbindungsschlüssel|pairing key"))' > /dev/null ||
    fail "the device does not say that the server has no key (4-device-report.txt)"
[ "$(others)" = "$devices_before" ] ||
    fail "the server without the key got a report"
pass "r12-01 without the key: the device refuses it (\"$(device_status | jq -r .last_error)\") and sends no report"

# --- 5. reading the stick with server.json --------------------------------------------------

log "reading the stick with server.json on both"
for vm in server device; do
    printf '%s' "$server_json" | vm_ssh "$vm" "cat > /tmp/goldfish-test-server.json"
    vm_root "$vm" "rm -rf /root/stick && install -d -m 0700 /root/stick &&
        install -m 0600 /tmp/goldfish-test-server.json /root/stick/server.json && rm /tmp/goldfish-test-server.json &&
        /usr/libexec/goldfish/goldfish-apply-setup --package /root/stick 2>&1; rm -rf /root/stick" > "$artifacts/5-read-stick-$vm.txt" 2>&1 ||
        fail "reading the stick failed on the $vm VM (5-read-stick-$vm.txt)"
    # The server restarts with its key; the device pairs as soon as it has read the stick.
    if [ "$vm" = server ]; then wait_announced "reading the stick with server.json"; fi
done
for _ in $(seq 30); do [ -n "$(pairing)" ] && break; sleep 2; done
paired=$(pairing)
echo "$paired" > "$artifacts/5-pairing.json"
jq -e '.name == "r12-01" and .by == "key"' <<< "$paired" > /dev/null ||
    fail "reading the stick with server.json did not pair the device by the key (5-pairing.json, 5-read-stick-device.txt)"
pass "reading the stick with server.json: the device paired with r12-01 by the key"

# --- 6. Mit Server verbinden: admin password and code -------------------------------------

log "Device setup: Mit Server verbinden"
unpair_device
vm_root device "rm /etc/goldfish/config/server.json" # no pairing by the key
wait_for_desktop device
gui device goldfish-test-connect "goldfish-device-setup --page server --connect r12-01"
sleep 15
screenshot device device-setup-connect-dialog.png
site_shot device connect-dialog
gui_stop device goldfish-test-connect
found=$(vm_ssh device "/usr/libexec/goldfish-server/goldfish-server-client discover 8")
echo "$found" | jq . > "$artifacts/6-discover.json"
entry=$(jq -c '.[] | select(.name == "r12-01")' <<< "$found" | head -n 1)
[ -n "$entry" ] || fail "the device does not find r12-01 (6-discover.json)"
[ "$(jq -r .code <<< "$entry")" = "$server_code" ] || fail "the device shows the code $(jq -r .code <<< "$entry"), the server ${server_code}"
address=$(jq -r .connect <<< "$entry")
printf '%s\n%s\n' "$admin_password" "wrong-$admin_password" |
    vm_ssh device "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup --pair-server $(printf '%q' "$address") ${server_fp}" > "$artifacts/6-wrong-password.txt" 2>&1 &&
    fail "a wrong main password paired (6-wrong-password.txt)"
grep -q "Falsches Hauptpasswort\|Wrong main password" "$artifacts/6-wrong-password.txt" || fail "no message for the wrong main password (6-wrong-password.txt)"
[ -z "$(pairing)" ] || fail "a wrong main password paired"
printf '%s\n%s\n' "$admin_password" "$main_password" |
    vm_ssh device "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup --pair-server $(printf '%q' "$address") ${server_fp}" > "$artifacts/6-pair.txt" 2>&1 ||
    fail "pairing with the main password failed (6-pair.txt)"
jq -e '.name == "r12-01" and .by == "password" and .fingerprint == "'"$server_fp"'"' <<< "$(pairing)" > /dev/null ||
    fail "the device is not paired with r12-01 by the admin password (6-pair.txt)"
vm_root device "/usr/libexec/goldfish-server/goldfish-server-client report" >> "$artifacts/6-pair.txt" 2>&1 || fail "the report after pairing failed (6-pair.txt)"
pass "Mit Server verbinden: the same code ${server_code} on both sides, a wrong admin password pairs nothing, the right one pairs (by password) and the report arrives"

gui device goldfish-test-setup "goldfish-device-setup --page server"
sleep 10
screenshot device device-setup-server-on-device.png
site_shot device device-connected
gui_stop device goldfish-test-setup

# --- 7. The app Schulserver, page Geraete -------------------------------------------------

log "the app Schulserver"
dev_mac=${mac[device]}
dev_model=$(vm_ssh device cat /sys/class/dmi/id/product_name)
dev_version=$(vm_ssh device ". /usr/lib/os-release && echo \$GOLDFISH_VERSION")
[ "$dev_version" = "$version" ] || log "note: the device runs ${dev_version}, the image is labelled ${version}"
gui server goldfish-test-app "/usr/libexec/goldfish-server/goldfish-server-app --report /root/app-report.json --export /root/app-export.csv"
for _ in $(seq 30); do vm_root server "test -s /root/app-report.json && test -s /root/app-export.csv" && break; sleep 2; done
sleep 3
screenshot server app-geraete.png
site_shot server devices
vm_root server "cat /root/app-report.json" > "$artifacts/7-app-report.json" || fail "the app wrote no report"
vm_root server "cat /root/app-export.csv" > "$artifacts/7-app-export.csv" || fail "the app wrote no CSV export"
gui_stop server goldfish-test-app
row=$(jq -c '.rows[] | select(.name == "r12-02")' "$artifacts/7-app-report.json")
[ -n "$row" ] || fail "r12-02 is not in Geräte (7-app-report.json)"
jq -e --arg mac "$dev_mac" --arg model "$dev_model" --arg version "$dev_version" \
    '.room == "r12" and .number == "02" and .mac == $mac and .image_version == $version and (.last_seen == "jetzt" or .last_seen == "now" or (.last_seen | test("^(heute|today) ")))' \
    <<< "$row" > /dev/null || fail "Geräte shows r12-02 as ${row}, expected r12, 02, ${dev_mac}, ${dev_version}, seen now"
# A click on the row: the details of the device, with its model.
gui server goldfish-test-details "/usr/libexec/goldfish-server/goldfish-server-app --report /root/app-details.json --details r12-02"
for _ in $(seq 30); do vm_root server "test -s /root/app-details.json" && break; sleep 2; done
sleep 3
screenshot server app-geraete-details.png
site_shot server device-details
vm_root server "cat /root/app-details.json" > "$artifacts/7-app-details.json" || fail "the app wrote no report of the details"
gui_stop server goldfish-test-details
jq -e --arg mac "$dev_mac" --arg model "$dev_model" '(.details.Modell // .details.Model) == $model and ((.details["MAC-Adresse (Kabel)"] // .details["MAC address (cable)"]) == $mac)' \
    "$artifacts/7-app-details.json" > /dev/null || fail "the details of r12-02 do not show model ${dev_model} and MAC ${dev_mac} (7-app-details.json)"
python3 - "$artifacts/7-app-export.csv" "$dev_mac" "$dev_model" "$dev_version" << 'EOF' || fail "the CSV export does not have the values of Geräte (7-app-export.csv)"
import csv, sys
path, mac, model, version = sys.argv[1:]
with open(path, newline="", encoding="utf-8-sig") as f:
    text = f.read()
assert "\r\n" in text, "no CRLF line ends"
rows = list(csv.DictReader(text.splitlines(), delimiter=";" if text.splitlines()[0].count(";") else ","))
row = [r for r in rows if r["name"] == "r12-02"]
assert row, "r12-02 missing"
row = row[0]
expected = {"room": "r12", "number": "02", "mac_wired": mac, "model": model, "image_version": version}
wrong = {k: row.get(k) for k, v in expected.items() if row.get(k) != v}
assert not wrong, wrong
assert row["last_seen"] and row["date"], "no last_seen or pairing date"
assert any(r["name"] == "r12-01" for r in rows), "the server itself is missing"
print("CSV row of r12-02:", row)
EOF
pass "Geräte shows r12-02 with room r12, seat 02, MAC ${dev_mac}, model ${dev_model}, version ${dev_version}, last seen $(jq -r .last_seen <<< "$row"); its details show the model; the CSV export has the same values (7-app-report.json, 7-app-details.json, 7-app-export.csv, app-geraete.png, app-geraete-details.png)"

# --- 8. server.json without a name: the switched-on server; two of them ------------------

log "server.json without \"server\""
nameless_json="{\"version\": 1, \"key\": \"${pairing_key}\"}
"
read_stick() { # VM: reading the stick with server.json without a name
    printf '%s' "$nameless_json" | vm_ssh "$1" "cat > /tmp/goldfish-test-server.json"
    vm_root "$1" "rm -rf /root/stick && install -d -m 0700 /root/stick &&
        install -m 0600 /tmp/goldfish-test-server.json /root/stick/server.json && rm /tmp/goldfish-test-server.json &&
        /usr/libexec/goldfish/goldfish-apply-setup --package /root/stick 2>&1; rm -rf /root/stick"
}
# r12-01 keeps the role by its switch (explicit in device.json since check 4).
read_stick server > "$artifacts/8-read-stick-server.txt" 2>&1 || fail "reading the stick failed on the server VM (8-read-stick-server.txt)"
for _ in $(seq 30); do vm_ssh server "ss -ltn | grep -q ':47110 '" && break; sleep 2; done
[ "$(vm_ssh server "jq -r .server /var/lib/goldfish/server-roles.json")" = true ] || fail "r12-01 lost the switched-on role (8-read-stick-server.txt)"
# Its restart may still be under way: the port above can be the one from before.
wait_announced "server.json without a name"
unpair_device
read_stick device > "$artifacts/8-read-stick-device.txt" 2>&1 || fail "reading the stick failed on the device VM (8-read-stick-device.txt)"
for _ in $(seq 30); do [ -n "$(pairing)" ] && break; sleep 2; done
jq -e '.name == "r12-01" and .by == "key"' <<< "$(pairing)" > /dev/null ||
    fail "with server.json without a name the device did not pair with the switched-on r12-01 (8-read-stick-device.txt)"
pass "server.json without a name: the device paired by the key with r12-01, where Schulserver is switched on"

log "a second switched-on school server with the key (r13-01)"
start_vm second
wait_for_ssh second
for _ in $(seq 60); do vm_ssh second "ss -ltn | grep -q ':47110 '" && break; sleep 2; done
[ "$(vm_ssh second "jq -r .server /var/lib/goldfish/server-roles.json")" = true ] || fail "r13-01 does not have the switched-on server role"
unpair_device
vm_root device "/usr/libexec/goldfish-server/goldfish-server-client report" > "$artifacts/8-two-servers.txt" 2>&1 || true
device_status | tee -a "$artifacts/8-two-servers.txt"
[ -z "$(pairing)" ] || fail "the device paired although two school servers have the key (8-two-servers.txt)"
device_status | jq -e '.last_error | test("Zwei Schulserver|Two school servers")' > /dev/null ||
    fail "the device does not say that two school servers have the key (8-two-servers.txt)"
gui device goldfish-test-setup "goldfish-device-setup --page server"
sleep 10
screenshot device device-setup-two-servers.png
site_shot device two-servers
gui_stop device goldfish-test-setup
pass "two switched-on school servers with the key (r12-01, r13-01): the device pairs with neither and Device setup says \"$(device_status | jq -r .last_error)\" (device-setup-two-servers.png)"

}
case "$stages" in
    all | accounts | channel) s1_checks ;;
    s5 | look | s7) log "checks 1 and 2 of S1 only: the rest is in the part \"accounts\"" ;;
    *) fail "SERVER_STAGES=${stages} is not a part of this test" ;;
esac

# --- Later stages -------------------------------------------------------------------------

if [ "$stages" = all ] || [ "$stages" = accounts ] || [ "$stages" = channel ]; then
    # shellcheck source=server-channel-test.sh
    source "$(dirname "$0")/server-channel-test.sh"
fi
if [ "$stages" = all ] || [ "$stages" = accounts ]; then
    # shellcheck source=.github/test-vm/server-s2-test.sh
    . "$(dirname "$0")/server-s2-test.sh"

    # shellcheck source=server-accounts-test.sh
    source "$(dirname "$0")/server-accounts-test.sh"
fi

if [ "$stages" = all ] || [ "$stages" = s5 ]; then
    # shellcheck source=server-s5-test.sh
    source "$(dirname "$0")/server-s5-test.sh"
fi
if [ "$stages" = all ] || [ "$stages" = look ]; then
    # shellcheck source=server-appearance-test.sh
    source "$(dirname "$0")/server-appearance-test.sh"
fi
if [ "$stages" = all ] || [ "$stages" = s7 ] || [ "$stages" = look ]; then
    # shellcheck source=server-s7-test.sh
    source "$(dirname "$0")/server-s7-test.sh"
    if declare -F look_after_restore > /dev/null; then
        look_after_restore
    fi
fi

# A check that is skipped without a word must not look like success: some
# stages do more or less depending on what ran before them. Whoever adds or
# removes a check changes the number here.
declare -A checks=([all]=74 [accounts]=47 [channel]=15 [s5]=12 [look]=19 [s7]=8)
[ "$passes" = "${checks[$stages]}" ] || fail "${passes} checks passed in the part \"${stages}\", expected ${checks[$stages]}"
echo "All school server checks passed (${passes} PASS)."
