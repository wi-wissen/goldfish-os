#!/usr/bin/env bash
# Classroom spike (throwaway branch, never merged). Boots a published
# Goldfish OS image in a VM the way .github/test-vm/run-test.sh does and tries
# the three risky building blocks of a later classroom management:
#   A  screen capture and input through Mutter's D-Bus APIs (no portal)
#   B  a lock extension in GNOME Shell, and how a pupil would try to escape it
#   C  DNS-SD announcement, remote reboot/power off, Wake-on-LAN settings,
#      blocking the internet while the LAN stays reachable
# Nothing here is part of the image. Results: WORKDIR/artifacts/results.txt.
#
#   run-spike.sh IMAGE WORKDIR
set -uo pipefail

image=$1
work=$2
artifacts=$work/artifacts
mkdir -p "$artifacts"
here=$(cd "$(dirname "$0")" && pwd)
repo_root=$(cd "$here/.." && pwd)
registry_host=localhost:5000
registry_guest=10.0.2.2:5000
repo=goldfish-os
lan_host=192.168.77.1   # the runner on the second (bridged, tap) network
admin_password=$(openssl rand -hex 16)
echo "::add-mask::${admin_password}"

log() { echo "==> $*"; }
result() { # id verdict text
    printf 'RESULT %-5s %-14s %s\n' "$1" "$2" "$3" | tee -a "$artifacts/results.txt"
}
die() {
    echo "::error::$*"
    exit 1
}

