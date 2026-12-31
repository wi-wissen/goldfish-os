#!/usr/bin/env bash
# VM test of "Bildschirm zeigen" of the classroom management (classroom/,
# docs/SPEC.md "Showing the teacher's screen"): a teacher PC shows its
# screen to two pupil devices. Called by .github/workflows/test-vm.yml (job
# "classroom-show") on a runner with KVM, and by
# .github/workflows/test-server.yml (input script) on the published image
# with the branch laid over it.
#
#   classroom-show-test.sh IMAGE WORKDIR
#
# Installs IMAGE once with bootc install to-disk and copies the disk for
# three VMs on one virtual network (a bridge on the runner with DHCP and
# NAT), all with the same classroom.json (a school key made here for this
# run):
#
#   r12-01  the teacher PC ("role": "teacher"): the app Klassenraum runs in
#           guest's session, without a password
#   r12-02, r12-03  two pupil devices
#
# Checks (PASS/FAIL lines; a failed check is recorded and the next one runs):
#   1. the app on the teacher PC finds both devices; the menus offer the showing
#  1b. the pane Alle Geräte beside the tiles (also at 1366x720, no tile cut
#      off); a narrow window has the menu Geräte instead; a block set on one
#      device in its tile shows "1 von 2", the pane's switch sets both
#  2a. the app's window minimises itself first; the teacher's taskbar says Bildschirm wird gezeigt
#  2b. while it is shown the pane offers only Zeigen beenden
#   2. full screen: both devices show the teacher's screen (read from their
#      screenshots), keys do nothing there, no new port is open anywhere
#   3. a change on the teacher's screen arrives on both devices
#   4. guest on a pupil device cannot start a viewer or open a showing, and
#      on the teacher PC the sending side serves nobody but the root helper
#   5. the viewer ended by guest in full screen: the cover stays, the picture is back
#   6. lock and showing together: the showing is seen, the lock is back afterwards
#  6b. the five blocks stay in force while the screen is shown and after it
#   7. Zeigen beenden from the teacher's taskbar: both devices are back on their own screens, nothing keeps running
#   8. in a window: both devices show it; one pupil closes the window, the other keeps it
#   9. one device from its tile; closing the app ends it
#  10. a pupil device restarted while the screen is shown to all gets it again
#  11. data volume and the teacher PC's processor time with 1 and 16 viewers,
#      still and scrolling (classroom/tests/show-probe.py)
#  12. a restart of the teacher PC ends the showing on the devices
#  13. the switch LocalSend blocks LocalSend on the pupil
#      devices, the teacher PC plays the other device
#      (classroom-localsend-checks.sh; run after check 6b)
#  14. the switch Webfilter with the real Firefox on a pupil device
#      (classroom-webfilter-checks.sh; run after check 13)
#
# GOLDFISH_SHOW_ONLY=localsend, webfilter or picture: after the VMs are up, only check 13
# (classroom-localsend-test.sh), 14 (classroom-webfilter-test.sh) or a picture for
# the website (classroom-picture-test.sh).
#
# Test-only changes as in server-test.sh: serial console, SSH, the apps are
# not installed. Screenshots and logs end up in WORKDIR/artifacts, the
# pictures for the website in WORKDIR/artifacts/site-shots.
set -euo pipefail

image=$1
work=$2
artifacts=$work/artifacts
mkdir -p "$artifacts"
here=$(cd "$(dirname "$0")" && pwd)

admin_password=$(openssl rand -hex 16)
echo "::add-mask::${admin_password}"

bridge=gfbr1
net=192.168.78
vms=(teacher pupil1 pupil2)
declare -A ip=([teacher]=$net.11 [pupil1]=$net.12 [pupil2]=$net.13)
declare -A mac=([teacher]=52:54:00:78:00:11 [pupil1]=52:54:00:78:00:12 [pupil2]=52:54:00:78:00:13)
declare -A name=([teacher]=r12-01 [pupil1]=r12-02 [pupil2]=r12-03)

log() { echo "==> $*"; }
passes=0
failures=0
pass() {
    passes=$((passes + 1))
    echo "PASS: $*"
}
fail() {
    failures=$((failures + 1))
    echo "::error::FAIL: $*"
}
die() {
    echo "::error::FAIL: $*"
    exit 1
}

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
as_guest() { # VM COMMAND-LINE
    vm_root "$1" "runuser -u guest -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus bash -c $(printf '%q' "$2")"
}
in_session() { # VM UNIT COMMAND...
    local vm=$1 unit=$2
    shift 2
    vm_root "$vm" "systemd-run --quiet --user --machine=guest@.host --collect --unit=${unit} --property=KillMode=process $*"
}
stop_unit() { vm_root "$1" "systemctl --user --machine=guest@.host stop $2" > /dev/null 2>&1 || true; }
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
    die "the $1 VM did not come up over SSH within 10 minutes"
}
wait_for_desktop() {
    local deadline=$((SECONDS + 300)) session
    while [ $SECONDS -lt $deadline ]; do
        session=$(vm_ssh "$1" "loginctl list-sessions --no-legend | awk '\$3 == \"guest\" {print \$1}' | head -n 1" || true)
        if [ -n "$session" ] &&
            [ "$(vm_ssh "$1" loginctl show-session "$session" --property=Active --value)" = yes ] &&
            vm_ssh "$1" pgrep -u guest -x gnome-shell > /dev/null; then
            return 0
        fi
        sleep 5
    done
    die "guest did not reach a graphical session on the $1 VM within 5 minutes"
}
monitor() { echo "$2" | sudo socat - "UNIX-CONNECT:${work}/monitor-$1.sock" > /dev/null; }
screenshot() { # VM FILE
    # Wakes the display first: after a long check the screen is blanked.
    sudo python3 "$(dirname "$0")/vm-shot.py" "$work/monitor-$1.sock" "$artifacts/$2"
    sudo chown "$(id -u):$(id -g)" "$artifacts/$2"
    log "screenshot $2"
}
# The text on a screenshot, kept as FILE.txt; ocr_has FILE.png PATTERN (grep -E).
ocr() { tesseract "$artifacts/$1" - -l deu+eng 2> /dev/null > "$artifacts/${1%.png}.txt" || true; }
ocr_has() {
    ocr "$1"
    grep -q -E "$2" "$artifacts/${1%.png}.txt"
}
# Words of the start menu (the Super key opens it), as check 8 reads them.
start_menu="Firefox|Tabellen|Dateien|Einstellungen|Suche|Abmelden|Ausschalten"
# Takes screenshots of VM until its text has PATTERN (grep -E), up to SECONDS.
screen_has() { # VM FILE PATTERN SECONDS
    local deadline=$((SECONDS + $4))
    while :; do
        screenshot "$1" "$2" > /dev/null
        ocr_has "$2" "$3" && return 0
        [ $SECONDS -lt "$deadline" ] || return 1
        sleep 2
    done
}
# The checks here use these pictures too, so they are always taken.
SITE_PICTURES=yes
# shellcheck source=.github/test-vm/server-site-shots.sh
. "$here/server-site-shots.sh"

