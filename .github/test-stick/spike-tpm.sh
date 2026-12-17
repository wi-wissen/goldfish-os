#!/usr/bin/env bash
# SPIKE (claude/spike-tpm, never merged): feasibility of a LUKS2 root bound
# only to the TPM 2.0 (no PCRs), installed by the Goldfish installer.
#
#   spike-tpm.sh MODE STICK_IMG WORKDIR
#
# MODE own:   swtpm; installer's own partitioning + systemd-cryptenroll
#             --tpm2-pcrs= + bootc install to-filesystem. Then: boots
#             unattended twice; update to a newer image (initramfs, kargs,
#             boot loader metadata); boot with Secure Boot off (PCR 7
#             changes); the disk in a VM with an empty TPM (prompt, admin
#             password); TPM cleared on the same VM (prompt, admin password,
#             re-enrolment with one command, then unattended again).
# MODE bootc: swtpm; bootc install to-disk --block-setup tpm2-luks as it is.
#             Boots twice; then the disk with an empty TPM (headless=true).
# MODE notpm: no TPM device: the installer must install unencrypted.
#
# The installed system gets (test only) a root debug shell on ttyS1
# (systemd.debug_shell, also in the initrd), reached via vmsh.py.
set -euo pipefail

mode=$1
stick_src=$2
work=$3
artifacts=$work/artifacts
mkdir -p "$artifacts"
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)

school_value() { bash "$repo/system/usr/libexec/goldfish/env-value" "$repo/config/school.env" "$1"; }
image=$(school_value IMAGE)
image=${image,,}
mac=52:54:00:12:34:56
# Test-only admin password, generated for this run (letters a-f and digits).
admin_password=$(openssl rand -hex 8)
echo "test admin password of this run: ${admin_password}" | tee "$artifacts/test-password.txt"

log() { echo "==> $(date -u +%H:%M:%S) $*"; }
pass() { echo "PASS: $*" | tee -a "$artifacts/RESULTS.txt"; }
note() { echo "NOTE: $*" | tee -a "$artifacts/RESULTS.txt"; }
fail() {
    echo "::error::FAIL: $*"
    echo "FAIL: $*" >> "$artifacts/RESULTS.txt"
    exit 1
}

