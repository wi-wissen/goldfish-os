#!/usr/bin/env bash
# VM test of the secrets encrypted with the device's TPM 2.0
# (system/usr/lib/goldfish/goldfish_secrets.py, docs/SPEC.md "Secrets on the
# disk"). Called by .github/workflows/test-vm.yml (job "secrets") and by
# .github/workflows/test-server.yml (fast, on the published image) on a
# runner with KVM.
#
#   secrets-test.sh IMAGE WORKDIR OLD_IMAGE
#
# IMAGE is the image under test, OLD_IMAGE a published image from before
# this feature. Three VMs on one virtual network (a bridge on the runner
# with DHCP and NAT, as in server-test.sh), each secret made here for this
# run: a Wi-Fi password, a school key (classroom.json), a pairing key
# (server.json).
#
#   r12-01  the school server, a VM WITHOUT a TPM: everything as before
#   r12-02  a device with a TPM 2.0 (swtpm), installed with IMAGE
#   r12-03  a device with a TPM 2.0, installed with OLD_IMAGE and updated
#
# Checks (PASS/FAIL lines; the first FAIL ends the test):
#   1. without a TPM (r12-01): the secrets are plain files of root, the
#      Wi-Fi connection is NetworkManager's own file, the server role works
#   2. with a TPM (r12-02), "reading the stick" (the files only in memory):
#      nothing plain on the disk, NetworkManager has the Wi-Fi connection
#      with its password from /run, the classroom management has the school
#      key, the device pairs with the server by the key; others cannot read
#      the files
#   3. after a restart the same (goldfish-secrets.service before
#      NetworkManager), and the device reports to the server with its token
#   4. the VM stopped: its raw disk holds none of the four secrets (Wi-Fi
#      password, school key, pairing key, token); the same search finds the
#      pairing key on the disk of the VM without a TPM
#   5. the TPM emptied (as after a cleared TPM or another main board): the
#      device starts to the desktop, the admin password works, no unit
#      failed, Wi-Fi connection, school key and pairing count as missing;
#      "reading the stick" brings all three back
#   6. an installed device (r12-03, OLD_IMAGE, plain secrets) updates to
#      IMAGE: its first boot encrypts all four, nothing plain is left as a
#      file, and everything still works. How many lines of the raw disk
#      still hold a secret is recorded (old blocks may remain), not judged.
#
# No Wi-Fi network is joined: the VMs have no Wi-Fi card. What is proven is
# that NetworkManager holds the connection with the right name and password.
#
# Test-only changes as in server-test.sh: serial console, SSH, the apps are
# not installed, a local registry without TLS for the updates of r12-03.
set -euo pipefail

image=$1
work=$2
old_image=$3
artifacts=$work/artifacts
mkdir -p "$artifacts"

admin_password=$(openssl rand -hex 16)
echo "::add-mask::${admin_password}"
pairing_key=$(openssl rand -base64 32)
echo "::add-mask::${pairing_key}"
wifi_password=$(openssl rand -hex 12)
echo "::add-mask::${wifi_password}"
wifi_ssid="Goldfish Test"
ssh-keygen -q -t ed25519 -N "" -C school -f "$work/school_key"
school_public=$(cut -d " " -f 1-2 "$work/school_key.pub")
# One line from the middle of the private key: what a search of the disk looks for.
school_line=$(sed -n 3p "$work/school_key")
echo "::add-mask::${school_line}"

bridge=gfbr1
net=192.168.78
registry_host=localhost:5000
registry_guest=$net.1:5000
repo=goldfish-os
declare -A ip=([server]=$net.11 [device]=$net.12 [old]=$net.13)
declare -A mac=([server]=52:54:00:78:00:11 [device]=52:54:00:78:00:12 [old]=52:54:00:78:00:13)
declare -A name=([server]=r12-01 [device]=r12-02 [old]=r12-03)
declare -A with_tpm=([server]=no [device]=yes [old]=yes)

log() { echo "==> $*"; }
passes=0
pass() {
    passes=$((passes + 1))
    echo "PASS: $*" | tee -a "$artifacts/RESULTS.txt"
}
note() { echo "NOTE: $*" | tee -a "$artifacts/RESULTS.txt"; }
fail() {
    echo "::error::FAIL: $*"
    echo "FAIL: $*" >> "$artifacts/RESULTS.txt"
    exit 1
}

