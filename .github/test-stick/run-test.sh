#!/usr/bin/env bash
# VM test of the installer stick (stages 5 and 6). Called by
# .github/workflows/build-stick.yml on a GitHub-hosted runner with KVM.
#
#   run-test.sh MODE STICK_IMG WORKDIR
#
# MODE stick:   (full stick) boot menu entry "Install from this stick", unattended: the
#               kernel arguments goldfish.room=r204 goldfish.number=07 answer
#               the questions; the configuration package is on the GOLDFISH
#               drive as Notepad saves it (BOM, CRLF): admin.json
#               (generated password), network.json (hidden Wi-Fi with
#               its password),
#               desktop.json (bookmarks, wallpaper.jpg: plain magenta, unlike
#               any default wallpaper), rooms.json (a list without r204:
#               the kernel arguments still answer the questions),
#               netdrives.json, and the examples
#               folder the stick ships with (ignored). The stick is pulled
#               (QEMU monitor) when the installer asks for it.
# MODE network: boot menu entry "Install over the network" (on the network
#               stick its only entry; on the full stick chosen with the arrow
#               key); of the configuration files only rooms.json on the
#               stick, so the test types the admin password, sees the rooms
#               of rooms.json as information, types room vr1 (another room)
#               and number 03 on
#               the VM's keyboard (without network.json there is no Wi-Fi
#               question). The VM has a second internal disk, so the
#               installer asks which disk to use; the test types 1 (the NVMe
#               disk). The stick is pulled as soon as the installer says so;
#               the image then comes from the registry (QEMU user network, by
#               "cable").
# MODE network-testing: MODE network with the stick marked for the update
#               channel "testing" (CHANNEL in its image.env), as
#               build-stick.sh marks the sticks of a pre-release: the image
#               comes from IMAGE:testing. MODE tpm marks its stick the same way.
# MODE refuse:  (network stick) its network entry changed to
#               goldfish.source=stick, as if someone forced an installation
#               from the stick: the installer must stop with its message
#               before asking anything, and leave the disk untouched.
# MODE blocked: (network stick) the image registry's host (from IMAGE in
#               config/school.env) answers with a certificate the live system
#               does not trust, as behind a school's web filter that inspects
#               encrypted connections: after the summary the installer must
#               say that the source cannot be reached, why and which hosts
#               the web filter must let through, and erase nothing.
# MODE bad-config: (network stick) a device.json with a comma too many and
#               a rooms.json with a printer address that is not ipp:// and a
#               room naming a printer that is not defined on
#               the GOLDFISH drive: the installer must stop with its message
#               (file, line, reason for both) before asking anything. The console is
#               80 columns wide here (kernel argument video=efifb:640x480,
#               test only), the smallest width the installer's texts are
#               wrapped for.
#
# The VM: UEFI with Secure Boot (OVMF with Microsoft's keys), a blank 30 GB
# NVMe disk (network mode: and a blank 25 GB virtio disk), the stick as a USB
# mass-storage device, a wired network card with a fixed MAC address and the
# serial number GF-TEST-0001.
#
# Untrusted host (modes stick and blocked): a host of the stick's
# required-hosts.json (stick: the first host of the last app source, that is
# a .flatpakref's source if the list has one; blocked: the registry) is
# pointed at the runner, where an HTTPS server answers with a self-signed
# certificate. The live system's /etc/hosts gets the line through the
# kernel argument systemd.set_credential_binary=tmpfiles.extra:... (test
# only). Stick mode: the installer must warn that this app source cannot be
# reached, with the source, the reason and the affected apps, and install.
#
# Test-only changes: the boot menu on the stick gets a serial console, a
# longer timeout and the kernel argument goldfish.karg=..., with which the
# installer gives the installed system a serial console and forwards its
# journal there; that is how the test sees the installed system. Nothing else
# in the installed system is changed. After the first boot the test stops the
# VM and checks the installed disk directly.
#
# Checks (PASS lines): Secure Boot on; the inventory line on the stick; the
# installer finished and the VM restarted from its disk without the stick;
# hostname; guest logged in graphically; admin exists, not in wheel; first-boot
# setup applied and removed its directory; the bootc image reference is
# registry IMAGE:latest, or IMAGE:testing with "updates": "testing" in
# device.json from a stick for the channel "testing"; goldfish-update did not
# have to switch. Stick mode:
# the summary lists the stick's files; the installed wallpaper is the
# stick's file (checksum) and the desktop shows it (colour in the
# screenshot); the Wi-Fi connection is hidden and has the password; the files are in
# /etc/goldfish/config without admin.json and without any password
# (netdrives.json readable by everyone).
# Network mode: the disk question appeared, the NVMe disk was installed and
# the second disk was not touched; on the network stick, its boot menu has
# only the network entry. Refuse mode: the installer stops with the network
# stick's message before any question, and the disk stays untouched.
# Bad-config mode: the same for configuration files that cannot be used.
# Console text (all modes, screen-check.py): the error screens and the
# summary are read back from the screenshots, cell by cell with the live
# system's console font taken from the stick, and must show correct umlauts,
# an unbroken line under the title, long texts wrapped at word boundaries
# (nothing in the rightmost column) and no raw "STATE failed" log line.
# Screenshots (with the text read from them, *.png.txt) and the serial log
# end up in WORKDIR/artifacts.
set -euo pipefail

mode=$1
stick_src=$2
work=$3
artifacts=$work/artifacts
mkdir -p "$artifacts"
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)

# shellcheck disable=SC1091 # .github/test-vm/shell-crash.sh
source "$repo/.github/test-vm/shell-crash.sh"

school_value() { bash "$repo/system/usr/libexec/goldfish/env-value" "$repo/config/school.env" "$1"; }
image=$(school_value IMAGE)
image=${image,,}
timezone=$(school_value TIMEZONE)
case "$(school_value LANGUAGES)" in en*) sep=, ;; *) sep=';' ;; esac
# The installer speaks German if the first entry of LANGUAGES is German.
case "$(school_value LANGUAGES)" in de*) german=true ;; *) german=false ;; esac

mac=52:54:00:12:34:56
serial_number=GF-TEST-0001
# Generated for this run only; letters a-f and digits, which are on the same
# keys with a German and a US keyboard layout.
admin_password=$(openssl rand -hex 12)
main_password=$(openssl rand -hex 12)
echo "::add-mask::${admin_password}"
echo "::add-mask::${main_password}"

log() { echo "==> $*"; }
pass() { echo "PASS: $*"; }
fail() {
    echo "::error::FAIL: $*"
    exit 1
}

# The update channel the stick was built for, and the tag it stands for.
stick_channel=$(sed -n 's/^channel=//p' "$(dirname "$stick_src")/stick.env")
[ -n "$stick_channel" ] || fail "stick.env does not name the stick's channel"
mark_testing=false
# MODE tpm is MODE stick in a VM with a TPM 2.0 (swtpm).
tpm=false
if [ "$mode" = tpm ]; then
    tpm=true
    mode=stick
    mark_testing=true
elif [ "$mode" = network-testing ]; then
    mode=network
    mark_testing=true
fi
case "$mode" in
    stick) expected_name=r204-07 room=r204 number=07 ;;
    network) expected_name=vr1-03 room=vr1 number=03 ;;
    blocked) expected_name=test-02 room=test number=02 ;;
    refuse | bad-config) ;;
    *) fail "unknown mode ${mode}" ;;
