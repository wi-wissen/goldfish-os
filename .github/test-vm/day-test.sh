#!/usr/bin/env bash
# VM test: a device never goes on with a session of an earlier day. Called
# by .github/workflows/test-day.yml on a runner with KVM.
#
#   day-test.sh IMAGE WORKDIR
#
# At the moment only the probe: does a VM with GNOME sleep and wake up, what
# do its clocks say about it, and what is on the screen while it wakes up?
set -euo pipefail

image=$1
work=$2
artifacts=$work/artifacts
mkdir -p "$artifacts"
admin_password=$(openssl rand -hex 16)
echo "::add-mask::${admin_password}"

log() { echo "==> $*"; }
die() { echo "::error::FAIL: $*"; exit 1; }
vm_ssh() {
    sshpass -p "$admin_password" ssh -p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        -o LogLevel=ERROR -o ConnectTimeout=5 -o ServerAliveInterval=5 admin@127.0.0.1 "$@"
}
vm_root() { printf '%s\n' "$admin_password" | vm_ssh "sudo -S -p '' bash -c $(printf '%q' "$1")"; }
as_schule() {
    vm_root "runuser -u schule -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus bash -c $(printf '%q' "$1")"
}
monitor() { echo "$1" | sudo socat - "UNIX-CONNECT:${work}/monitor.sock"; }
screenshot() {
    monitor "screendump ${artifacts}/$1 -f png" > /dev/null
    sleep "${2:-1}"
}
finish() {
    vm_root "journalctl --no-pager -b -o short-monotonic | grep -iE 'suspend|resume|sleep|rtc|PM:|logind|goldfish-day' | tail -n 200" > "$artifacts/journal.log" 2>&1 || true
    sudo chown -R "$(id -u):$(id -g)" "$artifacts" || true
    cat "$artifacts/journal.log" || true
}
trap finish EXIT

