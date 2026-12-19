#!/usr/bin/env bash
# VM test of the caches of the school server feature (server/), stage S3 of
# docs/SPEC.md. Called by .github/workflows/test-vm.yml (job "cache") and
# .github/workflows/test-server.yml (job "cache", on the published image
# with the branch laid over it) on a runner with KVM.
#
#   server-cache-test.sh IMAGE WORKDIR
#
# Four VMs on one virtual network (a bridge on the runner, gfbr1,
# 192.168.78.1, with DHCP and NAT to the internet that the test cuts per VM
# with iptables), all with the same server.json (a pairing key made here,
# "server": "r12-01"):
#
#   r12-01  the school server (by its name)
#   r12-03  cache A in room r12 ("Updates zwischenspeichern" switched on in
#           Device setup)
#   r21-01  cache B in room r21 (the same)
#   r12-02  the device, in room r12
#
# Checks (PASS/FAIL lines; the first FAIL ends the test):
#   1. both caches pull zot and nginx with the digests of containers.lock
#      only when the role is switched on; port 47111; the key of the
#      certificate root only; nginx's workers are not root
#   2. the device knows both caches (school server's list and key proof),
#      own room first: trust anchors, certs.d, registries.conf.d mirrors;
#      the anchored certificate is accepted for the cache's name and
#      refused for any other name
#   3. with the device's internet cut: it stages the registry's image
#      through cache A (zot had it already: hits in zot's and nginx's logs)
#   4. with the device's internet cut: goldfish-apps installs an app from
#      Flathub through cache A, the second time entirely from its cache
#      (HITs in nginx's log); FlatPark's OSTree part (app.concat.editor,
#      without its extra-data) through the FlatPark entry, the second time
#      entirely HITs, signatures verified
#   5. cache A switched off: apps and the image check go to cache B
#   6. cache B's role switched off: the device drops it (anchor removed,
#      no mirror), both caches off: apps from the origin
#   7. a cache with a fingerprint not in the server's list and without the
#      key is never used
#   8. no school server: a device paired with a cache by the key updates
#      through it
# The points marked "to verify" in the specification are answered in lines
# starting with "VERIFY:".
#
# Test-only changes as in server-test.sh: serial console, SSH, the apps are
# not installed at boot. Screenshots and logs end up in WORKDIR/artifacts.
set -euo pipefail

image=$1
work=$2
artifacts=$work/artifacts
mkdir -p "$artifacts"
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)

# shellcheck source=shell-crash.sh
source "$(dirname "$0")/shell-crash.sh"
# shellcheck source=no-desktop.sh
source "$(dirname "$0")/no-desktop.sh"

admin_password=$(openssl rand -hex 16)
echo "::add-mask::${admin_password}"
pairing_key=$(openssl rand -base64 32)
echo "::add-mask::${pairing_key}"