esac

# --- Helpers ---------------------------------------------------------------

monitor() { echo "$1" | socat - "UNIX-CONNECT:${work}/monitor.sock"; }
screenshot() {
    monitor "screendump ${artifacts}/$1 -f png" > /dev/null
    sleep 1
    # QEMU runs as root.
    sudo chown "$(id -u)" "${artifacts}/$1"
    log "screenshot $1"
}
# Types text on the VM's keyboard (letters and digits only).
type_text() {
    local i char
    for ((i = 0; i < ${#1}; i++)); do
        char=${1:i:1}
        monitor "sendkey ${char}" > /dev/null
        sleep 0.15
    done
}
enter() {
    monitor "sendkey ret" > /dev/null
    sleep 0.5
}
type_line() {
    type_text "$1"
    enter
}
# Reads the console text from a screenshot and checks it (screen-check.py);
# the arguments after the file name are its checks.
check_screen() { # file checks...
    local file=$1
    shift
    python3 "$here/screen-check.py" "$console_font" "$artifacts/$file" "$@" ||
        fail "the console text on ${file} is not right (see ${file}.txt)"
    pass "the console text on ${file} is right: umlauts, line under the title, wrapped at word boundaries"
}
# The serial log from the last mark on (mark: remember its current size).
since=0
mark() { since=$(stat -c %s "$artifacts/serial.log"); }
serial() { tail -c "+$((since + 1))" "$artifacts/serial.log" | tr -d '\r'; }
# Waits until the serial log contains PATTERN (extended regex).
wait_for() { # pattern minutes what
    local deadline=$((SECONDS + $2 * 60))
    while [ $SECONDS -lt $deadline ]; do
        serial | grep -a -E "$1" > /dev/null && return 0
        if serial | grep -a -E 'goldfish-installer\[[0-9]+\]: .*STATE failed' > /dev/null; then
            screenshot failed.png
            serial | grep -a -E 'goldfish-(installer|bootc)' | tail -n 40
            fail "the installer stopped with an error (while waiting for: $3)"
        fi
        if [ ! -e "/proc/$(cat "$work/qemu.pid")" ]; then
            fail "QEMU ended while waiting for: $3"
        fi
        sleep 3
    done
    serial | tail -n 60
    fail "timeout after $2 minutes while waiting for: $3"
}

# --- 1. The stick for this test ------------------------------------------------

log "preparing the stick (${mode})"
stick=$work/stick.img
cp --sparse=always "$stick_src" "$stick"
offset() { # partition name -> byte offset
    sfdisk --json "$stick" | jq -r --arg n "$1" '.partitiontable.partitions[] | select(.name == $n) | .start * 512'
}
goldfish_at="${stick}@@$(offset GOLDFISH)"
esp_at="${stick}@@$(offset 'EFI system partition')"

system_at="${stick}?offset=$(offset 'Goldfish installer')"
debugfs -R "cat /image.env" "$system_at" > "$work/image.env"
grep -q -x "CHANNEL=${stick_channel}" "$work/image.env" ||
    fail "image.env on the stick does not name the channel ${stick_channel} of stick.env"
if $mark_testing; then
    log "marking the stick for the channel testing"
    stick_channel=testing
    sed -i 's/^CHANNEL=.*/CHANNEL=testing/' "$work/image.env"
    printf 'rm image.env\nwrite %s image.env\n' "$work/image.env" | debugfs -w -f - "$system_at"
    debugfs -R "cat /image.env" "$system_at" | grep -q -x 'CHANNEL=testing' || fail "the stick could not be marked for the channel testing"
fi
image_tag=latest
[ "$stick_channel" = testing ] && image_tag=testing

# The console font of the live system (FONT= in its /etc/vconsole.conf),
# from the squashfs on the stick's installer partition, for screen-check.py.
debugfs -R "dump -p /LiveOS/squashfs.img ${work}/live.squashfs" "$system_at"
unsquashfs -no-progress -d "$work/live" "$work/live.squashfs" etc/vconsole.conf usr/lib/kbd/consolefonts \
    usr/share/goldfish > /dev/null
rm "$work/live.squashfs"
# The sources the installer checks (from the image; older images have none).
hosts_json=$work/live/usr/share/goldfish/required-hosts.json
cat "$work/live/etc/vconsole.conf"
font_name=$(sed -n 's/^FONT=//p' "$work/live/etc/vconsole.conf")
console_font=""
for candidate in "$work/live/usr/lib/kbd/consolefonts/${font_name}".psf*; do
    [ -e "$candidate" ] || [ -L "$candidate" ] || continue
    console_font=$candidate
    break
done
if [ -L "$console_font" ]; then
    console_font=$(dirname "$console_font")/$(basename "$(readlink "$console_font")")
fi
[ -f "$console_font" ] || fail "the console font ${font_name} was not found on the stick"
log "console font: ${console_font}"

# Boot menu: serial console (so the test sees the menu), and test arguments.
test_args="console=tty0 console=ttyS0,115200 systemd.journald.forward_to_console=1"
test_args+=" goldfish.karg=console=tty0 goldfish.karg=console=ttyS0,115200 goldfish.karg=systemd.journald.forward_to_console=1"
if [ "$mode" = stick ]; then
    test_args+=" goldfish.room=r204 goldfish.number=07"
fi
if [ "$mode" = bad-config ]; then
    # A screen of 640x480 pixels: 80 columns of the 8x16 console font.
    test_args+=" video=efifb:640x480"
fi
if [ "$mode" = blocked ]; then
    # Only the number: the room is typed ("test", a room of rooms.json).
    test_args+=" goldfish.number=02"
fi
# The untrusted host (see the top of this file).
untrusted_host='' untrusted_source=''
if [ "$mode" = stick ] || [ "$mode" = blocked ]; then
    if [ -f "$hosts_json" ]; then
        role=apps
        [ "$mode" = blocked ] && role=image
        read -r untrusted_source untrusted_host < <(jq -r --arg role "$role" \
            '[.sources[] | select(.role == $role)] | last | "\(.name) \(.hosts[0].host)"' "$hosts_json")
        if [ "$mode" = blocked ]; then
            [ "$untrusted_host" = "${image%%/*}" ] || fail "the registry in required-hosts.json (${untrusted_host}) is not the host of IMAGE (${image})"
        fi
        log "untrusted host: ${untrusted_host} (source ${untrusted_source})"
        jq -r --arg source "$untrusted_source" '.sources[] | select(.name == $source) | .apps[]' "$hosts_json" \
            > "$work/untrusted-apps.txt"
        openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=${untrusted_host}" \
            -addext "subjectAltName=DNS:${untrusted_host}" \
            -keyout "$work/untrusted-key.pem" -out "$work/untrusted-cert.pem" 2> /dev/null
        # Port 443 on the runner is 10.0.2.2:443 in the VM (QEMU user network).
        # shellcheck disable=SC2024 # the log belongs to the runner's user
        sudo python3 - "$work/untrusted-cert.pem" "$work/untrusted-key.pem" \
            > "$artifacts/untrusted-https-server.log" 2>&1 <<'PY' &
import http.server, ssl, sys
server = http.server.ThreadingHTTPServer(("127.0.0.1", 443), http.server.SimpleHTTPRequestHandler)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(sys.argv[1], sys.argv[2])
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
PY
        sleep 2
        curl -s -o /dev/null --cacert "$work/untrusted-cert.pem" --resolve "${untrusted_host}:443:127.0.0.1" \
            "https://${untrusted_host}/" || fail "the HTTPS server with the untrusted certificate does not answer"
        test_args+=" systemd.set_credential_binary=tmpfiles.extra:$(printf 'w+ /etc/hosts - - - - 10.0.2.2 %s\n' "$untrusted_host" | base64 -w 0)"
    elif [ "$mode" = blocked ]; then
        fail "the stick's live system has no required-hosts.json: the image is too old for this test"
    else
        echo "::warning::the stick's live system has no required-hosts.json (older image): no host check"
    fi
fi
menu_args=()
if [ "$mode" = refuse ]; then
    menu_args=(-e "s/goldfish\.source=network$/goldfish.source=stick/")
fi
mtype -i "$esp_at" ::EFI/BOOT/grub.cfg > "$work/grub.cfg.orig"
# The network stick (no oci/ on it) offers only the network entry.
has_stick_entry=false
grep -q -- '--id stick' "$work/grub.cfg.orig" && has_stick_entry=true
if { [ "$mode" = refuse ] || [ "$mode" = bad-config ] || [ "$mode" = blocked ]; } && $has_stick_entry; then
    fail "mode ${mode} needs the network stick (goldfish-netinstaller-*.img)"
fi
if [ "$mode" != stick ] && ! $has_stick_entry; then
    grep -c '^menuentry ' "$work/grub.cfg.orig" | grep -q -x 1 || fail "the network stick's boot menu has more than one entry"
    grep -q 'goldfish\.source=network' "$work/grub.cfg.orig" || fail "the network stick's boot menu has no network entry"
    pass "the network stick's boot menu has only the entry \"Install over the network\""
fi
sed "${menu_args[@]}" -e "s/^set timeout=.*/set timeout=20/" \
    -e "s/goldfish\.source=\([a-z]*\)$/goldfish.source=\1 ${test_args//\//\\/}/" \
    -e "1i serial --unit=0 --speed=115200\nterminal_input console serial\nterminal_output console serial" \
    "$work/grub.cfg.orig" > "$work/grub.cfg"
mcopy -o -i "$esp_at" "$work/grub.cfg" ::EFI/BOOT/grub.cfg
cat "$work/grub.cfg"

# A file of the configuration package as Windows Notepad saves it: byte
# order mark and CRLF line ends.
put_config() { # name json
    printf '\xef\xbb\xbf%s' "${2//$'\n'/$'\r\n'}" > "$work/$1"
    mcopy -o -i "$goldfish_at" "$work/$1" "::$1"
}
# As Notepad's "Unicode": UTF-16 little endian with byte order mark, CRLF.
put_config_utf16() { # name json
    printf '%s' "${2//$'\n'/$'\r\n'}" | python3 -c 'import sys; sys.stdout.buffer.write(sys.stdin.read().encode("utf-16"))' > "$work/$1"
    mcopy -o -i "$goldfish_at" "$work/$1" "::$1"
}
if [ "$mode" = stick ]; then
    mdir -i "$goldfish_at" ::examples > /dev/null || fail "the stick has no folder examples"
    mcopy -i "$goldfish_at" ::examples/config-editor.html "$work/config-editor.html" ||
        fail "the stick has no examples/config-editor.html"
    cmp -s "$work/config-editor.html" "$repo/installer/stick/config-editor.html" ||
        fail "examples/config-editor.html on the stick differs from installer/stick/config-editor.html"
    put_config admin.json "{
  \"version\": 1,
  \"password\": \"${admin_password}\",
  \"root_password\": \"${main_password}\"
}"
    put_config network.json '{
  "version": 1,
  "wifi": { "ssid": "Goldfish Test", "password": "test-wifi-password", "hidden": true }
}'
    # desktop.json in UTF-16 (Notepad's "Unicode"): its bookmarks and
    # wallpaper are checked on the installed system.
    put_config_utf16 desktop.json '{
  "version": 1,
  "bookmarks": [
    { "title": "LernSax", "url": "https://www.lernsax.de" },
    { "title": "Example", "url": "https://example.org" }
  ],
  "wallpaper": "wallpaper.jpg"
}'
    # r204 (from the kernel arguments) is not in the list: no question.
    put_config rooms.json '{
  "version": 1,
  "rooms": [ { "name": "r101" }, { "name": "r102" } ]
}'
    put_config netdrives.json '{
  "version": 1,
  "services": [
    {
      "name": "Schulserver",
      "domain": "LOPSGY",
      "drives": [
        { "name": "Eigene Dateien", "url": "smb://server/{user}$" },
        { "name": "Tausch", "url": "smb://server/tausch" }
      ]
    }
  ]
}'
    # A wallpaper that cannot be mistaken for the image's default: plain
    # magenta. Its checksum is compared with the installed copy, and the
    # desktop screenshot must show its colour.
    python3 -c 'from PIL import Image; Image.new("RGB", (1920, 1080), (255, 0, 255)).save("'"$work"'/wallpaper.jpg", quality=95)'
    wallpaper_sum=$(sha256sum "$work/wallpaper.jpg" | cut -d " " -f 1)
    cmp -s "$work/wallpaper.jpg" "$repo/config/wallpaper.jpg" && fail "the test wallpaper equals the default"
    mcopy -i "$goldfish_at" "$work/wallpaper.jpg" ::wallpaper.jpg