monitor() { echo "$1" | socat - "UNIX-CONNECT:${work}/monitor.sock"; }
screenshot() {
    monitor "screendump ${artifacts}/$1 -f png" > /dev/null || true
    sleep 1
    sudo chown "$(id -u)" "${artifacts}/$1" 2> /dev/null || true
    log "screenshot $1"
}
type_text() {
    local i
    for ((i = 0; i < ${#1}; i++)); do
        monitor "sendkey ${1:i:1}" > /dev/null
        sleep 0.15
    done
}
enter() { monitor "sendkey ret" > /dev/null; sleep 0.5; }
vmsh() { # timeout command
    python3 "$here/vmsh.py" "$work/shell.sock" "$1" "$2"
}
serial_file=""
since=0
mark() { since=$(stat -c %s "$serial_file"); }
serial() { tail -c "+$((since + 1))" "$serial_file" | tr -d '\r'; }
qemu_alive() { [ -e "$work/qemu.pid" ] && sudo kill -0 "$(cat "$work/qemu.pid")" 2> /dev/null; }
wait_for() { # pattern minutes what
    local deadline=$((SECONDS + $2 * 60))
    while [ $SECONDS -lt $deadline ]; do
        serial | grep -a -E "$1" > /dev/null && return 0
        if serial | grep -a -E 'goldfish-installer\[[0-9]+\]: .*STATE failed' > /dev/null; then
            screenshot failed.png
            serial | grep -a -E 'goldfish-(installer|bootc|spike)' | tail -n 60
            fail "the installer stopped with an error (while waiting for: $3)"
        fi
        qemu_alive || fail "QEMU ended while waiting for: $3"
        sleep 3
    done
    serial | tail -n 60
    fail "timeout after $2 minutes while waiting for: $3"
}

# --- TPM and VM ------------------------------------------------------------------

start_swtpm() { # state dir
    mkdir -p "$1"
    sudo pkill -f "swtpm socket.*$1" 2> /dev/null || true
    sleep 1
    sudo rm -f "$1/sock"
    sudo swtpm socket --tpm2 --tpmstate dir="$1" --ctrl type=unixio,path="$1/sock" \
        --log file="$1/swtpm.log",level=2 --daemon
    for _ in $(seq 20); do [ -S "$1/sock" ] && return 0; sleep 0.5; done
    fail "swtpm did not start ($1)"
}
stop_swtpm() { sudo pkill -f "swtpm socket.*$1" 2> /dev/null || true; }

# start_vm NAME DISK TPMDIR(or -) VARS STICK(or -) EXTRA(or -) NET(user|restricted)
vm_tpm=""
start_vm() {
    local name=$1 disk=$2 tpm=$3 vars=$4 stick=$5 extra=$6 net=$7 args=()
    serial_file=$artifacts/serial-${name}.log
    : > "$serial_file"
    since=0
    vm_tpm=$tpm
    if [ "$tpm" != - ]; then
        start_swtpm "$tpm"
        args+=(-chardev "socket,id=chrtpm,path=${tpm}/sock" -tpmdev emulator,id=tpm0,chardev=chrtpm -device tpm-crb,tpmdev=tpm0)
    fi
    if [ "$stick" != - ]; then
        args+=(-device qemu-xhci,id=xhci -drive "file=${stick},format=raw,if=none,id=stickdrive,cache=unsafe")
        args+=(-device usb-storage,bus=xhci.0,drive=stickdrive,id=stick,removable=on)
    fi
    if [ "$extra" != - ]; then
        args+=(-drive "file=${extra},format=raw,if=none,id=extra,cache=unsafe,readonly=on" -device virtio-blk-pci,drive=extra)
    fi
    local netopt=user,id=net0
    [ "$net" = restricted ] && netopt+=",restrict=on"
    sudo rm -f "$work/shell.sock" "$work/monitor.sock"
    log "starting VM ${name}: disk=$(basename "$disk") tpm=${tpm} vars=$(basename "$vars") stick=${stick} extra=${extra} net=${net}"
    vm_started=$SECONDS
    sudo qemu-system-x86_64 \
        -name "goldfish-spike-${name}" -machine q35,smm=on,accel=kvm -cpu host -smp 4 -m 6144 \
        -global driver=cfi.pflash01,property=secure,value=on \
        -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd \
        -drive if=pflash,format=raw,file="$vars" \
        -drive file="$disk",format=raw,if=none,id=disk,cache=unsafe \
        -device nvme,drive=disk,serial=GOLDFISHNVME \
        "${args[@]}" \
        -netdev "$netopt" -device virtio-net-pci,netdev=net0,mac="$mac" \
        -smbios type=1,serial=GF-TEST-0001 \
        -device virtio-vga,xres=1920,yres=1080 -display none \
        -serial file:"$serial_file" \
        -chardev socket,id=shell,path="$work/shell.sock",server=on,wait=off -serial chardev:shell \
        -monitor unix:"$work/monitor.sock",server,nowait \
        -pidfile "$work/qemu.pid" -daemonize
    sudo chown "$(id -u)" "$work/monitor.sock" "$work/shell.sock" "$serial_file" "$work/qemu.pid"
}
reboot_vm() {
    mark
    vmsh 10 'systemctl reboot' > /dev/null 2>&1 || true
}
stop_vm() {
    log "stopping the VM"
    vmsh 10 'systemctl poweroff' > /dev/null 2>&1 || true
    for _ in $(seq 90); do qemu_alive || break; sleep 2; done
    if qemu_alive; then
        monitor "sendkey alt-sysrq-s" > /dev/null || true
        sleep 3
        monitor quit > /dev/null || true
        sleep 3
    fi
    [ -n "$vm_tpm" ] && [ "$vm_tpm" != - ] && stop_swtpm "$vm_tpm"
    sudo chown -R "$(id -u):$(id -g)" "$artifacts" 2> /dev/null || true
}
finish() {
    if qemu_alive; then monitor quit > /dev/null 2>&1 || sudo kill "$(cat "$work/qemu.pid")" || true; fi
    sudo pkill swtpm 2> /dev/null || true
    sudo chown -R "$(id -u):$(id -g)" "$artifacts" 2> /dev/null || true
}
trap finish EXIT

# Where the VM is: none (no shell), initrd, prompt (initrd asks for a
# password), root (switched to the installed system).
boot_state() {
    local out
    out=$(vmsh 6 'if [ -e /etc/initrd-release ]; then if ls /run/systemd/ask-password/ask.* > /dev/null 2>&1; then echo PROMPT; else echo INITRD; fi; else echo "ROOT $(cat /proc/sys/kernel/random/boot_id)"; fi' 2> /dev/null |
        grep -E '^(PROMPT|INITRD|ROOT)' | tail -n 1) || true
    case "$out" in
        "ROOT $last_boot_id") echo OLDROOT ;; # the previous boot, still shutting down
        ROOT*) echo "${out#ROOT }" > "$work/boot_id"; echo ROOT ;;
        PROMPT | INITRD) echo "$out" ;;
        *) echo NONE ;;
    esac
}
last_boot_id=none
# Waits until the VM reached STATE (root or prompt); fails on a prompt when
# waiting for root (an unattended boot must not ask).
wait_state() { # root|prompt minutes what
    local deadline=$((SECONDS + $2 * 60)) state seen_initrd=false shot=0
    # Nothing may be sent to ttyS1 before the kernel runs: GRUB reads the
    # serial ports too, and the keys would stop its countdown.
    if [ "${4:-}" != same-boot ]; then
        wait_for 'Linux version' 5 "the kernel ($3)"
    fi
    while [ $SECONDS -lt $deadline ]; do
        qemu_alive || fail "QEMU ended while waiting for: $3"
        state=$(boot_state)
        # The initrd's debug shell may not answer; the prompt also shows on
        # the serial console (Plymouth in text mode writes to every console).
        if [ "${4:-}" != same-boot ] && [ "$state" != ROOT ] && serial | grep -a -q 'Please enter passphrase'; then state=PROMPT; fi
        case "$state" in
            INITRD) seen_initrd=true ;;
            PROMPT)
                if [ "$1" = prompt ]; then
                    log "password prompt after $((SECONDS - vm_started)) s"
                    mark
                    return 0
                fi
                screenshot "unexpected-prompt-$(date +%s).png"
                vmsh 10 'cat /run/systemd/ask-password/ask.*; journalctl -b --no-pager | tail -n 80' | tee "$artifacts/unexpected-prompt.txt" || true
                fail "a password prompt appeared while waiting for: $3"
                ;;
            ROOT)
                if [ "$1" = root ]; then
                    last_boot_id=$(cat "$work/boot_id")
                    log "switched to the installed system after $((SECONDS - vm_started)) s (initrd shell seen: ${seen_initrd})"
                    return 0
                fi
                ;;
        esac
        if [ $((SECONDS - shot)) -ge 60 ]; then
            shot=$SECONDS
            screenshot "progress-$(date +%H%M%S).png"
        fi
        sleep 4
    done
    fail "timeout after $2 minutes while waiting for: $3 (last state ${state:-?})"
}
# Saves facts about the running installed system to NAME.txt.
collect() { # name
    log "collecting ${1}"
    vmsh 660 'timeout 600 systemctl is-system-running --wait; true' > /dev/null || true
    vmsh 300 '
set +e
echo "## cmdline"; cat /proc/cmdline
echo "## os"; grep -E "^(PRETTY_NAME|IMAGE_VERSION|GOLDFISH_VERSION)=" /usr/lib/os-release
echo "## secure boot"; od -An -tu1 -j4 -N1 /sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c 2>&1
echo "## lsblk"; lsblk -o NAME,FSTYPE,SIZE,MOUNTPOINTS,LABEL
echo "## findmnt"; findmnt -n -o TARGET,SOURCE,FSTYPE / /sysroot /boot /var 2>&1
echo "## crypttab"; cat /etc/crypttab 2>&1
echo "## cryptsetup units"; systemctl list-units --all --no-pager "systemd-cryptsetup@*" 2>&1
echo "## cryptsetup journal"; journalctl -b --no-pager -o short-monotonic -u "systemd-cryptsetup@*" 2>&1 | tail -n 40
echo "## password / tpm lines in journal"; journalctl -b --no-pager -o short-monotonic | grep -i -E "passphrase|password for|ask-password|tpm2|TPM" | grep -v -E "vmsh|debug-shell" | head -n 60
echo "## systemd-analyze"; systemd-analyze 2>&1
echo "## blame (top 15)"; systemd-analyze blame 2>&1 | head -n 15
echo "## critical chain"; systemd-analyze critical-chain --no-pager 2>&1 | head -n 30
echo "## pcrs"; if [ -e /dev/tpmrm0 ]; then timeout 30 tpm2_pcrread sha256:0,1,2,3,4,5,7,8,9,11,12,14 2>&1; else echo "no TPM device"; fi
echo "## has-tpm2"; systemd-analyze has-tpm2 2>&1
echo "## luks"; for d in $(lsblk -lnpo NAME,FSTYPE | awk "\$2 == \"crypto_LUKS\" {print \$1}"); do cryptsetup luksDump "$d"; systemd-cryptenroll "$d"; done
echo "## bootc status"; bootc status 2>&1 | head -n 40
echo "## bootupctl status"; bootupctl status 2>&1
echo "## bootloader-update.service"; systemctl status --no-pager bootloader-update.service 2>&1 | head -n 15; journalctl -b --no-pager -u bootloader-update.service 2>&1 | tail -n 20
echo "## failed units"; systemctl --failed --no-pager
echo "## hostname"; hostname; ls -la /var/lib/goldfish/ 2>&1
echo "## sessions"; loginctl list-sessions --no-legend
echo "## initrd: debug shell, tpm2 token, plymouth"; lsinitrd /usr/lib/modules/$(uname -r)/initramfs.img 2>/dev/null | grep -E "debug-shell|cryptsetup-token-systemd-tpm2|libtss2-esys|bin/plymouth$|goldfish-spike" | sed "s/.* //"
echo "## /boot usage"; df -h /boot /sysroot 2>&1
' > "$artifacts/${1}.txt" 2>&1 || echo "collect ${1}: vmsh returned $?"
    sleep 20
    screenshot "${1}-desktop.png"
    grep -A4 '^## systemd-analyze' "$artifacts/${1}.txt" || true
}