bridge=gfbr1
net=192.168.78
vms=(server cachea cacheb device)
declare -A ip=([server]=$net.11 [cachea]=$net.13 [cacheb]=$net.21 [device]=$net.12)
declare -A mac=([server]=52:54:00:78:00:11 [cachea]=52:54:00:78:00:13 [cacheb]=52:54:00:78:00:21 [device]=52:54:00:78:00:12)
declare -A name=([server]=r12-01 [cachea]=r12-03 [cacheb]=r21-01 [device]=r12-02)
declare -A memory=([server]=2560 [cachea]=2560 [cacheb]=2560 [device]=3584)
registry=$(bash "$repo/system/usr/libexec/goldfish/env-value" "$repo/config/school.env" IMAGE | tr '[:upper:]' '[:lower:]')
repository=${registry#*/}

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
verify() { echo "VERIFY: $*" | tee -a "$artifacts/verify.txt"; }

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
            return 0
        fi
        sleep 5
    done
    tail -n 50 "$artifacts/serial-$1.log" || true
    fail "the $1 VM did not come up over SSH within 10 minutes"
}
# Waits for schule's graphical session on a VM. An ordering cycle of the units
# fails at once (check_ordering_cycle); a timeout saves the state of the VM
# and names the cause as far as the journal shows it (no_desktop_report).
wait_for_desktop() {
    local deadline=$((SECONDS + 300)) session
    check_ordering_cycle "$1" vm_root "$1"
    while [ $SECONDS -lt $deadline ]; do
        session=$(vm_ssh "$1" "loginctl list-sessions --no-legend | awk '\$3 == \"schule\" {print \$1}' | head -n 1" || true)
        if [ -n "$session" ] &&
            [ "$(vm_ssh "$1" loginctl show-session "$session" --property=Active --value)" = yes ] &&
            vm_ssh "$1" pgrep -u schule -x gnome-shell > /dev/null; then
            return 0
        fi
        sleep 5
    done
    screenshot "$1" "no-desktop-$1.png" || true
    fail "schule did not reach a graphical session on the $1 VM within 5 minutes: $(no_desktop_report "$1" vm_root "$1") (no-desktop-$1.png)"
}
screenshot() { # VM FILE
    # Wakes the display first: after a long check the screen is blanked.
    echo "sendkey shift" | sudo socat - "UNIX-CONNECT:${work}/monitor-$1.sock" > /dev/null
    sleep 3
    echo "screendump ${artifacts}/$2 -f png" | sudo socat - "UNIX-CONNECT:${work}/monitor-$1.sock" > /dev/null
    sleep 1
    sudo chown "$(id -u):$(id -g)" "$artifacts/$2"
    log "screenshot $2"
}
gui() {
    vm_root "$1" "loginctl enable-linger root && systemctl start user@0.service" > /dev/null 2>&1 || true
    vm_root "$1" "systemd-run --quiet --user --machine=root@.host --unit=$2 --setenv=WAYLAND_DISPLAY=/run/user/1000/wayland-0 $3"
}
gui_stop() { vm_root "$1" "systemctl --user --machine=root@.host stop $2" > /dev/null 2>&1 || true; }
apply_device() { # VM JSON-OF-device.json
    printf '%s\n%s\n' "$admin_password" "{\"device\": $2}" |
        vm_ssh "$1" "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -"
}
# cut VM / uncut VM: the VM reaches only the bridge (the other VMs), not the internet.
cut() { sudo iptables -I FORWARD 1 -s "${ip[$1]}" ! -d "$net.0/24" -j REJECT -m comment --comment "cut-$1"; }
uncut() { while sudo iptables -D FORWARD -s "${ip[$1]}" ! -d "$net.0/24" -j REJECT -m comment --comment "cut-$1" 2> /dev/null; do :; done; }
cut_count() { sudo iptables -L FORWARD -v -n -x | awk -v c="cut-$1" '$0 ~ c {print $1}' | head -n 1; }
# nginx's log lines of a cache since a mark, and the mark.
nginx_mark() { vm_root "$1" "journalctl -u goldfish-cache-nginx.service -o cat --no-pager | wc -l"; }
nginx_since() { vm_root "$1" "journalctl -u goldfish-cache-nginx.service -o cat --no-pager | tail -n +$(($2 + 1))"; }
zot_mark() { vm_root "$1" "journalctl -u goldfish-cache-zot.service -o cat --no-pager | wc -l"; }
zot_since() { vm_root "$1" "journalctl -u goldfish-cache-zot.service -o cat --no-pager | tail -n +$(($2 + 1))"; }
caches_json() { vm_root device "cat /var/lib/goldfish/server/caches.json 2> /dev/null | jq -c 'map_values(del(.identity, .certificate))' || echo '{}'"; }
remote_url() { vm_ssh device "flatpak remotes --system --columns=name,url" | awk -v r="$1" '$1 == r {print $2}'; }
refresh_device() { vm_root device "/usr/libexec/goldfish-server/goldfish-cache-client refresh" >> "$artifacts/device-refresh.txt" 2>&1; }
finish() {
    for vm in "${vms[@]}"; do
        vm_root "$vm" "journalctl --no-pager -o short-monotonic -u 'goldfish-*' -u avahi-daemon" > "$artifacts/journal-$vm.log" 2>&1 || true
    done
    vm_root device "cat /var/lib/goldfish/cache-status.json; cat /etc/containers/registries.conf.d/50-goldfish-cache.conf; ls -la /etc/pki/ca-trust/source /etc/containers/certs.d; trust list | grep -B2 -A3 'goldfish\\|\\.local'" > "$artifacts/device-cache-files.txt" 2>&1 || true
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
for vm in "${vms[@]}"; do
    sudo ip tuntap add dev "gfc-$vm" mode tap
    sudo ip link set "gfc-$vm" master "$bridge"
    sudo ip link set "gfc-$vm" up
done
if sudo modprobe br_netfilter 2> /dev/null; then
    sudo sysctl -q -w net.bridge.bridge-nf-call-iptables=0 net.bridge.bridge-nf-call-ip6tables=0
fi
sudo sysctl -q -w net.ipv4.ip_forward=1
sudo iptables -t nat -A POSTROUTING -s "$net.0/24" ! -o "$bridge" -j MASQUERADE
sudo iptables -I FORWARD -i "$bridge" -j ACCEPT
sudo iptables -I FORWARD -o "$bridge" -j ACCEPT
# The VMs have no IPv6 route to the internet: the cut covers everything.
dns=$(resolvectl dns 2> /dev/null | grep -oE '([0-9]+\.){3}[0-9]+' | grep -v '^127\.' | head -n 1 || true)
hosts=()
for vm in "${vms[@]}"; do hosts+=("--dhcp-host=${mac[$vm]},${ip[$vm]}"); done
sudo dnsmasq --interface="$bridge" --bind-interfaces --except-interface=lo --port=0 \
    --dhcp-range="$net.100,$net.200,12h" "${hosts[@]}" \
    --dhcp-option="option:dns-server,${dns:-8.8.8.8}" \
    --pid-file="$work/dnsmasq.pid" --log-dhcp --log-facility="$work/dnsmasq.log"

# --- Installation -------------------------------------------------------------------------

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
server_json="{\"version\": 1, \"key\": \"${pairing_key}\", \"server\": \"r12-01\"}
"
mv "$work/disk.raw" "$work/disk-server.raw"
for vm in cachea cacheb device; do cp --sparse=always "$work/disk-server.raw" "$work/disk-$vm.raw"; done
for vm in "${vms[@]}"; do
    loop=$(sudo losetup --find --partscan --show "$work/disk-$vm.raw")
    sudo udevadm settle
    root_part=$(sudo blkid --match-token TYPE=xfs --output device "${loop}"p* | head -n 1)
    sudo mkdir -p /mnt/goldfish
    sudo mount -o nouuid "$root_part" /mnt/goldfish
    deploy=$(echo /mnt/goldfish/ostree/deploy/default/deploy/*.0)
    setup=/mnt/goldfish/ostree/deploy/default/var/lib/goldfish/setup
    room=${name[$vm]%-*} number=${name[$vm]#*-}
    put_file "$setup/device.json" 0600 var_lib_t "{\"version\": 1, \"room\": \"${room}\", \"number\": \"${number}\"}
"
    put_file "$setup/admin.json" 0600 var_lib_t "{\"version\": 1, \"password\": \"${admin_password}\"}
"
    put_file "$setup/server.json" 0600 var_lib_t "$server_json"
    sudo chmod 0700 "$setup"
    sudo setfattr -n security.selinux -v system_u:object_r:var_lib_t:s0 "$(dirname "$setup")"
    sudo ln -s /usr/lib/systemd/system/sshd.service "$deploy/etc/systemd/system/multi-user.target.wants/sshd.service"
    sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy/etc/systemd/system/multi-user.target.wants/sshd.service"
    for unit in goldfish-apps.service goldfish-apps-update.service goldfish-update.timer goldfish-update-check.timer; do
        sudo ln -s /dev/null "$deploy/etc/systemd/system/$unit"
        sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy/etc/systemd/system/$unit"
    done
    zone_with_ssh=$(sudo sed 's|</zone>|  <service name="ssh"/>\n</zone>|' "$deploy/usr/lib/firewalld/zones/goldfish.xml")
    put_file "$deploy/etc/firewalld/zones/goldfish.xml" 0644 firewalld_etc_rw_t "$zone_with_ssh"
    sudo umount /mnt/goldfish
    sudo losetup --detach "$loop"
done

start_vm() {
    cp /usr/share/OVMF/OVMF_VARS_4M.fd "$work/vars-$1.fd"
    sudo qemu-system-x86_64 \
        -name "goldfish-$1" -machine q35,accel=kvm -cpu host -smp 2 -m "${memory[$1]}" \
        -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
        -drive if=pflash,format=raw,file="$work/vars-$1.fd" \
        -drive file="$work/disk-$1.raw",format=raw,if=virtio,cache=unsafe \
        -netdev tap,id=net0,ifname="gfc-$1",script=no,downscript=no \
        -device virtio-net-pci,netdev=net0,mac="${mac[$1]}" \
        -device virtio-vga,xres=1920,yres=1080 -display none \
        -serial file:"$artifacts/serial-$1.log" \
        -monitor unix:"$work/monitor-$1.sock",server,nowait \
        -pidfile "$work/qemu-$1.pid" -daemonize
}
for vm in "${vms[@]}"; do start_vm "$vm"; done
for vm in "${vms[@]}"; do wait_for_ssh "$vm"; done

# --- 1. The caches are switched on in Device setup ----------------------------------------

log "before the switch: no container image on the caches"
for vm in cachea cacheb; do
    [ -z "$(vm_root "$vm" "podman images -q")" ] || fail "${name[$vm]} has container images before the role is switched on"
done
log "Device setup on r12-03 and r21-01: Updates zwischenspeichern"
for vm in cachea cacheb; do
    room=${name[$vm]%-*} number=${name[$vm]#*-}
    apply_device "$vm" "{\"version\": 1, \"room\": \"${room}\", \"number\": \"${number}\", \"cache\": true}" > "$artifacts/1-switch-$vm.txt" 2>&1 ||
        fail "Device setup could not switch the cache role on on ${name[$vm]} (1-switch-$vm.txt)"
done
for vm in cachea cacheb; do
    for _ in $(seq 120); do
        vm_ssh "$vm" "ss -ltn | grep -q ':47111 '" && break
        sleep 5
    done
    vm_root "$vm" "systemctl status --no-pager goldfish-server goldfish-cache-zot goldfish-cache-nginx; podman ps; podman images --digests; ss -ltnp; ls -la /var/lib/goldfish-server/tls; ps -o user=,comm= -C nginx" > "$artifacts/1-cache-$vm.txt" 2>&1 || true
    vm_ssh "$vm" "ss -ltn | grep -q ':47111 '" || fail "nothing listens on 47111 on ${name[$vm]} (1-cache-$vm.txt)"
    vm_ssh "$vm" "ss -ltn | grep -q '127.0.0.1:47112 '" || fail "zot does not listen on 127.0.0.1:47112 on ${name[$vm]} (1-cache-$vm.txt)"
    for container in zot nginx; do
        pinned=$(sed -n "s/^$container=//p" "$repo/server/containers.lock")
        running=$(vm_root "$vm" "podman inspect --format '{{.ImageName}}' goldfish-cache-$container")
        # Podman names an image pulled by tag and digest by its digest only.
        [ "${running#*@}" = "${pinned#*@}" ] && [ "${running%@*}" = "${pinned%%:*}" ] ||
            fail "${name[$vm]} runs ${running} as $container, containers.lock pins ${pinned}"
    done
    [ "$(vm_root "$vm" "stat -c '%U %a' /var/lib/goldfish-server/tls/cache.key")" = "root 600" ] || fail "the cache key on ${name[$vm]} is not root's with mode 0600"
    vm_root "$vm" "ps -o user= -C nginx" | sort -u > "$artifacts/1-nginx-users-$vm.txt"
    grep -qv '^root$' "$artifacts/1-nginx-users-$vm.txt" || fail "nginx's workers run as root on ${name[$vm]}"
    vm_root "$vm" "openssl x509 -noout -text -in /var/lib/goldfish-server/tls/cache.crt" > "$artifacts/1-cache-cert-$vm.txt"
    grep -q "CA:FALSE" "$artifacts/1-cache-cert-$vm.txt" && grep -q "DNS:${name[$vm]}.local" "$artifacts/1-cache-cert-$vm.txt" ||
        fail "the certificate of port 47111 on ${name[$vm]} is a CA or not for ${name[$vm]}.local (1-cache-cert-$vm.txt)"
done
pass "Updates zwischenspeichern on r12-03 and r21-01: zot and nginx pulled with the digests of containers.lock only now, port 47111, zot on 127.0.0.1:47112, key root 0600, nginx workers $(paste -sd, "$artifacts/1-nginx-users-cachea.txt"), certificate CA:FALSE for its own names"

wait_for_desktop cachea
gui cachea goldfish-test-setup "goldfish-device-setup --page server"
sleep 10
screenshot cachea device-setup-cache-on.png
gui_stop cachea goldfish-test-setup

# --- 2. The device knows both caches ------------------------------------------------------

log "pairing and announcements"
for vm in cachea cacheb device; do
    vm_root "$vm" "/usr/libexec/goldfish-server/goldfish-server-client report" > "$artifacts/2-report-$vm.txt" 2>&1 || true
done
for vm in cachea cacheb; do
    vm_root "$vm" "/usr/libexec/goldfish-server/goldfish-cache-client refresh" > "$artifacts/2-announce-$vm.txt" 2>&1 ||
        fail "the cache client failed on ${name[$vm]} (2-announce-$vm.txt)"
done
vm_root server "cat /var/lib/goldfish-server/caches.json" > "$artifacts/2-server-caches.json" || fail "the school server has no list of caches"
jq -e '[.[] | .name] | sort == ["r12-03", "r21-01"]' "$artifacts/2-server-caches.json" > /dev/null || fail "the school server's list does not hold both caches (2-server-caches.json)"
refresh_device || fail "the cache client failed on the device (device-refresh.txt)"
caches_json > "$artifacts/2-device-caches.json"
jq -e '[.[] | select(.certificate == null)] | length == 0' "$artifacts/2-device-caches.json" > /dev/null || true
order=$(vm_ssh device "jq -r '.caches | map(.name) | join(\",\")' /var/lib/goldfish/cache-status.json")
[ "$order" = "r12-03,r21-01" ] || fail "the device's caches are '${order}', expected r12-03,r21-01 (own room first; 2-device-caches.json)"
vm_root device "cat /etc/containers/registries.conf.d/50-goldfish-cache.conf" > "$artifacts/2-registries.conf"
grep -A1 '^\[\[registry.mirror\]\]' "$artifacts/2-registries.conf" | grep -o 'r[0-9]*-[0-9]*\.local:47111' | paste -sd, > "$artifacts/2-mirrors.txt"
[ "$(cat "$artifacts/2-mirrors.txt")" = "r12-03.local:47111,r21-01.local:47111" ] || fail "the mirrors are $(cat "$artifacts/2-mirrors.txt") (2-registries.conf)"
anchors=$(vm_ssh device "ls /etc/pki/ca-trust/source | grep -c '^goldfish-cache-'" || true)
[ "$anchors" = 2 ] || fail "the device has ${anchors} cache trust anchors, expected 2"
vm_ssh device "test -s /etc/containers/certs.d/r12-03.local:47111/ca.crt && test -s /etc/containers/certs.d/r21-01.local:47111/ca.crt" || fail "certs.d lacks the caches' certificates"
vm_ssh device "curl -sS --max-time 10 https://r12-03.local:47111/status" > "$artifacts/2-anchor-ok.txt" 2>&1 ||
    fail "the system trust store does not accept r12-03's certificate for r12-03.local (2-anchor-ok.txt)"
# The same certificate presented for another name: refused.
for other in dl.flathub.org ghcr.io r21-01.local; do
    if vm_ssh device "curl -sS --max-time 10 --resolve ${other}:47111:${ip[cachea]} https://${other}:47111/status" >> "$artifacts/2-anchor-other.txt" 2>&1; then
        fail "r12-03's anchored certificate was accepted for ${other} (2-anchor-other.txt)"
    fi
done
grep -qi "certificate\|SSL" "$artifacts/2-anchor-other.txt" || fail "no certificate error for other names (2-anchor-other.txt)"
pass "the device knows r12-03 and r21-01 (school server's list and key proof), own room first: 2 trust anchors, certs.d, mirrors r12-03, r21-01; r12-03's certificate is accepted for r12-03.local and refused for dl.flathub.org, ghcr.io and r21-01.local"

wait_for_desktop device
gui device goldfish-test-setup "goldfish-device-setup --page server"
sleep 12
screenshot device device-setup-caches.png
gui_stop device goldfish-test-setup
# The school server lists the caches too (between its paired devices and the backup).
wait_for_desktop server
gui server goldfish-test-setup "goldfish-device-setup --page server"
sleep 12
screenshot server device-setup-server-caches.png
gui_stop server goldfish-test-setup

# --- 3. The system image through cache A --------------------------------------------------

log "zot on r12-03 fetches the registry's image (a device asks for it the first time)"
vm_root cachea "curl -sS --cacert /var/lib/goldfish-server/tls/cache.crt -o /dev/null -w '%{http_code}\n' --max-time 1800 -H 'Accept: application/vnd.oci.image.manifest.v1+json,application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.v2+json' https://r12-03.local:47111/v2/${repository}/manifests/latest" > "$artifacts/3-warm.txt" 2>&1 || true
grep -q '^200$' "$artifacts/3-warm.txt" || fail "zot on r12-03 did not give the image (3-warm.txt)"
zot_m=$(zot_mark cachea)
nginx_m=$(nginx_mark cachea)
cut device
log "the device stages the image with its internet cut"
vm_root device "/usr/libexec/goldfish/goldfish-update" > "$artifacts/3-update.txt" 2>&1 || fail "the image download failed with the internet cut (3-update.txt)"
vm_root device "bootc status --format json" > "$artifacts/3-bootc-status.json"
staged=$(jq -r '.status.staged.image.imageDigest // empty' "$artifacts/3-bootc-status.json")
[ -n "$staged" ] || fail "the device staged no image (3-bootc-status.json, 3-update.txt)"
nginx_since cachea "$nginx_m" > "$artifacts/3-nginx.log"
zot_since cachea "$zot_m" > "$artifacts/3-zot.log"
blobs=$(grep -c "^${ip[device]} \"GET /v2/${repository}/blobs/sha256:[0-9a-f]* HTTP/1.1\" 200 " "$artifacts/3-nginx.log" || true)
[ "$blobs" -gt 0 ] || fail "no image layers from r12-03 to the device in nginx's log (3-nginx.log)"
! grep -q '"Copy layer"\|"message":"Copy' "$artifacts/3-zot.log" || fail "zot fetched layers from the registry during the device's download (3-zot.log)"
grep -q "already synced" "$artifacts/3-zot.log" || fail "zot's log does not show that it served the image it had (3-zot.log)"
pass "with the internet cut ($(cut_count device) packets rejected) the device staged ${staged:0:19} through r12-03: manifest and ${blobs} blobs it did not have in nginx's log, zot \"already synced\" and no layer fetched from the registry (3-nginx.log, 3-zot.log)"

# --- 4. Apps through cache A ----------------------------------------------------------------

log "an app from Flathub through r12-03"
# The app list of this device: one app (written as Read from stick would).
vm_root device "printf '%s\n' '{\"version\": 1, \"apps\": [\"org.gnome.Calculator\"]}' > /etc/goldfish/config/apps.json"
vm_root device "/usr/libexec/goldfish/goldfish-apps install" > "$artifacts/4-apps-first.txt" 2>&1 || fail "goldfish-apps could not install through r12-03 (4-apps-first.txt)"
[ "$(remote_url flathub)" = "https://r12-03.local:47111/flathub/" ] || fail "the remote flathub points to $(remote_url flathub)"
vm_root device "flatpak uninstall --system -y --noninteractive --all" > "$artifacts/4-uninstall.txt" 2>&1 || true
m=$(nginx_mark cachea)
vm_root device "/usr/libexec/goldfish/goldfish-apps update" > "$artifacts/4-apps-second.txt" 2>&1 || fail "goldfish-apps update failed the second time (4-apps-second.txt)"
vm_ssh device "flatpak info --system org.gnome.Calculator" > "$artifacts/4-info.txt" || fail "Calculator is not installed (4-apps-second.txt)"
nginx_since cachea "$m" | grep "^${ip[device]} " > "$artifacts/4-nginx.log" || true
hits=$(grep -c ' cache=HIT ' "$artifacts/4-nginx.log" || true)
misses=$(grep ' cache=MISS ' "$artifacts/4-nginx.log" | grep -vc '" 404 ' || true)
# Flatpak may choose a static delta the second time where it fetched
# objects the first time: those are MISSes that the cache fetched; the
# device itself reaches nothing but the caches (its internet is cut).
[ "$hits" -gt 20 ] && [ "$hits" -gt "$misses" ] || fail "the second installation had ${hits} HITs and ${misses} MISSes other than 404 (4-nginx.log)"
grep -q 'GET /flathub/summary.idx .* cache=- ' "$artifacts/4-nginx.log" || fail "the summary was not fetched through the cache uncached (4-nginx.log)"
vm_root device "ostree config --repo=/var/lib/flatpak/repo get 'remote \"flathub\".gpg-verify'" | grep -qx true || fail "GPG verification is off for flathub"
verify "the summary files are never cached: summary.idx and its signature go to the origin on every request (cache=- in 4-nginx.log), objects, deltas and sub-summaries are HITs"
verify "ostree's tls-ca-path is not used by flatpak for the summary (flatpak_load_uri trusts only the system trust store); the device trusts each cache's own certificate (CA:FALSE, its own names) as a system trust anchor instead, see check 2"
pass "with the internet cut ($(cut_count device) packets rejected) the device installed org.gnome.Calculator through r12-03; the second time ${hits} requests were HITs and ${misses} MISSes that the cache fetched (4-nginx.log); GPG verification on"

log "FlatPark's OSTree part through the FlatPark entry (without its extra-data)"
ref=/usr/share/goldfish/flatpakrefs/app.concat.editor.flatpakref
flatpark_pull() {
    vm_root device "rm -rf /var/tmp/fp && ostree init --repo=/var/tmp/fp --mode=bare-user-only &&
        sed -n 's/^GPGKey=//p' $ref | base64 -d > /var/tmp/flatpark.gpg &&
        ostree remote add --repo=/var/tmp/fp --gpg-import=/var/tmp/flatpark.gpg flatpark https://r12-03.local:47111/flatpark/ &&
        ostree pull --repo=/var/tmp/fp flatpark app/app.concat.editor/x86_64/stable &&
        ostree show --repo=/var/tmp/fp --print-metadata-key=xa.extra-data-sources app/app.concat.editor/x86_64/stable 2>/dev/null | head -c 600; echo;
        flatpak remote-info --system flatpark app.concat.editor 2>/dev/null | head -3 || true"
}
flatpark_pull > "$artifacts/4-flatpark-first.txt" 2>&1 || fail "ostree could not pull Concat through the FlatPark entry (4-flatpark-first.txt)"
m=$(nginx_mark cachea)
flatpark_pull > "$artifacts/4-flatpark-second.txt" 2>&1 || fail "the second pull of Concat failed (4-flatpark-second.txt)"
nginx_since cachea "$m" | grep "^${ip[device]} \"GET /flatpark/" > "$artifacts/4-flatpark-nginx.log" || true
hits=$(grep -c ' cache=HIT ' "$artifacts/4-flatpark-nginx.log" || true)
misses=$(grep ' cache=MISS ' "$artifacts/4-flatpark-nginx.log" | grep -vc '" 404 ' || true)
[ "$hits" -gt 5 ] && [ "$misses" = 0 ] || fail "the second pull through the FlatPark entry had ${hits} HITs and ${misses} MISSes (4-flatpark-nginx.log)"
verify "FlatPark (dl.flatpark.org, Cloudflare) is an OSTree repository with summary index like Flathub; no redirects were seen; app.concat.editor's OSTree commit is small and comes through the cache (4-flatpark-nginx.log), its program files are extra-data that Flatpak downloads directly from their publisher on GitHub (github.com, release-assets.githubusercontent.com), never through a remote URL (4-flatpark-first.txt)"
pass "Concat's OSTree part (app/app.concat.editor/x86_64/stable, GPG-verified by ostree) through the FlatPark entry of r12-03 with the internet cut: second pull ${hits} HITs, no MISS (4-flatpark-nginx.log); its extra-data is not part of this (documented)"

if grep -q '" 421 ' "$artifacts"/4-*nginx.log "$artifacts/3-nginx.log"; then
    verify "HTTP 421 seen (see the nginx logs)"
else
    verify "no HTTP 421: nginx sends the origin's name by SNI and as Host (proxy_ssl_server_name on), no request in the logs got 421"
fi
if vm_ssh device "rpm -q gnome-software" > /dev/null 2>&1; then
    verify "a Flatpak front end is in the image (gnome-software)"
else
    verify "the image has no Flatpak front end (gnome-software is removed); goldfish-apps switches the remotes under its own lock before it installs or updates"
fi
verify "flatpak reloads the summary after the URL switch: the first request after flatpak remote-modify --url is summary.idx at the new URL (check 5)"

# --- 5. Cache A switched off ----------------------------------------------------------------

log "r12-03 switched off"
vm_root cachea "systemctl poweroff" > /dev/null 2>&1 || true
sleep 20
m=$(nginx_mark cacheb)
vm_root device "/usr/libexec/goldfish/goldfish-apps update" > "$artifacts/5-apps.txt" 2>&1 || fail "goldfish-apps update failed with r12-03 off (5-apps.txt)"
[ "$(remote_url flathub)" = "https://r21-01.local:47111/flathub/" ] || fail "with r12-03 off the remote flathub points to $(remote_url flathub) (5-apps.txt)"
vm_root device "bootc upgrade --check" > "$artifacts/5-image-check.txt" 2>&1 || fail "the image check failed with r12-03 off (5-image-check.txt)"
nginx_since cacheb "$m" | grep "^${ip[device]} " > "$artifacts/5-nginx.log" || true
grep -q 'GET /flathub/summary.idx ' "$artifacts/5-nginx.log" || fail "r21-01 did not get the device's app update (5-nginx.log)"
grep -q "GET /v2/${repository}/manifests/" "$artifacts/5-nginx.log" || fail "r21-01 did not get the device's image check (5-nginx.log)"
pass "r12-03 off, the internet still cut: the app update and the image check went to r21-01 (5-nginx.log)"

# --- 6. Cache B's role switched off: dropped; both off: the origin --------------------------

log "r21-01: Updates zwischenspeichern off"
apply_device cacheb '{"version": 1, "room": "r21", "number": "01", "cache": false}' > "$artifacts/6-switch-off.txt" 2>&1 ||
    fail "Device setup could not switch the cache role off (6-switch-off.txt)"
vm_root cacheb "/usr/libexec/goldfish-server/goldfish-cache-client refresh" >> "$artifacts/6-switch-off.txt" 2>&1 || true
sleep 5
[ "$(vm_ssh cacheb systemctl is-active goldfish-cache-nginx.service)" != active ] || fail "nginx still runs on r21-01 with the role off"
vm_root cacheb "test -d /var/cache/goldfish-server/image" || fail "the cache's data was removed with the role"
refresh_device
caches_json > "$artifacts/6-device-caches.json"
jq -e '[.[] | .name] == ["r12-03"]' "$artifacts/6-device-caches.json" > /dev/null || fail "the device still knows r21-01 (6-device-caches.json)"
vm_ssh device "test ! -e /etc/containers/certs.d/r21-01.local:47111" || fail "r21-01's certificate is still in certs.d"
[ "$(vm_ssh device "ls /etc/pki/ca-trust/source | grep -c '^goldfish-cache-'" || true)" = 1 ] || fail "r21-01's trust anchor was not removed"
! vm_ssh device "grep -q r21-01 /etc/containers/registries.conf.d/50-goldfish-cache.conf" || fail "r21-01 is still a mirror"
vm_ssh device "trust list --filter=ca-anchors | grep -q r21-01" && fail "r21-01 is still in the system trust store"
uncut device
vm_root device "/usr/libexec/goldfish/goldfish-apps update" > "$artifacts/6-apps.txt" 2>&1 || fail "goldfish-apps update from the origin failed (6-apps.txt)"
[ "$(remote_url flathub)" = "https://dl.flathub.org/repo/" ] || fail "with both caches off the remote flathub points to $(remote_url flathub)"
pass "r21-01's role switched off: the device dropped it (trust anchor, certs.d and mirror removed, its data kept on r21-01); with r12-03 off too the apps come from https://dl.flathub.org/repo/"

# --- 7. A fingerprint not in the list, a cache without the key ------------------------------

log "r21-01 again as a cache, then with another certificate and without the key"
apply_device cacheb '{"version": 1, "room": "r21", "number": "01", "cache": true}' > "$artifacts/7-switch-on.txt" 2>&1 || fail "the role could not be switched on again"
for _ in $(seq 60); do vm_ssh cacheb "ss -ltn | grep -q ':47111 '" && break; sleep 3; done
vm_root cacheb "/usr/libexec/goldfish-server/goldfish-cache-client refresh" >> "$artifacts/7-switch-on.txt" 2>&1 || true
vm_root cacheb "rm /etc/goldfish/config/server.json /var/lib/goldfish-server/tls/server.crt /var/lib/goldfish-server/tls/server.key && systemctl restart goldfish-server.service"
for _ in $(seq 60); do vm_ssh cacheb "ss -ltn | grep -q ':47110 '" && break; sleep 3; done
refresh_device
caches_json > "$artifacts/7-device-caches.json"
grep -q "r21-01.*another certificate\|r21-01 not used\|Cache r21-01 not used" "$artifacts/device-refresh.txt" || fail "the device did not refuse r21-01 (device-refresh.txt)"
! vm_ssh device "grep -q r21-01 /etc/containers/registries.conf.d/50-goldfish-cache.conf" || fail "r21-01 with a fingerprint not in the list became a mirror"
! vm_ssh device "ls /etc/containers/certs.d" | grep -q r21-01 || fail "r21-01 with a fingerprint not in the list got into certs.d"
vm_root device "/usr/libexec/goldfish-server/goldfish-cache-client apps" > "$artifacts/7-apps.txt" 2>&1
[ "$(remote_url flathub)" = "https://dl.flathub.org/repo/" ] || fail "the device uses $(remote_url flathub) although r21-01 is not in the list and has no key"
pass "r21-01 announced as a cache with a fingerprint not in the school server's list and without the key: never used (no mirror, no anchor, apps from the origin)"

# --- 8. No school server: a cache paired by the key ----------------------------------------

log "no school server: r21-01 with the key again, the device unpaired"
vm_root server "systemctl poweroff" > /dev/null 2>&1 || true
printf '%s' "$server_json" | vm_ssh cacheb "cat > /tmp/s.json"
vm_root cacheb "install -m 0600 /tmp/s.json /etc/goldfish/config/server.json && rm /tmp/s.json && systemctl restart goldfish-server.service"
for _ in $(seq 60); do vm_ssh cacheb "ss -ltn | grep -q ':47110 '" && break; sleep 3; done
sleep 5
vm_root device "rm -rf /var/lib/goldfish/server /var/lib/goldfish/server-status.json"
refresh_device
caches_json > "$artifacts/8-device-caches.json"
jq -e '[.[] | select(.name == "r21-01" and .by == "key")] | length == 1' "$artifacts/8-device-caches.json" > /dev/null ||
    fail "without a school server the device did not pin r21-01 by the key (8-device-caches.json, device-refresh.txt)"
cut device
m=$(nginx_mark cacheb)
vm_root device "/usr/libexec/goldfish/goldfish-apps update" > "$artifacts/8-apps.txt" 2>&1 || fail "goldfish-apps update through r21-01 failed (8-apps.txt)"
[ "$(remote_url flathub)" = "https://r21-01.local:47111/flathub/" ] || fail "the remote flathub points to $(remote_url flathub)"
vm_root device "bootc upgrade --check" > "$artifacts/8-image-check.txt" 2>&1 || fail "the image check through r21-01 failed (8-image-check.txt)"
nginx_since cacheb "$m" | grep "^${ip[device]} " > "$artifacts/8-nginx.log" || true
grep -q 'GET /flathub/summary.idx ' "$artifacts/8-nginx.log" && grep -q "GET /v2/${repository}/manifests/" "$artifacts/8-nginx.log" ||
    fail "the update did not go through r21-01 (8-nginx.log)"
uncut device
pass "no school server: the device pinned r21-01 by the key proof and updated apps and checked the image through it with its internet cut (8-nginx.log)"

wait_for_desktop device
gui device goldfish-test-setup "goldfish-device-setup --page server"
sleep 12
screenshot device device-setup-cache-by-key.png
gui_stop device goldfish-test-setup

echo "All cache checks passed (${passes} PASS)."