fi
if [ "$mode" = blocked ]; then
    put_config admin.json "{\"version\": 1, \"password\": \"${admin_password}\", \"root_password\": \"${main_password}\"}"
fi
if [ "$mode" = blocked ] || [ "$mode" = network ]; then
    # The rooms; "test" (blocked, typed) is one of them, vr1
    # (network) is another room. A room may carry keys this image does not know.
    put_config rooms.json '{
  "version": 1,
  "rooms": [
    { "name": "lab", "printers": ["Lab-Printer"] },
    { "name": "test", "teacher_pc": "test-01" },
    { "name": "r204" }
  ],
  "printers": [ { "name": "Lab-Printer", "uri": "ipp://10.0.2.2:8631/ipp/print" } ]
}'
fi
if [ "$mode" = bad-config ]; then
    # A comma too many after the last value (line 4), a printer address
    # with http:// (line 6) and a room naming a printer that is not defined
    # (line 10): all must be named.
    put_config device.json '{
  "version": 1,
  "room": "r204",
  "number": "07",
}'
    put_config rooms.json '{
  "version": 1,
  "printers": [
    {
      "name": "Room-204",
      "uri": "http://192.168.10.25/"
    }
  ],
  "rooms": [
    { "name": "r204", "printers": ["Room-205"] }
  ]
}'
fi
mdir -i "$goldfish_at" ::

# --- 2. Installation -------------------------------------------------------------

log "starting the VM (UEFI with Secure Boot)"
truncate -s 30G "$work/disk.raw"
second_disk=()
if [ "$mode" = network ]; then
    # A second internal disk: the installer must ask which one to erase.
    truncate -s 25G "$work/disk2.raw"
    second_disk=(-drive "file=$work/disk2.raw,format=raw,if=none,id=disk2,cache=unsafe")
    second_disk+=(-device "virtio-blk-pci,drive=disk2,serial=GOLDFISHDATA")