bus="io.github.wi_wissen.GoldfishOS.Classroom /io/github/wi_wissen/GoldfishOS/Classroom io.github.wi_wissen.GoldfishOS.Classroom1"
# Empty if the property cannot be read (the service not yet running): never a
# failed command, which would end the test inside a failure message.
prop() { { vm_ssh "$1" "busctl get-property ${bus} $2" 2> /dev/null || true; } | tr '\n' ' ' | sed 's/ $//'; }
wait_prop() { # VM PROPERTY VALUE SECONDS
    local deadline=$((SECONDS + $4))
    while [ "$(prop "$1" "$2")" != "$3" ]; do
        [ $SECONDS -lt "$deadline" ] || return 1
        sleep 1
    done
}
# The app Klassenraum on the teacher PC: its test hook writes what the
# window holds to a file and reads commands from FILE.cmd.
state=/tmp/goldfish-test-classroom-state.json
app_start() { # [WIDTHxHEIGHT: the window's first size]
    vm_root teacher "rm -f ${state} ${state}.cmd"
    in_session teacher goldfish-test-classroom "--setenv=GOLDFISH_CLASSROOM_TEST_STATE=${state}" \
        "--setenv=GOLDFISH_CLASSROOM_TEST_SIZE=${1:-}" /usr/libexec/goldfish-classroom/goldfish-classroom
}
app_restart() { # WIDTHxHEIGHT ARTIFACT
    stop_unit teacher goldfish-test-classroom
    sleep 2
    app_start "$1"
    app_state 60 "s['ready'] and ${connected}" "$2"
}
# One command file, read and removed by the app every half second: a command
# waits until the app has taken the one before it.
app_cmd() {
    as_guest teacher "for _ in \$(seq 50); do [ -e ${state}.cmd ] || break; sleep 0.2; done
        [ ! -e ${state}.cmd ] && echo '$*' > ${state}.cmd" || fail "the app did not take the command before '$*'"
}
app_state() { # SECONDS CONDITION ARTIFACT (Python, the state is s)
    local deadline=$((SECONDS + $1)) text
    while :; do
        text=$(vm_ssh teacher "cat ${state} 2> /dev/null" || true)
        echo "$text" > "$artifacts/$3"
        python3 -c "import json, sys; s = json.loads(sys.argv[1]); sys.exit(0 if ($2) else 1)" "$text" 2> /dev/null && return 0
        [ $SECONDS -lt "$deadline" ] || return 1
        sleep 1
    done
}
# What the teacher's screen says (show-probe.py text): the first line large.
teacher_says() {
    local text
    text=$(printf '%s\n' "$@")
    as_guest teacher "cat > /tmp/show-probe.word << 'WORDS'
${text}
WORDS"
}
# Clicks the first word on VM's screen that matches PATTERN (grep -E),
# found by the text recognition on the new screenshot FILE.
click_text() { # VM FILE PATTERN
    local at
    screenshot "$1" "$2" > /dev/null
    at=$(tesseract "$artifacts/$2" - -l deu+eng tsv 2> /dev/null |
        awk -F'\t' -v p="$3" 'NR > 1 && $12 ~ p { print int($7 + $9 / 2), int($8 + $10 / 2); exit }')
    [ -n "$at" ] || return 1
    # shellcheck disable=SC2086 # two numbers
    click_at "$1" $at
}
image_tool() { python3 "$here/image-tool.py" "$@"; }
# A click through QMP's absolute pointer events (netdrives-tool.py), as the
# other VM tests click: HMP's mouse_move did not reach the pill.
click_at() { # VM X Y
    sudo python3 "$here/netdrives-tool.py" click "$work/qmp-$1.sock" "$2" "$3" || return 1
    log "clicked at $2 $3 on $1"
}
# The orange pill "Bildschirm wird gezeigt" in the taskbar of the teacher PC:
# found by its colour, its text read on the pill alone (FILE-pill.png), as
# text recognition misses it on the whole screen.
pill_says() { # FILE SECONDS
    local deadline=$((SECONDS + $2))
    while :; do
        screenshot teacher "$1" > /dev/null
        if image_tool pill-text "$artifacts/$1" "$artifacts/${1%.png}-pill.png"; then
            tesseract "$artifacts/${1%.png}-pill.png" - -l deu+eng 2> /dev/null > "$artifacts/${1%.png}-pill.txt" || true
            grep -q -E "wird gezeigt" "$artifacts/${1%.png}-pill.txt" && return 0
        fi
        [ $SECONDS -lt "$deadline" ] || return 1
        sleep 2
    done
}
no_pill() { # FILE
    screenshot teacher "$1" > /dev/null
    ! image_tool pill "$artifacts/$1" > /dev/null
}
click_pill() { # FILE
    local box
    screenshot teacher "$1" > /dev/null
    box=$(image_tool pill "$artifacts/$1") || return 1
    read -r left top right bottom <<< "$box"
    # The pointer onto the pill first: the picture before the click (FILE)
    # then differs from the one with the menu by the menu alone.
    sudo python3 "$here/netdrives-tool.py" move "$work/qmp-teacher.sock" $(((left + right) / 2)) $(((top + bottom) / 2)) || return 1
    sleep 1
    screenshot teacher "$1" > /dev/null
    click_at teacher $(((left + right) / 2)) $(((top + bottom) / 2))
}
# Clicks the middle of the menu that opened since BEFORE (it holds one
# entry); its text is read on the menu alone (AFTER-part.png).
click_menu() { # BEFORE AFTER PATTERN
    local box
    screenshot teacher "$2" > /dev/null
    box=$(image_tool changed-box "$artifacts/$1" "$artifacts/$2") || return 1
    image_tool enlarge-changed "$artifacts/$1" "$artifacts/$2" "$artifacts/${2%.png}-part.png" || return 1
    tesseract "$artifacts/${2%.png}-part.png" - -l deu+eng 2> /dev/null > "$artifacts/${2%.png}-part.txt" || true
    grep -q -E "$3" "$artifacts/${2%.png}-part.txt" || return 1
    read -r left top right bottom <<< "$box"
    click_at teacher $(((left + right) / 2)) $(((top + bottom) / 2))
}
ports() { vm_ssh "$1" "ss -Hltn | awk '{print \$4}' | sort -u | tr '\n' ' '"; }
overview() { as_guest "$1" "gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.freedesktop.DBus.Properties.Get org.gnome.Shell OverviewActive" 2> /dev/null | grep -o -E 'true|false' || echo unknown; }

# true while something in VM's session keeps the screen from going dark (an idle inhibitor).
awake() { as_guest "$1" "gdbus call --session --dest org.gnome.SessionManager --object-path /org/gnome/SessionManager --method org.gnome.SessionManager.IsInhibited 8" 2> /dev/null | grep -o -E 'true|false' || echo unknown; }

finish() {
    for vm in "${vms[@]}"; do
        vm_root "$vm" "journalctl --no-pager -o short-monotonic -u 'goldfish-classroom*' -t goldfish-classroomd; journalctl --no-pager -o short-monotonic _UID=1000 | grep -i -E 'classroom|capture|viewer' | tail -n 200" > "$artifacts/journal-$vm.log" 2>&1 || true
    done
    sudo chown -R "$(id -u):$(id -g)" "$artifacts" || true
}
trap finish EXIT