# --- 1. The stick -------------------------------------------------------------------

log "preparing the stick (${mode})"
stick=$work/stick.img
cp --sparse=always "$stick_src" "$stick"
offset() {
    sfdisk --json "$stick" | jq -r --arg n "$1" '.partitiontable.partitions[] | select(.name == $n) | .start * 512'
}
goldfish_at="${stick}@@$(offset GOLDFISH)"
esp_at="${stick}@@$(offset 'EFI system partition')"
test_args="console=tty0 console=ttyS0,115200 systemd.journald.forward_to_console=1 goldfish.room=test goldfish.number=01 goldfish.spike_luks=${mode}"
# The installed system: tty0 is the primary console (what a user sees,
# Plymouth included); kernel messages also on ttyS0; a root shell on ttyS1.
test_args+=" goldfish.karg=console=ttyS0,115200 goldfish.karg=console=tty0"
test_args+=" goldfish.karg=systemd.debug_shell=ttyS1 goldfish.karg=rd.systemd.debug_shell=ttyS1"
mtype -i "$esp_at" ::EFI/BOOT/grub.cfg > "$work/grub.cfg.orig"
sed -e "s/^set timeout=.*/set timeout=20/" \
    -e "s/goldfish\.source=\([a-z]*\)$/goldfish.source=\1 ${test_args//\//\\/}/" \
    -e "1i serial --unit=0 --speed=115200\nterminal_input console serial\nterminal_output console serial" \
    "$work/grub.cfg.orig" > "$work/grub.cfg"