fi
tpm_device=()
if $tpm; then
    mkdir -p "$work/tpm"
    sudo swtpm socket --tpm2 --tpmstate dir="$work/tpm" --ctrl type=unixio,path="$work/tpm/sock" \
        --log file="$work/tpm/swtpm.log",level=2 --daemon
    for _ in $(seq 20); do sudo test -S "$work/tpm/sock" && break; sleep 0.5; done
    sudo test -S "$work/tpm/sock" || fail "swtpm did not start"
    tpm_device=(-chardev "socket,id=chrtpm,path=$work/tpm/sock" -tpmdev "emulator,id=tpm0,chardev=chrtpm"
        -device "tpm-crb,tpmdev=tpm0")
fi
cp /usr/share/OVMF/OVMF_VARS_4M.ms.fd "$work/vars.fd"
sudo qemu-system-x86_64 \
    -name "goldfish-stick-${mode}" -machine q35,smm=on,accel=kvm -cpu host -smp 4 -m 6144 \
    -global driver=cfi.pflash01,property=secure,value=on \
    -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd \
    -drive if=pflash,format=raw,file="$work/vars.fd" \
    -drive file="$work/disk.raw",format=raw,if=none,id=disk,cache=unsafe \
    -device nvme,drive=disk,serial=GOLDFISHNVME \
    "${second_disk[@]}" \
    "${tpm_device[@]}" \
    -device qemu-xhci,id=xhci \
    -drive file="$stick",format=raw,if=none,id=stickdrive,cache=unsafe \
    -device usb-storage,bus=xhci.0,drive=stickdrive,id=stick,removable=on \
    -netdev user,id=net0 -device virtio-net-pci,netdev=net0,mac="$mac" \
    -smbios type=1,serial="$serial_number" \
    -device virtio-vga,xres=1920,yres=1080 -display none \
    -serial file:"$artifacts/serial.log" \
    -monitor unix:"$work/monitor.sock",server,nowait \
    -pidfile "$work/qemu.pid" -daemonize
sudo chown "$(id -u)" "$work/monitor.sock" "$artifacts/serial.log" "$work/qemu.pid"

finish() {
    sudo chown -R "$(id -u):$(id -g)" "$artifacts" 2> /dev/null || true
    if [ -e "$work/qemu.pid" ] && sudo kill -0 "$(cat "$work/qemu.pid")" 2> /dev/null; then
        monitor quit > /dev/null 2>&1 || sudo kill "$(cat "$work/qemu.pid")" || true
    fi
}
trap finish EXIT

wait_for 'Install|installieren' 3 "the boot menu"
sleep 2
screenshot 01-boot-menu.png
if [ "$mode" = network ] && $has_stick_entry; then
    monitor "sendkey down" > /dev/null
    sleep 1
fi
monitor "sendkey ret" > /dev/null

# Up to the end of the line: the serial log may have only its first half yet.
wait_for 'goldfish-installer\[[0-9]+\]: .*STATE start.*Secure Boot (on|off|unknown)' 5 "the installer"
serial | grep -a 'STATE start' | tail -n 1
serial | grep -a 'STATE start' | grep -q 'Secure Boot on' || fail "Secure Boot is not on in the installer"
pass "the stick boots with Secure Boot on (Fedora's signed shim, GRUB and kernel)"

if [ "$mode" = refuse ]; then
    wait_for 'STATE no-image-on-stick' 2 "the refusal to install from the network stick"
    sleep 5
    screenshot 02-refused.png
    serial | grep -a -E 'goldfish-installer\[[0-9]+\]' | sed 's/\x1b\[[0-9;]*m//g' > "$artifacts/installer.log"
    grep -a 'console:' "$artifacts/installer.log" || true
    if $german; then
        check_screen 02-refused.png --rule --margin --forbid 'STATE failed' --forbid '[a-zß]Ä' \
            --expect "Die Installation wurde abgebrochen:" \
            --expect "Er enthält kein Image zum Installieren." --expect "wählen" \
            --expect "den vollständigen Installationsstick (goldfish-installer) verwenden. Es wurde nichts verändert." \
            --expect "Letzte Einträge im Protokoll:" --expect "Oder das Gerät ausschalten."
    else
        check_screen 02-refused.png --rule --margin --forbid 'STATE failed' \
            --expect "The installation stopped:" \
            --expect "or use the full installer stick (goldfish-installer). Nothing was changed." \
            --expect "Last entries of the log:" --expect "or switch the device off."
    fi
    # The message in the installer's language (first entry of LANGUAGES).
    grep -a -q -E 'STATE failed: (This is the network stick|Dies ist der Netzwerk-Stick)' "$artifacts/installer.log" ||
        fail "the installer did not stop with the network stick's message"
    grep -a -E 'STATE (questions|summary|installing)' "$artifacts/installer.log" &&
        fail "the installer went on after the refusal"
    [ "$(stat -c %b "$work/disk.raw")" = 0 ] || fail "the disk was written to"
    pass "forced to install from the network stick, the installer stopped with its message before any question; the disk is untouched"
    echo "All checks passed (${mode})."
    exit 0
fi

if [ "$mode" = bad-config ]; then
    wait_for 'STATE failed: .*(configuration files|Konfigurationsdateien)' 2 "the refusal of the configuration files"
    sleep 5
    screenshot 02-bad-config.png
    serial | grep -a -E 'goldfish-installer\[[0-9]+\]' | sed 's/\x1b\[[0-9;]*m//g' > "$artifacts/installer.log"
    grep -a 'config-invalid' "$artifacts/installer.log" || true
    # Python 3.13 and later name the line of the comma (4), older ones the
    # line after it (5).
    grep -a -q -E 'STATE config-invalid: .*device\.json, (line|Zeile) [45]: ' "$artifacts/installer.log" ||
        fail "the installer did not name the comma too many in device.json"
    grep -a -q -E 'STATE config-invalid: .*rooms\.json, (line|Zeile) 6: .*http://192\.168\.10\.25/' "$artifacts/installer.log" ||
        fail "the installer did not name the printer address in rooms.json"
    grep -a -q -E 'STATE config-invalid: .*rooms\.json, (line|Zeile) 10: .*Room-205' "$artifacts/installer.log" ||
        fail "the installer did not name the undefined printer Room-205 in rooms.json"
    grep -a -E 'STATE (questions|summary|installing)' "$artifacts/installer.log" &&
        fail "the installer went on with configuration files that cannot be used"
    if $german; then
        check_screen 02-bad-config.png --columns 80 --rule --margin --forbid 'STATE failed' --forbid '[a-zß]Ä' \
            --expect "Die Konfigurationsdateien auf dem Stick lassen sich so nicht verwenden:" \
            --expect "device.json, Zeile" --expect "ein Komma zu viel" \
            --expect "rooms.json, Zeile 6:" --expect "rooms.json, Zeile 10:" --expect "Es wurde nichts verändert." \
            --expect "Letzte Einträge im Protokoll:" --expect "Oder das Gerät ausschalten."
    else
        check_screen 02-bad-config.png --columns 80 --rule --margin --forbid 'STATE failed' \
            --expect "The configuration files on the stick cannot be used:" \
            --expect "device.json, line" --expect "a comma too many" \
            --expect "rooms.json, line 6:" --expect "rooms.json, line 10:" --expect "Nothing was changed." \
            --expect "Last entries of the log:" --expect "or switch the device off."
    fi
    [ "$(stat -c %b "$work/disk.raw")" = 0 ] || fail "the disk was written to"
    pass "with broken configuration files, the installer stopped before any question with file, line and reason for each; the disk is untouched"
    echo "All checks passed (${mode})."
    exit 0
