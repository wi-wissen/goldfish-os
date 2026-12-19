#!/usr/bin/env bash
# Throw-away trial (branch claude/taskbar-trial only, never on main): screenshots
# of taskbar spacing variants on the published image with the branch's system/ laid over
# it (overlay.Containerfile), one VM, no checks.
#
#   taskbar-trial.sh IMAGE WORKDIR
#
# Part B: the sidebars of Device setup and Schulserver with each icon set of
#         icons-trial/sets.txt (light and dark style).
# Part A: taskbar, start menu (ArcMenu) and Files with the default icon theme
#         and with MoreWaita (after goldfish-apps has installed the apps).
set -euo pipefail
image=$1
work=$2
here=$(cd "$(dirname "$0")" && pwd)
artifacts=$work/artifacts
mkdir -p "$artifacts"
admin_password=$(openssl rand -hex 16)
echo "::add-mask::${admin_password}"
pairing_key=$(openssl rand -base64 32)
echo "::add-mask::${pairing_key}"
bridge=gfbr0
net=192.168.77
ip=$net.11
mac=52:54:00:77:00:11

log() { echo "==> $*"; }
vm_ssh() {
    sshpass -p "$admin_password" ssh \
        -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        -o LogLevel=ERROR -o ConnectTimeout=5 -o ServerAliveInterval=5 \
        "admin@${ip}" "$@"
}
vm_root() {
    printf '%s\n' "$admin_password" | vm_ssh "sudo -S -p '' bash -c $(printf '%q' "$1")"
}
monitor() { echo "$1" | sudo socat - "UNIX-CONNECT:${work}/monitor.sock" > /dev/null; }
press() {
    local key
    for key in "$@"; do
        monitor "sendkey ${key}"
        sleep 0.3
    done
}
screenshot() {
    monitor "screendump ${artifacts}/$1 -f png"
    sleep 1
    sudo chown "$(id -u):$(id -g)" "$artifacts/$1"
    log "screenshot $1"
}
as_schule() {
    vm_root "runuser -u schule -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus bash -c $(printf '%q' "$1")"
}
in_session() { # unit command...
    local unit=$1
    shift
    vm_root "systemd-run --quiet --user --machine=schule@.host --collect --unit=${unit} --property=KillMode=process $*"
}
# gui UNIT COMMAND: runs COMMAND as root on schule's screen.
gui() {
    vm_root "loginctl enable-linger root && systemctl start user@0.service" > /dev/null 2>&1 || true
    vm_root "systemd-run --quiet --user --machine=root@.host --unit=$1 --setenv=WAYLAND_DISPLAY=/run/user/1000/wayland-0 --setenv=XDG_DATA_DIRS=/usr/local/share:/usr/share $2"
}
gui_stop() { vm_root "systemctl --user --machine=root@.host stop $1; systemctl --user --machine=root@.host reset-failed $1" > /dev/null 2>&1 || true; }
finish() {
    vm_root "journalctl -b --no-pager -o short-monotonic --user-unit 'gf-*' --machine=root@.host" > "$artifacts/journal-gui.log" 2>&1 || true
    vm_root "journalctl -b --no-pager -o cat -u goldfish-apps.service" > "$artifacts/goldfish-apps.log" 2>&1 || true
    sudo chown -R "$(id -u):$(id -g)" "$artifacts" || true
}
trap finish EXIT

log "bridge ${bridge} with DHCP and NAT"
sudo ip link add "$bridge" type bridge
sudo ip addr add "$net.1/24" dev "$bridge"
sudo ip link set "$bridge" up
sudo ip tuntap add dev gftap-pc mode tap
sudo ip link set gftap-pc master "$bridge"
sudo ip link set gftap-pc up
if sudo modprobe br_netfilter 2> /dev/null; then
    sudo sysctl -q -w net.bridge.bridge-nf-call-iptables=0 net.bridge.bridge-nf-call-ip6tables=0