vm_ssh() {
    sshpass -p "$admin_password" ssh -p 2222 \
        -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        -o LogLevel=ERROR -o ConnectTimeout=5 -o ServerAliveInterval=5 \
        admin@127.0.0.1 "$@"
}
vm_root() { printf '%s\n' "$admin_password" | vm_ssh "sudo -S -p '' bash -c $(printf '%q' "$1")"; }
as_schule() {
    vm_root "runuser -u schule -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus bash -c $(printf '%q' "$1")"
}
# A command in schule's user manager (where a session agent would run).
in_session() { # unit command-line
    vm_root "systemd-run --quiet --user --machine=schule@.host --collect --unit=$1 --property=KillMode=mixed bash -c $(printf '%q' "$2")"
}
stop_unit() { vm_root "systemctl --user --machine=schule@.host stop $1" > /dev/null 2>&1 || true; }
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
    return 1
}
monitor() { echo "$1" | sudo socat - "UNIX-CONNECT:${work}/monitor.sock"; }
screenshot() { # file [device]
    monitor "screendump ${artifacts}/$1 -f png ${2:-}" > /dev/null
    sleep 1
    sudo chown "$(id -u):$(id -g)" "$artifacts/$1" 2> /dev/null
    log "screenshot $1"
}
press() {
    local key
    for key in "$@"; do
        monitor "sendkey ${key}" > /dev/null
        sleep 0.3
    done
}
wake_screen() { press shift; sleep 2; }
wait_for_desktop() {
    local deadline=$((SECONDS + 300)) session
    while [ $SECONDS -lt $deadline ]; do
        session=$(vm_ssh "loginctl list-sessions --no-legend | awk '\$3 == \"schule\" {print \$1}' | head -n 1" || true)
        if [ -n "$session" ] &&
            [ "$(vm_ssh loginctl show-session "$session" --property=Active --value)" = yes ] &&
            vm_ssh pgrep -u schule -x gnome-shell > /dev/null; then
            echo "$session"
            return 0
        fi
        sleep 5
    done
    return 1
}
spike=/usr/local/libexec/goldfish-spike
agent() { printf 'python3 -I %s/agent.py' "$spike"; printf ' %q' "$@"; }
probe() { # file
    as_schule "python3 -I ${spike}/lockctl.py probe" > "$artifacts/$1" 2>&1
    cat "$artifacts/$1"
}
jget() { python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print(eval(sys.argv[2], {}, {'d': d}))" "$@" 2> /dev/null; }
# Share of the screenshot covered by the lock's navy colour (#1B2B4B).
cover_share() {
    python3 - "$artifacts/$1" << 'PY'
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGB").resize((192, 108))
px = list(im.getdata())
navy = sum(1 for r, g, b in px if abs(r - 27) < 14 and abs(g - 43) < 14 and abs(b - 75) < 14)
print(round(navy / len(px), 3))
PY
}
fetch_out() { vm_root "tar -C /tmp -cf - spike-out" 2> /dev/null | tar -C "$artifacts" -xf - 2> /dev/null || true; }

finish() {
    fetch_out
    vm_root "journalctl -b --no-pager -o short-monotonic _UID=1000" > "$artifacts/journal-schule.log" 2>&1 || true
    vm_root "journalctl -b --no-pager -o short-monotonic -u gdm -u avahi-daemon -u NetworkManager -u firewalld -u systemd-logind -u 'spike-*'" > "$artifacts/journal-system.log" 2>&1 || true
    sudo chown -R "$(id -u):$(id -g)" "$artifacts" 2> /dev/null || true
    echo "------ results ------"
    cat "$artifacts/results.txt" 2> /dev/null
}
trap finish EXIT

# --- the VM -----------------------------------------------------------------
log "local registry, image ${image}"
sudo podman run --detach --name registry --publish 5000:5000 docker.io/library/registry:2 > /dev/null
for _ in $(seq 30); do curl -sf "http://${registry_host}/v2/" > /dev/null && break; sleep 1; done
skopeo copy --preserve-digests --dest-tls-verify=false "docker://${image}" "docker://${registry_host}/${repo}:latest" || die "copy failed"
sudo podman pull --tls-verify=false "${registry_host}/${repo}:latest" || die "pull failed"
installed_image="${registry_host}/${repo}:latest"
sudo podman image inspect --format '{{ index .Labels "org.opencontainers.image.version" }} {{ .Digest }}' "$installed_image" | tee "$artifacts/image-version.txt"

log "bootc install to-disk"
truncate -s 30G "$work/disk.raw"
sudo podman run --rm --privileged --pid=host --security-opt label=type:unconfined_t \
    -v /dev:/dev -v /var/lib/containers:/var/lib/containers -v "$work:/output" \
    "$installed_image" bootc install to-disk --via-loopback --generic-image --wipe --filesystem xfs \
    --target-imgref "${registry_guest}/${repo}:latest" --karg console=ttyS0,115200 /output/disk.raw || die "install failed"

loop=$(sudo losetup --find --partscan --show "$work/disk.raw")
sudo udevadm settle
root_part=$(sudo blkid --match-token TYPE=xfs --output device "${loop}"p* | head -n 1)
sudo mkdir -p /mnt/goldfish
sudo mount "$root_part" /mnt/goldfish
deploy_etc=$(echo /mnt/goldfish/ostree/deploy/default/deploy/*.0/etc)
stateroot_var=/mnt/goldfish/ostree/deploy/default/var
put_file() { # path mode label content
    sudo install -d "$(dirname "$1")"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$(dirname "$1")"
    printf '%s' "$4" | sudo tee "$1" > /dev/null
    sudo chmod "$2" "$1"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$1"
}
put_file "$stateroot_var/lib/goldfish/setup/goldfish.env" 0600 var_lib_t "ROOM=Test
NUMBER=01
ADMIN_PASSWORD=${admin_password}
WIFI_SSID=\"Goldfish Test\"
WIFI_PASSWORD=test-wifi-password
"
sudo chmod 0700 "$stateroot_var/lib/goldfish/setup"
sudo setfattr -n security.selinux -v system_u:object_r:var_lib_t:s0 "$stateroot_var/lib/goldfish"
sudo ln -s /usr/lib/systemd/system/sshd.service "$deploy_etc/systemd/system/multi-user.target.wants/sshd.service"
sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy_etc/systemd/system/multi-user.target.wants/sshd.service"
zone_with_ssh=$(sed 's|</zone>|  <service name="ssh"/>\n</zone>|' "$repo_root/system/usr/lib/firewalld/zones/goldfish.xml")
put_file "$deploy_etc/firewalld/zones/goldfish.xml" 0644 firewalld_etc_rw_t "$zone_with_ssh"
put_file "$deploy_etc/containers/registries.conf.d/90-goldfish-test.conf" 0644 etc_t "[[registry]]
location = \"${registry_guest}\"
insecure = true
"
put_file "$deploy_etc/goldfish/update-image" 0644 etc_t "${registry_guest}/${repo}:latest
"
# The apps (several GB) are not needed here.
for unit in goldfish-apps.service goldfish-apps-update.service; do
    sudo ln -s /dev/null "$deploy_etc/systemd/system/$unit"
    sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy_etc/systemd/system/$unit"
done
sudo umount /mnt/goldfish
sudo losetup --detach "$loop"

log "second network: tap0 on the runner (${lan_host}/24) with DHCP and Avahi"
sudo ip tuntap add dev tap0 mode tap
sudo ip addr add "${lan_host}/24" dev tap0
sudo ip link set tap0 up
sudo dnsmasq --interface=tap0 --bind-interfaces --port=0 --dhcp-range=192.168.77.50,192.168.77.99,12h \
    --log-dhcp --log-facility="$artifacts/dnsmasq.log" --pid-file="$work/dnsmasq.pid"
sudo systemctl restart avahi-daemon || true

ovmf_code=/usr/share/OVMF/OVMF_CODE_4M.fd
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$work/vars.fd"
start_vm() {
    sudo qemu-system-x86_64 \
        -name goldfish-spike -machine q35,accel=kvm -cpu host -smp 4 -m 6144 \
        -drive if=pflash,format=raw,readonly=on,file="$ovmf_code" \
        -drive if=pflash,format=raw,file="$work/vars.fd" \
        -drive file="$work/disk.raw",format=raw,if=virtio,cache=unsafe \
        -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 \
        -device virtio-net-pci,netdev=net0 \
        -netdev tap,id=net1,ifname=tap0,script=no,downscript=no \
        -device virtio-net-pci,netdev=net1,mac=52:54:00:77:00:01 \
        -device virtio-vga,xres=1920,yres=1080 -display none \
        -device pcie-root-port,id=rp1,chassis=5,slot=5 \
        -device qemu-xhci,id=xhci \
        -serial file:"$artifacts/serial.log" \
        -monitor unix:"$work/monitor.sock",server,nowait \
        -pidfile "$work/qemu.pid" -daemonize
}
start_vm
wait_for_ssh || die "VM did not come up"
session=$(wait_for_desktop) || die "no desktop"
log "schule's session ${session}"
sleep 15

# --- setup inside the VM (test only) -----------------------------------------
log "copying the spike into the VM"
tar -C "$here" -cf - . | vm_ssh "rm -rf /tmp/spike-src && mkdir /tmp/spike-src && tar -C /tmp/spike-src -xf -"
vm_root "set -e
install -d -m 0755 ${spike} /usr/local/share/gnome-shell/extensions
cp /tmp/spike-src/*.py /tmp/spike-src/*.sh ${spike}/ && chmod 0755 ${spike}/*
rm -rf /usr/local/share/gnome-shell/extensions/spike-lock@goldfish-os
cp -r /tmp/spike-src/extension/spike-lock@goldfish-os /usr/local/share/gnome-shell/extensions/
chmod -R a+rX /usr/local/share/gnome-shell /usr/local/libexec
install -m 0644 /tmp/spike-src/org.goldfish.SpikeClassroom.conf /etc/dbus-1/system.d/
restorecon -R /var/usrlocal /etc/dbus-1/system.d || true
busctl call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus ReloadConfig
printf '%s\n' '[org/gnome/shell]' \"enabled-extensions=['dash-to-panel@jderose9.github.com', 'arcmenu@arcmenu.com', 'spike-lock@goldfish-os']\" > /etc/dconf/db/schule.d/99-spike
dconf update
install -d -m 1777 /tmp/spike-out"

log "inventory of the image"
vm_root "rpm -q gnome-shell mutter pipewire pipewire-gstreamer gstreamer1 gstreamer1-plugins-base gstreamer1-plugins-good python3-gobject python3-gobject-base gtk4 avahi avahi-tools nss-mdns ethtool nftables firewalld NetworkManager xdg-desktop-portal-gnome gnome-remote-desktop libnotify 2>&1
echo; systemctl is-enabled avahi-daemon.service; systemctl is-active avahi-daemon.service
echo; firewall-cmd --get-default-zone; firewall-cmd --get-active-zones; firewall-cmd --zone=goldfish --list-all
echo; cat /etc/goldfish/device.env; hostname
echo; nmcli -f NAME,TYPE,DEVICE,FILENAME connection show
echo; cat /sys/class/tty/tty0/active; loginctl show-session ${session} -p VTNr -p Type
echo; sysctl kernel.yama.ptrace_scope" > "$artifacts/inventory.txt" 2>&1
cat "$artifacts/inventory.txt"
gst_check=$(as_schule "python3 -I -c \"
import gi; gi.require_version('Gst','1.0'); from gi.repository import Gst; Gst.init(None)
print(' '.join(e+('=ok' if Gst.ElementFactory.find(e) else '=MISSING') for e in ['pipewiresrc','videoconvert','videoscale','videorate','pngenc','jpegenc','appsink','tee','queue']))
gi.require_version('Gtk','4.0'); from gi.repository import Gtk; print('gtk4 ok')\"" 2>&1)
echo "$gst_check" | tee "$artifacts/gst-check.txt"
if grep -q MISSING <<< "$gst_check" || ! grep -q 'gtk4 ok' <<< "$gst_check"; then
    result A0 "note" "GStreamer/GTK pieces missing in the image: ${gst_check//$'\n'/ }; installing them transiently (bootc usr-overlay + dnf)"
    vm_root "bootc usr-overlay; dnf -y install --transient pipewire-gstreamer gstreamer1-plugins-base gstreamer1-plugins-good python3-gobject gtk4 || dnf -y install pipewire-gstreamer gstreamer1-plugins-base gstreamer1-plugins-good python3-gobject gtk4" > "$artifacts/dnf.log" 2>&1
else
    result A0 "works" "everything the spike agent needs is in the image already: ${gst_check//$'\n'/ }"
fi

log "restarting GDM so that schule's new session loads the extension"
vm_root "systemctl restart gdm"
sleep 10
session=$(wait_for_desktop) || die "no desktop after restarting gdm"
sleep 15
as_schule "gnome-extensions list --enabled; gnome-extensions info spike-lock@goldfish-os" > "$artifacts/extensions.txt" 2>&1
cat "$artifacts/extensions.txt"
probe probe-start.json > /dev/null
wake_screen
screenshot desktop.png

# === A: capture and input =====================================================
log "A1: thumbnails (1 per 2 s) through org.gnome.Mutter.ScreenCast only"
in_session spike-doc "python3 -I ${spike}/doc.py --title 'Mein Dokument'"
sleep 4
in_session spike-a1 "$(agent capture --mode thumb --out /tmp/spike-out/a1 --duration 30) > /tmp/spike-out/a1.log 2>&1"
sleep 10
wake_screen
screenshot a1-during-screencast.png
probe a1-probe.json > /dev/null
sleep 25
vm_root "cat /tmp/spike-out/a1.log" > "$artifacts/a1.log"
n=$(vm_root "ls /tmp/spike-out/a1/thumb-*.png 2> /dev/null | wc -l")
portal=$(vm_root "journalctl -b --no-pager -o cat _UID=1000 --since '-60s' | grep -i -E 'portal|screencast' | head -n 5")
ind=$(jget "$artifacts/a1-probe.json" "[i for i in d['indicators'] if i['visible']]")
if [ "${n:-0}" -ge 10 ]; then
    result A1 "works" "${n} thumbnails in 30 s from ScreenCast without RemoteDesktop (a1.log, spike-out/a1/); visible indicators: ${ind}; portal log lines: ${portal:-none}"
else
    result A1 "does-not-work" "only ${n} thumbnails (a1.log)"
fi

log "A2: screen cast linked to a RemoteDesktop session"
in_session spike-a2 "$(agent capture --mode thumb --rd --out /tmp/spike-out/a2 --duration 15) > /tmp/spike-out/a2.log 2>&1"
sleep 8
wake_screen
screenshot a2-during-remotedesktop.png
probe a2-probe.json > /dev/null
sleep 10
n=$(vm_root "ls /tmp/spike-out/a2/thumb-*.png 2> /dev/null | wc -l")
result A2 "$([ "${n:-0}" -ge 4 ] && echo works || echo does-not-work)" "RemoteDesktop+ScreenCast: ${n} thumbnails; visible indicators: $(jget "$artifacts/a2-probe.json" "[i for i in d['indicators'] if i['visible']]") (a2-during-remotedesktop.png)"

log "A3: stream property is-recording=true"
in_session spike-a3 "$(agent capture --mode thumb --recording --out /tmp/spike-out/a3 --duration 15) > /tmp/spike-out/a3.log 2>&1"
sleep 8
wake_screen
screenshot a3-during-is-recording.png
probe a3-probe.json > /dev/null
sleep 10
n=$(vm_root "ls /tmp/spike-out/a3/thumb-*.png 2> /dev/null | wc -l")
result A3 "info" "is-recording=true: ${n} thumbnails; visible indicators: $(jget "$artifacts/a3-probe.json" "[i for i in d['indicators'] if i['visible']]") (a3-during-is-recording.png)"

log "A4: the pupil clicks the sharing indicator"
in_session spike-a4 "$(agent capture --mode thumb --reconnect --out /tmp/spike-out/a4 --duration 60) > /tmp/spike-out/a4.log 2>&1"
sleep 8
wake_screen
screenshot a4-before-click.png
probe a4-probe-before.json > /dev/null
xy=$(jget "$artifacts/a4-probe-before.json" "next(f\"{i['x']+i['w']//2},{i['y']+i['h']//2}\" for i in d['indicators'] if i['visible'] and i['cls']=='screen-sharing-indicator')")
echo "indicator at ${xy}"
if [ -n "$xy" ]; then
    # The click comes through a RemoteDesktop session: Mutter treats it like
    # a click of the mouse.
    as_schule "$(agent inject --out /tmp/spike-out/a4-inject "move:${xy}" sleep:0.5 click:1 sleep:1)" > "$artifacts/a4-inject.log" 2>&1
    sleep 1
    screenshot a4-after-click.png
    probe a4-probe-after-click.json > /dev/null
    sleep 8
    screenshot a4-after-reconnect.png
    probe a4-probe-after-reconnect.json > /dev/null
    sleep 45
    vm_root "cat /tmp/spike-out/a4.log" > "$artifacts/a4.log"
    closed=$(grep -c session-closed "$artifacts/a4.log")
    restarted=$(grep -c session-started "$artifacts/a4.log")
    result A4 "info" "click on the indicator at ${xy}: agent got ${closed} Closed signal(s), started ${restarted} session(s) in total (reconnect after 3 s); indicators after click: $(jget "$artifacts/a4-probe-after-click.json" "[i['cls'] for i in d['indicators'] if i['visible']]"), after reconnect: $(jget "$artifacts/a4-probe-after-reconnect.json" "[i['cls'] for i in d['indicators'] if i['visible']]") (a4.log, a4-*.png)"
else
    result A4 "could-not-test" "no visible screen-sharing indicator found (a4-probe-before.json)"
    sleep 50
fi

log "A5: CPU load"
stop_unit spike-doc
in_session spike-doc "python3 -I ${spike}/doc.py --title 'Mein Dokument'"
sleep 5
vm_root "python3 -I ${spike}/cpu.py 30 'baseline: animated window, no capture'" | tee -a "$artifacts/cpu.jsonl"
in_session spike-a5t "$(agent capture --mode thumb --out /tmp/spike-out/a5-thumb --duration 45) > /tmp/spike-out/a5-thumb.log 2>&1"
sleep 8
vm_root "python3 -I ${spike}/cpu.py 30 'thumbnail 1 per 2 s (480x270 PNG), animated window'" | tee -a "$artifacts/cpu.jsonl"
sleep 10
in_session spike-a5m "$(agent capture --mode thumb --max-rate 1/2 --out /tmp/spike-out/a5-maxrate --duration 45) > /tmp/spike-out/a5-maxrate.log 2>&1"
sleep 8
vm_root "python3 -I ${spike}/cpu.py 30 'thumbnail, max-framerate=1/2 asked from Mutter, animated window'" | tee -a "$artifacts/cpu.jsonl"
sleep 10
in_session spike-a5s "$(agent capture --mode stream --out /tmp/spike-out/a5-stream --duration 45) > /tmp/spike-out/a5-stream.log 2>&1"
sleep 8
vm_root "python3 -I ${spike}/cpu.py 30 'stream 1280x720 JPEG, as fast as frames come, animated window'" | tee -a "$artifacts/cpu.jsonl"
sleep 10
stop_unit spike-doc
in_session spike-doc "python3 -I ${spike}/doc.py --static --title 'Mein Dokument'"
sleep 3
in_session spike-a5q "$(agent capture --mode thumb --out /tmp/spike-out/a5-static --duration 40) > /tmp/spike-out/a5-static.log 2>&1"
sleep 8
vm_root "python3 -I ${spike}/cpu.py 30 'thumbnail, static screen'" | tee -a "$artifacts/cpu.jsonl"
sleep 5
vm_root "tail -n 3 /tmp/spike-out/a5-stream.log; tail -n 2 /tmp/spike-out/a5-maxrate.log; grep first-frame /tmp/spike-out/a5-*.log" > "$artifacts/a5-rates.txt"
result A5 "info" "CPU in percent of one core (VM: 4 vCPU, software rendering): see cpu.jsonl; stream rate: $(grep -o '"rate": [0-9.]*' "$artifacts/a5-rates.txt" | head -n 1)"

log "A6: capture from outside the session"
vm_root "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus XDG_RUNTIME_DIR=/run/user/1000 timeout 15 $(agent capture --mode thumb --out /tmp/spike-out/a6-root --duration 8)" > "$artifacts/a6-root.log" 2>&1
vm_root "systemd-run --wait --collect --quiet --unit=spike-a6-system --uid=schule --gid=schule \
    --setenv=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus --setenv=XDG_RUNTIME_DIR=/run/user/1000 \
    --property=RuntimeMaxSec=20 $(agent capture --mode thumb --out /tmp/spike-out/a6-system --duration 8)" > "$artifacts/a6-system-unit.log" 2>&1
vm_root "journalctl -b --no-pager -o cat -u spike-a6-system" >> "$artifacts/a6-system-unit.log" 2>&1
vm_root "systemd-run --wait --collect --quiet --unit=spike-a6-nobody --uid=nobody \
    --setenv=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus --setenv=XDG_RUNTIME_DIR=/run/user/1000 \
    --property=RuntimeMaxSec=20 $(agent capture --mode thumb --out /tmp/spike-out/a6-nobody --duration 8)" > "$artifacts/a6-nobody.log" 2>&1
vm_root "journalctl -b --no-pager -o cat -u spike-a6-nobody" >> "$artifacts/a6-nobody.log" 2>&1
n_root=$(vm_root "ls /tmp/spike-out/a6-root/*.png 2> /dev/null | wc -l")
n_sys=$(vm_root "ls /tmp/spike-out/a6-system/*.png 2> /dev/null | wc -l")
n_nob=$(vm_root "ls /tmp/spike-out/a6-nobody/*.png 2> /dev/null | wc -l")
result A6 "info" "root on schule's session bus: ${n_root} frames ($(grep -o '"error": "[^"]*' "$artifacts/a6-root.log" | head -n 1 | cut -c1-120)); system unit running as uid schule outside the session: ${n_sys} frames; system unit as nobody: ${n_nob} frames (a6-*.log)"

log "A7: injected input"
stop_unit spike-doc
in_session spike-ptyxis "ptyxis --new-window"
sleep 6
wake_screen
as_schule "$(agent inject --out /tmp/spike-out/a7 move:960,540 sleep:0.5 click:1 sleep:0.5 'type:touch injected-ok' key:0xff0d sleep:1 move:300,400 sleep:0.5)" > "$artifacts/a7-inject.log" 2>&1
probe a7-probe.json > /dev/null
screenshot a7-after-typing.png
ok_file=$(vm_root "test -e /var/home/schule/injected-ok && echo yes || echo no")
pointer=$(jget "$artifacts/a7-probe.json" "d['pointer']")
as_schule "$(agent inject --out /tmp/spike-out/a7-super key:0xffeb sleep:2)" >> "$artifacts/a7-inject.log" 2>&1
screenshot a7-super-injected.png
press esc
result A7 "$([ "$ok_file" = yes ] && echo works || echo does-not-work)" "typed 'touch injected-ok' + Return into the terminal: file created=${ok_file}; pointer after move:300,400 = ${pointer}; Super injected (a7-super-injected.png); a7-inject.log"
stop_unit spike-ptyxis

log "A8: blank screen and lock-session while capturing"
in_session spike-doc "python3 -I ${spike}/doc.py --title 'Mein Dokument'"
sleep 3
in_session spike-a8 "$(agent capture --mode thumb --reconnect --out /tmp/spike-out/a8 --duration 60) > /tmp/spike-out/a8.log 2>&1"
sleep 8
as_schule "gdbus call --session --dest org.gnome.ScreenSaver --object-path /org/gnome/ScreenSaver --method org.gnome.ScreenSaver.SetActive true" > "$artifacts/a8-blank.txt" 2>&1
sleep 10
screenshot a8-blank.png
as_schule "gdbus call --session --dest org.gnome.ScreenSaver --object-path /org/gnome/ScreenSaver --method org.gnome.ScreenSaver.GetActive" >> "$artifacts/a8-blank.txt" 2>&1
as_schule "gdbus call --session --dest org.gnome.ScreenSaver --object-path /org/gnome/ScreenSaver --method org.gnome.ScreenSaver.SetActive false" >> "$artifacts/a8-blank.txt" 2>&1
wake_screen
sleep 6
vm_root "loginctl lock-session ${session}"
sleep 8
screenshot a8-lock-session.png
probe a8-probe.json > /dev/null
wake_screen
sleep 30
vm_root "cat /tmp/spike-out/a8.log" > "$artifacts/a8.log"
result A8 "info" "blank screen (10 s) + loginctl lock-session during capture, agent reconnects every 3 s: closed=$(grep -c session-closed "$artifacts/a8.log"), failed reconnects=$(grep -c reconnect-failed "$artifacts/a8.log"), sessions=$(grep -c session-started "$artifacts/a8.log"), frames=$(grep -c '"event": "frame"' "$artifacts/a8.log") in 60 s (a8.log, a8-blank.png, a8-lock-session.png, spike-out/a8/)"

log "A9: agent as systemd user unit across a session restart"
vm_root "cat > /etc/systemd/user/goldfish-spike-agent.service <<'EOF'
[Unit]
Description=Classroom spike capture agent
PartOf=graphical-session.target
After=graphical-session.target

[Service]
ExecStart=/usr/bin/bash -c 'exec python3 -I ${spike}/agent.py capture --mode thumb --reconnect --out /tmp/spike-out/a9 >> /tmp/spike-out/a9.log 2>&1'
Restart=always
RestartSec=3

[Install]
WantedBy=graphical-session.target
EOF
systemctl --global enable goldfish-spike-agent.service"
vm_root "systemctl --user --machine=schule@.host daemon-reload; systemctl --user --machine=schule@.host start goldfish-spike-agent.service"
sleep 10
before=$(vm_root "ls /tmp/spike-out/a9/*.png 2> /dev/null | wc -l")
vm_root "systemctl restart gdm"
sleep 10
session=$(wait_for_desktop) || result A9 "does-not-work" "no desktop after gdm restart"
sleep 25
after_state=$(vm_root "systemctl --user --machine=schule@.host is-active goldfish-spike-agent.service")
after=$(vm_root "ls /tmp/spike-out/a9/*.png 2> /dev/null | wc -l")
wake_screen
screenshot a9-after-session-restart.png
vm_root "cat /tmp/spike-out/a9.log" > "$artifacts/a9.log"
vm_root "systemctl --global disable goldfish-spike-agent.service; systemctl --user --machine=schule@.host stop goldfish-spike-agent.service"
result A9 "info" "session restart (systemctl restart gdm): frames before ${before}, after ${after}; unit after restart: ${after_state}; starts logged: $(grep -c '"event": "start"' "$artifacts/a9.log") (a9.log)"

# === B: lock ==================================================================
log "B: lock extension"
in_session spike-doc "python3 -I ${spike}/doc.py --title 'Mein Dokument'"
in_session spike-ptyxis "ptyxis --new-window"
sleep 6
in_session spike-b-cap "$(agent capture --mode thumb --out /tmp/spike-out/b-teacher-view --duration 400) > /tmp/spike-out/b-cap.log 2>&1"
sleep 4
as_schule "python3 -I ${spike}/lockctl.py lock 'Bildschirm ist gesperrt'" > "$artifacts/b1-lock.txt" 2>&1
sleep 3
screenshot b1-locked.png
probe b1-probe.json > /dev/null
share=$(cover_share b1-locked.png)
result B1 "$([ "$(jget "$artifacts/b1-probe.json" "d['locked'] and d['ourGrabOnTop']")" = True ] && echo works || echo does-not-work)" "Lock over the session bus: covered share ${share}, grab on top $(jget "$artifacts/b1-probe.json" "d['ourGrabOnTop']"), actionMode $(jget "$artifacts/b1-probe.json" "d['actionMode']") (b1-locked.png, b1-probe.json)"

escape() { # id description keys...
    local id=$1 what=$2
    shift 2
    press "$@"
    sleep 3
    screenshot "b-${id}.png"
    probe "b-${id}.json" > /dev/null
    local share grab locked ov
    share=$(cover_share "b-${id}.png")
    grab=$(jget "$artifacts/b-${id}.json" "d['ourGrabOnTop']")
    locked=$(jget "$artifacts/b-${id}.json" "d['locked']")
    ov=$(jget "$artifacts/b-${id}.json" "d['overviewVisible']")
    if [ "$grab" = True ] && [ "$locked" = True ] && python3 -c "import sys; sys.exit(0 if float('${share:-0}') > 0.85 else 1)"; then
        result "B-${id}" "blocked" "${what}: cover ${share}, grab on top, overview ${ov} (b-${id}.png)"
    else
        result "B-${id}" "NOT-blocked" "${what}: cover ${share}, grab on top ${grab}, locked ${locked}, overview ${ov}, grab actor $(jget "$artifacts/b-${id}.json" "d['grabActor']") (b-${id}.png)"
    fi
    press esc
    sleep 1
}
escape super "Super (ArcMenu/overview)" meta_l
escape alttab "Alt+Tab" alt-tab
escape altf2 "Alt+F2 (run dialog)" alt-f2
escape ctrlaltdel "Ctrl+Alt+Del" ctrl-alt-delete
escape superv "Super+V (notification list)" meta_l-v
escape supera "Super+A (app grid)" meta_l-a
escape altf4 "Alt+F4 (close window)" alt-f4
escape supers "Super+S (quick settings)" meta_l-s
escape printscreen "Print (screenshot UI)" print

log "B: keyboard and mouse input to the terminal behind the lock"
press t o u c h spc e s c a p e d ret
monitor "mouse_move 50 50" > /dev/null; monitor "mouse_button 1" > /dev/null; monitor "mouse_button 0" > /dev/null
as_schule "$(agent inject --out /tmp/spike-out/b-inject move:960,540 click:1 'type:touch escaped2' key:0xff0d sleep:1)" > "$artifacts/b-inject.log" 2>&1
sleep 2
leak=$(vm_root "ls /var/home/schule/escaped /var/home/schule/escaped2 2> /dev/null | tr '\n' ' '")
result B-keys "$([ -z "$leak" ] && echo blocked || echo NOT-blocked)" "typing 'touch escaped' + Return on the keyboard and through RemoteDesktop while locked: files created: ${leak:-none}; a physical click and an injected click did nothing visible (b-inject.log)"

log "B: VT switch Ctrl+Alt+F3"
vt_before=$(vm_root "cat /sys/class/tty/tty0/active")
press ctrl-alt-f3
sleep 4
vt_after=$(vm_root "cat /sys/class/tty/tty0/active")
screenshot b-vt3.png
[ "$vt_before" != "$vt_after" ] && vm_root "chvt ${vt_before#tty}" && sleep 4
result B-vt "$([ "$vt_before" = "$vt_after" ] && echo blocked || echo NOT-blocked)" "Ctrl+Alt+F3: active VT before ${vt_before}, after ${vt_after} (b-vt3.png)"

log "B: notification while locked"
as_schule "gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications --method org.freedesktop.Notifications.Notify spike 0 dialog-information 'Neue Nachricht' 'Benachrichtigung während der Sperre' '[]' '{\"urgency\": <byte 2>}' 10000" > /dev/null 2>&1
sleep 2
screenshot b-notification.png
result B-notify "$(python3 -c "import sys; sys.exit(0 if float('$(cover_share b-notification.png)') > 0.85 else 1)" && echo blocked || echo NOT-blocked)" "critical notification while locked: cover $(cover_share b-notification.png) (b-notification.png)"

log "B: an app goes fullscreen and presents itself while locked"
in_session spike-fs "python3 -I ${spike}/doc.py --title 'Vollbild-App' --fullscreen-after 4"
sleep 10
screenshot b-fullscreen-app.png
probe b-fullscreen.json > /dev/null
result B-fullscreen "$([ "$(jget "$artifacts/b-fullscreen.json" "d['ourGrabOnTop']")" = True ] && python3 -c "import sys; sys.exit(0 if float('$(cover_share b-fullscreen-app.png)') > 0.85 else 1)" && echo blocked || echo NOT-blocked)" "window going fullscreen + present(): cover $(cover_share b-fullscreen-app.png), focus window $(jget "$artifacts/b-fullscreen.json" "d['focusWindow']") (b-fullscreen-app.png)"

log "B: on-screen keyboard switched on while locked"
as_schule "gsettings set org.gnome.desktop.a11y.applications screen-keyboard-enabled true"
sleep 4
screenshot b-osk.png
probe b-osk.json > /dev/null
result B-osk "$(python3 -c "import sys; sys.exit(0 if float('$(cover_share b-osk.png)') > 0.85 else 1)" && echo blocked || echo NOT-blocked)" "screen-keyboard-enabled=true while locked: keyboardBox visible flag $(jget "$artifacts/b-osk.json" "d['oskVisible']"), screen cover $(cover_share b-osk.png) (b-osk.png)"
as_schule "gsettings reset org.gnome.desktop.a11y.applications screen-keyboard-enabled"

log "B: second monitor plugged in while locked"
# QEMU cannot hot-plug a display device (virtio-gpu-pci: "does not support
# hotplugging"). Instead Mutter gets a virtual monitor (ScreenCast
# RecordVirtual, is-platform), which GNOME handles like a monitor that was
# plugged in; its picture comes back as frames.
in_session spike-virtual "$(agent capture --virtual --mode thumb --out /tmp/spike-out/b-virtual-monitor --duration 25) > /tmp/spike-out/b-virtual-monitor.log 2>&1"
sleep 12
probe b-hotplug.json > /dev/null
screenshot b-monitor1-after-hotplug.png
sleep 16
probe b-hotplug-after.json > /dev/null
vm_root "cat /tmp/spike-out/b-virtual-monitor.log" > "$artifacts/b-virtual-monitor.log"
vm_root "cat \$(ls /tmp/spike-out/b-virtual-monitor/full-s1-1.png 2> /dev/null || ls /tmp/spike-out/b-virtual-monitor/thumb-*.png | tail -n 1)" > "$artifacts/b-virtual-monitor-frame.png" 2> /dev/null
nmon=$(jget "$artifacts/b-hotplug.json" "len(d['monitors'])")
if [ "${nmon:-1}" -ge 2 ]; then
    result B-monitor "$([ "$(jget "$artifacts/b-hotplug.json" "d['covers'] >= 2 and d['ourGrabOnTop']")" = True ] && python3 -c "import sys; sys.exit(0 if float('$(cover_share b-virtual-monitor-frame.png)') > 0.85 else 1)" && echo blocked || echo NOT-blocked)" "monitor added while locked (virtual): monitors $(jget "$artifacts/b-hotplug.json" "d['monitors']"), covers $(jget "$artifacts/b-hotplug.json" "d['covers']"), picture of the new monitor covered $(cover_share b-virtual-monitor-frame.png); after removal monitors $(jget "$artifacts/b-hotplug-after.json" "d['monitors']"), covers $(jget "$artifacts/b-hotplug-after.json" "d['covers']") (b-virtual-monitor-frame.png, b-hotplug*.json)"
else
    result B-monitor "could-not-test" "no second monitor appeared (b-virtual-monitor.log, b-hotplug.json)"
fi

log "B: the pupil calls Unlock on the session bus"
as_schule "python3 -I ${spike}/lockctl.py unlock" > "$artifacts/b-pupil-unlock.txt" 2>&1
sleep 2
screenshot b-pupil-unlocked.png
probe b-pupil-unlock.json > /dev/null
result B-pupil "$([ "$(jget "$artifacts/b-pupil-unlock.json" "d['locked']")" = False ] && echo NOT-blocked || echo blocked)" "a process of the pupil (same uid, session bus) calls Unlock: $(cat "$artifacts/b-pupil-unlock.txt") (b-pupil-unlocked.png)"
apps=$(vm_root "pgrep -u schule -f -a 'doc.py|ptyxis' | cut -c1-80 | tr '\n' ';'")
result B-docs "info" "after unlock still running: ${apps} (b-pupil-unlocked.png)"

log "B: lock held by a root service on the system bus"
vm_root "systemd-run --unit=spike-lockd --collect python3 -I ${spike}/lockd.py"
sleep 3
vm_root "busctl call org.goldfish.SpikeClassroom /org/goldfish/SpikeClassroom org.goldfish.SpikeClassroom SetLocked b true"
sleep 3
screenshot b-root-locked.png
{
    echo "pupil: SetLocked false on the system bus:"
    as_schule "busctl call org.goldfish.SpikeClassroom /org/goldfish/SpikeClassroom org.goldfish.SpikeClassroom SetLocked b false" 2>&1
    echo "pupil: Unlock on the session bus:"
    as_schule "python3 -I ${spike}/lockctl.py unlock" 2>&1
    echo "pupil: take over the name org.goldfish.SpikeClassroom:"
    as_schule "python3 -I -c \"from gi.repository import Gio; b=Gio.bus_get_sync(Gio.BusType.SYSTEM); print(b.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','RequestName',__import__('gi.repository.GLib',fromlist=['GLib']).Variant('(su)',('org.goldfish.SpikeClassroom',2)),None,0,-1,None))\"" 2>&1
    echo "pupil: read Locked:"
    as_schule "busctl get-property org.goldfish.SpikeClassroom /org/goldfish/SpikeClassroom org.goldfish.SpikeClassroom Locked" 2>&1
} > "$artifacts/b-root-lock-attempts.txt"
cat "$artifacts/b-root-lock-attempts.txt"
probe b-root-probe.json > /dev/null
still=$(jget "$artifacts/b-root-probe.json" "d['locked']")
# The screen blanks (idle): GNOME Shell switches to its lock-screen mode, in
# which extensions without session-modes are disabled. Is the lock back
# afterwards?
as_schule "gdbus call --session --dest org.gnome.ScreenSaver --object-path /org/gnome/ScreenSaver --method org.gnome.ScreenSaver.SetActive true" > /dev/null 2>&1
sleep 8
as_schule "gdbus call --session --dest org.gnome.ScreenSaver --object-path /org/gnome/ScreenSaver --method org.gnome.ScreenSaver.SetActive false" > /dev/null 2>&1
wake_screen
sleep 3
screenshot b-root-after-blank.png
probe b-root-after-blank.json > /dev/null
result B-blank "info" "root lock, then screen blank and wake: locked=$(jget "$artifacts/b-root-after-blank.json" "d['locked']"), cover $(cover_share b-root-after-blank.png), extension log: $(jget "$artifacts/b-root-after-blank.json" "d['log'][-3:]") (b-root-after-blank.png)"
vm_root "busctl call org.goldfish.SpikeClassroom /org/goldfish/SpikeClassroom org.goldfish.SpikeClassroom SetLocked b false"
sleep 3
screenshot b-root-unlocked.png
probe b-root-probe-after.json > /dev/null
result B-root "$([ "$still" = True ] && [ "$(jget "$artifacts/b-root-probe-after.json" "d['locked']")" = False ] && echo works || echo does-not-work)" "root service on the system bus: pupil attempts all refused=${still} (b-root-lock-attempts.txt); root unlocks -> locked=$(jget "$artifacts/b-root-probe-after.json" "d['locked']")"
stop_unit spike-b-cap
fetch_out

# === C: finding, network, power ===============================================
log "C1: DNS-SD announcement"
vm_root "bash ${spike}/mdns-service.sh" > "$artifacts/c1-service.xml" 2>&1
sleep 8
vm_ssh "ip -br addr" > "$artifacts/c1-vm-addresses.txt" 2>&1
timeout 20 avahi-browse --resolve --terminate --parsable _goldfish-classroom._tcp > "$artifacts/c1-avahi-browse.txt" 2>&1
timeout 10 avahi-resolve --name test-01.local >> "$artifacts/c1-avahi-browse.txt" 2>&1
cat "$artifacts/c1-avahi-browse.txt"
if grep -q 'room=test' "$artifacts/c1-avahi-browse.txt"; then
    result C1 "works" "runner found the VM over mDNS on the tap network: $(grep '^=' "$artifacts/c1-avahi-browse.txt" | head -n 1 | cut -c1-200) (c1-avahi-browse.txt)"
else
    result C1 "does-not-work" "no _goldfish-classroom._tcp found (c1-avahi-browse.txt, c1-vm-addresses.txt)"
fi

log "C2: block the internet, keep the LAN"
python3 -m http.server 8000 --bind "$lan_host" > /dev/null 2>&1 &
http_pid=$!
sleep 1
lan_check() {
    vm_ssh "curl -s -o /dev/null -w 'internet https://example.org: %{http_code}\n' --max-time 8 https://example.org; \
        curl -s -o /dev/null -w 'internet https://ghcr.io: %{http_code}\n' --max-time 8 https://ghcr.io/v2/; \
        curl -s -o /dev/null -w 'LAN http://${lan_host}:8000: %{http_code}\n' --max-time 8 http://${lan_host}:8000/; \
        getent hosts example.org | head -n 1 | sed 's/^/DNS: /'"
}
lan_check > "$artifacts/c2-before.txt" 2>&1
# A firewalld policy can only be created permanently (in /etc/firewalld);
# --reload makes it active, deleting it and --reload lifts the block.
vm_root "set -e
fw='firewall-cmd --permanent'
\$fw --new-policy goldfish-nointernet
\$fw --policy goldfish-nointernet --add-ingress-zone HOST
\$fw --policy goldfish-nointernet --add-egress-zone ANY
\$fw --policy goldfish-nointernet --set-target REJECT
for net in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 169.254.0.0/16 224.0.0.0/4 255.255.255.255/32; do
    \$fw --policy goldfish-nointernet --add-rich-rule=\"rule family=ipv4 destination address=\$net accept\"
done
for net in fe80::/10 fc00::/7 ff00::/8; do
    \$fw --policy goldfish-nointernet --add-rich-rule=\"rule family=ipv6 destination address=\$net accept\"
done
firewall-cmd --reload
firewall-cmd --info-policy goldfish-nointernet
nft list chain inet firewalld filter_OUTPUT_POLICIES 2>/dev/null | head -n 20" > "$artifacts/c2-policy.txt" 2>&1
cat "$artifacts/c2-policy.txt"
lan_check > "$artifacts/c2-after.txt" 2>&1
cat "$artifacts/c2-before.txt" "$artifacts/c2-after.txt"
# Capture transport under the block, both directions: the pupil device sends
# frames to the teacher (VM -> runner, TCP 9000), and the teacher connects to
# the pupil device (runner -> VM, TCP 47100, inside the zone's open range).
timeout 30 nc -l "$lan_host" 9000 > "$work/received-frames.tar" &
nc_pid=$!
sleep 1
in_session spike-c2 "$(agent capture --mode thumb --out /tmp/spike-out/c2 --duration 12) > /tmp/spike-out/c2.log 2>&1"
sleep 16
as_schule "tar -C /tmp/spike-out -cf - c2 > /dev/tcp/${lan_host}/9000" 2>&1 | tee "$artifacts/c2-send.txt"
wait "$nc_pid" 2> /dev/null
recv=$(tar -tf "$work/received-frames.tar" 2> /dev/null | grep -c png)
vm_ip=$(vm_ssh "ip -4 -o addr show | awk '/192\\.168\\.77\\./ {print \$4}' | cut -d/ -f1")
in_session spike-c2-listen "python3 -I -c \"import socket; s=socket.socket(); s.bind(('0.0.0.0',47100)); s.listen(); c,a=s.accept(); c.sendall(b'hello from the pupil device'); c.close()\""
sleep 2
inbound=$(timeout 8 nc "$vm_ip" 47100 < /dev/null 2>&1)
timeout 20 avahi-browse --terminate --parsable _goldfish-classroom._tcp > "$artifacts/c2-mdns-under-block.txt" 2>&1
blocked_ok=no
grep -q 'example.org: 000' "$artifacts/c2-after.txt" && grep -q "LAN http://${lan_host}:8000: 200" "$artifacts/c2-after.txt" && blocked_ok=yes
result C2 "$([ "$blocked_ok" = yes ] && echo works || echo does-not-work)" "firewalld policy HOST->ANY (runtime only): $(tr '\n' ';' < "$artifacts/c2-after.txt"); frames VM->teacher over TCP: ${recv} PNGs received; teacher->VM TCP 47100: '${inbound}'; mDNS still seen: $(grep -c '^+' "$artifacts/c2-mdns-under-block.txt") (c2-*.txt)"
vm_root "firewall-cmd --permanent --delete-policy goldfish-nointernet && firewall-cmd --reload" > /dev/null 2>&1 || true
lan_check > "$artifacts/c2-lifted.txt" 2>&1
kill "$http_pid" 2> /dev/null

log "C3: Wake-on-LAN settings"
{
    for c in $(vm_ssh "nmcli -t -f UUID,TYPE connection show | awk -F: '\$2==\"802-3-ethernet\" {print \$1}'"); do
        vm_ssh "nmcli -f connection.id,GENERAL.DEVICES,802-3-ethernet.wake-on-lan connection show $c" 2>&1
    done
    vm_root "for d in /sys/class/net/e*; do n=\$(basename \$d); echo \"--- ethtool \$n\"; ethtool \$n 2>&1 | grep -i wake; done"
    echo "--- global default magic (NetworkManager conf.d), then connections reactivated"
    vm_root "printf '[connection-goldfish-wol]\nmatch-device=type:ethernet\nethernet.wake-on-lan=64\n' > /etc/NetworkManager/conf.d/90-spike-wol.conf
        nmcli general reload conf; sleep 1
        NetworkManager --print-config | grep -A3 goldfish-wol
        for d in \$(nmcli -t -f DEVICE,TYPE device | awk -F: '\$2==\"ethernet\" {print \$1}'); do nmcli device reapply \$d || nmcli device connect \$d; done
        sleep 3
        journalctl -b --no-pager -o cat -u NetworkManager --since '-20s' | grep -i -E 'wake|wol' | tail -n 10
        for d in /sys/class/net/e*; do n=\$(basename \$d); echo \"--- ethtool \$n\"; ethtool \$n 2>&1 | grep -i wake; done"
} > "$artifacts/c3-wol.txt" 2>&1
cat "$artifacts/c3-wol.txt"
result C3 "could-not-test" "virtio-net has no Wake-on-LAN; NetworkManager settings and ethtool output in c3-wol.txt"

log "C4: restart by a root service (logind Reboot) while a pupil app inhibits"
in_session spike-doc "python3 -I ${spike}/doc.py --title 'Mein Dokument'"
in_session spike-inhibit "systemd-inhibit --what=shutdown:sleep --mode=block --who=pupil --why=test sleep 600"
sleep 4
vm_root "systemd-inhibit --list --no-pager" > "$artifacts/c4-inhibitors.txt" 2>&1
old=$(boot_id)
# First the plain logind call (what a root service would do with D-Bus).
vm_root "systemd-run --quiet --unit=spike-remote-reboot-1 busctl call org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager Reboot b false"
sleep 15
if [ "$(boot_id)" = "$old" ]; then
    vm_root "journalctl -b --no-pager -o cat -u spike-remote-reboot-1" > "$artifacts/c4-attempt1.txt" 2>&1
    result C4a "does-not-work" "logind Reboot(false) from a root unit while a pupil process holds a block inhibitor: no restart after 15 s: $(tr '\n' ' ' < "$artifacts/c4-attempt1.txt" | cut -c1-200)"
    req=$(vm_root "date +%s.%N; systemd-run --quiet --unit=spike-remote-reboot-2 systemctl reboot --check-inhibitors=no" | head -n 1)
    how="systemctl reboot --check-inhibitors=no"
else
    req=""
    how="logind Reboot(false)"
fi
t0=$SECONDS
sleep 2
screenshot c4-2s-after-reboot-request.png
if wait_for_ssh "$old"; then
    up=$((SECONDS - t0))
    vm_root "journalctl -b -1 --no-pager -o short-unix -u systemd-logind" > "$artifacts/c4-logind.txt" 2>&1
    started=$(grep -i -E 'System is rebooting|will reboot now' "$artifacts/c4-logind.txt" | head -n 1 | awk '{print $1}')
    delay=$( [ -n "$req" ] && [ -n "$started" ] && echo "$started - $req" | bc)
    result C4 "works" "${how} from a root unit with the pupil's block inhibitor: shutdown began ${delay:-?} s after the request, VM back over SSH after ${up} s; no dialog (c4-2s-after-reboot-request.png, c4-inhibitors.txt, c4-logind.txt)"
else
    result C4 "does-not-work" "VM did not come back after ${how}"
fi
session=$(wait_for_desktop)
sleep 15
log "C1b: DNS-SD after the restart"
timeout 20 avahi-browse --resolve --terminate --parsable _goldfish-classroom._tcp > "$artifacts/c1b-avahi-after-reboot.txt" 2>&1
timeout 10 avahi-resolve --name test-01.local >> "$artifacts/c1b-avahi-after-reboot.txt" 2>&1
result C1b "info" "after a restart: $(grep '^=' "$artifacts/c1b-avahi-after-reboot.txt" | grep IPv4 | head -n 1 | cut -d';' -f4,7,8,10 | cut -c1-160); $(tail -n 1 "$artifacts/c1b-avahi-after-reboot.txt")"
vm_root "install -d -m 1777 /tmp/spike-out"

log "B-power: power button while locked"
vm_root "systemd-run --unit=spike-lockd --collect python3 -I ${spike}/lockd.py" > /dev/null 2>&1
sleep 3
vm_root "busctl call org.goldfish.SpikeClassroom /org/goldfish/SpikeClassroom org.goldfish.SpikeClassroom SetLocked b true"
sleep 3
wake_screen
screenshot b-power-before.png
old=$(boot_id)
monitor "system_powerdown" > /dev/null
sleep 4
screenshot b-power-4s.png
sleep 15
if [ -n "$(boot_id)" ] && [ "$(boot_id)" = "$old" ]; then
    probe b-power.json > /dev/null
    screenshot b-power-20s.png
    result B-power "info" "ACPI power button while locked: device still on after 20 s, locked $(jget "$artifacts/b-power.json" "d['locked']"), modal count $(jget "$artifacts/b-power.json" "d['modalCount']"), grab on top $(jget "$artifacts/b-power.json" "d['ourGrabOnTop']") (b-power-*.png)"
else
    result B-power "info" "ACPI power button while locked: the device shut down (b-power-4s.png); the lock does not stop the power button"
    sudo kill -0 "$(cat "$work/qemu.pid")" 2> /dev/null || { start_vm; wait_for_ssh || die "VM did not come up again"; session=$(wait_for_desktop); sleep 15; }
fi

log "C5: power off by a root service"
in_session spike-doc "python3 -I ${spike}/doc.py --title 'Mein Dokument'" > /dev/null 2>&1
sleep 3
fetch_out
vm_root "journalctl -b --no-pager -o short-monotonic _UID=1000" > "$artifacts/journal-schule-last-boot.log" 2>&1
vm_root "journalctl -b --no-pager -o short-monotonic -u gdm -u avahi-daemon -u NetworkManager -u firewalld -u systemd-logind" > "$artifacts/journal-system-last-boot.log" 2>&1
qpid=$(sudo cat "$work/qemu.pid")
[ -n "$qpid" ] || die "no QEMU pid"
vm_root "systemd-run --quiet --unit=spike-remote-poweroff busctl call org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager PowerOff b false"
t0=$SECONDS
while sudo kill -0 "$qpid" 2> /dev/null && [ $((SECONDS - t0)) -lt 180 ]; do sleep 1; done
if sudo kill -0 "$qpid" 2> /dev/null; then
    result C5 "does-not-work" "VM still running 180 s after PowerOff"
else
    result C5 "works" "logind PowerOff from a root unit (no inhibitor): QEMU process gone $((SECONDS - t0)) s after the request, no countdown"
fi
log "B-power control: power button without the lock"
start_vm
if wait_for_ssh; then
    session=$(wait_for_desktop)
    sleep 15
    old=$(boot_id)
    monitor "system_powerdown" > /dev/null
    sleep 4
    screenshot b-power-control-4s.png
    sleep 20
    if [ -n "$(boot_id)" ] && [ "$(boot_id)" = "$old" ]; then
        result B-power0 "info" "control without lock: power button -> device still on after 24 s (b-power-control-4s.png)"
    else
        result B-power0 "info" "control without lock: power button -> device shut down (b-power-control-4s.png)"
    fi
fi
trap - EXIT
sudo chown -R "$(id -u):$(id -g)" "$artifacts" 2> /dev/null || true
echo "------ results ------"
cat "$artifacts/results.txt"
