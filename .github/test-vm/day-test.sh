#!/usr/bin/env bash
# VM test: a device never goes on with a session of an earlier day. Called
# by .github/workflows/test-day.yml on a runner with KVM.
#
#   day-test.sh IMAGE WORKDIR
#
# Installs IMAGE in one VM and checks with a real sleep (S3) and the clock
# set by hand:
#   0. "daily_restart" is off, as it is by default: slept over midnight, no
#      cover, no restart, the file is still there; the other checks have it on
#   1. slept for a moment on the same day: the session goes on, and how long
#      the cover stays
#   2. slept over midnight: no picture after waking up shows the old session,
#      the device restarts, the home is new; then no further restart
#   3. the notes of the service are missing: the session is shown
#   4. awake at midnight: not under somebody's hands, but once nobody has
#      touched the device
#   5. an unused device is not restarted
# Not possible here: a lid, a second screen, a real laptop's waking up, and
# the lighter sleep s2idle that many laptops use (the VM does not wake up).
#
# Test-only changes: serial console, SSH, no updates, no time service, and
# for check 4 one minute instead of 30 until nobody counts as being there, and
# no spread after midnight.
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
as_guest() {
    vm_root "runuser -u guest -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus bash -c $(printf '%q' "$1")"
}
monitor() { echo "$1" | sudo socat - "UNIX-CONNECT:${work}/monitor.sock"; }
screenshot() {
    monitor "screendump ${artifacts}/$1 -f png" > /dev/null
    sleep "${2:-1}"
}
finish() {
    vm_root "journalctl --no-pager -b -o short-monotonic | grep -iE 'PM: suspend|will suspend|goldfish-day|goldfish.day|JS ERROR|bochs|virtio_gpu|drm|KMS|blank' | tail -n 200" > "$artifacts/journal.log" 2>&1 || true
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
for unit in goldfish-apps.service goldfish-apps-update.service goldfish-update.service goldfish-update-check.service \
    chronyd.service; do
    link /dev/null "$deploy/etc/systemd/system/$unit"
done
# sudo for admin, for the test only: on a device admin has no root rights.
put_file "$deploy/etc/sudoers.d/goldfish-test" 0440 etc_t "admin ALL=(ALL) ALL
"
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
    -vga none -device VGA,xres=1920,yres=1080,vgamem_mb=64 -display none -device qemu-xhci,id=xhci -device usb-tablet,bus=xhci.0 \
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
# admin's user manager stays between the test's many short sessions: it
# ends with the last one (logind.conf.d/50-goldfish-guest.conf), and a
# session that starts in the same moment would end with it.
vm_root "loginctl enable-linger admin" > /dev/null 2>&1 || true
for _ in $(seq 60); do vm_ssh pgrep -u guest -x gnome-shell > /dev/null && break; sleep 5; done
sleep 30
as_guest "gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.freedesktop.DBus.Properties.Set org.gnome.Shell OverviewActive '<false>'" > /dev/null 2>&1 || true


passes=0 failures=0
pass() { passes=$((passes + 1)); echo "PASS: $*"; }
fail() { failures=$((failures + 1)); echo "::error::FAIL: $*"; }
boot_id() { vm_ssh cat /proc/sys/kernel/random/boot_id; }
# The device counts its clock as confirmed: there is no time service here.
wanted=false
confirm() { vm_root "echo '{\"used\": ${1:-false}, \"clock\": true, \"wanted\": ${wanted}}' > /run/goldfish/day.json"; }
set_clock() { vm_root "date -s '$1' > /dev/null; hwclock --systohc --utc"; }
use() { monitor "sendkey shift" > /dev/null; }
show() { vm_root "/usr/libexec/goldfish/goldfish-day --show" | tail -n 1; }
# Sleeps for SECONDS without anybody signed in over SSH, wakes up and takes
# pictures NAME-*.png for a while, each with the milliseconds since waking up.
sleep_for() { # NAME SECONDS
    local start n
    vm_root "systemd-run --quiet --timer-property=AccuracySec=100ms --on-active=3 systemctl suspend"
    start=$(date +%s%3N)
    until monitor "info status" | grep -q suspended; do
        n=$(($(date +%s%3N) - start)); [ $n -lt 40000 ] || { fail "the VM does not sleep"; return 1; }
        monitor "screendump ${artifacts}/$1-asleep-$(printf %05d $n).png -f png" > /dev/null
        sleep 0.05
    done
    sleep "$2"
    start=$(date +%s%3N)
    monitor "system_wakeup" > /dev/null
    (sleep 3; use) &
    while [ $(($(date +%s%3N) - start)) -lt "${3:-8000}" ]; do
        n=$(printf %05d $(($(date +%s%3N) - start)))
        monitor "screendump ${artifacts}/$1-$n.png -f png" > /dev/null
        sleep 0.05
    done
    sleep 1
    sudo chown -R "$(id -u):$(id -g)" "$artifacts"
}
# What the pictures show: "dark" (nothing yet), "cover", "session". One line per change.
look() { # NAME
    python3 - "$artifacts" "$1" <<'P'
import glob, sys
from PIL import Image
last = None
for name in sorted(glob.glob(f"{sys.argv[1]}/{sys.argv[2]}-[0-9]*.png")):
    try:
        picture = Image.open(name).convert("RGB").resize((64, 36), Image.NEAREST)
    except OSError:
        continue
    points = list(zip(*[iter(picture.tobytes())] * 3))
    share = lambda colour: sum(max(abs(a - b) for a, b in zip(p, colour)) < 12 for p in points) / len(points)
    what = "dark" if share((0, 0, 0)) > .9 else "cover" if share((0x1b, 0x2b, 0x4b)) > .9 else "session"
    if what != last:
        print(what, int(name[-9:-4]))
        print(name.split("/")[-1], points[len(points) // 2 + 32], picture.size, file=sys.stderr)
    last = what
P
}

vm_ssh test -e /run/goldfish/day.json || true
vm_root "systemctl is-enabled goldfish-day.timer goldfish-day-sleep.service" || true
as_guest "gnome-extensions info goldfish-day@wi-wissen.github.io" | tee "$artifacts/extension.txt"
grep -q "ACTIVE" "$artifacts/extension.txt" && pass "the extension is active" || fail "the extension is not active"
sleep 45

log "check 0: switched off (the default)"
confirm true
set_clock "2027-01-10 23:59:30"
use
as_guest "echo mine > ~/file.txt"
boot=$(boot_id)
said=$(show)
[ "$said" = "no restart: not switched on" ] && pass "check 0: off by default" || fail "check 0: $said"
sleep_for 0-off 40 15000
look 0-off | tee "$artifacts/0-off.txt"
wait_for_ssh 30 || fail "check 0: the VM did not come back"
sleep 10
vm_root "systemctl start goldfish-day.service"
sleep 5
if [ "$(boot_id)" = "$boot" ] && ! grep -q "^cover" "$artifacts/0-off.txt" && vm_root "test -e /var/home/guest/file.txt"; then
    pass "check 0: the session goes on over midnight, without the cover"
else
    fail "check 0: $(tr '\n' ',' < "$artifacts/0-off.txt")"
fi
# As from the school server; the restart also makes the device unused again.
printf '%s\n%s\n' "$admin_password" '{"desktop": {"version": 1, "daily_restart": "on"}}' |
    vm_ssh "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -"
wanted=true
vm_root "systemctl start goldfish-day.service; cat /run/goldfish/day.json" | grep -q '"wanted": true' && pass "check 0: switched on" || fail "check 0: not switched on"
vm_root "systemd-run --quiet --on-active=2 systemctl reboot"
sleep 20
wait_for_ssh 300 || die "check 0: the VM did not come back"
for _ in $(seq 60); do vm_ssh pgrep -u guest -x gnome-shell > /dev/null && break; sleep 5; done
sleep 45

log "check 5: nobody has touched the device"
confirm
set_clock "2027-01-11 23:59:50"
sleep 15
said=$(show)
[ "$said" = "no restart: not used since the start" ] && pass "check 5: an unused device is not restarted" || fail "check 5: $said"

log "check 1: a moment asleep on the same day"
set_clock "2027-01-12 10:00:00"
use
as_guest "echo mine > ~/file.txt"
boot=$(boot_id)
sleep_for 1-today 5
echo "falling asleep: $(look 1-today-asleep 2> /dev/null | tr '\n' ',')"
look 1-today | tee "$artifacts/1-today.txt"
wait_for_ssh 30 || fail "check 1: the VM did not come back"
sleep 10
if [ "$(boot_id)" = "$boot" ] && [ "$(tail -n 1 "$artifacts/1-today.txt" | cut -d' ' -f1)" = session ]; then
    pass "check 1: the session goes on; seen after waking up: $(tr '\n' ',' < "$artifacts/1-today.txt")"
else
    fail "check 1: $(tr '\n' ',' < "$artifacts/1-today.txt")"
fi
vm_root "cat /run/goldfish/day.json" | grep -q '"used": true' && pass "check 1: the device counts as used" || fail "check 1: not noted as used"

log "check 3: the service has failed over midnight"
vm_root "mkdir -p /run/systemd/system/goldfish-day-sleep.service.d; printf '[Service]\nExecStart=\nExecStart=/usr/bin/rm -f /run/goldfish/day.json\nExecStop=\n' > /run/systemd/system/goldfish-day-sleep.service.d/test.conf; systemctl daemon-reload; systemctl stop goldfish-day.timer"
set_clock "2027-01-12 23:59:30"
use
sleep_for 3-broken 40
look 3-broken | tee "$artifacts/3-broken.txt"
wait_for_ssh 30 || fail "check 3: the VM did not come back"
[ "$(boot_id)" = "$boot" ] && [ "$(tail -n 1 "$artifacts/3-broken.txt" | cut -d' ' -f1)" = session ] &&
    pass "check 3: without the service the session is shown" || fail "check 3: $(tr '\n' ',' < "$artifacts/3-broken.txt")"
vm_root "rm -r /run/systemd/system/goldfish-day-sleep.service.d; systemctl daemon-reload; systemctl start goldfish-day.timer"

log "check 4: awake at midnight"
confirm
set_clock "2027-01-13 23:59:30"
# /usr is read-only again since the restart of check 0.
vm_root "mount -o remount,rw /usr 2> /dev/null || bootc usroverlay" || true
vm_root "systemctl stop goldfish-day.timer; sed -i 's/^IDLE_SECONDS = .*/IDLE_SECONDS = 60/; s/^SPREAD_SECONDS = .*/SPREAD_SECONDS = 0/' /usr/lib/goldfish/goldfish_day.py; grep -E '^(IDLE|SPREAD)_SECONDS' /usr/lib/goldfish/goldfish_day.py; grep -q '^IDLE_SECONDS = 60$' /usr/lib/goldfish/goldfish_day.py" ||
    die "check 4: the waiting time could not be shortened"
confirm true
sleep 35
use
# Asked without this SSH session of admin, which would be a reason by itself.
vm_root "systemd-run --quiet --timer-property=AccuracySec=100ms --on-active=15 --unit=day-show --property=StandardOutput=file:/run/day-show /usr/libexec/goldfish/goldfish-day --show"
sleep 20
said=$(vm_root "cat /run/day-show")
[ "$(tail -n 1 <<< "$said")" = "no restart: in use" ] && pass "check 4: not under somebody's hands" || fail "check 4: $said"
said=$(show)
[ "$said" = "no restart: somebody else is signed in" ] && pass "check 4: not while admin is signed in" || fail "check 4: with admin: $said"
vm_root "systemd-run --quiet --timer-property=AccuracySec=100ms --on-active=75 systemctl start goldfish-day.service"
sleep 100
wait_for_ssh 300 || die "check 4: the VM did not come back"
if [ "$(boot_id)" != "$boot" ]; then
    pass "check 4: once nobody has touched it, the device restarts"
else
    fail "check 4: no restart"
    vm_root "journalctl -b --no-pager -u goldfish-day.service | tail -n 5; /usr/libexec/goldfish/goldfish-day --show" || true
fi
sleep 60
vm_root "test ! -e /var/home/guest/file.txt" && pass "check 4: the home is new" || fail "check 4: the file of yesterday is still there"

for round in 1 2 3; do
    log "check 2: slept over midnight, round $round of 3"
    # Also used only shortly after the sign-in: 20 to 40 seconds.
    for _ in $(seq 60); do vm_ssh pgrep -u guest -x gnome-shell > /dev/null && break; sleep 1; done
    sleep $((10 + round * 10))
    confirm
    set_clock "2027-01-1$((3 + round)) 23:59:30"
    use
    as_guest "echo mine > ~/file.txt"
    boot=$(boot_id)
    echo "the shell has run for $(vm_ssh "ps -o etimes= -p \$(pgrep -o -u guest -x gnome-shell)") s when the device is used"
    sleep_for "2-midnight$round" 40 25000
    echo "falling asleep: $(look "2-midnight$round-asleep" 2> /dev/null | tr '\n' ',')"
    look "2-midnight$round" | tee "$artifacts/2-midnight$round.txt"
    seen=$(tr '\n' ',' < "$artifacts/2-midnight$round.txt")
    if grep -q "^session" "$artifacts/2-midnight$round.txt"; then
        fail "check 2: the old session was seen: $seen"
    else
        # Perhaps only a dark screen: the restart does not wait for the cover, check 6 sees it.
        pass "check 2: the old session was not seen until the restart: $seen"
    fi
    wait_for_ssh 300 || die "check 2: the VM did not come back"
    [ "$(boot_id)" != "$boot" ] && pass "check 2: the device has restarted" || fail "check 2: no restart"
    vm_root "test ! -e /var/home/guest/file.txt" && pass "check 2: the home is new" || fail "check 2: the file of yesterday is still there"
done
boot=$(boot_id)
sleep 90
use
confirm
vm_root "systemctl start goldfish-day.service"
sleep 5
[ "$(boot_id)" = "$boot" ] && [ "$(show)" = "no restart: started today" ] && pass "check 2: no further restart" || fail "check 2: $(show)"

log "check 6: eight times asleep with an old session, without the restart"
vm_root "mkdir -p /run/systemd/system/goldfish-day-sleep.service.d; printf '[Service]\\nExecStart=\\nExecStart=/usr/bin/true\\nExecStop=\\n' > /run/systemd/system/goldfish-day-sleep.service.d/test.conf; systemctl daemon-reload; systemctl stop goldfish-day.timer"
set_clock "2027-01-20 23:59:50"
sleep 15
seen=0 covered=0
for round in 1 2 3 4 5 6 7 8; do
    confirm true
    sleep_for "6-round$round" 3 6000 || break
    look "6-round$round" 2> /dev/null > "$artifacts/6-round$round.txt"
    echo "round $round: falling asleep: $(look "6-round$round-asleep" 2> /dev/null | tr '\n' ',') awake: $(tr '\n' ',' < "$artifacts/6-round$round.txt")"
    ! grep -q "^session" "$artifacts/6-round$round.txt" || seen=$((seen + 1))
    ! grep -q "^cover" "$artifacts/6-round$round.txt" || covered=$((covered + 1))
    wait_for_ssh 30
    sleep 40    # then the extension gives up waiting for the restart
    screenshot "6-after$round.png"
done
[ "$seen" = 0 ] && [ "$covered" = 8 ] && pass "check 6: only the cover was seen, 8 of 8 times" || fail "check 6: the old session was seen $seen times, the cover $covered times"
vm_root "journalctl -b --no-pager -o short-monotonic | grep -E 'goldfish-day: |will suspend|suspend entry|KMS|[Pp]ower.?[Ss]ave' | tail -n 60"

echo "${passes} checks passed, ${failures} failed"
[ "$failures" = 0 ]