mcopy -o -i "$esp_at" "$work/grub.cfg" ::EFI/BOOT/grub.cfg
grep -n 'goldfish.source' "$work/grub.cfg"
printf '%s\r\n' "# Test settings (fake values)" "ADMIN_PASSWORD=${admin_password}" 'WIFI_SSID="Goldfish Test"' \
    'WIFI_PASSWORD=test-wifi-password-not-real' > "$work/goldfish.env"
mcopy -i "$goldfish_at" "$work/goldfish.env" ::goldfish.env

# --- The newer image for the update test (own mode), built meanwhile -------------------

build_next() {
    local digest base
    digest=$(sed -n 's/^digest=//p' "$(dirname "$stick_src")/stick.env")
    base="${image}@${digest}"
    echo "base ${base}"
    sudo podman pull -q "$base"
    sudo podman build --build-arg BASE="$base" -f "$here/Containerfile.spike-next" -t localhost/goldfish-spike:next "$here"
    mkdir -p "$work/next"
    # Fedora's previous signed GRUB (release repository), for the simulated
    # boot loader update.
    sudo podman run --rm -v "$work/next:/out:z" quay.io/fedora/fedora:45 bash -euxc '
        dnf -y -q install cpio > /dev/null
        cd /tmp && dnf -y download --repo fedora grub2-efi-x64
        mkdir x && cd x
        rpm2cpio ../grub2-efi-x64-*.rpm | cpio -idmv "*grubx64.efi"
        cp "$(find . -name grubx64.efi | head -n 1)" /out/grubx64-old.efi
        cd ..
        ls grub2-efi-x64-*.rpm | sed "s/^grub2-efi-x64-//; s/\.x86_64\.rpm$//" > /out/grub-old-version'
    cat "$work/next/grub-old-version"
    sudo podman save --format oci-archive -o "$work/next/next.tar" localhost/goldfish-spike:next
    sudo podman rmi -a -f > /dev/null 2>&1 || true
    local size
    size=$(( $(sudo stat -c %s "$work/next/next.tar") / 1024 / 1024 + 2048 ))
    truncate -s "${size}M" "$work/next.img"
    sudo mkfs.ext4 -q -L SPIKENEXT -d "$work/next" "$work/next.img"
    sudo rm -rf "$work/next"
    echo "next image disk ready: $(ls -l "$work/next.img")"
}
if [ "$mode" = own ]; then
    log "building the newer image in the background"
    build_next > "$artifacts/next-build.log" 2>&1 &
    next_pid=$!
