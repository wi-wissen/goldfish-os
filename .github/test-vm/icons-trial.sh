#!/usr/bin/env bash
# Throw-away trial (branch claude/icons-trial only, never on main): screenshots
# of icon variants on the published image with the branch's system/ laid over
# it (overlay.Containerfile), one VM, no checks.
#
#   icons-trial.sh IMAGE WORKDIR MOREWAITA_DIR
#
# Part B: the sidebars of Device setup and Schulserver with each icon set of
#         icons-trial/sets.txt (light and dark style).
# Part A: taskbar, start menu (ArcMenu) and Files with the default icon theme
#         and with MoreWaita (after goldfish-apps has installed the apps).
set -euo pipefail
image=$1
work=$2
morewaita=$3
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

# --- Part B: sidebars ---------------------------------------------------------------------

tar -C "$here/icons-trial/icons" -cf "$work/trial-icons.tar" .
vm_ssh "cat > /tmp/trial-icons.tar" < "$work/trial-icons.tar"
vm_ssh "cat > /tmp/trial-patch.py" < "$here/icons-trial/patch.py"
vm_root "install -d /usr/local/share/icons/hicolor/scalable/actions &&
    tar -C /usr/local/share/icons/hicolor/scalable/actions --no-same-owner -xf /tmp/trial-icons.tar &&
    cp /usr/share/icons/hicolor/index.theme /usr/local/share/icons/hicolor/ &&
    ls -l /usr/local/share/icons/hicolor/scalable/actions" > "$artifacts/trial-icons.txt" 2>&1
vm_root "systemctl is-active goldfish-server.service; cat /var/lib/goldfish/server-roles.json" >> "$artifacts/trial-icons.txt" 2>&1 || true

while read -r -u 3 set device network apps desktop rooms netdrives server geraete; do
    [ -n "$set" ] || continue
    log "icon set ${set}"
    vm_root "python3 /tmp/trial-patch.py $set $device $network $apps $desktop $rooms $netdrives $server $geraete"
    for style in light dark; do
        scheme=prefer-light
        [ "$style" = light ] || scheme=prefer-dark
        gui gf-setup "env ADW_DEBUG_COLOR_SCHEME=$scheme python3 /tmp/gf-device-setup-$set"
        sleep 12
        screenshot "b-${set}-device-setup-${style}.png"
        gui_stop gf-setup
        sleep 2
        gui gf-app "env ADW_DEBUG_COLOR_SCHEME=$scheme python3 /tmp/gf-server-app-$set"
        sleep 10
        screenshot "b-${set}-schulserver-${style}.png"
        gui_stop gf-app
        sleep 2
    done
done 3< <(grep -v '^#' "$here/icons-trial/sets.txt")

# --- Part A: app icons --------------------------------------------------------------------

log "waiting for goldfish-apps to install the apps"
deadline=$((SECONDS + 3600))
until vm_ssh "journalctl --no-pager -o cat -u goldfish-apps.service | grep -q 'apps of the list are installed'"; do
    [ $SECONDS -lt $deadline ] || { log "goldfish-apps did not finish; screenshots with what is there"; break; }
    sleep 30
done
vm_ssh "flatpak list --system --app --columns=application" > "$artifacts/apps.txt" 2>&1 || true
sleep 20

tar -C "$morewaita" -cf "$work/morewaita.tar" index.theme scalable symbolic 16x16 LICENSE
vm_ssh "cat > /tmp/morewaita.tar" < "$work/morewaita.tar"

shots() { # label
    press shift
    sleep 3
    screenshot "a-$1-taskbar.png"
    press meta_l
    sleep 4
    screenshot "a-$1-startmenu.png"
    press esc
    sleep 2
    in_session "gf-files-$1" nautilus --new-window /var/home/schule
    sleep 10
    screenshot "a-$1-files.png"
    as_schule "nautilus -q 2> /dev/null || pkill -u schule -x nautilus" || true
    sleep 3
}
shots jetzt
as_schule "gsettings get org.gnome.desktop.interface icon-theme" > "$artifacts/icon-theme-before.txt" 2>&1 || true

log "MoreWaita (bootc usr-overlay, /usr/share/icons/MoreWaita)"
vm_root "bootc usr-overlay && install -d /usr/share/icons/MoreWaita &&
    tar -C /usr/share/icons/MoreWaita --no-same-owner -xf /tmp/morewaita.tar &&
    gtk-update-icon-cache -f -t /usr/share/icons/MoreWaita" > "$artifacts/morewaita-install.txt" 2>&1
as_schule "gsettings set org.gnome.desktop.interface icon-theme MoreWaita && gsettings get org.gnome.desktop.interface icon-theme" > "$artifacts/icon-theme-after.txt" 2>&1 || true
sleep 8
shots morewaita