fi
sudo sysctl -q -w net.ipv4.ip_forward=1
sudo iptables -t nat -A POSTROUTING -s "$net.0/24" ! -o "$bridge" -j MASQUERADE
sudo iptables -I FORWARD -i "$bridge" -j ACCEPT
sudo iptables -I FORWARD -o "$bridge" -j ACCEPT
dns=$(resolvectl dns 2> /dev/null | grep -oE '([0-9]+\.){3}[0-9]+' | grep -v '^127\.' | head -n 1 || true)
sudo dnsmasq --interface="$bridge" --bind-interfaces --except-interface=lo --port=0 \
    --dhcp-range="$net.100,$net.200,12h" --dhcp-host="${mac},${ip}" \
    --dhcp-option="option:dns-server,${dns:-8.8.8.8}" \
    --pid-file="$work/dnsmasq.pid" --log-facility="$work/dnsmasq.log"

log "installing ${image} into a disk image"
sudo podman image exists "$image" || sudo podman pull "$image"
truncate -s 40G "$work/disk.raw"
sudo podman run --rm --privileged --pid=host --security-opt label=type:unconfined_t \
    -v /dev:/dev -v /var/lib/containers:/var/lib/containers -v "$work:/output" \
    "$image" \
    bootc install to-disk --via-loopback --generic-image --wipe --filesystem xfs \
    --target-imgref "$image" --karg console=ttyS0,115200 /output/disk.raw
sudo podman rmi "$image" > /dev/null || true