fi

if [ "$mode" = network ]; then
    # No configuration files: the main password and the admin password, each twice.
    sleep 8
    screenshot 02-settings-questions.png
    type_line "$main_password"
    type_line "$main_password"
    type_line "$admin_password"
    type_line "$admin_password"
    wait_for 'STATE questions' 2 "the questions"
    sleep 2
    screenshot 03a-room-list.png
    if $german; then
        check_screen 03a-room-list.png --rule --margin \
            --expect "Vorkonfigurierte Räume (rooms.json): lab, test, r204" \
            --expect "Ein anderer Raum geht auch: Er bekommt die Standarddrucker." \
            --expect "Raum (Buchstaben und Ziffern"
    else
        check_screen 03a-room-list.png --rule --margin \
            --expect "Preconfigured rooms (rooms.json): lab, test, r204" \
            --expect "Another room is fine too: it gets the default printers." \
            --expect "Room (letters and digits"
    fi
    type_line vr1
    wait_for 'room: vr1 \(another room\)' 1 "the typed room, not in rooms.json"
    sleep 1
    type_text 03
    sleep 1
    screenshot 03-questions.png
    enter
    # Two internal disks: the installer asks which one; no default.
    wait_for 'STATE disk-question' 2 "the question for the disk"
    sleep 2
    enter # an empty answer must not choose a disk
    sleep 1
    type_text 1
    sleep 1
    screenshot 03b-disk-question.png
    enter
fi

if [ "$mode" = blocked ]; then
    # A room of rooms.json, typed: the device is test-02.
    wait_for 'STATE questions' 3 "the room question"
    sleep 2
    type_text test
    sleep 1
    screenshot 03-room-choice.png
    enter
    wait_for 'room: test \(in rooms.json\)' 1 "the typed room, found in rooms.json"
    sleep 1
    type_text 02
    sleep 1
    enter
fi

wait_for 'STATE summary' 3 "the summary"
sleep 1
screenshot 04-summary.png
if $german; then
    check_screen 04-summary.png --rule --margin --forbid '[a-zß]Ä' \
        --expect "Gerätename: ${expected_name}" --expect "ALLES AUF DIESER PLATTE WIRD GELÖSCHT."
else
    check_screen 04-summary.png --rule --margin \
        --expect "Device name: ${expected_name}" --expect "EVERYTHING ON THIS DISK WILL BE ERASED."
fi
if [ "$mode" = stick ]; then
    check_screen 04-summary.png --rule --margin \
        --expect "network.json, admin.json, desktop.json, rooms.json, netdrives.json, wallpaper.jpg"
fi

if [ "$mode" = blocked ]; then
    wait_for 'STATE image-source-unreachable' 5 "the message that the registry cannot be reached"
    sleep 3
    screenshot 05-image-source-unreachable.png
    serial | grep -a -E 'goldfish-installer\[[0-9]+\]' | sed 's/\x1b\[[0-9;]*m//g' > "$artifacts/installer.log"
    grep -a 'hosts (image)' "$artifacts/installer.log" || true
    grep -a -q "hosts (image): ${untrusted_source}: ${untrusted_host} (.*): certificate" "$artifacts/installer.log" ||
        fail "the installer's log does not say that the certificate of ${untrusted_host} was rejected"
    if $german; then
        check_screen 05-image-source-unreachable.png --rule --margin --forbid 'STATE failed' --forbid '[a-zß]Ä' \
            --expect "Keine Verbindung zu ${image}." \
            --expect "Die Quelle ${untrusted_source} des Systems (Installation und Updates) ist nicht erreichbar: das Zertifikat von ${untrusted_host} wurde abgelehnt" \
            --expect "Der Webfilter der Schule muss ${untrusted_host}" --expect "Es wurde nichts gelöscht." \
            --expect "Weiter mit der Eingabetaste."
    else
        check_screen 05-image-source-unreachable.png --rule --margin --forbid 'STATE failed' \
            --expect "No connection to ${image}." \
            --expect "The source ${untrusted_source} of the system (installation and updates) cannot be reached: the certificate of ${untrusted_host} was rejected" \
            --expect "The school's web filter must let ${untrusted_host}" --expect "Nothing was erased." \
            --expect "Press Enter to continue."
    fi
    grep -a -E 'STATE (remove-stick-now|installing)' "$artifacts/installer.log" &&
        fail "the installer went on although the registry cannot be reached"
    [ "$(stat -c %b "$work/disk.raw")" = 0 ] || fail "the disk was written to"
    pass "with a certificate of ${untrusted_host} that the live system does not trust, the network installation stopped after the summary with the source, the reason and the hosts to let through; the disk is untouched"
    echo "All checks passed (${mode})."
    exit 0
fi

if [ "$mode" = stick ] && [ -n "$untrusted_host" ]; then
    wait_for 'STATE app-sources-unreachable' 3 "the warning about the app source that cannot be reached"
    sleep 2
    screenshot 04b-app-sources-warning.png
    if $german; then
        check_screen 04b-app-sources-warning.png --rule --margin --forbid '[a-zß]Ä' \
            --expect "Warnung: Nicht alle Quellen der Apps sind erreichbar." \
            --expect "Die Quelle ${untrusted_source} ist nicht erreichbar: das Zertifikat von ${untrusted_host} wurde abgelehnt" \
            --expect "Betroffene Apps:" --expect "Der Webfilter der Schule muss ${untrusted_host}" \
            --expect "Die Installation geht weiter"
    else
        check_screen 04b-app-sources-warning.png --rule --margin \
            --expect "Warning: not every source of the apps can be reached." \
            --expect "The source ${untrusted_source} cannot be reached: the certificate of ${untrusted_host} was rejected" \
            --expect "Affected apps:" --expect "The school's web filter must let ${untrusted_host}" \
            --expect "The installation goes on"
    fi
fi

# The last stable release before the images were signed (2026.12.22.1). Until
# the next stable release :latest points to it, and the installer must refuse
# it. Only this one image: any other image without a signature fails the test.
last_unsigned=sha256:0c5970e1492bc4af8115c5bd7ab662a3c6526b7881e23074ab573ccb221bab04