fi

# --- 2. Installation -------------------------------------------------------------------

truncate -s 30G "$work/disk.raw"
cp /usr/share/OVMF/OVMF_VARS_4M.ms.fd "$work/vars.fd"
tpm=-
[ "$mode" != notpm ] && tpm=$work/tpm
start_vm install "$work/disk.raw" "$tpm" "$work/vars.fd" "$stick" - user

wait_for 'Install|installieren' 3 "the boot menu"
sleep 2
monitor "sendkey ret" > /dev/null
wait_for 'goldfish-installer\[[0-9]+\]: .*STATE start' 5 "the installer"
serial | grep -a 'STATE start' | tail -n 1
wait_for 'STATE tpm:' 3 "the TPM check"
serial | grep -a -o 'STATE tpm:.*' | tail -n 1 | tee "$artifacts/installer-tpm-decision.txt"
wait_for 'STATE summary' 3 "the summary"
sleep 1
screenshot 01-summary.png
if [ "$mode" = notpm ]; then
    grep -q 'encrypt=false' "$artifacts/installer-tpm-decision.txt" || fail "the installer did not notice that there is no TPM"
    pass "no TPM: the installer decided before erasing anything to install unencrypted ($(cat "$artifacts/installer-tpm-decision.txt"))"
else
    grep -q 'encrypt=true' "$artifacts/installer-tpm-decision.txt" || fail "the installer did not find the TPM"
    pass "TPM found by the installer: $(cat "$artifacts/installer-tpm-decision.txt")"