# --- The virtual network ------------------------------------------------------------------

log "bridge ${bridge} with DHCP and NAT"
sudo ip link add "$bridge" type bridge
sudo ip addr add "$net.1/24" dev "$bridge"
sudo ip link set "$bridge" up
for vm in "${vms[@]}"; do
    sudo ip tuntap add dev "gftap-$vm" mode tap
    sudo ip link set "gftap-$vm" master "$bridge"
    sudo ip link set "gftap-$vm" up
done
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
    --dhcp-host="${mac[teacher]},${ip[teacher]}" --dhcp-host="${mac[pupil1]},${ip[pupil1]}" \
    --dhcp-host="${mac[pupil2]},${ip[pupil2]}" \
    --dhcp-option="option:dns-server,${dns:-8.8.8.8}" \
    --pid-file="$work/dnsmasq.pid" --log-dhcp --log-facility="$work/dnsmasq.log"

# --- Installation -------------------------------------------------------------------------

log "installing ${image} into a disk image"
sudo podman image exists "$image" || sudo podman pull "$image"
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
# The school key of the classroom management, made for this run only.
ssh-keygen -q -t ed25519 -N "" -C goldfish-test -f "$work/school-key"
classroom_json=$(python3 -c 'import json, sys; print(json.dumps({"version": 1, "private_key": open(sys.argv[1]).read()}))' "$work/school-key")
mv "$disks/disk.raw" "$disks/disk-teacher.raw"
for vm in pupil1 pupil2; do
    copy_disk "$disks/disk-teacher.raw" "$disks/disk-$vm.raw"