if [ "$mode" = network ]; then
    # The network stick installs whatever the tag of its channel is. An image older than
    # version 2 cannot read the configuration files (it has no config-version
    # label): the installer must refuse it before erasing anything. Which
    # case applies is decided by the digest the installer logged, checked
    # here with skopeo, not by the installer's own answer.
    wait_for 'STATE (remove-stick-now|image-too-old|image-not-signed|failed: )' 10 "the message to remove the stick"
    serial | grep -a -E 'goldfish-installer\[[0-9]+\]' | sed 's/\x1b\[[0-9;]*m//g' > "$artifacts/installer.log"
    # Any other stop: wait_for reports it.
    grep -a -q -E 'STATE (remove-stick-now|image-too-old|image-not-signed)' "$artifacts/installer.log" ||
        wait_for 'STATE remove-stick-now' 1 "the message to remove the stick"
    latest_digest=$(grep -a -o -E 'registry: [^ ]+:'"${image_tag}"' is [^ ]* \(sha256:[0-9a-f]{64}\)' "$artifacts/installer.log" |
        tail -n 1 | grep -o -E 'sha256:[0-9a-f]{64}') || fail "the installer did not log the digest of :${image_tag}"
    latest_config=$(skopeo inspect --format '{{index .Labels "io.github.wi-wissen.goldfish-os.config-version"}}' \
        "docker://${image}@${latest_digest}")
    echo ":${image_tag} (${latest_digest}) has config-version '${latest_config}'"
    if grep -a -q 'STATE image-not-signed' "$artifacts/installer.log"; then
        [ "$latest_digest" = "$last_unsigned" ] ||
            fail "the installer found no valid signature on :${image_tag} (${latest_digest})"
        wait_for 'STATE failed: ' 1 "the message about the missing signature"
        sleep 3
        screenshot 05-image-not-signed.png
        serial | grep -a -E 'goldfish-installer\[[0-9]+\]' | sed 's/\x1b\[[0-9;]*m//g' > "$artifacts/installer.log"
        if $german; then
            check_screen 05-image-not-signed.png --rule --margin --forbid '[a-zß]Ä' \
                --expect "Die Installation wurde abgebrochen:" \
                --expect "hat keine gültige Signatur und wird nicht installiert." \
                --expect "Es wurde nichts gelöscht."
        else
            check_screen 05-image-not-signed.png --rule --margin \
                --expect "The installation stopped:" \
                --expect "has no valid signature and is not installed." \
                --expect "Nothing was erased."
        fi
        grep -a -E 'STATE (remove-stick-now|installing)' "$artifacts/installer.log" &&
            fail "the installer went on with an image without a valid signature"
        [ "$(stat -c %b "$work/disk.raw")" = 0 ] || fail "the disk was written to"
        pass "network installation: :${image_tag} is the last release without a signature; the installer stopped after the summary with its message (05-image-not-signed.png); the disk is untouched"
        echo "::warning:::${image_tag} is the last release without a signature: MODE network did not install in this run; MODE network-testing installs a signed image over the network"
        echo "All checks passed (${mode}, image without a signature: refused)."
        exit 0
    fi
    [ "$latest_digest" != "$last_unsigned" ] || fail "the installer went on with :${image_tag}, which has no signature"
    if grep -a -q 'STATE image-too-old' "$artifacts/installer.log"; then
        [ -z "$latest_config" ] || fail "the installer refused :${image_tag} although it has config-version ${latest_config}"
        sleep 3
        screenshot 05-image-too-old.png
        if $german; then
            check_screen 05-image-too-old.png --rule --margin --forbid '[a-zß]Ä' \
                --expect "Die Installation wurde abgebrochen:" \
                --expect "kann die Konfigurationsdateien dieses Sticks noch nicht lesen: Sie brauchen Konfigurationsversion 1" \
                --expect "Es wurde nichts gelöscht."
        else
            check_screen 05-image-too-old.png --rule --margin \
                --expect "The installation stopped:" \
                --expect "cannot read the configuration files of this stick yet: they need configuration version 1" \
                --expect "Nothing was erased."
        fi
        grep -a -E 'STATE (remove-stick-now|installing)' "$artifacts/installer.log" &&
            fail "the installer went on with an image that cannot read the configuration files"
        [ "$(stat -c %b "$work/disk.raw")" = 0 ] || fail "the disk was written to"
        pass "network installation: :${image_tag} predates version 2 (no config-version label); the installer stopped after the summary with its message (05-image-too-old.png); the disk is untouched"
        echo "::warning:::${image_tag} is an image before version 2: the network installation, the first boot and the checks of the installed system were not tested in this run"
        echo "All checks passed (${mode}, image too old: refused)."
        exit 0
    fi
    [ -n "$latest_config" ] || fail "the installer went on with :${image_tag}, which has no config-version label"
    sleep 1
    screenshot 05-remove-stick-now.png
    log "pulling the stick"
    monitor "device_del stick"
    sleep 3
    monitor "info usb"
    # The installation in progress, and the last screen before the restart
    # (it stays for 10 seconds).
    sleep 90
    screenshot 05b-installing.png
    # bootc's own download progress (it runs in a pseudo-terminal), and no
    # kernel messages in the middle of the screen. No --margin: bootc's
    # progress lines fill the whole width.
    # The download may already be over after 90 seconds ("Fetched layers"),
    # so the screen is checked for a line bootc prints before it; the
    # progress lines themselves are counted in bootc.log below.
    check_screen 05b-installing.png --expect "layers needed" --forbid 'EXT4-fs'
    wait_for 'STATE installed' 45 "the end of the installation (from the registry)"
    sleep 1
    screenshot 05c-installed-restarting.png
    check_screen 05c-installed-restarting.png --forbid 'EXT4-fs'
else
    wait_for 'STATE installing' 5 "the start of the installation (from the stick)"
    sleep 30
    screenshot 04c-installing.png
    wait_for 'STATE remove-stick-to-restart' 45 "the end of the installation (from the stick)"
    sleep 1
    screenshot 05-installed-remove-stick.png
    check_screen 05-installed-remove-stick.png --forbid 'EXT4-fs'
    log "pulling the stick"
    monitor "device_del stick"
fi
pass "the installer finished: $(serial | grep -a -o 'STATE installed.*' | tail -n 1)"
serial | grep -a -E 'goldfish-installer\[[0-9]+\]' | sed 's/\x1b\[[0-9;]*m//g' > "$artifacts/installer.log"
grep -a -q 'the image reads configuration version' "$artifacts/installer.log" ||
    fail "the installer did not check that the image reads the configuration files"
pass "the installer checked the image's config-version label before installing"
# Information only: whether NTP was reachable from the runner (the
# installation goes on with the firmware's clock if not).
grep -a -E 'clock' "$artifacts/installer.log" || true
# The host check: every host's result is in the log.
grep -a -E 'hosts \(' "$artifacts/installer.log" || true
if [ "$mode" = network ] && [ ! -f "$hosts_json" ]; then
    echo "::warning::the stick's live system has no required-hosts.json (older image): no host check"
elif [ "$mode" = network ]; then
    grep -a -q -E 'hosts \(image\): .*: ok' "$artifacts/installer.log" || fail "the installer did not check the registry's hosts"
    grep -a -q -E 'hosts \(apps\): .*: ok' "$artifacts/installer.log" || fail "the installer did not check the app sources"
    grep -a -q -E 'hosts \((image|apps)\): .*: (certificate|dns|unreachable|http)' "$artifacts/installer.log" &&
        fail "a host the devices need cannot be reached from the runner"
    pass "network installation: the installer checked the registry's and the app sources' hosts; all reachable"
fi
if [ "$mode" = stick ] && [ -n "$untrusted_host" ]; then
    grep -a -q "hosts (apps): ${untrusted_source}: ${untrusted_host} (.*): certificate" "$artifacts/installer.log" ||
        fail "the installer's log does not say that the certificate of ${untrusted_host} was rejected"
    pass "installation from the stick with a cable: the installer warned that the source ${untrusted_source} cannot be reached (certificate of ${untrusted_host} rejected, 04b-app-sources-warning.png) and installed"