fi
wait_for 'STATE installing' 5 "the start of the installation"
install_started=$SECONDS
wait_for 'STATE remove-stick-to-restart' 60 "the end of the installation"
log "installation took $((SECONDS - install_started)) s"
screenshot 02-installed.png
serial | grep -a -E 'goldfish-(installer|bootc|spike)\[[0-9]+\]' | sed 's/\x1b\[[0-9;]*m//g' > "$artifacts/installer.log"
monitor "device_del stick"
wait_for 'STATE restart' 2 "the restart"
mark
wait_state root 15 "the first boot (unattended)"
collect boot1
grep -q 'test-01' "$artifacts/boot1.txt" || note "hostname test-01 not seen in boot1.txt"
if [ "$mode" = notpm ]; then
    grep -q '^## lsblk' "$artifacts/boot1.txt" || fail "boot1.txt is empty"
    grep -q crypto_LUKS "$artifacts/boot1.txt" && fail "the system without TPM is encrypted"
    pass "no TPM: installed unencrypted, booted (boot1.txt)"
    vmsh 10 'ls /var/lib/goldfish/setup' && note "setup dir still present" || pass "first-boot settings applied and removed"
    stop_vm
    echo "All checks done (${mode})."
    exit 0
fi
grep -q crypto_LUKS "$artifacts/boot1.txt" || fail "root is not on LUKS"
pass "boot 1: root on LUKS2, booted without any key press (boot1.txt, boot1-desktop.png)"
vmsh 10 'test ! -e /var/lib/goldfish/setup' && pass "first-boot settings were found and applied (setup dir removed)" ||
    note "/var/lib/goldfish/setup still exists after boot 1"
luks_part=$(vmsh 10 'lsblk -lnpo NAME,FSTYPE | awk "\$2 == \"crypto_LUKS\" {print \$1; exit}"' | tr -d '\r\n ')
log "LUKS partition: ${luks_part}"
stop_vm

# --- 3. Boot 2 (unattended again), separate QEMU run, no network ----------------------

start_vm boot2 "$work/disk.raw" "$work/tpm" "$work/vars.fd" - - restricted
wait_state root 10 "boot 2 (unattended)"
collect boot2
pass "boot 2: unattended again"
log "rebooting within the VM"
reboot_vm
sleep 15
wait_state root 10 "boot 3 (reboot, unattended)"
collect boot3
pass "boot 3 (reboot): unattended again"
stop_vm
cp --sparse=always "$work/disk.raw" "$work/disk-foreign.raw"
cp "$work/vars.fd" "$work/vars-foreign.fd"

if [ "$mode" = bootc ]; then
    log "the disk with an empty TPM (headless=true from bootc)"
    start_vm foreign-tpm "$work/disk-foreign.raw" "$work/tpm-foreign" "$work/vars-foreign.fd" - - restricted
    for i in 1 2 3 4 5 6 7 8; do
        sleep 45
        state=$(boot_state)
        log "foreign TPM: state ${state} after $((SECONDS - vm_started)) s"
        screenshot "foreign-tpm-${i}.png"
        if [ "$state" = PROMPT ]; then note "bootc layout: password prompt despite headless=true"; break; fi
    done
    vmsh 30 'systemctl --failed --no-pager; systemctl list-jobs --no-pager | head -n 20; journalctl -b --no-pager | grep -i -E "crypt|tpm|emergency|timeout|Dependency" | tail -n 60' \
        > "$artifacts/foreign-tpm-bootc.txt" 2>&1 || true
    note "bootc layout with an empty TPM: final state $(boot_state) (foreign-tpm-bootc.txt, foreign-tpm-*.png)"
    stop_vm
    echo "All checks done (${mode})."
    exit 0
fi

# --- 4. Update to a newer image (initramfs, kargs, boot loader) ---------------------------