done
for vm in "${vms[@]}"; do
    loop=$(sudo losetup --find --partscan --show "$disks/disk-$vm.raw")
    sudo udevadm settle
    root_part=$(sudo blkid --match-token TYPE=xfs --output device "${loop}"p* | head -n 1)
    sudo mkdir -p /mnt/goldfish
    sudo mount -o nouuid "$root_part" /mnt/goldfish
    deploy=$(echo /mnt/goldfish/ostree/deploy/default/deploy/*.0)
    setup=/mnt/goldfish/ostree/deploy/default/var/lib/goldfish/setup
    room=${name[$vm]%-*} number=${name[$vm]#*-}
    role=""
    [ "$vm" != teacher ] || role=', "role": "teacher"'
    put_file "$setup/device.json" 0600 var_lib_t "{\"version\": 1, \"room\": \"${room}\", \"number\": \"${number}\"${role}}
"
    put_file "$setup/admin.json" 0600 var_lib_t "{\"version\": 1, \"password\": \"${admin_password}\"}
"
    put_file "$setup/classroom.json" 0600 var_lib_t "$classroom_json
"
    sudo chmod 0700 "$setup"
    sudo setfattr -n security.selinux -v system_u:object_r:var_lib_t:s0 "$(dirname "$setup")"
    sudo ln -s /usr/lib/systemd/system/sshd.service "$deploy/etc/systemd/system/multi-user.target.wants/sshd.service"
    sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy/etc/systemd/system/multi-user.target.wants/sshd.service"
    # No system image update either: the VMs follow IMAGE:latest of
    # school.env (channel stable), and goldfish-update.timer (2 min after
    # boot plus up to UPDATE_RANDOM_DELAY) could stage the published image,
    # which the restarts of checks 10 and 12 then boot instead of the image
    # under test (run 50732949604: r12-03 came back as 2026.12.20.1, without
    # "Bildschirm zeigen").
    for unit in goldfish-apps.service goldfish-apps-update.service goldfish-update.service \
        goldfish-update-check.service; do
        sudo ln -s /dev/null "$deploy/etc/systemd/system/$unit"
        sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy/etc/systemd/system/$unit"
    done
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

log "starting the three VMs"
for vm in "${vms[@]}"; do start_vm "$vm"; done
for vm in "${vms[@]}"; do
    wait_for_ssh "$vm"
    [ "$(vm_ssh "$vm" hostname)" = "${name[$vm]}" ] || die "the $vm VM is not ${name[$vm]}"
done
for vm in "${vms[@]}"; do wait_for_desktop "$vm"; done
vm_ssh teacher "cat > /tmp/show-probe.py" < "$here/../../classroom/tests/show-probe.py"
sleep 15
# GNOME Shell starts in the overview, which hides windows: leave it.
for vm in "${vms[@]}"; do
    as_guest "$vm" "gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.freedesktop.DBus.Properties.Set org.gnome.Shell OverviewActive '<false>'" > /dev/null 2>&1 || true
done

# --- 1. The app finds the devices ---------------------------------------------------------

if [ -n "${GOLDFISH_SHOW_ONLY:-}" ]; then
    app_start
    app_state 60 "s['ready'] and all(s['devices'].get(n, {}).get('connection') == 'connected' for n in ('r12-02', 'r12-03'))" 13-app.json ||
        die "the app does not show both devices connected (13-app.json)"
    # shellcheck source=classroom-localsend-checks.sh
    # shellcheck source=classroom-webfilter-checks.sh
    # shellcheck source=classroom-picture-checks.sh
    . "$here/classroom-${GOLDFISH_SHOW_ONLY}-checks.sh"
    echo "${passes} checks passed, ${failures} failed"
    [ "$failures" = 0 ]
    exit
fi

log "check 1: the app Klassenraum on the teacher PC"
vm_ssh teacher "test -e /run/goldfish-classroom/teacher" || fail "r12-01 has no teacher mark"
for vm in pupil1 pupil2; do
    [ "$(vm_ssh "$vm" systemctl is-active goldfish-classroomd.service)" = active ] || fail "the pupil side does not run on ${name[$vm]}"
done
ports_before="$(ports teacher) | $(ports pupil1)"
app_start
connected="all(s['devices'].get(n, {}).get('connection') == 'connected' for n in ('r12-02', 'r12-03'))"
if app_state 60 "s['ready'] and ${connected} and len(s['devices']) == 2" 1-app.json; then
    menus=$(python3 -c 'import json, sys; m = json.load(open(sys.argv[1]))["menus"]; print(m["devices"][8:11], m["tile"][13:16])' "$artifacts/1-app.json")
    if [ "$menus" = "['Bildschirm zeigen', 'Im Fenster zeigen', 'Zeigen beenden'] ['Bildschirm zeigen', 'Im Fenster zeigen', 'Zeigen beenden']" ]; then
        pass "check 1: the app on the teacher PC (guest, no password) shows r12-02 and r12-03; the menu Geräte and the tile's menu have Bildschirm zeigen, Im Fenster zeigen, Zeigen beenden"
    else
        fail "check 1: the menus do not offer the showing: ${menus} (1-app.json)"
    fi
else
    fail "check 1: the app does not show both devices connected (1-app.json)"
fi
sleep 6
# --- 1b. The pane "Alle Geräte" (added on 19 Dec 2026) -------------------------------------

log "check 1b: the pane Alle Geräte"
ok=yes
note() { [ "$ok" != yes ] || ok=$1; }
pane="s['sidebar']"
app_state 10 "${pane}['shown'] and not ${pane}['devices_button'] and ${pane}['show'] == ['Zeigen als', 'Bildschirm zeigen'] and ${pane}['show_start_sensitive'] and ${pane}['counts'] == dict.fromkeys(('locked', 'internet', 'webfilter', 'drives', 'localsend', 'storage', 'media'), '')" 1b-wide.json ||
    note "the pane is not beside the tiles as expected at the default size (1b-wide.json)"
site_shot teacher classroom-sidebar
cp "$artifacts/site-shots/classroom-sidebar.png" "$artifacts/seite-breit.png"
app_restart 1366x720 1b-1366-start.json || note "the app did not come back at 1366x720 (1b-1366-start.json)"
app_state 10 "s['header']['width'] == 1366 and ${pane}['shown'] and s['tiles']['width'] >= s['tiles']['natural'] and s['tiles']['per_line'] == 2" 1b-1366.json ||
    note "at 1366x720 the pane is not beside the tiles, or a tile is cut off (1b-1366.json)"
sleep 2
screenshot teacher seite-1366x720.png
app_restart 820x700 1b-narrow-start.json || note "the app did not come back at 820x700 (1b-narrow-start.json)"
app_state 10 "${pane}['narrow'] and not ${pane}['shown'] and ${pane}['devices_button']" 1b-narrow.json ||
    note "a narrow window (820 px) has no menu Geräte instead of the pane (1b-narrow.json)"
sleep 2
app_cmd "popup devices"
sleep 3
site_shot teacher classroom-menu-narrow
cp "$artifacts/site-shots/classroom-menu-narrow.png" "$artifacts/seite-schmal-menue.png"
app_cmd "popdown"
app_restart "" 1b-back-start.json || note "the app did not come back at its own size (1b-back-start.json)"
app_state 10 "${pane}['shown']" 1b-back.json || note "the pane does not come back in a wide window (1b-back.json)"
# A block on all, then off on one device in its tile: "1 von 2"; the pane's
# switch off: both, also the one set by itself.
app_cmd "sidebar-switch storage on"
app_state 30 "all(d['storage'] for d in s['devices'].values()) and ${pane}['counts']['storage'] == ''" 1b-storage.json ||
    note "USB-Sticks in the pane did not block both devices (1b-storage.json)"
app_cmd "tile r12-02 storage off"
app_state 30 "not s['devices']['r12-02']['storage'] and ${pane}['counts']['storage'] == '1 von 2' and ${pane}['switches']['storage']" 1b-mixed.json ||
    note "one device off in its tile: the pane does not say 1 von 2 (1b-mixed.json)"
sleep 2
screenshot teacher seite-gemischt-1-von-2.png
site_shot teacher classroom-mixed
app_cmd "sidebar-switch storage off"
app_state 30 "not any(d['storage'] for d in s['devices'].values()) and ${pane}['counts']['storage'] == ''" 1b-storage-off.json ||
    note "USB-Sticks off in the pane did not unblock both devices (1b-storage-off.json)"
app_cmd "sidebar off"
app_state 10 "not ${pane}['shown'] and ${pane}['devices_button']" 1b-hidden.json || note "the pane's toggle does not hide it (1b-hidden.json)"
app_cmd "sidebar on"
if [ "$ok" = yes ]; then
    pass "check 1b: the pane Alle Geräte beside the tiles (also at 1366x720, two tiles a row, none cut off); 820 px wide or the pane hidden: the menu Geräte; USB-Sticks off on r12-02 in its tile: 1 von 2, the pane's switch sets both (seite-breit.png, seite-1366x720.png, seite-schmal-menue.png, seite-gemischt-1-von-2.png)"
else
    fail "check 1b: ${ok}"
fi
app_cmd "popup tile r12-02"
sleep 3
screenshot teacher 1-tile-menu.png
site_shot teacher classroom-tile-menu
app_cmd "popdown"
sleep 1
# For the website: the large view of one device ("Ansehen"); nothing is checked.
app_cmd "open r12-02 watch"
app_state 20 "s.get('view') and s['view']['device'] == 'r12-02' and s['view']['shown']" 1-view.json || true
sleep 3
site_shot teacher classroom-view
app_cmd "back"
app_state 10 "s.get('view') is None" 1-view-back.json || true
sleep 1
# For the website: signs ("Melden"), on the teacher's tiles and in the
# pupil's indicator menu; nothing is checked.
as_guest pupil1 "busctl call ${bus} SetSign s question" > "$artifacts/1-signs-raise.txt" 2>&1 || true
sleep 2
as_guest pupil2 "busctl call ${bus} SetSign s done" >> "$artifacts/1-signs-raise.txt" 2>&1 || true
app_state 20 "s['devices']['r12-02']['sign'] == 'question' and s['devices']['r12-03']['sign'] == 'done'" 1-signs.json || true
sleep 3
site_shot teacher classroom-signs
site_wallpaper pupil1 image
sleep 4
# The indicator "Fernansicht aktiv" left of the clock; where the text
# recognition misses it, its usual place.
click_text pupil1 1-signs-pupil-before.png "Fernansicht" || click_at pupil1 1562 1056 || true
sleep 3
screenshot pupil1 site-shots/classroom-signs-pupil.png
monitor pupil1 "sendkey esc"
site_wallpaper pupil1 device
for vm in pupil1 pupil2; do
    as_guest "$vm" "busctl call ${bus} SetSign s ''" >> "$artifacts/1-signs-raise.txt" 2>&1 || true
done
app_state 20 "not s['devices']['r12-02']['sign'] and not s['devices']['r12-03']['sign']" 1-signs-cleared.json || true
sleep 1

# --- 2. Full screen -----------------------------------------------------------------------

log "check 2: full screen on both devices"
# Through the pane: Zeigen als Vollbild, Bildschirm zeigen.
app_cmd "sidebar-show-as fullscreen"
app_cmd "sidebar-show"
shown_full="all(d['shown'] == 'fullscreen' for d in s['show']['devices'].values())"
app_state 30 "s['show']['active'] and s['show']['viewers'] == 2 and ${shown_full}" 2-app.json ||
    fail "check 2: the app does not report two devices showing in full screen (2-app.json)"
# The app's window is minimised before anything is sent: right after the
# start the devices show the teacher's desktop, never the tiles of the
# classmates; the taskbar of the teacher PC says "Bildschirm wird gezeigt".
ok=yes
screenshot pupil1 2-start-pupil1.png
ocr_has 2-start-pupil1.png "r12-0[23]|Klassenraum|Geräte" && ok="right after the start pupil1 shows the app Klassenraum (2-start-pupil1.png)"
app_state 5 "s['minimized']" 2-app-minimized.json || ok="the app's window is not minimised while the screen is shown (2-app-minimized.json)"
pill_says 2-start-teacher.png 10 || ok="the taskbar of the teacher PC does not say Bildschirm wird gezeigt (2-start-teacher.png)"
if [ "$ok" = yes ]; then
    pass "check 2a: showing started: the app's window minimised itself before the first picture, pupil1 shows no tiles (2-start-pupil1.png), the teacher's taskbar says Bildschirm wird gezeigt (2-start-teacher.png)"
else
    fail "check 2a: ${ok}"
fi
site_shot teacher show-indicator
# Something to read on the teacher's screen.
teacher_says "Brüche addieren" "Aufgabe 3, Seite 42"
in_session teacher goldfish-test-words python3 /tmp/show-probe.py text Goldfish 3600
ok=yes
for vm in pupil1 pupil2; do
    screen_has "$vm" "2-fullscreen-$vm.png" "Seite 42" 30 || ok="$vm does not show the teacher's screen (2-fullscreen-$vm.png)"
    [ "$(prop "$vm" Shown)" = 's "fullscreen"' ] || ok="$vm: Shown is $(prop "$vm" Shown)"
done
# Keys on the pupil device go nowhere: no overview, no other console.
before=$(vm_ssh pupil1 "cat /sys/class/tty/tty0/active")
monitor pupil1 "sendkey meta_l"
sleep 2
[ "$(overview pupil1)" = false ] || ok="the Super key opened the overview on pupil1 ($(overview pupil1))"
screenshot pupil1 2-fullscreen-super.png
ocr_has 2-fullscreen-super.png "$start_menu" && ok="the Super key opened the start menu on pupil1 (2-fullscreen-super.png)"
monitor pupil1 "sendkey esc"
monitor pupil1 "sendkey alt-f4"
monitor pupil1 "sendkey ctrl-alt-f3"
sleep 3
[ "$(vm_ssh pupil1 "cat /sys/class/tty/tty0/active")" = "$before" ] || ok="Ctrl+Alt+F3 changed the console on pupil1"
screen_has pupil1 2-fullscreen-keys.png "Seite 42" 10 || ok="pupil1 no longer shows the teacher's screen after Super, Alt+F4, Ctrl+Alt+F3 (2-fullscreen-keys.png)"
# Nobody touches a device while the teacher talks: no screen goes dark meanwhile.
for vm in teacher pupil1 pupil2; do
    [ "$(awake "$vm")" = true ] || ok="$vm may switch its screen off while the screen is shown (no idle inhibitor: $(awake "$vm"))"
done
ports_shown="$(ports teacher) | $(ports pupil1)"
[ "$ports_shown" = "$ports_before" ] || ok="listening ports changed: before ${ports_before}, while shown ${ports_shown}"
site_shot pupil1 show-fullscreen
if [ "$ok" = yes ]; then
    pass "check 2: Bildschirm zeigen: r12-02 and r12-03 show the teacher's screen in full screen (\"Seite 42\" read on both), Super, Alt+F4 and Ctrl+Alt+F3 do nothing on the device, the screens of all three stay on (idle inhibitor), no new listening port on teacher PC or device (${ports_shown}) (2-fullscreen-pupil1.png, 2-fullscreen-pupil2.png)"
else
    fail "check 2: ${ok}"
fi

# While it is shown, the pane offers only Zeigen beenden (the window
# brought back for a picture, then out of the way again).
app_cmd "present"
if app_state 10 "s['sidebar']['show'] == ['Zeigen beenden'] and s['show']['active']" 2-pane.json; then
    sleep 2
    screenshot teacher seite-zeigen.png
    pass "check 2b: while the screen is shown the pane Alle Geräte has only Zeigen beenden (seite-zeigen.png)"
else
    fail "check 2b: the pane does not offer only Zeigen beenden while the screen is shown (2-pane.json)"
fi
app_cmd "minimize"
sleep 2

# --- 3. A change arrives ------------------------------------------------------------------

log "check 3: a change on the teacher's screen"
teacher_says "Brüche addieren" "Aufgabe 5, Seite 57"
changed=$SECONDS
ok=yes
for vm in pupil1 pupil2; do
    screen_has "$vm" "3-changed-$vm.png" "Seite 57" 20 || ok="$vm does not show the changed text (3-changed-$vm.png)"
done
if [ "$ok" = yes ]; then
    pass "check 3: a change on the teacher's screen (\"Seite 57\") is on both devices within $((SECONDS - changed)) s, screenshots included (3-changed-pupil1.png, 3-changed-pupil2.png)"
else
    fail "check 3: ${ok}"
fi

# --- 4. What guest cannot do -------------------------------------------------------------

log "check 4: guest cannot start or reach a showing"
ok=yes
viewer_rc=$(as_guest pupil2 "WAYLAND_DISPLAY=wayland-0 /usr/libexec/goldfish-classroom/goldfish-classroom-viewer fullscreen > /dev/null 2>&1; echo \$?" || true)
[ "$viewer_rc" = 1 ] || ok="guest's own viewer did not end at once (exit ${viewer_rc})"
# The view socket, where a showing arrives: closed for guest.
for vm in pupil2 teacher; do vm_ssh "$vm" "cat > /tmp/socket-probe.py" << 'PY'
import socket, sys
s = socket.socket(socket.AF_UNIX)
try:
    s.connect(sys.argv[1])
    if len(sys.argv) > 2:
        s.sendall(sys.argv[2].encode() + b"\n")
    s.settimeout(4)
    print("data" if s.recv(64) else "closed")
except OSError:
    print("closed")
PY
done
refused=$(as_guest pupil2 "python3 /tmp/socket-probe.py /run/goldfish-classroom/view.sock '{\"cmd\": \"view\", \"mode\": \"show\"}'" || true)
[ "$refused" = closed ] || ok="goldfish-classroomd answered guest on the view socket (${refused})"
pid_before=$(prop pupil2 ShownPid)
# guest cannot read the school key, with which a device connects.
as_guest pupil2 "cat /etc/goldfish/config/classroom.json" > /dev/null 2>&1 && ok="guest can read classroom.json on a pupil device"
vm_root pupil2 "test ! -e /run/goldfish-classroom/key && ! grep -q private_key /etc/goldfish/config/classroom.json" || ok="the usable school key is on a pupil device"
# The teacher PC: the sending side listens on no network port (check 2) and
# serves only the root helper on its socket.
served=$(as_guest teacher "python3 /tmp/socket-probe.py /run/user/1000/goldfish-classroom-show.sock" || true)
[ "$served" = closed ] || ok="the sending side served guest on the teacher PC (${served})"
# No TCP port of the teacher PC answers a pupil device with RFB.
rfb=$(vm_ssh pupil2 "for p in \$(seq 5900 5910) 47100; do timeout 2 bash -c \"head -c 4 < /dev/tcp/${ip[teacher]}/\$p\" 2> /dev/null; done" | tr -d '\0' || true)
[[ "$rfb" != *RFB* ]] || ok="a TCP port of the teacher PC answers with RFB"
[ "$(prop pupil2 ShownPid)" = "$pid_before" ] || ok="the viewer of pupil2 changed during guest's attempts"
if [ "$ok" = yes ]; then
    pass "check 4: guest on a pupil device: its own viewer ends at once (exit 1), the view socket closes without an answer, the school key is unreadable, no port of the teacher PC answers with RFB; on the teacher PC the sending side's socket gives guest nothing"
else
    fail "check 4: ${ok}"
fi

# --- 5. The viewer ended by the pupil in full screen --------------------------------------

log "check 5: guest ends the viewer in full screen"
old=$(prop pupil1 ShownPid)
as_guest pupil1 "pkill -f 'goldfish-classroom-[v]iewer'" || true
sleep 1
screenshot pupil1 5-viewer-ended.png
ok=yes
[ "$(prop pupil1 Shown)" = 's "fullscreen"' ] || ok="Shown is $(prop pupil1 Shown) after the viewer ended"
[ "$(overview pupil1)" = false ] || ok="the overview is open after the viewer ended"
for _ in $(seq 20); do
    new=$(prop pupil1 ShownPid)
    [ "$new" != "u 0" ] && [ "$new" != "$old" ] && break
    sleep 1
done
{ [ "$new" != "u 0" ] && [ "$new" != "$old" ]; } || ok="no new viewer after 20 s (ShownPid ${new})"
screen_has pupil1 5-viewer-back.png "Seite 57" 20 || ok="the teacher's screen is not back on pupil1 (5-viewer-back.png)"
if [ "$ok" = yes ]; then
    pass "check 5: guest ended its viewer in full screen: the cover stayed (Shown fullscreen, 5-viewer-ended.png), the teacher PC connected a new viewer and the picture is back (5-viewer-back.png)"
else
    fail "check 5: ${ok}"
fi

# --- 6. Lock and showing ------------------------------------------------------------------

log "check 6: lock while the screen is shown"
app_cmd "sidebar-switch locked on"
ok=yes
wait_prop pupil1 Locked "b true" 15 || ok="pupil1 is not locked"
screen_has pupil1 6-locked-shown.png "Seite 57" 10 || ok="a locked device does not show the teacher's screen (6-locked-shown.png)"
[ "$(prop pupil1 Shown)" = 's "fullscreen"' ] || ok="Shown is $(prop pupil1 Shown) while locked"
app_cmd "show end"
wait_prop pupil1 Shown 's ""' 15 || ok="the showing did not end on pupil1"
screen_has pupil1 6-locked-after.png "gesperrt" 15 || ok="the lock's cover is not back after the showing (6-locked-after.png)"
[ "$(prop pupil1 Locked)" = "b true" ] || ok="pupil1 is no longer locked after the showing"
# Locked, then shown in a window: the lock is seen.
app_cmd "show window"
wait_prop pupil1 Shown 's "window"' 20 || ok="no window on the locked device"
sleep 5
screenshot pupil1 6-locked-window.png
ocr_has 6-locked-window.png gesperrt || ok="a locked device shows the window instead of the lock (6-locked-window.png)"
app_cmd "show end"
wait_prop pupil1 Shown 's ""' 15 || ok="the window did not end"
app_cmd "sidebar-switch locked off"
wait_prop pupil1 Locked "b false" 15 || ok="pupil1 was not unlocked"
wait_prop pupil2 Locked "b false" 15 || ok="pupil2 was not unlocked"
if [ "$ok" = yes ]; then
    pass "check 6: Alle sperren while the screen is shown in full screen: the devices keep showing it; after Beenden they show Bildschirm ist gesperrt; shown in a window, a locked device shows the lock (6-locked-shown.png, 6-locked-after.png, 6-locked-window.png)"
else
    fail "check 6: ${ok}"
fi

# --- 6b. Blocks and showing --------------------------------------------------------------

# The five blocks and the showing are independent (docs/SPEC.md): a device
# keeps its blocks while it shows the teacher's screen, and starting or
# ending the showing switches none of them.
log "check 6b: the five blocks while the screen is shown in full screen"
blocks="InternetBlocked DrivesLocked LocalSendBlocked StorageBlocked MediaBlocked"
block_files() { vm_ssh "$1" "test -e /run/polkit-1/rules.d/05-goldfish-classroom-storage.rules && test -e /run/udev/rules.d/72-goldfish-classroom-media.rules"; }
ok=yes
for key in internet drives localsend storage media; do app_cmd "switch ${key} on"; sleep 2; done
for vm in pupil1 pupil2; do
    for property in $blocks; do wait_prop "$vm" "$property" "b true" 20 || ok="${property} is not true on ${vm} after the switch"; done
done
app_cmd "show fullscreen"
app_state 30 "s['show']['viewers'] == 2 and ${shown_full}" 6b-app-shown.json || ok="the showing did not start with the blocks on (6b-app-shown.json)"
for vm in pupil1 pupil2; do
    screen_has "$vm" "6b-blocked-shown-$vm.png" "Seite 57" 20 || ok="${vm} with the blocks on does not show the teacher's screen (6b-blocked-shown-$vm.png)"
    for property in $blocks; do [ "$(prop "$vm" "$property")" = "b true" ] || ok="${property} on ${vm} is $(prop "$vm" "$property") while the screen is shown"; done
    block_files "$vm" || ok="the rules of the storage or media block are gone on ${vm} while the screen is shown"
done
app_cmd "show end"
for vm in pupil1 pupil2; do
    wait_prop "$vm" Shown 's ""' 15 || ok="the showing did not end on ${vm}"
    for property in $blocks; do [ "$(prop "$vm" "$property")" = "b true" ] || ok="${property} on ${vm} is $(prop "$vm" "$property") after the showing"; done
    block_files "$vm" || ok="the rules of the storage or media block are gone on ${vm} after the showing"
done
for key in internet drives localsend storage media; do app_cmd "switch ${key} off"; sleep 2; done
for vm in pupil1 pupil2; do
    for property in $blocks; do wait_prop "$vm" "$property" "b false" 20 || ok="${property} is still true on ${vm} after the switch is off"; done
done
if [ "$ok" = yes ]; then
    pass "check 6b: with all five blocks on, both devices show the teacher's screen in full screen; the blocks stay in force while it is shown and after Beenden, and end only with their switches (6b-blocked-shown-pupil1.png)"
else
    fail "check 6b: ${ok}"
fi

# --- 13. LocalSend -------------------------------------------------------------------------

# shellcheck source=classroom-localsend-checks.sh
. "$here/classroom-localsend-checks.sh"

# --- 14. Webfilter -------------------------------------------------------------------------

# shellcheck source=classroom-webfilter-checks.sh
. "$here/classroom-webfilter-checks.sh"

# --- 7. Beenden ---------------------------------------------------------------------------

log "check 7: Beenden"
app_cmd "show fullscreen"
app_state 30 "s['show']['viewers'] == 2 and ${shown_full}" 7-app-shown.json || fail "check 7: the showing did not start again (7-app-shown.json)"
screen_has pupil2 7-shown.png "Seite 57" 20 || true
# Beenden from the taskbar of the teacher PC: "Bildschirm wird gezeigt",
# then "Zeigen beenden" in its menu.
ok=yes
note() { [ "$ok" != yes ] || ok=$1; }
click_pill 7-indicator.png || note "no Bildschirm wird gezeigt to click in the teacher's taskbar (7-indicator.png)"
sleep 2
site_shot teacher show-indicator-menu
ended=$SECONDS
click_menu 7-indicator.png 7-indicator-menu.png "Zeigen beenden" || note "no Zeigen beenden in the indicator's menu (7-indicator-menu-part.png)"
# The menu has no other entry: "Klassenraum" is not offered there.
! grep -q -i "Klassenraum" "$artifacts/7-indicator-menu-part.txt" || note "the indicator's menu offers more than Zeigen beenden (7-indicator-menu-part.txt)"
for vm in pupil1 pupil2; do
    wait_prop "$vm" Shown 's ""' 15 || ok="$vm still shows after Beenden"
done
took=$((SECONDS - ended))
sleep 3
for vm in pupil1 pupil2; do
    screenshot "$vm" "7-ended-$vm.png"
    ocr_has "7-ended-$vm.png" "Seite 57" && ok="$vm still shows the teacher's screen (7-ended-$vm.png)"
    vm_ssh "$vm" "pgrep -f 'goldfish-classroom-[v]iewer'" > /dev/null && ok="a viewer still runs on $vm"
done
vm_ssh teacher "pgrep -f 'goldfish-classroom-[c]apture --show'" > /dev/null && ok="the sending side still runs on the teacher PC"
app_state 5 "not s['show']['active'] and s['show']['viewers'] == 0" 7-app.json || ok="the app still reports a showing (7-app.json)"
no_pill 7-ended-teacher.png || ok="the teacher's taskbar still shows Bildschirm wird gezeigt (7-ended-teacher.png)"
for vm in teacher pupil1 pupil2; do
    [ "$(awake "$vm")" = false ] || ok="$vm still keeps its screen on after Beenden (idle inhibitor: $(awake "$vm"))"
done
if [ "$ok" = yes ]; then
    pass "check 7: Zeigen beenden in the menu of Bildschirm wird gezeigt in the teacher's taskbar: both devices are back on their own screens within ${took} s, no viewer runs, the sending side on the teacher PC has ended (7-ended-pupil1.png, 7-ended-pupil2.png)"
else
    fail "check 7: ${ok}"
fi

# --- 8. In a window -----------------------------------------------------------------------

log "check 8: in a window"
app_cmd "sidebar-show-as window"
app_cmd "sidebar-show"
ok=yes
app_state 30 "s['show']['viewers'] == 2 and all(d['shown'] == 'window' for d in s['show']['devices'].values())" 8-app.json ||
    ok="the app does not report two devices showing in a window (8-app.json)"
for vm in pupil1 pupil2; do
    screen_has "$vm" "8-window-$vm.png" "Seite 57" 30 || ok="$vm does not show the teacher's screen in a window (8-window-$vm.png)"
    grep -q "Lehrerrechner" "$artifacts/8-window-$vm.txt" || ok="the window on $vm is not titled Lehrerrechner (8-window-$vm.png)"
done
site_shot pupil1 show-window
# The pupil works on: the Super key opens the start menu (no cover), Esc closes it.
monitor pupil1 "sendkey meta_l"
sleep 3
screenshot pupil1 8-window-menu.png
ocr_has 8-window-menu.png "$start_menu" ||
    ok="the Super key does not open the start menu while shown in a window (8-window-menu.png)"
monitor pupil1 "sendkey esc"
sleep 2
# The pupil closes the window: it has the focus.
monitor pupil1 "sendkey alt-f4"
wait_prop pupil1 Shown 's ""' 15 || ok="Alt+F4 on pupil1 did not end the showing there ($(prop pupil1 Shown))"
app_state 15 "s['show']['devices']['r12-02']['show'] is None and s['show']['devices']['r12-03']['shown'] == 'window' and s['show']['active'] and s['show']['viewers'] == 1" 8-app-closed.json ||
    ok="after the pupil closed the window the app does not show one device left (8-app-closed.json)"
screenshot pupil1 8-window-closed.png
ocr_has 8-window-closed.png "Seite 57" && ok="pupil1 still shows the window (8-window-closed.png)"
screen_has pupil2 8-window-other.png "Seite 57" 10 || ok="pupil2 lost its window when pupil1 closed its own (8-window-other.png)"
app_cmd "show end"
wait_prop pupil2 Shown 's ""' 15 || ok="the window on pupil2 did not end"
if [ "$ok" = yes ]; then
    pass "check 8: Im Fenster zeigen: both devices show the teacher's screen in a window Lehrerrechner, the pupil keeps working (the start menu opens, 8-window-menu.png); Alt+F4 on r12-02 closes its window and ends the showing there only, r12-03 keeps it (8-window-pupil1.png, 8-window-pupil2.png, 8-window-closed.png)"
else
    fail "check 8: ${ok}"
fi

# --- 9. One device; closing the app -------------------------------------------------------

log "check 9: one device from its tile, then the app closes"
app_cmd "show fullscreen r12-02"
ok=yes
wait_prop pupil1 Shown 's "fullscreen"' 20 || ok="r12-02 does not show"
screen_has pupil1 9-one.png "Seite 57" 20 || ok="r12-02 does not show the teacher's screen (9-one.png)"
[ "$(prop pupil2 Shown)" = 's ""' ] || ok="r12-03 shows too ($(prop pupil2 Shown))"
app_state 5 "s['show']['viewers'] == 1 and s['show']['active'] and s['show']['mode'] is None" 9-app.json || ok="the app does not report one device (9-app.json)"
closed=$SECONDS
stop_unit teacher goldfish-test-classroom
wait_prop pupil1 Shown 's ""' 40 || ok="r12-02 still shows 40 s after the app was closed"
took=$((SECONDS - closed))
sleep 2
vm_ssh teacher "pgrep -f 'goldfish-classroom-[c]apture|goldfish-classroom-[l]ink'" > /dev/null && ok="the sending side or the root helper still runs after the app was closed"
if [ "$ok" = yes ]; then
    pass "check 9: Bildschirm zeigen in the tile's menu shows it on r12-02 only; closing the app ends it there within ${took} s, and neither the sending side nor the root helper keeps running (9-one.png)"
else
    fail "check 9: ${ok}"
fi

# --- 10. A pupil device restarts ----------------------------------------------------------

log "check 10: a device restarted while the screen is shown to all"
app_start
app_state 60 "s['ready'] and ${connected}" 10-app.json || fail "check 10: the app did not come back (10-app.json)"
# "Zeigen als" is kept for the session: Fenster, chosen in check 8.
if python3 -c 'import json, sys; sys.exit(0 if json.load(open(sys.argv[1]))["sidebar"]["show_as"] == "window" else 1)' "$artifacts/10-app.json"; then
    pass "check 10a: the app started again keeps Zeigen als Fenster for the session (10-app.json)"
else
    fail "check 10a: the app started again forgot Zeigen als Fenster (10-app.json)"
fi
app_cmd "show fullscreen"
app_state 30 "s['show']['viewers'] == 2" 10-app-shown.json || fail "check 10: the showing did not start (10-app-shown.json)"
vm_root pupil2 "systemctl reboot" || true
sleep 20
wait_for_ssh pupil2
wait_for_desktop pupil2
ok=yes
wait_prop pupil2 Shown 's "fullscreen"' 90 || ok="r12-03 does not show again after its restart ($(prop pupil2 Shown))"
# The app, started again for this check, minimised itself: the words show.
screen_has pupil2 10-restarted.png "Seite 57" 40 || ok="r12-03 does not show the teacher's screen after its restart (10-restarted.png)"
if [ "$ok" = yes ]; then
    pass "check 10: r12-03 restarted while the screen was shown to all: it shows the teacher's screen again by itself (10-restarted.png)"
else
    app_state 1 "True" 10-app-after-restart.json || true
    fail "check 10: ${ok} (the app's state: 10-app-after-restart.json)"
fi
app_cmd "show end"
wait_prop pupil1 Shown 's ""' 15 || true
stop_unit teacher goldfish-test-words

# --- 11. Data volume and processor time ---------------------------------------------------

log "check 11: data volume and processor time with 1 and 16 viewers"
measure() { # NAME VIEWERS SECONDS
    local pid
    # The probe's sending side runs without the app and its idle inhibitor:
    # a key keeps the screen on (a dark screen sends no pictures).
    monitor teacher "sendkey shift"
    pid=$(vm_ssh teacher "pgrep -f 'goldfish-classroom-[c]apture --show' | head -n 1")
    vm_root teacher "python3 /tmp/show-probe.py viewers $2 $3 /run/user/1000/goldfish-classroom-show.sock ${pid}" > "$artifacts/11-$1.json" 2> "$artifacts/11-$1.err" || true
}
summary() { # NAME: viewers, share of a core, kB/s for each viewer (after the first two seconds), updates a second
    python3 - "$artifacts/11-$1.json" << 'PY'
import json, sys
try:
    m = json.load(open(sys.argv[1]))
except ValueError:
    print("none")
    sys.exit()
rest = m["per_second"][2:]
rate = sum(s["bytes_each"] for s in rest) / max(1, len(rest)) / 1000
cpu = sum(s["cpu"] for s in rest) / max(1, len(rest))
print(m["viewers"], round(cpu * 100), round(rate, 1), round(min(m["updates"]) / m["seconds"], 1),
      max(m["updates"]) - min(m["updates"]), len(m["errors"]), "x".join(map(str, m["size"])))
PY
}
in_session teacher goldfish-test-sender python3 /tmp/show-probe.py sender 170
in_session teacher goldfish-test-still python3 /tmp/show-probe.py text Standbild 40
sleep 6
measure still-16 16 20
stop_unit teacher goldfish-test-still
in_session teacher goldfish-test-scroll python3 /tmp/show-probe.py scroll 110
sleep 5
measure scroll-1 1 20
sleep 2
measure scroll-16 16 30
sleep 2
measure scroll-32 32 20
screenshot teacher 11-scroll.png
as_guest teacher "gdbus call --session --dest org.gnome.Mutter.DisplayConfig --object-path /org/gnome/Mutter/DisplayConfig --method org.freedesktop.DBus.Properties.Get org.gnome.Mutter.DisplayConfig PowerSaveMode; gdbus call --session --dest org.gnome.Mutter.IdleMonitor --object-path /org/gnome/Mutter/IdleMonitor/Core --method org.gnome.Mutter.IdleMonitor.GetIdletime" > "$artifacts/11-teacher.txt" 2>&1 || true
stop_unit teacher goldfish-test-scroll
stop_unit teacher goldfish-test-sender
read -r _ still_cpu still_rate _ _ still_errors size <<< "$(summary still-16)"
read -r _ one_cpu one_rate one_ups _ one_errors _ <<< "$(summary scroll-1)"
read -r _ many_cpu many_rate many_ups many_spread many_errors _ <<< "$(summary scroll-16)"
read -r _ more_cpu more_rate more_ups _ more_errors _ <<< "$(summary scroll-32)"
echo "still, 16 viewers: ${still_cpu:-?} % of a core, ${still_rate:-?} kB/s each (${size:-?})"
echo "scrolling, 1 viewer: ${one_cpu:-?} %, ${one_rate:-?} kB/s, ${one_ups:-?} updates/s"
echo "scrolling, 16 viewers: ${many_cpu:-?} %, ${many_rate:-?} kB/s each, ${many_ups:-?} updates/s"
echo "scrolling, 32 viewers: ${more_cpu:-?} %, ${more_rate:-?} kB/s each, ${more_ups:-?} updates/s"
if python3 -c "
import sys
still, one, many, more = float('${still_rate:-9999}'), float('${one_rate:-0}'), float('${many_rate:-0}'), float('${more_rate:-0}')
ok = (still < 5 and 5 < many <= 300 and 5 < one <= 300 and 5 < more <= 300
      and '${still_errors:-1}${one_errors:-1}${many_errors:-1}${more_errors:-1}' == '0000'
      and float('${many_ups:-0}') > 0.5 and int('${many_spread:-99}') <= 2
      and float('${many_cpu:-999}') <= max(60, 2.5 * float('${one_cpu:-0}')))
sys.exit(0 if ok else 1)"; then
    pass "check 11 (${size}): a still screen sends ${still_rate} kB/s to each of 16 viewers (${still_cpu} % of one core); scrolling text: 1 viewer ${one_rate} kB/s and ${one_cpu} % of one core, 16 viewers ${many_rate} kB/s each and ${many_cpu} %, 32 viewers ${more_rate} kB/s each and ${more_cpu} %, ${many_ups} updates a second, every viewer the same updates (11-*.json)"
else
    fail "check 11: unexpected numbers: still ${still_rate:-?} kB/s; scrolling 1 viewer ${one_rate:-?} kB/s ${one_cpu:-?} %, 16 viewers ${many_rate:-?} kB/s ${many_cpu:-?} % (spread ${many_spread:-?}), 32 viewers ${more_rate:-?} kB/s ${more_cpu:-?} % (11-*.json, 11-*.err)"
fi

# --- 12. The teacher PC restarts ----------------------------------------------------------

# The teacher PC's journal so far (its restart follows).
vm_root teacher "journalctl --no-pager -o short-monotonic _UID=1000 | grep -i -E 'classroom|capture|show|inhibit|Traceback|Error' | tail -n 300" > "$artifacts/journal-teacher-before-restart.log" 2>&1 || true

log "check 12: the teacher PC restarts while it shows its screen"
app_cmd "show fullscreen"
ok=yes
wait_prop pupil1 Shown 's "fullscreen"' 30 || ok="the showing did not start"
wait_prop pupil2 Shown 's "fullscreen"' 30 || ok="the showing did not start on r12-03"
restarted=$SECONDS
vm_root teacher "systemctl reboot" || true
for vm in pupil1 pupil2; do
    wait_prop "$vm" Shown 's ""' 60 || ok="$vm still shows 60 s after the teacher PC restarted"
done
took=$((SECONDS - restarted))
sleep 3
screenshot pupil1 12-after-restart.png
[ "$(overview pupil1)" != unknown ] || ok="pupil1's session does not answer after the showing ended"
vm_ssh pupil1 "pgrep -f 'goldfish-classroom-[v]iewer'" > /dev/null && ok="a viewer still runs on pupil1"
if [ "$ok" = yes ]; then
    pass "check 12: the teacher PC restarted while showing in full screen: both devices are back on their own screens within ${took} s (12-after-restart.png)"
else
    fail "check 12: ${ok}"
fi

echo "${passes} checks passed, ${failures} failed"
[ "$failures" = 0 ]