fi
# bootc's progress in the journal (progress-log): readable lines, at most
# one copy of a redrawn line a minute, not every redraw.
serial | grep -a -E 'goldfish-bootc\[[0-9]+\]' | sed 's/\x1b\[[0-9;]*m//g' > "$artifacts/bootc.log"
progress_lines=$(grep -a -c 'Fetching layers' "$artifacts/bootc.log" || true)
echo "bootc: ${progress_lines} progress lines in the journal"
if [ "$mode" = network ]; then
    [ "$progress_lines" -gt 0 ] || fail "bootc's download progress is not in the journal"
    [ "$progress_lines" -lt 500 ] || fail "bootc's progress fills the journal (${progress_lines} lines)"
    grep -a -q $'\e' "$artifacts/bootc.log" && fail "bootc's lines in the journal contain escape sequences"
    pass "bootc's download progress is on the screen (05b-installing.png) and in the journal as ${progress_lines} readable lines"
fi

# --- 3. First boot from the disk ------------------------------------------------------

wait_for 'STATE restart' 2 "the restart"
mark
wait_for 'Linux version' 3 "the restart"
wait_for 'goldfish-apply-setup|Apply the device settings' 10 "the first boot of the installed system"
pass "the VM restarted from its own disk without the stick"
# systemd-logind: New session '1' of user 'guest' with class 'user' and type 'wayland'.
wait_for "New session '?[^ ]+'? of user '?guest'?.* type '?wayland" 10 "the automatic login of guest"
wait_for "_?gnome-shell\[[0-9]+\]|org\.gnome\.Shell@wayland" 5 "GNOME Shell"
sleep 60
screenshot 06-desktop.png
# Leave time for the first update check (two minutes after boot).
sleep 120
screenshot 07-desktop-later.png

log "stopping the VM (sync with SysRq, then quit)"
monitor "sendkey alt-sysrq-s" > /dev/null
sleep 5
monitor quit > /dev/null || true
for _ in $(seq 30); do sudo kill -0 "$(cat "$work/qemu.pid")" 2> /dev/null || break; sleep 1; done
sudo chown -R "$(id -u):$(id -g)" "$artifacts"

# --- 4. Checks ---------------------------------------------------------------------------

# The journal of the installed system (since the restart).
serial | sed 's/\x1b\[[0-9;]*m//g' > "$artifacts/serial-clean.log"
clean=$artifacts/serial-clean.log

grep -E "New session '?[^ ]+'? of user '?guest'?.* type '?wayland" "$clean" | head -n 1
grep -q -E "gdm-autologin.*session opened for user guest" "$clean" ||
    fail "no automatic login of guest in the journal"
grep -q -E "gnome-shell\[[0-9]+\]" "$clean" || fail "GNOME Shell did not run"
pass "guest was logged in automatically into a graphical session (GDM autologin, GNOME Shell)"
# The screenshots and the wallpaper check need guest's session to still be
# there; a crashed GNOME Shell leaves GDM's login screen behind.
guest_uid=$(grep -a -o -E "session opened for user guest\(uid=[0-9]+\)" "$clean" | head -n 1 | grep -o -E '[0-9]+' || true)
[ -n "$guest_uid" ] || fail "the journal does not show guest's user ID"
if crash=$(shell_crash "$clean" "$guest_uid" "$artifacts/shell-crash.log"); then
    fail "${crash} (shell-crash.log)"
fi
pass "guest's GNOME Shell did not crash (no core dump of gnome-shell for uid ${guest_uid} in the journal)"

grep -q -E "Finished goldfish-firstboot-setup.service" "$clean" || fail "the first-boot setup did not finish"
pass "the first-boot setup ran"
if grep -E "goldfish-update\[[0-9]+\]:.*switching to registry" "$clean"; then
    fail "goldfish-update had to switch: the installed system does not follow registry ${image}:${image_tag}"
fi
grep -E "goldfish-update\[[0-9]+\]:" "$clean" | tail -n 5 || true

log "checking the installed disk"
loop=$(sudo losetup --find --partscan --show "$work/disk.raw")
sudo udevadm settle
root_part=$(sudo blkid --match-token TYPE=xfs --output device "${loop}"p* | head -n 1)
mnt=$work/mnt
mkdir -p "$mnt"
sudo mount "$root_part" "$mnt"
# The deployment that was booted. If the first update check already staged
# another version (the stick's image is not :latest), there are two: the
# boot loader's link (ostree/boot.N/default/CHECKSUM/0) names the booted one.
deploy=$(sudo bash -c 'cd "$1"/ostree/boot.?/default/*/0 && pwd -P' _ "$mnt")
case "$deploy" in "$mnt"/ostree/deploy/default/deploy/*.0) ;; *) fail "booted deployment not found (${deploy})" ;; esac
ls -d "$mnt"/ostree/deploy/default/deploy/*.0
echo "booted deployment: ${deploy}"
var=$mnt/ostree/deploy/default/var

hostname=$(sudo cat "$deploy/etc/hostname")
[ "$hostname" = "$expected_name" ] || fail "hostname is '${hostname}', expected ${expected_name}"
pass "hostname ${hostname}"

sudo grep -q '^admin:' "$deploy/etc/passwd" || fail "the account admin does not exist"
sudo grep -E '^wheel:' "$deploy/etc/group" | grep -q -w admin && fail "admin is in wheel"
for user in admin root; do
    sudo grep -E "^${user}:\\\$" "$deploy/etc/shadow" > /dev/null || fail "${user} has no password"
done
[ "$(sudo sed -n 's/^admin:\([^:]*\):.*/\1/p' "$deploy/etc/shadow")" != "$(sudo sed -n 's/^root:\([^:]*\):.*/\1/p' "$deploy/etc/shadow")" ] ||
    fail "admin and root have the same password"
pass "admin exists without root rights (not in wheel); admin and root have a password each"

sudo test ! -e "$var/lib/goldfish/setup" || fail "/var/lib/goldfish/setup (with the passwords) is still there"
pass "the first-boot setup removed /var/lib/goldfish/setup"

origin=$(sudo cat "$deploy".origin)
echo "$origin"
grep -q "^container-image-reference=ostree-image-signed:docker://${image}:${image_tag}$" <<< "$origin" ||
    fail "the bootc image reference is not registry ${image}:${image_tag}, only with a signature"
pass "bootc image reference: registry ${image}:${image_tag}, only with a valid signature"
updates=$(sudo jq -r '.updates // "not set"' "$deploy/etc/goldfish/config/device.json")
if [ "$stick_channel" = testing ]; then
    [ "$updates" = testing ] || fail "device.json from a stick for the channel testing has \"updates\": ${updates}"
else
    [ "$updates" = "not set" ] || fail "device.json from a stick for the channel stable has \"updates\": ${updates}"
fi
pass "a stick for the channel ${stick_channel}: \"updates\" in the installed device.json is ${updates}"