put_file() { # path mode label content
    sudo install -d "$(dirname "$1")"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$(dirname "$1")"
    printf '%s' "$4" | sudo tee "$1" > /dev/null
    sudo chmod "$2" "$1"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$1"
}
loop=$(sudo losetup --find --partscan --show "$work/disk.raw")
sudo udevadm settle
root_part=$(sudo blkid --match-token TYPE=xfs --output device "${loop}"p* | head -n 1)
sudo mkdir -p /mnt/goldfish
sudo mount -o nouuid "$root_part" /mnt/goldfish
deploy=$(echo /mnt/goldfish/ostree/deploy/default/deploy/*.0)
setup=/mnt/goldfish/ostree/deploy/default/var/lib/goldfish/setup
put_file "$setup/device.json" 0600 var_lib_t '{"version": 1, "room": "r12", "number": "01"}
'
put_file "$setup/admin.json" 0600 var_lib_t "{\"version\": 1, \"password\": \"${admin_password}\"}
"
# The VM's name is the server's name: it takes the role by itself, so that
# Device setup shows the page Server and the app Schulserver runs.
put_file "$setup/server.json" 0600 var_lib_t "{\"version\": 1, \"key\": \"${pairing_key}\", \"server\": \"r12-01\"}
"
sudo chmod 0700 "$setup"
sudo setfattr -n security.selinux -v system_u:object_r:var_lib_t:s0 "$(dirname "$setup")"
sudo ln -s /usr/lib/systemd/system/sshd.service "$deploy/etc/systemd/system/multi-user.target.wants/sshd.service"
sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy/etc/systemd/system/multi-user.target.wants/sshd.service"
zone_with_ssh=$(sudo sed 's|</zone>|  <service name="ssh"/>\n</zone>|' "$deploy/usr/lib/firewalld/zones/goldfish.xml")
put_file "$deploy/etc/firewalld/zones/goldfish.xml" 0644 firewalld_etc_rw_t "$zone_with_ssh"
sudo umount /mnt/goldfish
sudo losetup --detach "$loop"

cp /usr/share/OVMF/OVMF_VARS_4M.fd "$work/vars.fd"
sudo qemu-system-x86_64 \
    -name goldfish-pc -machine q35,accel=kvm -cpu host -smp 4 -m 6144 \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive if=pflash,format=raw,file="$work/vars.fd" \
    -drive file="$work/disk.raw",format=raw,if=virtio,cache=unsafe \
    -netdev tap,id=net0,ifname=gftap-pc,script=no,downscript=no \
    -device virtio-net-pci,netdev=net0,mac="$mac" \
    -device virtio-vga,xres=1920,yres=1080 -display none \
    -serial file:"$artifacts/serial.log" \
    -monitor unix:"$work/monitor.sock",server,nowait \
    -pidfile "$work/qemu.pid" -daemonize

deadline=$((SECONDS + 600))
until vm_ssh true 2> /dev/null; do
    [ $SECONDS -lt $deadline ] || { tail -n 50 "$artifacts/serial.log"; exit 1; }
    sleep 5
done
log "VM is up"
deadline=$((SECONDS + 300))
until vm_ssh "pgrep -u schule -x gnome-shell" > /dev/null; do
    [ $SECONDS -lt $deadline ] || { echo "no desktop"; exit 1; }
    sleep 5
done
sleep 20
vm_root "rpm -q gtk4 libadwaita adwaita-icon-theme gnome-shell; cat /usr/lib/os-release | grep -i version" > "$artifacts/versions.txt" 2>&1 || true

log "waiting for goldfish-apps to install the apps"
deadline=$((SECONDS + 3600))
until vm_ssh "journalctl --no-pager -o cat -u goldfish-apps.service | grep -q 'apps of the list are installed'"; do
    [ $SECONDS -lt $deadline ] || { log "goldfish-apps did not finish"; break; }
    sleep 30
done
sleep 20
d2p=/usr/share/gnome-shell/extensions/dash-to-panel@jderose9.github.com
vm_ssh "jq -c '{version, \"version-name\"}' $d2p/metadata.json; grep -A3 -E 'name=\"(panel-sizes|appicon-padding|appicon-margin)\"' $d2p/schemas/*.gschema.xml; grep -n 'appicon-padding' $d2p/taskbar.js" > "$artifacts/dash-to-panel-schema.txt" 2>&1 || true
key=org.gnome.shell.extensions.dash-to-panel
in_session gf-files nautilus --new-window /var/home/schule
sleep 8
in_session gf-calc flatpak run org.gnome.Calculator
sleep 12
# label padding margin unfocused focused dot-size radius
while read -r -u 3 label padding margin unfocused focused size radius; do
    as_schule "gsettings set $key appicon-padding $padding && gsettings set $key appicon-margin $margin &&
        gsettings set $key dot-style-unfocused $unfocused && gsettings set $key dot-style-focused $focused &&
        gsettings set $key dot-size $size && gsettings set $key highlight-appicon-hover-border-radius $radius"
    as_schule "echo $label: \$(for k in panel-sizes appicon-padding appicon-margin dot-style-unfocused dot-style-focused dot-size dot-position focus-highlight highlight-appicon-hover-border-radius; do printf '%s=%s ' \$k \$(gsettings get $key \$k); done)" >> "$artifacts/values.txt" 2>&1 || true
    sleep 6
    screenshot "taskbar-$label.png"
done 3<<'EOF2'
a 8 8 DOTS DASHES 3 8
d 8 8 DOTS DOTS 3 8
EOF2
# D+: the dots lifted by 3 px with a few lines appended to the extension's
# stylesheet (test only, on a transient /usr overlay); disable and enable
# reloads it.
vm_root "bootc usr-overlay > /dev/null 2>&1 || true
    printf '\n.dtp-dots-container StDrawingArea { margin-bottom: 3px; }\n' >> $d2p/stylesheet.css; tail -3 $d2p/stylesheet.css" > "$artifacts/dplus-css.txt" 2>&1 || true
as_schule "gnome-extensions disable dash-to-panel@jderose9.github.com; sleep 4; gnome-extensions enable dash-to-panel@jderose9.github.com" || true
sleep 8
as_schule "gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell/Extensions --method org.gnome.Shell.Extensions.GetExtensionInfo dash-to-panel@jderose9.github.com" > "$artifacts/d2p-state.txt" 2>&1 || true
in_session gf-calc2 flatpak run org.gnome.Calculator
sleep 6
as_schule "gsettings get $key dot-style-focused" >> "$artifacts/values.txt" 2>&1 || true
screenshot taskbar-dplus.png