# vm_ssh VM COMMAND..., vm_root VM SCRIPT. The script text ends up in the
# VM's journal (sudo logs it): secrets go through stdin (vm_file), never here.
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
wait_for_desktop() { # VM [ACCOUNT]
    local deadline=$((SECONDS + 300)) session account=${2:-guest}
    while [ $SECONDS -lt $deadline ]; do
        session=$(vm_ssh "$1" "loginctl list-sessions --no-legend | awk '\$3 == \"${account}\" {print \$1}' | head -n 1" || true)
        if [ -n "$session" ] &&
            [ "$(vm_ssh "$1" loginctl show-session "$session" --property=Active --value)" = yes ] &&
            vm_ssh "$1" pgrep -u "$account" -x gnome-shell > /dev/null; then
            return 0
        fi
        sleep 5
    done
    fail "${account} did not reach a graphical session on the $1 VM within 5 minutes"
}
screenshot() { # VM FILE
    # Wakes the display first: after a long check the screen is blanked.
    sudo python3 "$(dirname "$0")/vm-shot.py" "$work/monitor-$1.sock" "$artifacts/$2"
    sudo chown "$(id -u):$(id -g)" "$artifacts/$2"
    log "screenshot $2"
}

start_swtpm() { # VM
    mkdir -p "$work/tpm-$1"
    sudo pkill -f "swtpm socket.*tpm-$1/" 2> /dev/null || true
    sleep 1
    sudo rm -f "$work/tpm-$1/sock"
    sudo swtpm socket --tpm2 --tpmstate dir="$work/tpm-$1/" --ctrl type=unixio,path="$work/tpm-$1/sock" \
        --log file="$work/tpm-$1/swtpm.log",level=2 --daemon
    for _ in $(seq 20); do sudo test -S "$work/tpm-$1/sock" && return 0; sleep 0.5; done
    fail "swtpm did not start for the $1 VM"
}
start_vm() {
    local tpm=()
    [ -e "$work/vars-$1.fd" ] || cp /usr/share/OVMF/OVMF_VARS_4M.fd "$work/vars-$1.fd"
    if [ "${with_tpm[$1]}" = yes ]; then
        start_swtpm "$1"
        tpm=(-chardev "socket,id=chrtpm,path=$work/tpm-$1/sock" -tpmdev "emulator,id=tpm0,chardev=chrtpm"
            -device "tpm-crb,tpmdev=tpm0")
    fi
    sudo qemu-system-x86_64 \
        -name "goldfish-$1" -machine q35,accel=kvm -cpu host -smp 2 -m 3584 \
        -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
        -drive if=pflash,format=raw,file="$work/vars-$1.fd" \
        -drive file="$disks/disk-$1.raw",format=raw,if=virtio,cache=unsafe \
        -netdev tap,id=net0,ifname="gfsec-$1",script=no,downscript=no \
        -device virtio-net-pci,netdev=net0,mac="${mac[$1]}" \
        "${tpm[@]}" \
        -device virtio-vga,xres=1920,yres=1080 -display none \
        -serial file:"$artifacts/serial-$1.log" \
        -monitor unix:"$work/monitor-$1.sock",server,nowait \
        -pidfile "$work/qemu-$1.pid" -daemonize
}
vm_runs() { sudo test -e "$work/qemu-$1.pid" && sudo kill -0 "$(sudo cat "$work/qemu-$1.pid")" 2> /dev/null; }
stop_vm() { # a clean shutdown, so that everything is on the disk
    vm_root "$1" "sync; systemctl poweroff" > /dev/null 2>&1 || true
    for _ in $(seq 60); do vm_runs "$1" || break; sleep 2; done
    if vm_runs "$1"; then
        echo quit | sudo socat - "UNIX-CONNECT:${work}/monitor-$1.sock" > /dev/null || true
        sleep 3
    fi
    sudo rm -f "$work/qemu-$1.pid"
    log "$1 VM stopped"
}
reboot_vm() {
    vm_root "$1" "systemctl reboot" > /dev/null 2>&1 || true
    sleep 25
    wait_for_ssh "$1"
}