if [ "$mode" = stick ]; then
    config_dir=$deploy/etc/goldfish/config
    sudo ls -l "$config_dir" | tee "$artifacts/etc-goldfish-config.txt"
    sudo test -f "$config_dir/wallpaper.jpg" || fail "the wallpaper from the stick was not applied"
    installed_sum=$(sudo sha256sum "$config_dir/wallpaper.jpg" | cut -d " " -f 1)
    [ "$installed_sum" = "$wallpaper_sum" ] ||
        fail "/etc/goldfish/config/wallpaper.jpg (${installed_sum}) is not the stick's wallpaper (${wallpaper_sum})"
    pass "/etc/goldfish/config/wallpaper.jpg is the stick's magenta wallpaper (sha256 ${installed_sum})"
    for file in device network desktop rooms netdrives; do
        sudo python3 -c 'import json, sys; json.load(open(sys.argv[1]))' "$config_dir/$file.json" ||
            fail "/etc/goldfish/config/$file.json is missing or not JSON"
    done
    [ "$(sudo jq -r '.room + "-" + .number' "$config_dir/device.json")" = "$expected_name" ] ||
        fail "device.json does not name the device ${expected_name}"
    [ "$(sudo jq -r '.wifi.hidden' "$config_dir/network.json")" = true ] || fail "network.json lost \"hidden\""
    [ "$(sudo jq -r '.wifi | has("password")' "$config_dir/network.json")" = false ] ||
        fail "network.json was stored with the Wi-Fi password"
    [ "$(sudo stat -c %a "$config_dir/netdrives.json")" = 644 ] || fail "netdrives.json is not readable by everyone"
    [ "$(sudo jq -r '.services[0].drives[0].url' "$config_dir/netdrives.json")" = 'smb://server/{user}$' ] ||
        fail "netdrives.json is not the stick's"
    if sudo grep -r -l -F -e "$admin_password" -e test-wifi-password "$config_dir"; then
        fail "a password from admin.json or network.json is stored in /etc/goldfish/config"
    fi
    sudo test ! -e "$config_dir/admin.json" || fail "admin.json was stored"
    pass "/etc/goldfish/config holds device, network (without the Wi-Fi password), desktop, rooms and netdrives.json (0644) from the stick; no admin.json, no password"
    share=$(python3 "$here/wallpaper-colour.py" "$artifacts/07-desktop-later.png")
    awk -v s="$share" 'BEGIN { exit !(s >= 0.6) }' ||
        fail "the desktop does not show the stick's wallpaper (magenta share ${share})"
    pass "the desktop shows the stick's wallpaper (share of magenta pixels above the taskbar: ${share})"
    connection=$deploy/etc/NetworkManager/system-connections/goldfish-wifi.nmconnection
    if $tpm && sudo test -f "$deploy/usr/lib/goldfish/goldfish_secrets.py"; then
        # A device with a TPM 2.0: the installer put the files with secrets
        # on the disk encrypted, and the first boot stored the Wi-Fi
        # connection encrypted (NetworkManager has it in /run).
        sed 's/\x1b\[[0-9;]*m//g' "$artifacts/serial.log" > "$artifacts/serial-all.log"
        grep -a 'TPM' "$artifacts/serial-all.log" || true
        for file in admin.json network.json; do
            grep -a -q "${file}: encrypted with the TPM" "$artifacts/serial-all.log" ||
                fail "the installer did not encrypt ${file} with the TPM (serial-all.log)"
        done
        grep -q 'Settings of the installation opened with the TPM' "$clean" ||
            fail "the first boot did not open the installer's encrypted files"
        sudo test ! -e "$connection" || fail "the Wi-Fi connection is on the disk in plain form"
        sudo test -s "$deploy/etc/goldfish/wifi.nmconnection.cred" || fail "the encrypted Wi-Fi connection is missing"
        grep -q "saved (encrypted with the TPM)" "$clean" ||
            fail "the first boot did not store the Wi-Fi connection encrypted"
        pass "TPM 2.0: the installer encrypted admin.json and network.json, the first boot opened them and stored the Wi-Fi connection encrypted"
        sudo umount "$mnt"
        # The whole disk, as someone who took it out reads it.
        for secret in "$admin_password" test-wifi-password; do
            hits=$(sudo grep -c -a -F -e "$secret" "$work/disk.raw" || true)
            [ "$hits" = 0 ] || fail "the raw disk holds a password in plain form (${hits} lines; ${#secret} characters long)"
        done
        hits=$(sudo grep -c -a -F -e "$expected_name" "$work/disk.raw" || true)
        [ "$hits" -gt 0 ] || fail "the search of the raw disk does not work: the device name was not found"
        pass "the raw disk holds neither the admin password nor the Wi-Fi password (0 hits each; the device name is found, ${hits} lines)"
        sudo mount "$root_part" "$mnt"
    else
        if $tpm; then
            echo "NOTE: the image on this stick is from before the TPM encryption (no goldfish_secrets.py): secrets are plain, as without a TPM"
        fi
        sudo test -f "$connection" || fail "the Wi-Fi connection from network.json is missing"
        sudo grep -q -x 'hidden=true' "$connection" || fail "the Wi-Fi connection is not marked hidden (\"hidden\": true)"
        sudo grep -q -x 'psk=test-wifi-password' "$connection" || fail "the Wi-Fi password from network.json is not in the connection"
        pass "the Wi-Fi connection is marked hidden and has the password of network.json"
    fi
    # The Firefox policy: in /etc/firefox (Firefox RPM) or, with the Firefox
    # Flatpak, at its extension point below /var/lib/flatpak.
    sudo grep -q 'lernsax' "$deploy/etc/firefox/policies/policies.json" 2> /dev/null ||
        sudo grep -q 'lernsax' "$var"/lib/flatpak/extension/org.mozilla.firefox.systemconfig/*/stable/policies/policies.json ||
        fail "the bookmarks are missing"
    pass "Wi-Fi connection and bookmarks from the stick's configuration package applied"
else
    grep -a -q 'disk chosen by number 1: /dev/nvme0n1' "$artifacts/installer.log" ||
        fail "the installer did not log the choice of /dev/nvme0n1"
    [ "$(stat -c %b "$work/disk2.raw")" = 0 ] || fail "the second disk was written to"
    pass "two internal disks: the installer asked, installed on the NVMe disk chosen by number, and left the second disk untouched"
fi
sudo umount "$mnt"
sudo losetup --detach "$loop"

log "inventory.csv on the stick"
mtype -i "$goldfish_at" ::inventory.csv | tee "$artifacts/inventory.csv"
if [ "$mode" = stick ]; then
    # The version of the image on the stick (written by build-stick.sh).
    expected_version=$(sed -n 's/^version=//p' "$(dirname "$stick_src")/stick.env")
else
    # The version the channel's tag pointed to (the installer pins its digest).
    expected_version=$(skopeo inspect "docker://${image}:${image_tag}" | jq -r '.Labels["org.opencontainers.image.version"]')
fi
expected="${expected_name}${sep}${room}${sep}${number}${sep}${mac}${sep}${sep}${serial_number}${sep}$(TZ=$timezone date +%Y-%m-%d)${sep}${expected_version}"
head -n 1 "$artifacts/inventory.csv" | grep -q "^name${sep}room${sep}number${sep}mac_wired${sep}mac_wireless${sep}serial${sep}date${sep}image_version"$'\r'"$" ||
    fail "inventory.csv has no header line with CRLF"
grep -q -x -F "${expected}"$'\r' "$artifacts/inventory.csv" ||
    fail "inventory.csv has no line '${expected}'"
pass "inventory.csv: ${expected} (CRLF)"

echo "All checks passed (${mode})."