log "installing ${image} into a disk image"
truncate -s 30G "$work/disk.raw"
sudo podman run --rm --privileged --pid=host --security-opt label=type:unconfined_t \
    -v /dev:/dev -v /var/lib/containers:/var/lib/containers -v "$work:/output" "$image" \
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
sudo mkdir -p /mnt/goldfish
sudo mount -o nouuid "$(sudo blkid --match-token TYPE=xfs --output device "${loop}"p* | head -n 1)" /mnt/goldfish
deploy=$(echo /mnt/goldfish/ostree/deploy/default/deploy/*.0)
setup=/mnt/goldfish/ostree/deploy/default/var/lib/goldfish/setup
put_file "$setup/device.json" 0600 var_lib_t '{"version": 1, "room": "r12", "number": "02"}
'
put_file "$setup/admin.json" 0600 var_lib_t "{\"version\": 1, \"password\": \"${admin_password}\"}
"
sudo chmod 0700 "$setup"
sudo setfattr -n security.selinux -v system_u:object_r:var_lib_t:s0 "$(dirname "$setup")"
link() { # target path
    sudo ln -s "$1" "$2"
    sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$2"
}
link /usr/lib/systemd/system/sshd.service "$deploy/etc/systemd/system/multi-user.target.wants/sshd.service"
for unit in goldfish-apps.service goldfish-apps-update.service goldfish-update.service goldfish-update-check.service; do
    link /dev/null "$deploy/etc/systemd/system/$unit"
done
put_file "$deploy/etc/firewalld/zones/goldfish.xml" 0644 firewalld_etc_rw_t \
    "$(sudo sed 's|</zone>|  <service name="ssh"/>\n</zone>|' "$deploy/usr/lib/firewalld/zones/goldfish.xml")"
sudo umount /mnt/goldfish
sudo losetup --detach "$loop"

cp /usr/share/OVMF/OVMF_VARS_4M.fd "$work/vars.fd"
sudo qemu-system-x86_64 \
    -name goldfish-day -machine q35,accel=kvm -cpu host -smp 4 -m 6144 \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
    -drive if=pflash,format=raw,file="$work/vars.fd" \
    -drive file="$work/disk.raw",format=raw,if=virtio,cache=unsafe \
    -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=net0 \
    -device virtio-vga,xres=1920,yres=1080 -display none -device qemu-xhci,id=xhci -device usb-tablet,bus=xhci.0 \
    -serial file:"$artifacts/serial.log" -monitor unix:"$work/monitor.sock",server,nowait \
    -pidfile "$work/qemu.pid" -daemonize

wait_for_ssh() { # SECONDS
    local deadline=$((SECONDS + $1))
    until vm_ssh true 2> /dev/null; do
        [ $SECONDS -lt $deadline ] || return 1
        sleep 1
    done
}
wait_for_ssh 600 || die "the VM did not come up"
for _ in $(seq 60); do vm_ssh pgrep -u schule -x gnome-shell > /dev/null && break; sleep 5; done
sleep 30
as_schule "gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.freedesktop.DBus.Properties.Set org.gnome.Shell OverviewActive '<false>'" > /dev/null 2>&1 || true

clocks() {
    vm_root 'python3 -c "
import time, datetime
print(datetime.datetime.now(), \"boottime\", round(time.clock_gettime(time.CLOCK_BOOTTIME), 1), \"monotonic\", round(time.clock_gettime(time.CLOCK_MONOTONIC), 1))"'
}
session() {
    vm_ssh 'for s in $(loginctl list-sessions --no-legend | awk "\$3 == \"schule\" {print \$1}"); do loginctl show-session "$s" -p Id -p Class -p Type -p Active -p IdleHint -p IdleSinceHint -p Timestamp; done; busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager BlockInhibited DelayInhibited InhibitDelayMaxUSec LidClosed Docked OnExternalPower; systemd-inhibit --list --no-pager; timedatectl show'
}
log "what the VM can do"
vm_root "cat /sys/power/state /sys/power/mem_sleep; ls /sys/class/rtc; cat /sys/class/rtc/rtc0/name"
session
screenshot 1-before.png

for try in deep:system_wakeup "s2idle:sendkey shift" s2idle:system_powerdown; do
    mode=${try%%:*} wake=${try#*:}
    name=${mode}-${wake##* }
    log "sleep over midnight: $mode, woken with $wake"
    if ! wait_for_ssh 20; then
        monitor "system_reset" > /dev/null
        sleep 20
        wait_for_ssh 300 || { echo "RESULT: $name: not up after a reset"; continue; }
        sleep 40
    fi
    vm_root "echo $mode > /sys/power/mem_sleep; echo N > /sys/module/printk/parameters/console_suspend; echo 1 > /sys/power/pm_debug_messages" || true
    boot=$(vm_ssh cat /proc/sys/kernel/random/boot_id)
    vm_root "timedatectl set-ntp false; date -s '23:59:40' > /dev/null; hwclock --systohc" || true
    clocks
    vm_root "systemd-run --quiet --on-active=2 systemctl suspend"
    for n in $(seq -w 0 29); do screenshot "2-$name-a$n.png" 0.3; done
    sleep 30
    monitor "info status" | tr -d '\r' | grep "VM status" || true
    monitor "$wake" > /dev/null
    for n in $(seq -w 0 59); do screenshot "2-$name-b$n.png" 0.1; done
    if wait_for_ssh 60; then
        [ "$(vm_ssh cat /proc/sys/kernel/random/boot_id)" = "$boot" ] && echo "RESULT: $name: woke up in the same boot" || echo "RESULT: $name: another boot"
        clocks
        session | head -8
        vm_root "journalctl --no-pager -b -o short-precise | grep -iE 'PM: |suspend|Lid|sleep' | tail -n 30"
    else
        echo "RESULT: $name: did not come back"
        tail -n 15 "$artifacts/serial.log" | tr -d '\r' || true
    fi
done
# Which pictures differ, so that nobody has to look through all of them.
sudo chown -R "$(id -u):$(id -g)" "$artifacts"
python3 - "$artifacts" <<'P'
import glob, os, sys
from PIL import Image
last = None
for name in sorted(glob.glob(sys.argv[1] + "/2-*.png"), key=os.path.getmtime):
    try:
        picture = Image.open(name).convert("L")
    except OSError as error:
        print(os.path.basename(name), "no picture:", error); continue
    small = picture.resize((32, 18))
    data = list(small.tobytes())
    if last is None or max(abs(a - b) for a, b in zip(data, last)) > 6:
        print(os.path.basename(name), picture.size, "changed, mean", sum(data) // len(data))
    else:
        os.remove(name)
    last = data
P