# vm_file VM NAME: stdin becomes /tmp/stick-in/NAME on the VM (memory, admin only).
# Not /dev/shm: logind empties it for an account that has signed out (RemoveIPC).
vm_file() {
    vm_ssh "$1" "umask 077; mkdir -p /tmp/stick-in && cat > /tmp/stick-in/$2"
}
# "reading the stick" with network.json, classroom.json and server.json; the
# files exist only in memory on the VM.
read_stick() { # VM
    vm_ssh "$1" "rm -rf /tmp/stick-in"
    printf '%s' "$network_json" | vm_file "$1" network.json
    printf '%s' "$classroom_json" | vm_file "$1" classroom.json
    printf '%s' "$server_json" | vm_file "$1" server.json
    vm_root "$1" "rm -rf /run/stick && install -d -m 0700 /run/stick &&
        install -m 0600 -t /run/stick /tmp/stick-in/*.json && rm -rf /tmp/stick-in &&
        /usr/libexec/goldfish/goldfish-apply-setup --package /run/stick 2>&1; status=\$?; rm -rf /run/stick; exit \$status"
}
status_of() { vm_root "$1" "/usr/libexec/goldfish/goldfish-secrets status"; }
# The pairing as the device's programs read it ("" if there is none); the
# previous image has no read_pairing and a plain file.
pairing_of() {
    vm_root "$1" "python3 -I -c 'import sys, json; sys.path.insert(0, \"/usr/lib/goldfish\"); import goldfish_server as gs
p = gs.read_pairing() if hasattr(gs, \"read_pairing\") else (json.load(open(gs.PAIRING)) if __import__(\"os\").path.exists(gs.PAIRING) else None)
print(json.dumps({k: p.get(k) for k in (\"name\", \"by\", \"kind\")}) if p else \"\")'"
}
token_of() {
    vm_root "$1" "python3 -I -c 'import sys; sys.path.insert(0, \"/usr/lib/goldfish\"); import goldfish_server as gs
print(gs.read_pairing()[\"token\"])'"
}
wifi_of() { # the connection NetworkManager holds: FILE and PASSWORD, two lines
    vm_root "$1" "nmcli -g NAME,FILENAME connection show | grep '^goldfish-wifi:' | cut -d: -f2-;
        nmcli -s -g 802-11-wireless-security.psk connection show goldfish-wifi"
}
# wifi_settled VM WIFI_FILE: wifi_of once NetworkManager gives the connection
# from WIFI_FILE with the test's password, at most 30 s after reading the
# stick; else what it gave last. Right after "nmcli connection reload"
# nmcli -s can give the connection without its password for a moment (fast
# run 50787281162: no password 1-3 s after the reload, the right one 4 s
# after it, the file right all along).
wifi_settled() {
    local wifi deadline=$((SECONDS + 30)) tries=0
    while :; do
        wifi=$(wifi_of "$1")
        tries=$((tries + 1))
        if [ "$(sed -n 1p <<< "$wifi")" = "$2" ] && [ "$(sed -n 2p <<< "$wifi")" = "$wifi_password" ]; then
            [ "$tries" = 1 ] || log "NetworkManager gave the Wi-Fi password at try ${tries}" >&2
            break
        fi
        [ $SECONDS -lt $deadline ] || break
        sleep 1
    done
    printf '%s\n' "$wifi"
}
school_key_of() { # the school's public key the classroom management uses
    vm_root "$1" "cut -d ' ' -f 1-2 /etc/goldfish/classroom/school.pub"
}
wait_paired() { # VM
    for _ in $(seq 45); do [ -n "$(pairing_of "$1")" ] && return 0; sleep 2; done
    return 1
}
# wifi_diagnosis VM WIFI_FILE: what NetworkManager and the file hold, without
# the password itself (only whether it matches), once and again 20 s later.
wifi_diagnosis() {
    local want file_psk nm_psk
    want=$(printf '%s\n' "$wifi_password" | sha256sum | cut -d ' ' -f 1)
    for round in now "20 s later"; do
        [ "$round" = now ] || sleep 20
        echo "== ${round}"
        vm_root "$1" "nmcli -g NAME,UUID,TYPE,FILENAME connection show; ls -laZ $(printf '%q' "$(dirname "$2")"); date -u +%T.%N"
        file_psk=$(vm_root "$1" "sed -n 's/^psk=//p' $(printf '%q' "$2") | sha256sum | cut -d ' ' -f 1")
        nm_psk=$(vm_root "$1" "nmcli -s -g 802-11-wireless-security.psk connection show goldfish-wifi 2>&1 | sha256sum | cut -d ' ' -f 1")
        echo "psk in the file is the test's password: $([ "$file_psk" = "$want" ] && echo yes || echo no)"
        echo "psk NetworkManager gives is the test's password: $([ "$nm_psk" = "$want" ] && echo yes || echo no)"
        echo "psk NetworkManager gives is empty: $([ "$nm_psk" = "$(printf '\n' | sha256sum | cut -d ' ' -f 1)" ] && echo yes || echo no)"
        vm_root "$1" "nmcli -g 802-11-wireless-security.key-mgmt,802-11-wireless-security.psk-flags connection show goldfish-wifi 2>&1
            nmcli -s -g 802-11-wireless-security.psk connection show goldfish-wifi 2>&1 > /dev/null; echo \"nmcli -s exit status \$?\""
    done
    vm_root "$1" "journalctl -b --no-pager -o short-monotonic -u NetworkManager | tail -n 30"
}
# check_working VM WIFI_FILE WHAT: Wi-Fi connection, school key and pairing are in use.
check_working() {
    local wifi
    wifi=$(wifi_settled "$1" "$2")
    [ "$(sed -n 1p <<< "$wifi")" = "$2" ] || fail "$3: NetworkManager reads the Wi-Fi connection from '$(sed -n 1p <<< "$wifi")', not $2"
    if [ "$(sed -n 2p <<< "$wifi")" != "$wifi_password" ]; then
        { echo "the check saw $(wc -l <<< "$wifi") lines; its second line is empty: $([ -z "$(sed -n 2p <<< "$wifi")" ] && echo yes || echo no)"
          wifi_diagnosis "$1" "$2"; } > "$artifacts/wifi-diagnosis-$1.txt" 2>&1 || true
        fail "$3: NetworkManager's Wi-Fi connection does not have the password (wifi-diagnosis-$1.txt)"
    fi
    [ "$(vm_root "$1" "nmcli -g 802-11-wireless.ssid connection show goldfish-wifi")" = "$wifi_ssid" ] || fail "$3: the Wi-Fi name is wrong"
    [ "$(school_key_of "$1")" = "$school_public" ] || fail "$3: the classroom management does not have the school key"
    vm_ssh "$1" "ss -ltn | grep -q ':47100 '" || fail "$3: the classroom management does not listen (port 47100)"
    wait_paired "$1" || fail "$3: the device is not paired with the server"
    jq -e '.name == "r12-01" and .by == "key"' <<< "$(pairing_of "$1")" > /dev/null || fail "$3: the pairing is not the one by the key with r12-01"
    vm_root "$1" "/usr/libexec/goldfish-server/goldfish-server-client report" > "$artifacts/report-$1.txt" 2>&1 ||
        fail "$3: the report to the server failed (report-$1.txt)"
}
# hits DISK SECRET: lines of the raw disk that hold SECRET.
hits() { sudo grep -c -a -F -e "$2" "$1" || true; }

finish() {
    for vm in server device old; do
        vm_runs "$vm" || continue
        vm_root "$vm" "journalctl --no-pager -o short-monotonic -u 'goldfish-*' -u NetworkManager" > "$artifacts/journal-$vm.log" 2>&1 || true
    done
    sudo pkill -f "swtpm socket.*$work" 2> /dev/null || true
    sudo chown -R "$(id -u):$(id -g)" "$artifacts" || true
    rm -f "$work/school_key"
}
trap finish EXIT

# --- The virtual network and the registry ---------------------------------------------------

log "bridge ${bridge} with DHCP and NAT"
sudo ip link add "$bridge" type bridge
sudo ip addr add "$net.1/24" dev "$bridge"
sudo ip link set "$bridge" up
for vm in server device old; do
    sudo ip tuntap add dev "gfsec-$vm" mode tap
    sudo ip link set "gfsec-$vm" master "$bridge"
    sudo ip link set "gfsec-$vm" up
done
if sudo modprobe br_netfilter 2> /dev/null; then
    sudo sysctl -q -w net.bridge.bridge-nf-call-iptables=0 net.bridge.bridge-nf-call-ip6tables=0
fi
sudo sysctl -q -w net.ipv4.ip_forward=1
sudo iptables -t nat -A POSTROUTING -s "$net.0/24" ! -o "$bridge" -j MASQUERADE
sudo iptables -I FORWARD -i "$bridge" -j ACCEPT
sudo iptables -I FORWARD -o "$bridge" -j ACCEPT
sudo iptables -I INPUT -i "$bridge" -p tcp --dport 5000 -j ACCEPT
dns=$(resolvectl dns 2> /dev/null | grep -oE '([0-9]+\.){3}[0-9]+' | grep -v '^127\.' | head -n 1 || true)
sudo dnsmasq --interface="$bridge" --bind-interfaces --except-interface=lo --port=0 \
    --dhcp-range="$net.100,$net.200,12h" \
    --dhcp-host="${mac[server]},${ip[server]}" --dhcp-host="${mac[device]},${ip[device]}" \
    --dhcp-host="${mac[old]},${ip[old]}" \
    --dhcp-option="option:dns-server,${dns:-8.8.8.8}" \
    --pid-file="$work/dnsmasq.pid" --log-dhcp --log-facility="$work/dnsmasq.log"

log "local registry"
sudo podman run --detach --name registry --publish 5000:5000 docker.io/library/registry:2
for _ in $(seq 30); do curl -sf "http://${registry_host}/v2/" > /dev/null && break; sleep 1; done

# --- Installation ---------------------------------------------------------------------------

sudo podman image exists "$image" || sudo podman pull "$image"
sudo podman image exists "$old_image" || sudo podman pull "$old_image"
sudo podman run --rm "$image" test -e /usr/lib/goldfish/goldfish_secrets.py || fail "${image} has no goldfish_secrets.py"
if sudo podman run --rm "$old_image" test -e /usr/lib/goldfish/goldfish_secrets.py; then
    old_has_feature=yes
    note "${old_image} already encrypts secrets: check 6 runs as an update between two such systems"
else
    old_has_feature=no
fi
for which in new old; do
    ref=$image
    [ "$which" = old ] && ref=$old_image
    echo "$which: $(sudo podman run --rm "$ref" rpm -q systemd)" | tee -a "$artifacts/systemd-versions.txt"
done
note "systemd in the image under test: $(sed -n 's/^new: //p' "$artifacts/systemd-versions.txt"); in the previous image: $(sed -n 's/^old: //p' "$artifacts/systemd-versions.txt")"

# shellcheck source=.github/test-vm/thin-disks.sh
. "$(dirname "$0")/thin-disks.sh"
disks=$work/disks
thin_disks "$disks"
install_disk() { # IMAGE TARGET_IMGREF FILE
    truncate -s 30G "$disks/$3"
    sudo podman run --rm --privileged --pid=host --security-opt label=type:unconfined_t \
        -v /dev:/dev -v /var/lib/containers:/var/lib/containers -v "$disks:/output" \
        "$1" \
        bootc install to-disk --via-loopback --generic-image --wipe --filesystem xfs \
        --target-imgref "$2" --karg console=ttyS0,115200 "/output/$3"
}
log "installing ${image} (r12-01, r12-02) and ${old_image} (r12-03)"
install_disk "$image" "$image" disk-server.raw
copy_disk "$disks/disk-server.raw" "$disks/disk-device.raw"
sudo skopeo copy --dest-tls-verify=false "containers-storage:${old_image}" "docker://${registry_host}/${repo}:latest"
sudo podman pull --tls-verify=false "${registry_host}/${repo}:latest"
# shellcheck source=signing.sh
source "$(dirname "$0")/signing.sh"
signing_new_keys "$work"
install_disk "${registry_host}/${repo}:latest" "${registry_guest}/${repo}:latest" disk-old.raw

put_file() { # path mode label content
    sudo install -d "$(dirname "$1")"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$(dirname "$1")"
    printf '%s' "$4" | sudo tee "$1" > /dev/null
    sudo chmod "$2" "$1"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$1"
}
server_json="{\"version\": 1, \"key\": \"${pairing_key}\", \"server\": \"r12-01\"}
"
network_json="{\"version\": 1, \"wifi\": {\"ssid\": \"${wifi_ssid}\", \"password\": \"${wifi_password}\"}}
"
classroom_json=$(jq -n --rawfile key "$work/school_key" '{version: 1, private_key: $key}')
for vm in server device old; do
    loop=$(sudo losetup --find --partscan --show "$disks/disk-$vm.raw")
    sudo udevadm settle
    root_part=$(sudo blkid --match-token TYPE=xfs --output device "${loop}"p* | head -n 1)
    sudo mkdir -p /mnt/goldfish
    sudo mount -o nouuid "$root_part" /mnt/goldfish
    deploy=$(echo /mnt/goldfish/ostree/deploy/default/deploy/*.0)
    setup=/mnt/goldfish/ostree/deploy/default/var/lib/goldfish/setup
    room=${name[$vm]%-*} number=${name[$vm]#*-}
    # The installer leaves the device's name and the admin password. r12-03,
    # installed before this feature, also got its secrets this way, in plain
    # form; the other two get them by "reading the stick".
    put_file "$setup/device.json" 0600 var_lib_t "{\"version\": 1, \"room\": \"${room}\", \"number\": \"${number}\"}
"
    put_file "$setup/admin.json" 0600 var_lib_t "{\"version\": 1, \"password\": \"${admin_password}\"}
"
    if [ "$vm" = old ]; then
        put_file "$setup/network.json" 0600 var_lib_t "$network_json"
        put_file "$setup/classroom.json" 0600 var_lib_t "$classroom_json"
        put_file "$setup/server.json" 0600 var_lib_t "$server_json"
        put_file "$deploy/etc/containers/registries.conf.d/90-goldfish-test.conf" 0644 etc_t "[[registry]]
location = \"${registry_guest}\"
insecure = true
"
        put_file "$deploy/etc/goldfish/update-image" 0644 etc_t "${registry_guest}/${repo}:latest
"
        signing_prepare_disk "$deploy" "${registry_guest}/${repo}"
    fi
    sudo chmod 0700 "$setup"
    sudo setfattr -n security.selinux -v system_u:object_r:var_lib_t:s0 "$(dirname "$setup")"
    sudo ln -s /usr/lib/systemd/system/sshd.service "$deploy/etc/systemd/system/multi-user.target.wants/sshd.service"
    sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy/etc/systemd/system/multi-user.target.wants/sshd.service"
    for unit in goldfish-apps.service goldfish-apps-update.service; do
        sudo ln -s /dev/null "$deploy/etc/systemd/system/$unit"
        sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy/etc/systemd/system/$unit"
    done
    # r12-01 and r12-02 follow IMAGE:latest of school.env (channel stable):
    # goldfish-update.service (its timer or the catch-up of the check after
    # boot) could stage the published image, which their restarts would boot
    # instead of the image under test. Only their download is replaced; r12-03
    # follows the test's registry, and its update is the subject of check 6.
    if [ "$vm" != old ]; then
        put_file "$deploy/etc/systemd/system/goldfish-update.service.d/90-vm-test.conf" 0644 systemd_unit_file_t "[Service]
ExecStart=
ExecStart=/usr/bin/echo 'VM test: no system image download, the VM keeps the image under test'
"
    fi
    zone_with_ssh=$(sudo sed 's|</zone>|  <service name="ssh"/>\n</zone>|' "$deploy/usr/lib/firewalld/zones/goldfish.xml")
    # sudo for admin, for the test only: on a device admin has no root rights.
    put_file "$deploy/etc/sudoers.d/goldfish-test" 0440 etc_t "admin ALL=(ALL) ALL
"
    put_file "$deploy/etc/firewalld/zones/goldfish.xml" 0644 firewalld_etc_rw_t "$zone_with_ssh"
    sudo umount /mnt/goldfish
    sudo losetup --detach "$loop"
done

# --- 1. Without a TPM: the school server ------------------------------------------------------

log "starting r12-01 (no TPM) and r12-02 (TPM)"
start_vm server
start_vm device
wait_for_ssh server
wait_for_ssh device
read_stick server > "$artifacts/1-read-stick-server.txt" 2>&1 || fail "reading the stick failed on r12-01 (1-read-stick-server.txt)"
status_of server | tee "$artifacts/1-status-server.txt"
grep -q -x 'TPM 2.0: no' "$artifacts/1-status-server.txt" || fail "r12-01 has no TPM, but the status says otherwise"
[ "$(grep -c ': plain$' "$artifacts/1-status-server.txt")" -ge 3 ] || fail "without a TPM the secrets are not plain files (1-status-server.txt)"
vm_root server "test ! -e /etc/goldfish/wifi.nmconnection.cred && ! ls /etc/goldfish/config/*.cred 2> /dev/null &&
    [ \"\$(stat -c %a /etc/goldfish/config/server.json)\" = 600 ] && [ \"\$(stat -c %a /etc/goldfish/config/classroom.json)\" = 600 ]" ||
    fail "without a TPM there is an encrypted file, or a plain one is not root's alone"
plain_file=/etc/NetworkManager/system-connections/goldfish-wifi.nmconnection
wifi=$(wifi_settled server "$plain_file")
if [ "$(sed -n 1p <<< "$wifi")" != "$plain_file" ] || [ "$(sed -n 2p <<< "$wifi")" != "$wifi_password" ]; then
    { echo "the check saw $(wc -l <<< "$wifi") lines; the first is the plain file: $([ "$(sed -n 1p <<< "$wifi")" = "$plain_file" ] && echo yes || echo no); the second is empty: $([ -z "$(sed -n 2p <<< "$wifi")" ] && echo yes || echo no)"
      wifi_diagnosis server "$plain_file"; } > "$artifacts/wifi-diagnosis-server.txt" 2>&1 || true
    fail "without a TPM the Wi-Fi connection is not NetworkManager's own file with the password (wifi-diagnosis-server.txt)"
fi
for _ in $(seq 30); do vm_ssh server "ss -ltn | grep -q ':47110 '" && break; sleep 2; done
vm_ssh server "ss -ltn | grep -q ':47110 '" || fail "r12-01 did not take the school server role"
pass "without a TPM (r12-01): the secrets are plain files of root as before, the Wi-Fi connection is NetworkManager's own file, the school server runs"

# --- 2. With a TPM: reading the stick -----------------------------------------------------------

log "r12-02: reading the stick"
status_of device | tee "$artifacts/2-status-before.txt"
grep -q -x 'TPM 2.0: yes' "$artifacts/2-status-before.txt" || fail "r12-02 does not see its TPM 2.0 (2-status-before.txt)"
read_stick device > "$artifacts/2-read-stick-device.txt" 2>&1 || fail "reading the stick failed on r12-02 (2-read-stick-device.txt)"
[ "$(grep -c 'encrypted with the TPM' "$artifacts/2-read-stick-device.txt")" -ge 3 ] ||
    fail "reading the stick did not encrypt Wi-Fi connection, classroom.json and server.json (2-read-stick-device.txt)"
check_working device /run/NetworkManager/system-connections/goldfish-wifi.nmconnection "after reading the stick"
status_of device | tee "$artifacts/2-status-after.txt"
[ "$(grep -c ': encrypted$' "$artifacts/2-status-after.txt")" = 4 ] || fail "not all four secrets are encrypted (2-status-after.txt)"
vm_root device "ls -la /etc/goldfish /etc/goldfish/config /var/lib/goldfish/server /etc/NetworkManager/system-connections" > "$artifacts/2-files.txt"
vm_root device "test ! -e /etc/goldfish/config/classroom.json && test ! -e /etc/goldfish/config/server.json &&
    test ! -e /var/lib/goldfish/server/pairing.json && test ! -e /etc/NetworkManager/system-connections/goldfish-wifi.nmconnection" ||
    fail "a secret is still on the disk as a plain file (2-files.txt)"
vm_root device "for f in /etc/goldfish/wifi.nmconnection.cred /etc/goldfish/config/classroom.json.cred /etc/goldfish/config/server.json.cred /var/lib/goldfish/server/pairing.json.cred /run/NetworkManager/system-connections/goldfish-wifi.nmconnection; do
        [ \"\$(stat -c %a:%U \$f)\" = 600:root ] || exit 1; done" || fail "an encrypted file or the connection in /run is not root's alone (2-files.txt)"
if vm_ssh device "cat /etc/goldfish/config/server.json.cred /run/NetworkManager/system-connections/goldfish-wifi.nmconnection" > /dev/null 2>&1; then
    fail "admin without sudo can read a secret file"
fi
[ -z "$(vm_ssh device "python3 -I -c 'import sys; sys.path.insert(0, \"/usr/lib/goldfish\"); import goldfish_config as c; print(c.load_applied(\"server\") or \"\")'" 2> /dev/null)" ] ||
    fail "an account that is not root reads server.json"
pass "with a TPM (r12-02), reading the stick: Wi-Fi connection, school key, pairing key and the device's token are encrypted, nothing plain is left as a file; NetworkManager has the connection with its password from /run, the classroom management has the school key, the device paired with r12-01 by the key and reports; only root reads them"

# --- 3. After a restart -----------------------------------------------------------------------

log "r12-02: restart"
reboot_vm device
wait_for_desktop device
check_working device /run/NetworkManager/system-connections/goldfish-wifi.nmconnection "after a restart"
vm_root device "systemctl show -p ActiveState,Result,ExecMainStatus goldfish-secrets.service; journalctl -b --no-pager -o cat -u goldfish-secrets.service" | tee "$artifacts/3-secrets-service.txt"
grep -q 'Wi-Fi connection given to NetworkManager' "$artifacts/3-secrets-service.txt" || fail "goldfish-secrets.service did not give NetworkManager the connection (3-secrets-service.txt)"
vm_root device "systemd-analyze critical-chain NetworkManager.service 2> /dev/null | head -n 20; systemctl show -p After NetworkManager.service" > "$artifacts/3-order.txt" || true
grep -q 'goldfish-secrets.service' "$artifacts/3-order.txt" || fail "NetworkManager does not start after goldfish-secrets.service (3-order.txt)"
token=$(token_of device)
[ ${#token} -ge 20 ] || fail "the device's token could not be read for the search of the disk"
echo "::add-mask::${token}"
pass "after a restart: goldfish-secrets.service gave NetworkManager the connection before it started; school key and pairing are in use, the device reports with its token"

# --- 4. The raw disk --------------------------------------------------------------------------

log "r12-02 stopped: searching its raw disk"
stop_vm device
vm_root server "sync"
{
    for secret in wifi_password school_line pairing_key token; do
        echo "$secret: $(hits "$disks/disk-device.raw" "${!secret}") lines on the disk of r12-02 (TPM)"
    done
    echo "pairing_key: $(hits "$disks/disk-server.raw" "$pairing_key") lines on the disk of r12-01 (no TPM)"
    echo "device name r12-02: $(hits "$disks/disk-device.raw" r12-02) lines on the disk of r12-02"
} | tee "$artifacts/4-raw-disk.txt"
for secret in wifi_password school_line pairing_key token; do
    grep -q "^$secret: 0 lines" "$artifacts/4-raw-disk.txt" || fail "the raw disk of r12-02 holds the secret ${secret} (4-raw-disk.txt)"
done
grep -q '^pairing_key: 0 lines on the disk of r12-01' "$artifacts/4-raw-disk.txt" && fail "the search does not work: the plain pairing key was not found on the disk without a TPM"
grep -q '^device name r12-02: 0 lines' "$artifacts/4-raw-disk.txt" && fail "the search does not work: the device name was not found"
pass "the raw disk of the stopped r12-02 holds none of the four secrets (Wi-Fi password, school key, pairing key, token: 0 lines each); the same search finds the pairing key on the disk without a TPM (4-raw-disk.txt)"

# --- 5. The TPM emptied -----------------------------------------------------------------------

log "r12-02 with an emptied TPM"
sudo pkill -f "swtpm socket.*tpm-device/" 2> /dev/null || true
sleep 1
sudo rm -rf "$work/tpm-device"
start_vm device
wait_for_ssh device
wait_for_desktop device
sleep 15
screenshot device 5-desktop-emptied-tpm.png
status_of device > "$artifacts/5-status.txt" 2>&1 || true
cat "$artifacts/5-status.txt"
[ "$(grep -c 'encrypted, not opened by the TPM' "$artifacts/5-status.txt")" = 4 ] || fail "with an emptied TPM the four files should not open (5-status.txt)"
vm_root device "systemctl --failed --no-legend --plain" > "$artifacts/5-failed-units.txt" || true
if grep -E 'goldfish|NetworkManager' "$artifacts/5-failed-units.txt"; then
    fail "a unit failed with the emptied TPM (5-failed-units.txt)"
fi
[ -z "$(vm_root device "nmcli -g NAME connection show | grep -x goldfish-wifi || true")" ] || fail "with an emptied TPM NetworkManager still has the Wi-Fi connection"
vm_root device "test ! -e /run/goldfish-classroom && test ! -e /etc/goldfish/classroom" || fail "with an emptied TPM the classroom management still has a key"
vm_ssh device "! ss -ltn | grep -q ':47100 '" || fail "with an emptied TPM the classroom management listens"
[ -z "$(pairing_of device)" ] || fail "with an emptied TPM the device still has a pairing"
pass "TPM emptied: the device starts to the desktop and the admin password works; no unit failed; Wi-Fi connection, school key and pairing count as missing (5-status.txt, 5-desktop-emptied-tpm.png)"
read_stick device > "$artifacts/5-read-stick-device.txt" 2>&1 || fail "reading the stick failed with the emptied TPM (5-read-stick-device.txt)"
check_working device /run/NetworkManager/system-connections/goldfish-wifi.nmconnection "after reading the stick with the new TPM"
[ "$(status_of device | grep -c ': encrypted$')" = 4 ] || fail "after reading the stick with the new TPM not all four secrets are encrypted"
pass "reading the stick brings Wi-Fi connection, school key and pairing back, encrypted with the new TPM"
stop_vm device

# --- 6. An installed device updates -------------------------------------------------------------

version_of() { vm_root "$1" "bootc status --format json" | jq -r '.status.booted.image.version'; }
update_to() { # IMAGE in the runner's storage: becomes :latest, the device stages it and restarts
    sudo skopeo copy --dest-tls-verify=false "containers-storage:$1" "docker://${registry_host}/${repo}:latest"
    signing_sign "${registry_host}/${repo}:latest" "${registry_guest}/${repo}"
    vm_ssh old systemctl start goldfish-update.service || fail "goldfish-update.service failed"
    vm_root old "bootc status --format json" | jq -e '.status.staged != null' > /dev/null || {
        vm_root old "journalctl -b --no-pager -o cat -u goldfish-update.service | tail -n 30" || true
        fail "goldfish-update did not stage the update"
    }
    reboot_vm old
}
log "starting r12-03 with ${old_image}"
start_vm old
wait_for_ssh old
# The shared account is "schule" in images before 2027; the update renames it.
wait_for_desktop old "$(vm_ssh old "id -un 1000")"
old_version=$(version_of old)
plain_wifi=/etc/NetworkManager/system-connections/goldfish-wifi.nmconnection
if [ "$old_has_feature" = no ]; then
    check_working old "$plain_wifi" "installed with the previous image"
    vm_root old "test -f /etc/goldfish/config/classroom.json && test -f /etc/goldfish/config/server.json && test -f /var/lib/goldfish/server/pairing.json" ||
        fail "the previous image does not hold its secrets as plain files"
fi
log "r12-03: update to the image under test"
update_to "$image"
new_version=$(version_of old)
wait_for_desktop old
status_of old | tee "$artifacts/6-status.txt"
vm_root old "journalctl -b --no-pager -o cat -u goldfish-secrets.service" | tee "$artifacts/6-secrets-service.txt"
if [ "$old_has_feature" = no ]; then
    # The version label may be the same (the fast test lays the branch over
    # the published image): the new system is the one with goldfish-secrets.
    vm_root old "test -x /usr/libexec/goldfish/goldfish-secrets" || fail "r12-03 does not run the image under test"
    [ "$(grep -c -E '^(/.* encrypted with the TPM|Wi-Fi connection encrypted)\.$' "$artifacts/6-secrets-service.txt")" = 4 ] ||
        fail "the first boot after the update did not encrypt the four plain secrets (6-secrets-service.txt)"
fi
[ "$(grep -c ': encrypted$' "$artifacts/6-status.txt")" = 4 ] || fail "after the update not all four secrets are encrypted (6-status.txt)"
check_working old /run/NetworkManager/system-connections/goldfish-wifi.nmconnection "after the update"
vm_root old "test ! -e /etc/goldfish/config/classroom.json && test ! -e /etc/goldfish/config/server.json &&
    test ! -e /var/lib/goldfish/server/pairing.json && test ! -e $plain_wifi" || fail "a plain secret file is left after the update"
pass "an installed device with plain secrets, updated from ${old_version} to ${new_version}: the first boot encrypted all four; no plain file is left; Wi-Fi connection, school key and pairing work"
old_token=$(token_of old)
echo "::add-mask::${old_token}"
stop_vm old
{
    for secret in wifi_password school_line pairing_key old_token; do
        echo "$secret: $(hits "$disks/disk-old.raw" "${!secret}") lines on the disk of r12-03 after the update"
    done
} | tee "$artifacts/6-raw-disk.txt"
note "raw disk of the updated r12-03 (plain before; old blocks may remain): $(tr '\n' ';' < "$artifacts/6-raw-disk.txt")"

echo "All ${passes} checks passed."