log "waiting for the newer image"
wait "$next_pid" || { cat "$artifacts/next-build.log"; fail "building the newer image failed"; }
tail -n 3 "$artifacts/next-build.log"
start_vm update "$work/disk.raw" "$work/tpm" "$work/vars.fd" - "$work/next.img" restricted
wait_state root 10 "the boot before the update"
vmsh 30 'tpm2_pcrread sha256:4,7,8,9,12 2>&1; bootupctl status 2>&1' > "$artifacts/before-update-pcrs.txt" || true
log "simulating an older installed boot loader: Fedora's previous signed GRUB on the ESP"
vmsh 120 'set -ex
mkdir -p /run/next && mount -o ro /dev/disk/by-label/SPIKENEXT /run/next
old=$(cat /run/next/grub-old-version); old=${old#1:}; old=${old%.fc45}; echo "old GRUB: $old"
mkdir -p /run/esp && mount /dev/disk/by-label/EFI-SYSTEM /run/esp
sha256sum /run/esp/EFI/fedora/grubx64.efi /run/next/grubx64-old.efi
cp /run/next/grubx64-old.efi /run/esp/EFI/fedora/grubx64.efi
umount /run/esp
cur=$(grep -o "grub2-1:2.12-[0-9]*" /boot/bootupd-state.json | head -n 1); cur=${cur#grub2-1:2.12-}
mount -o remount,rw /boot
sed -i "s/2\.12-${cur}\.fc45/2.12-${old#2.12-}.fc45/g" /boot/bootupd-state.json
mount -o remount,ro /boot
cat /boot/bootupd-state.json; bootupctl status' 2>&1 | tee "$artifacts/bootloader-downgrade.txt" || note "the boot loader downgrade failed"
reboot_vm
wait_state root 10 "the boot with the older GRUB"
collect boot-old-grub
log "bootc switch to the newer image (oci-archive from a second disk)"
vmsh 1800 'mkdir -p /run/next && (mountpoint -q /run/next || mount -o ro /dev/disk/by-label/SPIKENEXT /run/next) && bootc switch --transport oci-archive /run/next/next.tar 2>&1 | tail -n 20; bootc status 2>&1 | head -n 30' \
    | tee "$artifacts/update-switch.txt" || fail "bootc switch failed"
grep -q -i 'staged' "$artifacts/update-switch.txt" || note "bootc status does not say staged (see update-switch.txt)"
reboot_vm
sleep 15
wait_state root 15 "the first boot of the newer image (unattended)"
collect boot-updated
grep -q 'goldfish.spike=next' "$artifacts/boot-updated.txt" || fail "the newer image is not booted (no goldfish.spike=next)"
vmsh 60 'lsinitrd /usr/lib/modules/$(uname -r)/initramfs.img 2>/dev/null | grep -c goldfish-spike-next; ls -la /boot/ostree/*/ 2>&1 | head' > "$artifacts/updated-initramfs.txt" || true
pass "after the update (new initramfs, new kernel argument, boot loader metadata): booted without a prompt (boot-updated.txt)"
grep -A12 '^## bootupctl status' "$artifacts/boot-updated.txt" || true
log "a second boot of the newer image (after bootloader-update.service ran)"
reboot_vm
sleep 15
wait_state root 10 "the second boot of the newer image"
collect boot-updated2
pass "second boot after the update: no prompt"
stop_vm

# --- 5. Secure Boot off (other PCR 7), same TPM ----------------------------------------------

cp /usr/share/OVMF/OVMF_VARS_4M.fd "$work/vars-nosb.fd"
start_vm secureboot-off "$work/disk.raw" "$work/tpm" "$work/vars-nosb.fd" - - restricted
wait_state root 10 "the boot with Secure Boot off"
collect boot-sb-off
pass "Secure Boot off (no keys enrolled, PCR 7 differs): booted without a prompt (boot-sb-off.txt)"
stop_vm

# --- 6. The disk in a VM with an empty TPM ------------------------------------------------

start_vm foreign-tpm "$work/disk-foreign.raw" "$work/tpm-foreign" "$work/vars-foreign.fd" - - restricted
wait_state prompt 10 "the password prompt with a foreign TPM"
sleep 5
screenshot 10-foreign-tpm-prompt.png
vmsh 20 'cat /run/systemd/ask-password/ask.*; echo; plymouth --ping && echo "plymouth: running" || echo "plymouth: not running"; ps -eo pid,args | grep -E "plymouth|ask-password|cryptsetup" | grep -v grep; journalctl -b --no-pager | grep -i -E "tpm|crypt" | tail -n 30' \
    > "$artifacts/foreign-tpm-prompt.txt" 2>&1 || true
cat "$artifacts/foreign-tpm-prompt.txt"
pass "foreign/empty TPM: no unattended unlock, prompt appears (10-foreign-tpm-prompt.png, foreign-tpm-prompt.txt)"
type_text "$admin_password"
sleep 1
screenshot 11-foreign-tpm-typed.png
enter
wait_state root 10 "the boot after typing the admin password" same-boot
collect boot-foreign-password
pass "foreign TPM: the admin password unlocks the disk"
stop_vm

# --- 7. TPM cleared on the same VM ------------------------------------------------------

start_vm tpm-clear "$work/disk.raw" "$work/tpm" "$work/vars.fd" - - restricted
wait_state root 10 "the boot before clearing the TPM"
vmsh 30 'tpm2_clear -c l 2>&1 || tpm2_clear -c p 2>&1; echo rc=$?' | tee "$artifacts/tpm-clear.txt"
reboot_vm
sleep 10
wait_state prompt 10 "the password prompt after the TPM was cleared"
sleep 5
screenshot 20-cleared-tpm-prompt.png
vmsh 20 'cat /run/systemd/ask-password/ask.*; echo; plymouth --ping && echo "plymouth: running" || echo "plymouth: not running"; journalctl -b --no-pager | grep -i -E "tpm|crypt" | tail -n 30' \
    > "$artifacts/cleared-tpm-prompt.txt" 2>&1 || true
cat "$artifacts/cleared-tpm-prompt.txt"
log "waiting 4 minutes at the prompt (timeout behaviour)"
sleep 240
screenshot 21-cleared-tpm-after-4min.png
state=$(boot_state)
vmsh 20 'systemctl list-jobs --no-pager | head; systemctl --failed --no-pager' > "$artifacts/cleared-tpm-after-4min.txt" 2>&1 || true
serial > "$artifacts/cleared-tpm-serial-during-wait.txt"
if [ "$state" != ROOT ] && ! serial | grep -a -v clocksource | grep -a -q -i -E 'emergency|timed out|Dependency failed|Linux version'; then
    pass "after 4 more minutes the prompt is still waiting (no timeout, no emergency shell; 21-cleared-tpm-after-4min.png)"
else
    note "after 4 minutes at the prompt: state ${state}, see cleared-tpm-serial-during-wait.txt"
fi
type_text "$admin_password"
enter
wait_state root 10 "the boot after typing the admin password (cleared TPM)" same-boot
collect boot-cleared-password
pass "cleared TPM: the admin password unlocks the disk"
log "re-enrolment with one command"
# Run 50060670990: "--wipe-slot=tpm2 --tpm2-device=auto" in one call answers
# "This PCR set is already enrolled, executing no operation" and keeps the
# dead TPM slot. Wipe first, then enrol (one command line).
vmsh 120 "systemd-cryptenroll --wipe-slot=tpm2 ${luks_part} && PASSWORD=${admin_password} systemd-cryptenroll --tpm2-device=auto --tpm2-pcrs= ${luks_part} 2>&1; echo rc=\$?; systemd-cryptenroll ${luks_part}" |
    tee "$artifacts/re-enrol.txt"
grep -q 'rc=0' "$artifacts/re-enrol.txt" || fail "re-enrolment failed"
reboot_vm
sleep 15
wait_state root 10 "the boot after re-enrolment (unattended)"
collect boot-reenrolled
pass "after re-enrolment: unattended again"
stop_vm

echo "All checks done (${mode})."
