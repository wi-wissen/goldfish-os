#!/usr/bin/env bash
# VM test of Goldfish OS: system behaviour (stage 2), desktop and language
# (stage 3), apps (stage 4). Called by
# .github/workflows/test-vm.yml on a GitHub-hosted runner with KVM.
#
#   run-test.sh IMAGE WORKDIR
#
# What it does:
#   1. Copies IMAGE into a local registry and installs it with
#      "bootc install to-disk" into a disk image, the way the installer will.
#      Like the installer, it leaves a configuration package (device.json,
#      network.json with the Wi-Fi password, admin.json, desktop.json with bookmarks and a pointer
#      speed, netdrives.json, classroom.json with a school key made for this
#      run) in /var/lib/goldfish/setup/ for the first boot.
#   2. Boots the disk in QEMU and checks, over SSH as admin:
#        check 1  guest is logged in automatically into a graphical session
#        check 2  a file created as guest is gone after a restart, a file of
#                 admin stays
#        check 3  a newer image in the registry is staged by goldfish-update
#                 and is active after the next restart
#        check 4  Device Info shows the right version before and after
#        check 5  root is locked, guest has no sudo, bootc's timer is off
#        check 6  guest cannot keep anything over a restart: lingering, user
#                 services, files outside the home, real name, network and
#                 Bluetooth state; polkit denies what guest may not do and
#                 allows what it needs; the Wi-Fi password stays secret
#        check 7  the boot menu asks for a password before an entry can be
#                 edited (the admin password works, timed), and boots the
#                 previous version without one
#        check 8  the update channel of device.json: goldfish-update follows
#                 :testing with bootc switch (and, before the VM starts,
#                 .github/promote-image.sh gives the tags of the channels in
#                 the local registry)
#        check 9  if the reset or the first-boot setup fails, guest is not
#                 logged in and the screen shows a message
#        check 10 system language, keyboard and time zone from school.env;
#                 guest's session runs in the system language; every
#                 language of LANGUAGES is installed
#        check 11 Dash to Panel and ArcMenu are active in guest's session;
#                 locked settings cannot be changed by guest, not even with
#                 another dconf profile; admin keeps the lock screen and can
#                 change the settings; the Super key opens the start menu
#                 (sent as a key press to the VM)
#        check 12 fc-match maps the Microsoft fonts to their replacements
#        check 13 firewall (exactly the zone goldfish), no remote desktop or
#                 sharing services, printer discovery and print job settings,
#                 a BitLocker USB stick opens after the password prompt
#        check 15 Goldfish logos instead of Fedora's, also on the boot screen
#                 in the initramfs
#        check 14 a wallpaper from the installer stick replaces the default
#        check 16 goldfish-apps installs every app of config/flatpaks.list at
#                 the first boot, continues after being killed, notifies
#                 guest; Flathub, languages, override, daily update timer;
#                 admin can run the apps; after an update that changed the
#                 list, an unlisted app is removed although another cannot be
#                 installed, with one notice and growing pauses
#        check 17 every app starts in guest's session and shows a window
#        check 18 Video Player plays H.264 (MP4), H.265 (MKV) and VP9 (WebM)
#        check 19 Concat cuts and exports a video (through its MCP interface)
#        check 20 Firefox shows uBlock Origin, Unhook, QR Beam and I still don't care about cookies, the Unhook
#                 switches are set, the policies are active
#        check 21 Marmota Office: its three apps on the taskbar and in the
#                 start menu, in German; it keeps the page breaks of a Word
#                 file with Aptos, Calibri and Arial, opens the Microsoft
#                 formats by double click and saves a file in its place
#        check 22 the update timers have the random delays of school.env, the
#                 check after boot runs within minutes; a changed key changes
#                 the timers, an invalid one fails the build
#        check 23 "Check for updates now" in Device Info: guest starts the
#                 image update and the app update without a password (twice
#                 at once runs them once; again right after starts nothing)
#                 and nothing else; the window shows the result
#        check 26 LocalSend tells other devices the device name as its alias
#                 (multicast announcement and HTTP API), also after the
#                 device was renamed and restarted
#        check 27 rooms.json: only the printers of the device's room (two
#                 ippeveprinter instances on the runner; a room of the list,
#                 a room not in the list gets "default_printers"; an unknown
#                 key in a room is accepted) are set up with driverless IPP,
#                 automatic discovery is off; Device setup's page Rooms;
#                 a faked printer in the network appears nowhere, also with
#                 "only_released_printers" and no printers, but without it;
#                 with a rooms.json of rooms only (no printers) discovery is
#                 on again, and stays on without rooms.json
#        check 28 apps.json removes an app of the image's list, and without
#                 it the app comes back
#        check 29 the configuration package: stored in /etc/goldfish/config
#                 without passwords, "reading the stick" (--package), broken
#                 files are refused with file and line and change nothing
#        check 30 "My files" (netdrives/): sign-in window, network drives from
#                 Samba and WebDAV, each once under its name in Files, the
#                 file dialog and the Network view (volume monitor), panel
#                 indicator (netdrives-test.sh)
#        check 31 only Downloads among the standard folders of guest (the
#                 others are the home itself, Files shows only Downloads),
#                 with a note that sorts first and comes back at every
#                 restart, naming Meine Dateien only with netdrives.json
#        check 32 the classroom management (classroom/): announcement, a
#                 controlling device with the school key gets pictures and
#                 locks the screen, what is refused, the teacher PC, nothing
#                 without classroom.json (classroom-test.sh)
#        check 33 after logging out, a click on "Gast" on the login screen
#                 signs in without a password, admin needs its password, no
#                 other way in as guest (su, console, SSH); the power
#                 button and its menu on the login screen (login-test.sh)
#        check 34 Device setup's page USB stick: without and with a stick
#                 plugged in (live), files switched off stay unchanged, a
#                 broken file switched off does not block (stick-test.sh)
#        check 35 the desktop layouts: the taskbar (Alt+Tab through the
#                 windows, grouped windows with previews, Tiling Assistant,
#                 Sushi) and, after desktop.json "layout": "dock" and a
#                 restart, the dock (Dash to Dock instead of Dash to Panel and
#                 ArcMenu, window buttons left, natural scrolling, Alt+Tab
#                 still through the windows), also after another restart, and back
#                 (layout-test.sh)
#   The update of a device installed with the previous image (the one-time
#   migration of version 1 settings) is tested by migration-test.sh.
#   Screenshots (1920x1080), the serial console and the journals end up in
#   WORKDIR/artifacts.
#
# Text on screenshots is read with tesseract (OCR); the test files (videos,
# Word documents) are made on the runner by the scripts next to this one.
#
# Test-only changes to the installed system, all made from outside:
#   - kernel argument console=ttyS0 (serial log),
#   - sshd is enabled with a link in /etc/systemd/system and the zone goldfish
#     gets the service ssh in /etc/firewalld/zones (SSH for the test; both
#     are off on Goldfish OS),
#   - the local registry is allowed without TLS, and the device follows it
#     instead of ghcr.io (/etc/goldfish/update-image),
#   - for check 7 only: the boot menu also uses the serial console.
# The BitLocker stick is a test image of the cryptsetup project (BitLocker To
# Go, created on Windows), downloaded at a pinned commit and checked.
# The admin password is generated here and exists only for this run.
set -euo pipefail

image=$1
work=$2
artifacts=$work/artifacts
mkdir -p "$artifacts"
here=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=shell-crash.sh
source "$here/shell-crash.sh"
# shellcheck source=no-desktop.sh
source "$here/no-desktop.sh"

registry_host=localhost:5000          # the registry as the runner sees it
registry_guest=10.0.2.2:5000          # the same registry as the VM sees it (QEMU user network)
repo=goldfish-os

admin_password=$(openssl rand -hex 16)
echo "::add-mask::${admin_password}"

# Reads KEY from the school configuration the image was built from.
school_value() {
    bash "$here/../../system/usr/libexec/goldfish/env-value" "$here/../../config/school.env" "$1"
}

log() { echo "==> $*"; }
pass() { echo "PASS: $*"; }
# A known upstream bug that is tolerated once, not hidden: a visible WARN
# line, a GitHub warning annotation and a count in the summary.
warnings=()
warn() { echo "::warning::WARN: $*"; warnings+=("$*"); }

# Known issues of apps at their start (check 17). Remove an entry in one
# step when upstream fixes it.
# org.gnome.NetworkDisplays aborts at about 4 % of its starts in libpulse
# (https://github.com/wi-wissen/goldfish-os/issues/2): retried once.
known_crash_app=org.gnome.NetworkDisplays
known_crash_exe=/app/bin/gnome-network-displays
known_crash_signature="Assertion 'c->defer_event == e' failed at ../src/pulsecore/socket-client.c"
known_crash_issue=https://github.com/wi-wissen/goldfish-os/issues/2
fail() {
    echo "::error::FAIL: $*"
    exit 1
}

# --- Helpers for the VM ---------------------------------------------------

vm_ssh() {
    sshpass -p "$admin_password" ssh -p 2222 \
        -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        -o LogLevel=ERROR -o ConnectTimeout=5 -o ServerAliveInterval=5 \
        admin@127.0.0.1 "$@"
}

# Runs a command line as root in the VM (admin uses sudo with its password).
vm_root() {
    printf '%s\n' "$admin_password" | vm_ssh "sudo -S -p '' bash -c $(printf '%q' "$1")"
}

boot_id() {
    vm_ssh cat /proc/sys/kernel/random/boot_id 2> /dev/null || true
}

wait_for_ssh() {
    local old_boot=${1:-} deadline=$((SECONDS + 600)) id
    while [ $SECONDS -lt $deadline ]; do
        id=$(boot_id)
        if [ -n "$id" ] && [ "$id" != "$old_boot" ]; then
            log "VM is up (boot ${id})"
            # admin's user manager stays between the test's many short sessions: it
            # ends with the last one (logind.conf.d/50-goldfish-guest.conf), and a
            # session that starts in the same moment would end with it.
            vm_root "loginctl enable-linger admin" > /dev/null 2>&1 || true
            return 0
        fi
        sleep 5
    done
    tail -n 50 "$artifacts/serial.log" || true
    fail "the VM did not come up over SSH within 10 minutes"
}

# Runs a command of QEMU's monitor.
monitor() {
    echo "$1" | sudo socat - "UNIX-CONNECT:${work}/monitor.sock" > /dev/null
}

screenshot() {
    monitor "screendump ${artifacts}/$1 -f png"
    sleep 1
    sudo chown "$(id -u):$(id -g)" "$artifacts/$1"
    log "screenshot $1"
}

# Runs a group of checks (a function that ends with fail at its first
# failure) in a subshell, so that a failure there does not end the run: it
# is recorded with its reason and a screenshot, RECOVERY cleans up, and the
# run goes on. The job fails at the end with the list of failed checks.
failed_checks=()
run_check() { # name function [recovery]
    local rc reason
    set +e
    (
        set -e
        "$2"
    ) 2>&1 | tee "$artifacts/$1.log"
    rc=${PIPESTATUS[0]}
    set -e
    [ "$rc" -ne 0 ] || return 0
    reason=$(grep -o 'FAIL: .*' "$artifacts/$1.log" | tail -n 1 | cut -c 7- || true)
    screenshot "failed-$1.png" || true
    failed_checks+=("$1: ${reason:-ended with status ${rc}} ($1.log, failed-$1.png)")
    echo "(recorded; the run goes on)"
    [ -z "${3:-}" ] || "$3" || true
}
report_failed_checks() {
    [ "${#failed_checks[@]}" -gt 0 ] || return 0
    echo "::error::${#failed_checks[@]} check group(s) failed:"
    printf '  %s\n' "${failed_checks[@]}"
}

# Presses keys on the VM's keyboard, as a person would, for example
# "meta_l" (the Super key) or "ret".
press() {
    local key
    for key in "$@"; do
        monitor "sendkey ${key}"
        sleep 0.3
    done
}

# Runs a command line as guest, with the D-Bus session bus of guest's
# graphical session.
as_guest() {
    vm_root "runuser -u guest -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus bash -c $(printf '%q' "$1")"
}

# GNOME Shell's overview: true, false, or unknown (no answer). The property
# OverviewActive of org.gnome.Shell is readable and settable on guest's
# session bus without the shell's unsafe mode.
overview_state() {
    as_guest "gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.freedesktop.DBus.Properties.Get org.gnome.Shell OverviewActive" 2> /dev/null |
        grep -o -m 1 'true\|false' || echo unknown
}

# Closes the overview if it is open and waits until the shell reports it
# closed. Fails if the shell does not answer or the overview stays open.
# (That the session starts without it is checked at every login:
# desktop_start_check.)
close_overview() {
    local state
    state=$(overview_state)
    case "$state" in
        false) return 0 ;;
        unknown) fail "GNOME Shell does not report whether its overview is open" ;;
    esac
    echo "GNOME's overview is open; closing it through org.gnome.Shell OverviewActive"
    as_guest "gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.freedesktop.DBus.Properties.Set org.gnome.Shell OverviewActive '<false>'" > /dev/null
    for _ in $(seq 10); do
        sleep 1
        if [ "$(overview_state)" = false ]; then
            sleep 1 # the end of the animation
            return 0
        fi
    done
    fail "GNOME's overview stays open"
}

# The session starts on the desktop, never in GNOME's overview: once the
# extensions are enabled (goldfish-desktop-start closes an overview that
# ArcMenu's hide-overview-on-startup missed; see its extension.js), the
# overview must be closed. Checked after every login (wait_for_desktop).
desktop_start_extensions="dash-to-panel@jderose9.github.com arcmenu@arcmenu.com goldfish-desktop-start@wi-wissen.github.io"
desktop_start_check() {
    local uuid state deadline=$((SECONDS + 120))
    for uuid in $desktop_start_extensions; do
        until as_guest "env LC_ALL=C.UTF-8 gnome-extensions info ${uuid}" 2> /dev/null | grep -q "State: ACTIVE"; do
            [ $SECONDS -lt $deadline ] || fail "${uuid} is not active 2 minutes after the login"
            sleep 2
        done
    done
    sleep 3 # the overview's closing animation
    state=$(overview_state)
    [ "$state" = false ] || fail "GNOME's overview is open after the login (OverviewActive: ${state})"
    pass "the session started on the desktop: the extensions are active and GNOME's overview is closed"
}
desktop_logins=0
check_desktop_start() {
    desktop_logins=$((desktop_logins + 1))
    if [ "$BASH_SUBSHELL" -gt 0 ]; then
        # Inside a check run with run_check: a failure fails that check.
        desktop_start_check
    else
        run_check "desktop-start-${desktop_logins}" desktop_start_check close_overview
    fi
}

# Waits until guest has an active graphical session with a running GNOME
# Shell, then checks that it started on the desktop (check_desktop_start).
# A crash of guest's GNOME Shell fails with the crash (check_shell_crash).
wait_for_desktop() {
    local deadline=$((SECONDS + 300)) session
    check_ordering_cycle "" vm_root
    while [ $SECONDS -lt $deadline ]; do
        check_shell_crash
        session=$(vm_ssh "loginctl list-sessions --no-legend | awk '\$3 == \"guest\" {print \$1}' | head -n 1" || true)
        if [ -n "$session" ] &&
            [ "$(vm_ssh loginctl show-session "$session" --property=Type --value)" = wayland ] &&
            [ "$(vm_ssh loginctl show-session "$session" --property=Active --value)" = yes ] &&
            vm_ssh pgrep -u guest -x gnome-shell > /dev/null; then
            vm_ssh loginctl show-session "$session"
            check_shell_crash
            check_desktop_start
            return 0
        fi
        sleep 5
    done
    desktop_timeout_report
}

# Saves what is needed to find out why guest has no graphical session and
# fails with the cause as far as the journal shows it (no_desktop_report).
desktop_timeout_report() {
    screenshot no-desktop.png || true
    fail "guest did not reach a graphical session within 5 minutes: $(no_desktop_report "" vm_root) (no-desktop.png)"
}

# Opens Device Info in the session of guest, takes a screenshot, closes it.
device_info_screenshot() {
    vm_root "systemd-run --quiet --user --machine=guest@.host --unit=goldfish-test-device-info goldfish-device-info"
    sleep 8
    screenshot "$1"
    vm_root "systemctl --user --machine=guest@.host stop goldfish-test-device-info" || true
}

# Shows a tool as root on the screen of guest's session, for screenshots of
# the admin tools, which guest itself cannot start. The tool runs in root's
# own user manager (kept running with linger), so it has its own D-Bus
# session bus, and draws on guest's Wayland display.
show_as_root() { # unit command
    vm_root "loginctl enable-linger root && systemctl start user@0.service &&
        systemd-run --quiet --user --machine=root@.host --unit=$1 --setenv=WAYLAND_DISPLAY=/run/user/1000/wayland-0 $2"
}

stop_as_root() { # unit
    vm_root "systemctl --user --machine=root@.host stop $1; journalctl -b --no-pager -o cat USER_UNIT=$1.service" \
        > "$artifacts/$1.log" 2>&1 || true
}

json_value() { jq -r "$1" <<< "$2"; }

# Prints "yes" if the command line succeeds as root in the VM, "no" if it
# fails, and fails the test if the VM cannot be reached at all. Used for
# checks that expect a failure, which must not pass just because SSH failed.
vm_root_succeeds() {
    local answer
    answer=$(vm_root "if $1; then echo yes; else echo no; fi") || fail "the VM did not answer"
    case "$answer" in
        *yes) echo yes ;;
        *no) echo no ;;
        *) fail "unexpected answer: ${answer}" ;;
    esac
}

# Device setup's changes: a partial configuration package as JSON on the
# stdin of goldfish-apply-setup (the interface the tool uses).
apply_json() { # json
    printf '%s\n%s\n' "$admin_password" "$1" | vm_ssh "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -"
}

# A stick's GOLDFISH drive in /root/stick for "reading the stick": the files
# the device has now (without device.json, which --package never applies),
# so that a test changes only what it adds or removes afterwards.
stick_from_config() {
    vm_root "rm -rf /root/stick && install -d -m 0700 /root/stick && cp /etc/goldfish/config/*.json /root/stick/ &&
        rm -f /root/stick/device.json && if [ -f /etc/goldfish/config/wallpaper.jpg ]; then cp /etc/goldfish/config/wallpaper.jpg /root/stick/; fi"
}
read_stick() { # log-file
    vm_root "/usr/libexec/goldfish/goldfish-apply-setup --package /root/stick 2>&1" | tee "$artifacts/$1"
}

# Size of the serial log now, and the part of it written after such a mark.
serial_mark() { sudo stat -c %s "$artifacts/serial.log"; }
serial_since() { sudo tail -c "+$(($1 + 1))" "$artifacts/serial.log" | tr -d '\r'; }

# Asks polkit whether guest's graphical session may do something
# (prints yes, no or auth for "needs a password"). Further arguments are
# details of the request, as pkcheck takes them ("--detail unit x.service").
polkit_check() { # action [pkcheck-detail-arguments...]
    local result action=$1
    shift
    result=$(vm_root "pkcheck --action-id ${action} $* --process \$(pgrep -u guest -x gnome-shell | head -n 1) > /dev/null 2>&1; echo \$?") ||
        fail "pkcheck could not be run"
    case "$result" in
        0) echo yes ;;
        1) echo no ;;
        2) echo auth ;;
        *) fail "pkcheck for ${action} $* ended with ${result}" ;;
    esac
}

# --- Helpers for the apps (stage 4) ----------------------------------------

# Starts a command in guest's user manager, where the apps of the session
# run. Only the command itself belongs to the unit (KillMode=process): what
# it starts keeps running when it ends. Apps are started with "flatpak run"
# (what their menu entries run), not with "gio launch": for apps started over
# D-Bus, gio may exit before its request is sent.
in_session() { # unit command...
    local unit=$1
    shift
    vm_root "systemd-run --quiet --user --machine=guest@.host --collect --unit=${unit} --property=KillMode=process $*"
}

# Copies a file of the runner into guest's home, owned by guest.
put_guest() { # local-file path-below-home
    vm_ssh "cat > /tmp/goldfish-test-upload" < "$1"
    vm_root "runuser -u guest -- install -D -m 0644 /tmp/goldfish-test-upload /var/home/guest/$2 && rm /tmp/goldfish-test-upload"
}

image_tool() { python3 "$here/image-tool.py" "$@"; }

# Reads the text on a screenshot (tesseract, German and English) and keeps it
# next to the screenshot as .txt.
# GNOME blanks the screen after some minutes without input; a key press
# (Shift, which does nothing on its own) switches it on again.
wake_screen() {
    press shift
    sleep 2
}

ocr() { # screenshot
    image_tool enlarge "$artifacts/$1" "$work/ocr.png"
    tesseract "$work/ocr.png" - -l deu+eng 2> /dev/null > "$artifacts/${1%.png}.txt" || true
    cat "$artifacts/${1%.png}.txt"
}

# The text of what appeared between two screenshots (a menu that opened),
# read on that part alone; empty when nothing changed.
ocr_changed() { # screenshot-before screenshot-after
    : > "$artifacts/${2%.png}.txt"
    image_tool enlarge-changed "$artifacts/$1" "$artifacts/$2" "$work/ocr.png" || return 0
    tesseract "$work/ocr.png" - -l deu+eng 2> /dev/null > "$artifacts/${2%.png}.txt" || true
    cat "$artifacts/${2%.png}.txt"
}

# The same for light text on a coloured background (a suggested button).
ocr_inverted() { # screenshot
    image_tool enlarge-inverted "$artifacts/$1" "$work/ocr.png"
    tesseract "$work/ocr.png" - -l deu+eng 2> /dev/null > "$artifacts/${1%.png}-inverted.txt" || true
    cat "$artifacts/${1%.png}-inverted.txt"
}

# The taskbar only, inverted: the light text of an orange indicator pill.
ocr_taskbar() { # screenshot
    image_tool taskbar-inverted "$artifacts/$1" "$work/ocr.png"
    tesseract "$work/ocr.png" - -l deu+eng 2> /dev/null > "$artifacts/${1%.png}-taskbar.txt" || true
    cat "$artifacts/${1%.png}-taskbar.txt"
}

# Closes a Flatpak app of guest.
close_app() { # app-id
    as_guest "flatpak kill $1" 2> /dev/null || true
    sleep 2
}

# Starts LocalSend in guest's session and checks that it tells other
# devices the device name as its alias, both in its multicast announcement
# and in the answer of its HTTP API (localsend-probe.py), and that its
# settings still hold that alias afterwards. Screenshot of its window.
localsend_alias_check() { # expected-name screenshot
    local expected=$1 shot=$2 info="" announced="" alias
    local prefs=/var/home/guest/.var/app/org.localsend.localsend_app/data/org.localsend.localsend_app/shared_preferences.json
    [ "$(vm_ssh hostname)" = "$expected" ] || fail "the device name is $(vm_ssh hostname), not ${expected}"
    close_app org.localsend.localsend_app
    vm_ssh "cat > /tmp/goldfish-localsend-probe.py" < "$here/localsend-probe.py"
    # The client certificate the probe presents, as another LocalSend device would.
    [ -f "$work/localsend-client.pem" ] ||
        openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 7 -subj /CN=goldfish-test \
            -keyout "$work/localsend-client.key" -out "$work/localsend-client.pem" 2> /dev/null
    vm_ssh "cat > /tmp/goldfish-localsend-client.pem" < "$work/localsend-client.pem"
    vm_ssh "umask 077; cat > /tmp/goldfish-localsend-client.key" < "$work/localsend-client.key"
    # Listens (as root, in the background) before LocalSend starts and announces itself.
    vm_root "rm -f /run/goldfish-test-announcement.json; setsid -f python3 -I /tmp/goldfish-localsend-probe.py announcement 120 \
        > /run/goldfish-test-announcement.json 2> /run/goldfish-test-announcement.err < /dev/null"
    sleep 2
    in_session goldfish-test-localsend-${shot%.png} flatpak run org.localsend.localsend_app
    for _ in $(seq 24); do
        sleep 5
        info=$(vm_ssh "python3 -I /tmp/goldfish-localsend-probe.py info /tmp/goldfish-localsend-client.pem /tmp/goldfish-localsend-client.key" \
            2>> "$artifacts/${shot%.png}-api.log") && break
        info=""
    done
    echo "LocalSend's API (/api/localsend/v2/info): ${info}"
    [ -n "$info" ] || fail "LocalSend's API did not answer on port 53317"
    sleep 5
    wake_screen
    screenshot "$shot"
    # Only the names of the settings and the two values that matter: the
    # settings hold LocalSend's private key.
    vm_root "cat ${prefs}" | jq '{keys: keys, alias: .["flutter.ls_alias"], whats_new: .["flutter.ls_whats_new"]}' \
        > "$artifacts/${shot%.png}-settings.json" || fail "LocalSend's settings file ${prefs} cannot be read"
    cat "$artifacts/${shot%.png}-settings.json"
    for _ in $(seq 24); do
        announced=$(vm_root "cat /run/goldfish-test-announcement.json")
        [ -n "$announced" ] && break
        vm_root "pgrep -f 'goldfish-localsend-probe.py announcemen[t]'" > /dev/null || break
        sleep 5
    done
    echo "LocalSend's announcement (multicast, port 53317): ${announced}"
    if [ -z "$announced" ]; then
        vm_root "ip -br addr; ip maddr; journalctl -b --no-pager -o cat _UID=1000 | grep -i -E 'discovery|multicast' | tail -n 20" \
            > "$artifacts/${shot%.png}-network.txt" 2>&1 || true
        fail "no LocalSend announcement was seen: $(vm_root "cat /run/goldfish-test-announcement.err") (${shot%.png}-network.txt)"
    fi
    alias=$(json_value .alias "$info")
    [ "$alias" = "$expected" ] || fail "LocalSend's API gives the alias '${alias}', not the device name ${expected}"
    alias=$(json_value .alias "$announced")
    [ "$alias" = "$expected" ] || fail "LocalSend announces the alias '${alias}', not the device name ${expected}"
    alias=$(jq -r .alias "$artifacts/${shot%.png}-settings.json")
    [ "$alias" = "$expected" ] || fail "LocalSend's settings hold the alias '${alias}' after the start, not ${expected}"
    # The window shows the alias in the middle; only noted, the checks above decide.
    if grep -q -F "$expected" <<< "$(ocr "$shot")"; then
        echo "the LocalSend window shows ${expected} (${shot})"
    else
        echo "note: OCR did not find ${expected} on ${shot}; see the screenshot"
    fi
    close_app org.localsend.localsend_app
    vm_root "pkill -f 'goldfish-localsend-probe.py announcemen[t]'; rm -f /run/goldfish-test-announcement.*" || true
}

# At the end, also after a failure: save the journals of the Goldfish units
# and make the artifacts readable for the upload step (QEMU runs as root).
finish() {
    vm_root "journalctl --no-pager -o short-monotonic -u 'goldfish-*' -u gdm.service -u bootc-fetch-apply-updates.timer -u getty@tty1.service -u kmsconvt@tty1.service" \
        > "$artifacts/journal-goldfish.log" 2>&1 || true
    vm_root "journalctl --no-pager -o short-monotonic -b _UID=1000" > "$artifacts/journal-guest.log" 2>&1 || true
    vm_root "coredumpctl --no-pager list" > "$artifacts/coredumps.txt" 2>&1 || true
    # A crash of guest's GNOME Shell after the last login fails the run too.
    local crash_check=0
    (check_shell_crash) || crash_check=1
    sudo chown -R "$(id -u):$(id -g)" "$artifacts" || true
    report_failed_checks
    [ "$crash_check" -eq 0 ] || exit 1
}
trap finish EXIT

reboot_vm() {
    local old
    old=$(boot_id)
    log "restarting the VM"
    vm_root "systemctl reboot" || true
    sleep 10
    wait_for_ssh "$old"
}

# Asks gnome-session in guest's session to restart or power off, with the
# D-Bus call that GNOME Shell's system menu and ArcMenu's power buttons make
# (both call systemActions.js, which calls org.gnome.SessionManager.Reboot
# or .Shutdown without arguments). The call is answered only when the
# session has ended, so it runs in the background and SSH returns at once,
# before the shutdown ends the connection. Prints the VM's clock (seconds
# since 1970) at the request.
session_end_request() { # Reboot|Shutdown
    local requested
    requested=$(as_guest "date +%s.%N; setsid -f timeout 10 gdbus call --session --dest org.gnome.SessionManager \
        --object-path /org/gnome/SessionManager --method org.gnome.SessionManager.$1 > /dev/null 2>&1 < /dev/null" | tail -n 1) || true
    [[ $requested =~ ^[0-9]+\.[0-9]+$ ]] || fail "the request $1 could not be sent in guest's session" >&2
    echo "$requested"
}

# Succeeds if a screenshot shows GNOME's end-session dialog with its
# countdown ("... automatisch in 60 Sekunden ...").
shows_countdown() { # screenshot
    # The dialog is in the middle of the 1920x1080 screen; read on the whole
    # screenshot, its light text on the dimmed desktop is not recognised.
    image_tool enlarge-box "$artifacts/$1" "$work/ocr.png" 660 380 1260 700
    tesseract "$work/ocr.png" - -l deu+eng 2> /dev/null > "$artifacts/${1%.png}-dialog.txt" || true
    grep -q -i automatisch "$artifacts/${1%.png}-dialog.txt"
}

# Seconds from such a request (VM clock) to the moment logind started the
# shutdown or restart, read from the journal of the previous boot after the
# VM is up again. Without the confirmation dialog this is a few seconds;
# with it, at least the 60 seconds of its countdown.
end_request_delay() { # request-time log-file
    local started
    vm_root "journalctl -b -1 --no-pager -o short-unix -u systemd-logind.service; journalctl -b -1 --no-pager -o short-unix _UID=1000 | grep -i -E 'gnome-session|endSession|end session' | tail -n 30" > "$artifacts/$2" || true
    started=$(grep -i -E 'System is (powering down|rebooting)|will (power off|reboot) now' "$artifacts/$2" | head -n 1 | awk '{print $1}')
    [ -n "$started" ] || fail "logind did not log the start of the shutdown or restart (see $2)" >&2
    echo "$started - $1" | bc
}

# Runs only some groups of checks if GOLDFISH_TEST_ONLY lists them (comma
# separated: timers, system, printers, desktop, apps, firefox, office, netdrives,
# classroom, reset, login, stick, layout); all by
# default. The device setup, the first boot, check 1 and the installation
# of the apps (check 16) always run. Meant for trial branches, to save time.
section() { [ -z "${GOLDFISH_TEST_ONLY:-}" ] || [[ ",${GOLDFISH_TEST_ONLY}," == *",$1,"* ]]; }

# --- 1. Registry, update image and disk -----------------------------------

# The VM's port 47100 is in the range from which the runner takes the ports of
# its own connections: without this one of them may hold it when QEMU starts.
sudo sysctl -q -w net.ipv4.ip_local_reserved_ports=47100

log "local registry"
sudo podman run --detach --name registry --publish 5000:5000 docker.io/library/registry:2
for _ in $(seq 30); do curl -sf "http://${registry_host}/v2/" > /dev/null && break; sleep 1; done

if [[ "$image" == localhost/* ]]; then
    # An image only in the runner's container storage: the published image
    # with the branch laid over it (test-server.yml, stick-only.sh).
    log "copying ${image} from the runner's container storage into the local registry"
    sudo skopeo copy --dest-tls-verify=false "containers-storage:${image}" "docker://${registry_host}/${repo}:latest"
else
    log "copying ${image} into the local registry (digests unchanged)"
    skopeo copy --preserve-digests --dest-tls-verify=false \
        "docker://${image}" "docker://${registry_host}/${repo}:latest"
fi
# shellcheck source=signing.sh
source "$here/signing.sh"
signing_new_keys "$work"
signing_sign "${registry_host}/${repo}:latest" "${registry_guest}/${repo}"
sudo podman pull --tls-verify=false "${registry_host}/${repo}:latest"
installed_image="${registry_host}/${repo}:latest"
version=$(sudo podman image inspect --format '{{ index .Labels "org.opencontainers.image.version" }}' "$installed_image")

log "the release of the update channels (.github/promote-image.sh) against the local registry"
# Its :testing is also the channel Test of check 8.
"$here/test-promote.sh" "$registry_host" "$repo" "$version" "$artifacts" | tee "$artifacts/promote.txt" ||
    fail "the release of the update channels (promote.txt)"
pass "$(sed -n 's/^PASS: //p' "$artifacts/promote.txt")"
next_version="${version}-next"
log "version under test: ${version}; update for the test: ${next_version}"

if section system; then
log "building the newer image ${next_version}"
sudo podman build --file "$here/Containerfile.next" \
    --build-arg BASE="$installed_image" --build-arg NEXT_VERSION="$next_version" \
    --tag "${registry_host}/${repo}:next" "$here"
sudo podman build --file "$here/Containerfile.next" \
    --build-arg BASE="$installed_image" --build-arg NEXT_VERSION=2020.1.1.1 \
    --tag "${registry_host}/${repo}:older" "$here"

fi # section system
if section timers; then
log "check 22: the random delays of the update timers follow config/school.env"
# The build writes the timers' settings with build/update-timers.sh. Run it
# in a container of the image under test with a changed school.env: changed
# keys must change the drop-ins, an invalid value must fail with a message.
sed -e 's/^UPDATE_RANDOM_DELAY=.*/UPDATE_RANDOM_DELAY=45min/' \
    -e 's/^APPS_UPDATE_RANDOM_DELAY=.*/APPS_UPDATE_RANDOM_DELAY="1h 30min"/' \
    "$here/../../config/school.env" > "$work/school-changed.env"
sed -e 's/^UPDATE_RANDOM_DELAY=.*/UPDATE_RANDOM_DELAY="two hours"/' \
    "$here/../../config/school.env" > "$work/school-invalid.env"
grep -v '^APPS_UPDATE_RANDOM_DELAY=' "$here/../../config/school.env" > "$work/school-missing.env"
# shellcheck disable=SC2016 # expanded in the container
timer_script='set -e
d=/tmp/root/usr/lib/systemd/system
bash /repo/build/update-timers.sh /work/school-changed.env /tmp/root
cat $d/goldfish-update.timer.d/10-school.conf $d/goldfish-apps-update.timer.d/10-school.conf
for f in invalid missing; do
    if bash /repo/build/update-timers.sh /work/school-$f.env /tmp/root-$f 2> /tmp/err; then
        echo "school-$f.env: accepted"
    else
        echo "school-$f.env: refused: $(cat /tmp/err)"
    fi
done'
sudo podman run --rm -v "$(cd "$here/../.." && pwd):/repo:ro" -v "$work:/work:ro" "$installed_image" \
    bash -c "$timer_script" | tee "$artifacts/update-timers-changed.txt"
grep -qx "RandomizedDelaySec=45min" "$artifacts/update-timers-changed.txt" ||
    fail "a changed UPDATE_RANDOM_DELAY does not change goldfish-update.timer"
grep -qx "RandomizedDelaySec=1h 30min" "$artifacts/update-timers-changed.txt" ||
    fail "a changed APPS_UPDATE_RANDOM_DELAY does not change goldfish-apps-update.timer"
grep -q "school-invalid.env: refused: UPDATE_RANDOM_DELAY='two hours' in config/school.env is not a valid time span" "$artifacts/update-timers-changed.txt" ||
    fail "an invalid UPDATE_RANDOM_DELAY does not fail the build"
grep -q "school-missing.env: refused: APPS_UPDATE_RANDOM_DELAY is not set" "$artifacts/update-timers-changed.txt" ||
    fail "a missing APPS_UPDATE_RANDOM_DELAY does not fail the build"
pass "check 22: changed keys give RandomizedDelaySec=45min and 1h 30min in the timers' drop-ins; an invalid or missing value fails the build with a message (update-timers-changed.txt)"

fi # section timers
if section system; then
# For check 16c: an app source whose HTTPS certificate is not trusted, as
# when a school's web filter inspects encrypted connections and answers
# with a certificate of its own (seen on a real device for dl.flatpark.org).
# The newer image (Containerfile.next) lists a .flatpakref with this URL;
# the VM finds the host at the runner (/etc/hosts below, test only).
log "HTTPS server with an untrusted certificate (untrusted.goldfish.test:8443)"
mkdir -p "$work/untrusted/www"
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=untrusted.goldfish.test" \
    -addext "subjectAltName=DNS:untrusted.goldfish.test" \
    -keyout "$work/untrusted/key.pem" -out "$work/untrusted/cert.pem" 2> /dev/null
python3 - "$work/untrusted" > "$artifacts/untrusted-https-server.log" 2>&1 <<'PY' &
import http.server, os, ssl, sys
d = sys.argv[1]
handler = lambda *a: http.server.SimpleHTTPRequestHandler(*a, directory=os.path.join(d, "www"))
server = http.server.ThreadingHTTPServer(("0.0.0.0", 8443), handler)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(os.path.join(d, "cert.pem"), os.path.join(d, "key.pem"))
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
PY
sleep 1
curl -s -o /dev/null --cacert "$work/untrusted/cert.pem" --resolve untrusted.goldfish.test:8443:127.0.0.1 \
    https://untrusted.goldfish.test:8443/ || fail "the HTTPS server with the untrusted certificate does not answer"
fi # section system
log "installing into a disk image with bootc install to-disk"
truncate -s 30G "$work/disk.raw"
sudo podman run --rm --privileged --pid=host \
    --security-opt label=type:unconfined_t \
    -v /dev:/dev -v /var/lib/containers:/var/lib/containers -v "$work:/output" \
    "$installed_image" \
    bootc install to-disk --via-loopback --generic-image --wipe --filesystem xfs \
    --target-imgref "${registry_guest}/${repo}:latest" \
    --karg console=ttyS0,115200 \
    /output/disk.raw

log "adding the installer's settings and the test registry to the disk"
loop=$(sudo losetup --find --partscan --show "$work/disk.raw")
sudo udevadm settle
root_part=$(sudo blkid --match-token TYPE=xfs --output device "${loop}"p* | head -n 1)
sudo mkdir -p /mnt/goldfish
sudo mount "$root_part" /mnt/goldfish
deploy_etc=$(echo /mnt/goldfish/ostree/deploy/default/deploy/*.0/etc)
stateroot_var=/mnt/goldfish/ostree/deploy/default/var

# Writes a file into the installed system with the SELinux label it would get
# there (the runner has no SELinux, so the label is set by hand).
put_file() { # path mode label content
    sudo install -d "$(dirname "$1")"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$(dirname "$1")"
    printf '%s' "$4" | sudo tee "$1" > /dev/null
    sudo chmod "$2" "$1"
    sudo setfattr -n security.selinux -v "system_u:object_r:$3:s0" "$1"
}

# What the installer will leave for the first boot (see goldfish-apply-setup),
# in a directory only root can read (mode 0700), as the installer must do.
setup_dir=$stateroot_var/lib/goldfish/setup
put_file "$setup_dir/device.json" 0600 var_lib_t '{"version": 1, "room": "test", "number": "01"}'
put_file "$setup_dir/admin.json" 0600 var_lib_t "{\"version\": 1, \"password\": \"${admin_password}\"}"
put_file "$setup_dir/network.json" 0600 var_lib_t '{"version": 1, "wifi": {"ssid": "Goldfish Test", "password": "test-wifi-password"}}'
# The touchpad speed of desktop.json overrides TOUCHPAD_SPEED of school.env
# (check 11b); the mouse speed stays the school's.
put_file "$setup_dir/desktop.json" 0600 var_lib_t '{"version": 1,
  "bookmarks": [{"title": "LernSax", "url": "https://www.lernsax.de"}, {"title": "Example", "url": "https://example.org"}],
  "pointer": {"touchpad_speed": -0.3}}'
put_file "$setup_dir/netdrives.json" 0600 var_lib_t '{"version": 1, "services": [{"name": "Schulserver", "domain": "LOPSGY", "drives": [
  {"name": "Eigene Dateien", "url": "smb://server/{user}$"}, {"name": "Tausch", "url": "davs://cloud.example.org/tausch"}]}]}'
# The school key of the classroom management, made for this run only.
classroom_key=$work/school-key
ssh-keygen -q -t ed25519 -N "" -C goldfish-test -f "$classroom_key"
put_file "$setup_dir/classroom.json" 0600 var_lib_t \
    "$(python3 -c 'import json, sys; print(json.dumps({"version": 1, "private_key": open(sys.argv[1]).read()}))' "$classroom_key")"
sudo chmod 0700 "$stateroot_var/lib/goldfish/setup"
sudo setfattr -n security.selinux -v system_u:object_r:var_lib_t:s0 "$stateroot_var/lib/goldfish"
# SSH for the test only: enable sshd the way "systemctl enable" would.
sudo ln -s /usr/lib/systemd/system/sshd.service "$deploy_etc/systemd/system/multi-user.target.wants/sshd.service"
sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 \
    "$deploy_etc/systemd/system/multi-user.target.wants/sshd.service"
# ... and open its port: a copy of the image's zone goldfish with the service
# ssh in /etc, which firewalld prefers to the one in /usr/lib.
[ -z "$(sudo ls -A "$deploy_etc/firewalld/zones")" ] || fail "the image has firewall zone files in /etc"
zone_with_ssh=$(sed 's|</zone>|  <service name="ssh"/>\n</zone>|' "$here/../../system/usr/lib/firewalld/zones/goldfish.xml")
# sudo for admin, for the test only: on a device admin has no root rights.
put_file "$deploy_etc/sudoers.d/goldfish-test" 0440 etc_t "admin ALL=(ALL) ALL
"
put_file "$deploy_etc/firewalld/zones/goldfish.xml" 0644 firewalld_etc_rw_t "$zone_with_ssh"
put_file "$deploy_etc/containers/registries.conf.d/90-goldfish-test.conf" 0644 etc_t "[[registry]]
location = \"${registry_guest}\"
insecure = true
"
put_file "$deploy_etc/goldfish/update-image" 0644 etc_t "${registry_guest}/${repo}:latest
"
sudo jq -e '.default == [{type: "reject"}]' "$(dirname "$deploy_etc")/usr/share/containers/policy.json" > /dev/null ||
    fail "the image accepts images without a signature (containers-policy.json)"
signing_prepare_disk "$(dirname "$deploy_etc")" "${registry_guest}/${repo}"
# The host of the untrusted app source of check 16c is the runner.
echo "${registry_guest%:*} untrusted.goldfish.test" | sudo tee -a "$deploy_etc/hosts" > /dev/null
# For the picture of a device before its apps are installed (check 20e, as
# without network at the first boot), and so that check 16 finds the
# installation still running also when only some groups of checks run:
# goldfish-apps waits until the test starts it.
for unit in goldfish-apps.service goldfish-apps-update.service; do
    sudo ln -s /dev/null "$deploy_etc/systemd/system/$unit"
    sudo setfattr -h -n security.selinux -v system_u:object_r:systemd_unit_file_t:s0 "$deploy_etc/systemd/system/$unit"
done
sudo umount /mnt/goldfish
sudo losetup --detach "$loop"

if section desktop; then
log "BitLocker test stick (cryptsetup's test images)"
bitlk_commit=edbbabd0b550d8e09050bd516674684cd0c7317a
bitlk_sha256=68bf5669f777668112d497234ebe2166b5feaf0e33b206b095b917f82937bd30
curl --fail --silent --show-error --location --proto =https --proto-redir =https --retry 3 --output "$work/bitlk-images.tar.xz" \
    "https://gitlab.com/cryptsetup/cryptsetup/-/raw/${bitlk_commit}/tests/bitlk-images.tar.xz"
echo "${bitlk_sha256}  $work/bitlk-images.tar.xz" | sha256sum --check --strict -
tar -xJf "$work/bitlk-images.tar.xz" -C "$work" bitlk-images/bitlk-togo-aes-xts-128.img
bitlk_image=$work/bitlk-images/bitlk-togo-aes-xts-128.img
bitlk_password=anaconda # from bitlk-images/images.conf

fi # section desktop
# --- 2. Boot and check -----------------------------------------------------

log "starting the VM (UEFI, 1920x1080)"
ovmf_code=/usr/share/OVMF/OVMF_CODE_4M.fd
cp /usr/share/OVMF/OVMF_VARS_4M.fd "$work/vars.fd"
# Also used to switch the VM on again after it powered itself off (check 25).
start_vm() {
    sudo qemu-system-x86_64 \
        -name goldfish-test -machine q35,accel=kvm -cpu host -smp 4 -m 6144 \
        -drive if=pflash,format=raw,readonly=on,file="$ovmf_code" \
        -drive if=pflash,format=raw,file="$work/vars.fd" \
        -drive file="$work/disk.raw",format=raw,if=virtio,cache=unsafe \
        -netdev user,id=net0,hostfwd=tcp:127.0.0.1:2222-:22,hostfwd=tcp:127.0.0.1:47100-:47100 \
        -device virtio-net-pci,netdev=net0 \
        -device virtio-vga,xres=1920,yres=1080 -display none \
        ${GOLDFISH_TEST_HEADS:+-device virtio-gpu-pci,id=gpu1,xres=1920,yres=1080} \
        -device qemu-xhci,id=xhci \
        -audiodev none,id=snd0 -device intel-hda -device hda-duplex,audiodev=snd0 \
        -serial file:"$artifacts/serial.log" \
        -monitor unix:"$work/monitor.sock",server,nowait \
        -qmp unix:"$work/qmp.sock",server,nowait \
        -pidfile "$work/qemu.pid" -daemonize
}
start_vm
wait_for_ssh

log "first boot: the installer's settings"
vm_ssh "hostname; id admin; cat /etc/os-release | grep -E '^(NAME|PRETTY_NAME|GOLDFISH_VERSION)='"
[ "$(vm_ssh hostname)" = test-01 ] || fail "device name is not test-01"
vm_ssh id -nG admin | grep -qw wheel && fail "admin is in wheel"
vm_root "test ! -e /var/lib/goldfish/setup" || fail "the setup directory with the passwords was not removed"
vm_root "nmcli --get-values connection.id,802-11-wireless.ssid connection show goldfish-wifi" ||
    fail "the Wi-Fi connection is missing"
# The Firefox Flatpak reads its policies from its extension point.
firefox_policy=/var/lib/flatpak/extension/org.mozilla.firefox.systemconfig/x86_64/stable/policies/policies.json
vm_ssh "jq -e '.policies.Bookmarks | length == 2' ${firefox_policy}" > /dev/null ||
    fail "the Firefox bookmarks policy is missing"
pass "device setup from the installer's package applied (name test-01, admin without the group wheel, Wi-Fi, 2 bookmarks)"

log "check 29a: the applied package in /etc/goldfish/config"
vm_root "ls -la /etc/goldfish/config; ls -la /etc/goldfish" | tee "$artifacts/etc-goldfish-config.txt"
for file in device network desktop netdrives; do
    vm_ssh "jq -e .version /etc/goldfish/config/${file}.json" > /dev/null ||
        fail "/etc/goldfish/config/${file}.json is missing or not JSON"
done
[ "$(vm_ssh "jq -r '.room + \"-\" + .number' /etc/goldfish/config/device.json")" = test-01 ] || fail "device.json does not name test-01"
[ "$(vm_root_succeeds "test -e /etc/goldfish/config/admin.json")" = no ] || fail "admin.json was stored"
[ "$(vm_ssh "jq -r '.wifi | has(\"password\")' /etc/goldfish/config/network.json")" = false ] ||
    fail "network.json was stored with the Wi-Fi password"
[ "$(vm_ssh "jq -r .wifi.ssid /etc/goldfish/config/network.json")" = "Goldfish Test" ] ||
    fail "network.json was not stored with its Wi-Fi name"
[ "$(vm_root_succeeds "grep -r -q -F -e ${admin_password} -e test-wifi-password /etc/goldfish /var/lib/goldfish")" = no ] ||
    fail "a password of admin.json or network.json is stored in /etc/goldfish or /var/lib/goldfish"
[ "$(vm_root_succeeds "test -e /etc/goldfish/device.env")" = no ] || fail "/etc/goldfish/device.env (version 1) was written"
# The network drive tool runs in the users' sessions: guest must read it.
[ "$(vm_ssh stat -c %a /etc/goldfish/config/netdrives.json)" = 644 ] || fail "netdrives.json is not mode 644"
[ "$(as_guest "jq -r '.services[0].drives[0].url' /etc/goldfish/config/netdrives.json")" = 'smb://server/{user}$' ] ||
    fail "guest cannot read netdrives.json"
pass "check 29: device, network, desktop and netdrives.json are in /etc/goldfish/config; netdrives.json is readable by guest; network.json without the Wi-Fi password, no admin.json and no password stored, the setup directory is gone (etc-goldfish-config.txt)"
# With netdrives.json, My files (netdrives/) opens its sign-in window at every
# session start. The checks run as a device without it: the file is kept
# aside in /root and only put back for reading the stick in check 14a;
# check 30 (section netdrives) places its own. The window of this first
# session is closed at check 1.
vm_root "mv /etc/goldfish/config/netdrives.json /root/netdrives.json.firstboot"

if section system; then
log "check 7a: boot menu password from ADMIN_PASSWORD"
grub_user_cfg=$(vm_root "stat -c '%a %U' /boot/grub2/user.cfg && cat /boot/grub2/user.cfg") ||
    fail "/boot/grub2/user.cfg is missing"
grep -q '^600 root$' <<< "$grub_user_cfg" || fail "/boot/grub2/user.cfg is not mode 600, owned by root"
grep -q '^GRUB2_PASSWORD=grub\.pbkdf2\.sha512\.200000\.[0-9A-F]*\.[0-9A-F]*$' <<< "$grub_user_cfg" ||
    fail "/boot/grub2/user.cfg holds no PBKDF2 password hash with 200000 rounds"
vm_root "grep -r -A 7 '01_users' /boot/grub2 --include='*.cfg'" | tee "$artifacts/grub-users.cfg" | grep -q 'password_pbkdf2 root' ||
    fail "the boot menu configuration does not load user.cfg"
grub_hash_1=$(grep '^GRUB2_PASSWORD=' <<< "$grub_user_cfg")
pass "check 7: /boot/grub2/user.cfg has a PBKDF2 hash (200000 rounds) of the admin password (mode 600), and grub.cfg loads it for the superuser root"

fi # section system
log "check 1: automatic login of guest"
wait_for_desktop
vm_root "systemctl --user --machine=guest@.host stop goldfish-netdrives.service" || true
sleep 20
screenshot desktop-1.png
pass "check 1: guest is logged in automatically into a graphical (Wayland) session"

# Check 31 (goldfish-home-folders): only Downloads among the standard
# folders of guest, with the note. The login has run xdg-user-dirs-update
# (and xdg-user-dirs-gtk-update, if installed) by now.
# home_folders_check LABEL TEXT: the folders, the files of .config and the
# note, whose text must contain TEXT.
home_folders_check() {
    local dirs listing
    dirs=$(as_guest "for d in DESKTOP DOCUMENTS DOWNLOAD MUSIC PICTURES PUBLICSHARE TEMPLATES VIDEOS; do echo \"\$d=\$(xdg-user-dir \$d)\"; done")
    echo "$dirs" | tee "$artifacts/home-folders-$1.txt"
    as_guest "cat ~/.config/user-dirs.dirs ~/.config/gtk-3.0/bookmarks; ls -la ~ ~/Downloads" | tee -a "$artifacts/home-folders-$1.txt"
    grep -qx "DOWNLOAD=/var/home/guest/Downloads" <<< "$dirs" || fail "Downloads is not guest's download folder (home-folders-$1.txt)"
    # Pictures and Videos are Downloads: screenshots and screen recordings.
    grep -qx "PICTURES=/var/home/guest/Downloads" <<< "$dirs" && grep -qx "VIDEOS=/var/home/guest/Downloads" <<< "$dirs" ||
        fail "Pictures and Videos of guest are not Downloads (home-folders-$1.txt)"
    [ "$(grep -c "=/var/home/guest/\?$" <<< "$dirs")" = 5 ] ||
        fail "not every other standard folder of guest is the home itself (home-folders-$1.txt)"
    listing=$(vm_root "ls -A /var/home/guest")
    for name in Desktop Schreibtisch Documents Dokumente Music Musik Pictures Bilder Public Öffentlich Templates Vorlagen Videos Projects Projekte; do
        grep -qx "$name" <<< "$listing" && fail "guest's home has the folder ${name} after the login (home-folders-$1.txt)"
    done
    [ "$(as_guest "cat ~/.config/gtk-3.0/bookmarks")" = "file:///var/home/guest/Downloads" ] ||
        fail "the bookmarks of Files are not only Downloads (home-folders-$1.txt)"
    vm_root "test -f '/var/home/guest/Downloads/0 BITTE LESEN.txt'" || fail "the note '0 BITTE LESEN.txt' is not in Downloads"
    [ "$(vm_root "stat -c %U '/var/home/guest/Downloads/0 BITTE LESEN.txt'")" = guest ] || fail "the note does not belong to guest"
    vm_root "cat '/var/home/guest/Downloads/0 BITTE LESEN.txt'" | tee "$artifacts/home-folders-note-$1.txt" | grep -q "$2" ||
        fail "the note does not mention '$2' (home-folders-note-$1.txt)"
    grep -q "bei jedem Abmelden und Neustart geleert" "$artifacts/home-folders-note-$1.txt" || fail "the note does not say that the folder is emptied"
}
log "check 31a: only Downloads among the standard folders, with the note (netdrives.json at this boot)"
home_folders_check first-boot "Meine Dateien"
# The note sorts before ordinary file names in Files (Nautilus sorts by
# GLib's collation key for file names, in the system language). Names that
# start with punctuation and a digit, such as "(1) Bild.png", come before
# any name (README, "How a device works"); they are not in this list.
order=$(vm_ssh "python3 -I -c 'import locale, gi; locale.setlocale(locale.LC_ALL, \"\"); from gi.repository import GLib
names = [\"0 BITTE LESEN.txt\", \"Arbeitsblatt.pdf\", \"Arbeitsblatt (1).pdf\", \"aaa.txt\", \"2026-03-01 Klassenfahrt.pdf\", \"1.jpg\", \"_Entwurf.odt\", \"Ärger.txt\", \"Bildschirmfoto vom 2026-12-17.png\"]
print(sorted(names, key=lambda n: GLib.utf8_collate_key_for_filename(n, -1))[0])'" | tail -n 1)
[ "$order" = "0 BITTE LESEN.txt" ] || fail "the note does not sort before ordinary names in Files (first: ${order})"
# Files with the new sidebar and the note (picture for the website too).
mkdir -p "$artifacts/site-shots"
wake_screen
in_session goldfish-test-files nautilus --new-window /var/home/guest/Downloads
sleep 10
screenshot files-downloads.png
cp "$artifacts/files-downloads.png" "$artifacts/site-shots/files-downloads.png"
ocr files-downloads.png > /dev/null
grep -q "LESEN" "$artifacts/files-downloads.txt" || fail "Files does not show the note (files-downloads.png)"
grep -q "Lokaler Ordner" "$artifacts/files-downloads.txt" || fail "Files does not name the home folder Lokaler Ordner (files-downloads.png)"
grep -q "Persönlicher Ordner" "$artifacts/files-downloads.txt" && fail "Files still shows Persönlicher Ordner (files-downloads.png)"
for name in Dokumente Bilder Musik Videos; do
    grep -qw "$name" "$artifacts/files-downloads.txt" && fail "Files shows ${name} in its sidebar (files-downloads.png)"
done
as_guest "nautilus -q 2> /dev/null || pkill -u guest -x nautilus" || true
pass "check 31a: guest has only Downloads among its standard folders (Pictures and Videos are Downloads, the others the home itself, no such folder after the login, only Downloads bookmarked); the note '0 BITTE LESEN.txt' in German names Meine Dateien and sorts first; Files shows it and names the home folder Lokaler Ordner in its sidebar and path bar (home-folders-first-boot.txt, files-downloads.png)"
# Shift+Print: GNOME Shell saves a screenshot of the whole screen at once,
# to <Pictures>/Bildschirmfotos.
wake_screen
press shift-print
sleep 5
shot=$(vm_root "find /var/home/guest -name '*.png' -newer '/var/home/guest/Downloads/0 BITTE LESEN.txt' -path '*Bildschirmfotos*'" | head -n 1)
echo "screenshot of guest: ${shot}"
[ "${shot%/*}" = "/var/home/guest/Downloads/Bildschirmfotos" ] ||
    fail "GNOME's screenshot did not land in Downloads/Bildschirmfotos (${shot:-none})"
vm_root "rm -rf /var/home/guest/Downloads/Bildschirmfotos"
pass "check 31a: a screenshot (Shift+Print) of guest lands in Downloads/Bildschirmfotos"

# --- Stage 4: installing the apps at the first boot ---------------------------

if section firefox; then
    log "check 20e: a device before its apps are installed (no browser yet)"
    vm_ssh "flatpak info --system org.mozilla.firefox" > /dev/null 2>&1 && fail "Firefox is installed although goldfish-apps did not run yet"
    wake_screen
    screenshot no-apps-desktop.png
    press meta_l
    sleep 3
    screenshot no-apps-startmenu.png
    press esc
    as_guest "gio open https://example.org" > "$artifacts/no-apps-open-link.txt" 2>&1 || true
    cat "$artifacts/no-apps-open-link.txt"
    pass "check 20e: before goldfish-apps has installed the apps there is no browser: taskbar and start menu without Firefox (no-apps-desktop.png, no-apps-startmenu.png), opening a link gives: $(head -c 200 "$artifacts/no-apps-open-link.txt")"
fi # section firefox
vm_root "rm /etc/systemd/system/goldfish-apps.service /etc/systemd/system/goldfish-apps-update.service &&
    systemctl daemon-reload && systemctl start --no-block goldfish-apps.service &&
    systemctl restart goldfish-apps-update.timer"

# GOLDFISH_TEST_SKIP_APPS: check 16 is left out (classroom-blocks-fast-test.sh: the
# apps are not what it tests, and their installation goes on meanwhile).
if [ -z "${GOLDFISH_TEST_SKIP_APPS:-}" ]; then
log "check 16: goldfish-apps installs the apps of the list at the first boot"
app_entries=$(vm_ssh "sed -e 's/#.*//' -e 's/[[:space:]]//g' /usr/share/goldfish/flatpaks.list | grep -v '^\$'")
app_count=$(wc -l <<< "$app_entries")
echo "$app_entries"
# Interrupted installation: once two apps are in, the service is killed the
# hard way (like a power cut). systemd starts it again a minute later, and
# it must continue with the apps that are still missing.
deadline=$((SECONDS + 1800))
until [ "$(vm_root "jq '.installed | length' /var/lib/goldfish/apps-state.json 2> /dev/null || echo 0")" -ge 2 ]; do
    [ $SECONDS -lt $deadline ] || fail "goldfish-apps did not install two apps within 30 minutes"
    [ "$(vm_ssh systemctl is-failed goldfish-apps.service || true)" != failed ] || fail "goldfish-apps.service failed"
    sleep 5
done
vm_root "cat /var/lib/goldfish/apps-state.json"
installed_before=$(vm_root "jq -r '.installed[]' /var/lib/goldfish/apps-state.json")
kill_time=$(vm_ssh date +%s)
vm_root "systemctl kill --signal=SIGKILL goldfish-apps.service"
sleep 3
vm_ssh "systemctl show goldfish-apps.service --property=ActiveState,SubState,Result"
[ "$(vm_ssh systemctl show goldfish-apps.service --property=SubState --value)" = auto-restart ] ||
    fail "goldfish-apps.service is not waiting to restart after it was killed"
log "killed goldfish-apps after: $(tr '\n' ' ' <<< "$installed_before")"

# The restarted run updates the notification of this boot. The screenshot
# shows it in GNOME's notification list (Super+V), as guest would open it.
# (The killed run may have notified in the same second as the kill, so the
# restart is awaited first.)
deadline=$((SECONDS + 300))
until [ "$(vm_ssh systemctl show goldfish-apps.service --property=NRestarts --value)" -ge 1 ] &&
    restart_time=$(vm_ssh "systemctl show goldfish-apps.service --property=ExecMainStartTimestamp --value | xargs -I{} date -d {} +%s") &&
    vm_root "journalctl --no-pager -o cat -u goldfish-apps.service --since=@${restart_time} | grep -q '^Notified guest'"; do
    [ $SECONDS -lt $deadline ] || fail "goldfish-apps did not restart and notify guest within 5 minutes"
    sleep 2
done
press meta_l-v
sleep 2
screenshot apps-notification.png
press esc
# What the restarted run told guest, from its journal: a progress
# notification ("3 von 14: ...", in German). The screenshot is evidence
# only: when the remaining apps install quickly, the final notification has
# already replaced the progress one when it is taken.
vm_root "journalctl --no-pager -o cat -u goldfish-apps.service --since=@${restart_time} | grep '^Notified guest'" |
    tee "$artifacts/apps-notification-journal.txt"
grep -q -E '^Notified guest: .*: [0-9]+ von [0-9]+: ' "$artifacts/apps-notification-journal.txt" ||
    fail "the restarted goldfish-apps did not send guest a progress notification in German (apps-notification-journal.txt)"
notification_text=$(ocr apps-notification.png)
grep -q -z -E "Goldfish OS.*([0-9]+ von [0-9]+: |Alle Apps sind installiert)" <<< "$notification_text" ||
    echo "note: OCR did not read the notification on apps-notification.png; see the screenshot"
[ "$(vm_ssh systemctl show goldfish-apps.service --property=NRestarts --value)" -ge 1 ] ||
    fail "goldfish-apps.service was not restarted"
pass "check 16: after a hard kill systemd restarted goldfish-apps, which notified guest of its progress in German (apps-notification-journal.txt, apps-notification.png)"

# Waiting for the end; then the final notification in the notification list.
deadline=$((SECONDS + 2700))
until vm_root "journalctl --no-pager -o cat -u goldfish-apps.service --since=@${kill_time} | grep -q 'apps of the list are installed'"; do
    [ $SECONDS -lt $deadline ] || fail "goldfish-apps did not finish within 45 minutes"
    sleep 5
done
sleep 5
press meta_l-v
sleep 2
screenshot apps-installed.png
press esc
vm_root "journalctl --no-pager -o cat -u goldfish-apps.service" > "$artifacts/goldfish-apps.log"
grep -q "^All ${app_count} apps of the list are installed." "$artifacts/goldfish-apps.log" ||
    fail "goldfish-apps did not report all ${app_count} apps as installed"
grep -q "^Notified guest: Apps installiert: Alle Apps sind installiert und bereit." "$artifacts/goldfish-apps.log" ||
    fail "guest was not told (in German) that the apps are installed"
[ "$(vm_ssh systemctl is-active goldfish-apps.service || true)" != failed ] || fail "goldfish-apps.service failed"
# Resumed, not started again: the apps installed before the kill were not
# installed a second time.
for app in $installed_before; do
    [ "$(grep -c "^+ flatpak install .*${app}\$" "$artifacts/goldfish-apps.log")" -le 1 ] ||
        fail "${app} was installed again after the restart"
done
pass "check 16: all ${app_count} entries installed; the restart continued with the missing apps; final notification in German (apps-installed.png)"

apps_state=$(vm_root "cat /var/lib/goldfish/apps-state.json")
app_ids=()
while read -r entry; do
    if [[ "$entry" == *://* ]]; then
        app_ids+=("$(jq -r --arg url "$entry" '.refs[$url]' <<< "$apps_state")")
    else
        app_ids+=("$entry")
    fi
done <<< "$app_entries"
echo "app IDs: ${app_ids[*]}"
for app in "${app_ids[@]}"; do
    vm_ssh "flatpak info --system ${app} > /dev/null" || fail "${app} is not installed system-wide"
done
# Disabled remotes are not listed; the filter column shows "-" without a filter.
remotes=$(vm_ssh "flatpak remotes --system --columns=name,filter")
echo "$remotes"
awk '$1 == "flathub"' <<< "$remotes" | grep -q . || fail "the Flathub remote is missing or disabled"
[ "$(awk '$1 == "flathub" {print $2}' <<< "$remotes")" = - ] || fail "the Flathub remote has a filter"
! grep -q "^fedora" <<< "$remotes" || fail "Fedora's Flatpak remote is configured"
flatpak_langs=$(vm_ssh "flatpak config --system --get languages")
expected_langs=$(school_value LANGUAGES | tr -d '[:space:]' | tr ',' '\n' | sed 's/_.*//' | awk '!seen[$0]++' | paste -s -d ';')
[ "$flatpak_langs" = "$expected_langs" ] || fail "Flatpak languages are '${flatpak_langs}', expected '${expected_langs}'"
vm_ssh "flatpak override --system --show app.concat.editor" | tee "$artifacts/concat-override.txt" | grep -q "^filesystems=.*home" ||
    fail "Concat has no home folder override"
vm_ssh "flatpak info --system org.gtk.Gtk3theme.adw-gtk3" > /dev/null || fail "the adw-gtk3 theme for Flatpak apps is missing"
pass "check 16: every app is installed system-wide; Flathub without a filter, no Fedora remote; languages ${flatpak_langs}; Concat override filesystems=home"
# Size of the first-boot installation, for the README: what the device
# received over the network since boot (apps, plus anything else at that time)
# and what the apps and runtimes take on the disk.
vm_root "flatpak list --system --app --columns=application,branch,size; echo; flatpak list --system --runtime --columns=application,branch,size" |
    tee "$artifacts/flatpak-sizes.txt"
rx_bytes=$(vm_root "cat /sys/class/net/\$(ip -o route get 1.1.1.1 | sed -n 's/.* dev \\([^ ]*\\).*/\\1/p')/statistics/rx_bytes" || echo 0)
flatpak_disk=$(vm_root "du -sxb /var/lib/flatpak | cut -f1" || echo 0)
image_runs=$(vm_root "journalctl -b --no-pager -o cat -u goldfish-update.service | grep -c '^Checking '" || true)
df_root=$(vm_root "df -B1 --output=used,size /sysroot | tail -n 1" || echo "0 0")
echo "received since boot: ${rx_bytes} bytes (image update runs so far: ${image_runs}); /var/lib/flatpak: ${flatpak_disk} bytes; /sysroot used and size: ${df_root}" |
    tee "$artifacts/first-boot-size.txt"
pass "check 16: first boot received $((rx_bytes / 1000000)) MB (image update runs so far: ${image_runs}); apps and runtimes use $((flatpak_disk / 1000000)) MB on the disk; disk used $(awk '{printf "%d MB of %d MB", $1/1e6, $2/1e6}' <<< "$df_root") (first-boot-size.txt, flatpak-sizes.txt)"

[ "$(vm_ssh systemctl is-enabled goldfish-apps-update.timer)" = enabled ] &&
    [ "$(vm_ssh systemctl is-active goldfish-apps-update.timer)" = active ] || fail "goldfish-apps-update.timer is not active"
vm_ssh "systemctl show goldfish-apps-update.timer --property=TimersCalendar --value" | grep -q -E "OnCalendar=(daily|\*-\*-\* 00:00:00)" ||
    fail "goldfish-apps-update.timer is not daily"
vm_ssh "systemctl list-timers goldfish-apps-update.timer --all"
vm_root "systemctl start goldfish-apps-update.service" || fail "goldfish-apps-update.service failed"
vm_root "journalctl -b --no-pager -o cat -u goldfish-apps-update.service" | tee "$artifacts/goldfish-apps-update.log" |
    grep -q "^+ flatpak update --system --noninteractive -y" || fail "the daily update did not run flatpak update"
pass "check 16: goldfish-apps-update.timer is active (daily); a run of the update service succeeds"

log "check 16: the apps for admin"
admin_apps=$(vm_ssh "flatpak list --app --columns=application")
for app in "${app_ids[@]}"; do
    [[ "$app" == org.gtk.Gtk3theme.* ]] && continue
    grep -qx "$app" <<< "$admin_apps" || fail "admin does not see ${app}"
    vm_ssh "flatpak run --command=true ${app}" || fail "admin cannot run ${app}"
done
pass "check 16: admin sees and can run every app"
vm_root "firewall-cmd --info-zone=P2P-WiFi-Display" | tee "$artifacts/firewall-p2p.txt" | grep -q "7236/tcp" ||
    fail "the firewall zone of Network Displays is missing"
pass "check 16: the firewall zone P2P-WiFi-Display of Network Displays exists (only used for Wi-Fi Direct connections)"
fi # GOLDFISH_TEST_SKIP_APPS

if section desktop; then
# --- Stage 3: desktop and language -------------------------------------------

log "check 10: language, keyboard and time zone"
languages=$(school_value LANGUAGES)
keymap=$(school_value KEYMAP)
timezone=$(school_value TIMEZONE)
# KEYMAP is "layout" or "layout-variant" (see build/keyboard.sh); GNOME names
# the input source "layout+variant".
xkb_layout=${keymap%%-*}
xkb_variant=""
[ "$xkb_layout" = "$keymap" ] || xkb_variant=${keymap#*-}
gnome_source=${xkb_layout}${xkb_variant:++${xkb_variant}}
IFS=, read -r -a langs <<< "${languages//[[:space:]]/}"
system_lang=${langs[0]}
vm_ssh LC_ALL=C.UTF-8 localectl status | tee "$artifacts/localectl.txt"
grep -q "System Locale: LANG=${system_lang}[_.]" "$artifacts/localectl.txt" ||
    fail "the system language is not ${system_lang}"
grep -q "X11 Layout: ${xkb_layout}\$" "$artifacts/localectl.txt" || fail "the keyboard layout is not ${xkb_layout}"
if [ -n "$xkb_variant" ]; then
    grep -q "X11 Variant: ${xkb_variant}\$" "$artifacts/localectl.txt" || fail "the keyboard variant is not ${xkb_variant}"
fi
grep -q "VC Keymap: [a-z]" "$artifacts/localectl.txt" || fail "the console has no keymap"
vm_ssh timedatectl
[ "$(vm_ssh timedatectl show --property=Timezone --value)" = "$timezone" ] || fail "the time zone is not ${timezone}"
pass "check 10: system language ${system_lang}, keyboard ${keymap} (layout ${xkb_layout}${xkb_variant:+, variant ${xkb_variant}}), time zone ${timezone}"

# The session of guest: its AccountsService data is reset at every boot, so
# the language must come from the system default.
# shellcheck disable=SC2016 # expanded in the VM
shell_lang=$(vm_root 'pid=$(pgrep -u guest -x gnome-shell | head -n 1); tr "\0" "\n" < "/proc/${pid}/environ" | sed -n "s/^LANG=//p"')
manager_lang=$(vm_root "systemctl --user --machine=guest@.host show-environment" | sed -n 's/^LANG=//p')
echo "GNOME Shell of guest: LANG=${shell_lang}; user manager of guest: LANG=${manager_lang}"
[[ "$shell_lang" == "${system_lang}"[_.]* ]] || fail "guest's session runs with LANG=${shell_lang}"
[[ "$manager_lang" == "${system_lang}"[_.]* ]] || fail "guest's apps start with LANG=${manager_lang}"
pass "check 10: guest's session and the apps it starts use ${shell_lang}"

# The home folder label "Lokaler Ordner" (build/home-label): LANGUAGE names
# the variant <lang>@goldfish first, for guest's session and its apps only;
# gettext takes the label from it and every other message from the language.
manager_language=$(vm_root "systemctl --user --machine=guest@.host show-environment" | sed -n 's/^LANGUAGE=//p')
# shellcheck disable=SC2016 # expanded in the VM
admin_language=$(vm_ssh 'bash -l -c "echo \${LANGUAGE-unset}"')
# shellcheck disable=SC2016 # expanded in the VM
english_language=$(vm_root 'runuser -u guest -- env -i LANG=en_US.UTF-8 sh -c ". /etc/profile.d/goldfish-home-label.sh; echo \${LANGUAGE-unset}"')
echo "LANGUAGE: guest's user manager ${manager_language:-unset}; admin ${admin_language}; guest in English ${english_language}"
[ "$manager_language" = "${system_lang%%_*}@goldfish:${manager_lang%%.*}" ] ||
    fail "guest's apps start with LANGUAGE=${manager_language:-unset}, not ${system_lang%%_*}@goldfish:${manager_lang%%.*}"
[ "$admin_language" = unset ] || fail "admin's login shell has LANGUAGE=${admin_language}"
[ "$english_language" = "en@goldfish:en_US" ] || fail "an English session of guest would get LANGUAGE=${english_language}"
labels=$(vm_ssh "python3 -I -c 'import ctypes, os
libc = ctypes.CDLL(\"libc.so.6\"); libc.dgettext.restype = ctypes.c_char_p; libc.setlocale.restype = ctypes.c_char_p
for lang, language in ((\"${manager_lang}\", \"${manager_language}\"), (\"en_US.UTF-8\", \"en@goldfish:en_US\")):
    os.environ[\"LANG\"], os.environ[\"LANGUAGE\"] = lang, language
    libc.setlocale(6, b\"\")
    print(\"|\".join(libc.dgettext(d, m).decode() for d, m in ((b\"nautilus\", b\"Home\"), (b\"gtk40\", b\"Home\"), (b\"nautilus\", b\"Trash\"), (b\"gtk40\", b\"_Cancel\"))))'")
echo "$labels" | tee "$artifacts/home-label.txt"
[ "$(sed -n 1p <<< "$labels")" = "Lokaler Ordner|Lokaler Ordner|Papierkorb|_Abbrechen" ] ||
    fail "gettext with guest's LANGUAGE does not give the home label and German otherwise (home-label.txt)"
[ "$(sed -n 2p <<< "$labels")" = "Local folder|Local folder|Trash|_Cancel" ] ||
    fail "gettext in English does not give the home label Local folder and English otherwise (home-label.txt)"
pass "check 10: guest's session has LANGUAGE=${manager_language}: Files and GTK name the home folder Lokaler Ordner, everything else stays German; in English Local folder; admin keeps the system's labels (home-label.txt)"

for lang in "${langs[@]}"; do
    base=${lang%%_*}
    vm_ssh "locale -a | grep -q -i '^${lang}[_.]'" || fail "no locale for ${lang}"
    vm_ssh "rpm -qa 'langpacks-${base}*' | grep -q ." || fail "no language packs for ${lang}"
    vm_ssh "rpm -q hunspell-${base}" || fail "no dictionary for ${lang}"
    if [ "$base" != en ]; then
        vm_ssh "ls /var/lib/flatpak/runtime/org.mozilla.firefox.Locale/x86_64/stable/active/files/${base}/langpack-${base}*@firefox.mozilla.org.xpi" ||
            fail "no Firefox language pack for ${lang} (org.mozilla.firefox.Locale)"
    fi
done
pass "check 10: languages ${langs[*]} installed (locale, language packs, dictionary, Firefox)"

log "check 11: taskbar and start menu"
for uuid in $desktop_start_extensions; do
    info=$(as_guest "env LC_ALL=C.UTF-8 gnome-extensions info ${uuid}")
    echo "$info"
    grep -q "State: ACTIVE" <<< "$info" || fail "${uuid} is not active in guest's session"
done
pass "check 11: Dash to Panel, ArcMenu and goldfish-desktop-start are ACTIVE in guest's session"

# Every key in the image's lock list must refuse a write by guest; an
# unlocked key must accept one (control).
vm_ssh "cat > /tmp/goldfish-lock-check.sh" <<'SH'
failed=0
for key in $(grep -h -v -e '^#' -e '^[[:space:]]*$' /etc/dconf/db/guest.d/locks/*); do
    value=$(dconf read "$key")
    if [ -z "$value" ]; then
        echo "no value: ${key}"
        failed=1
    elif dconf write "$key" "$value" 2> /dev/null; then
        echo "WRITABLE: ${key}"
        failed=1
    else
        echo "locked: ${key} = ${value}"
    fi
done
if dconf write /org/gnome/desktop/interface/gtk-theme "'adw-gtk3'"; then
    echo "unlocked (control): /org/gnome/desktop/interface/gtk-theme can be written"
    dconf reset /org/gnome/desktop/interface/gtk-theme
else
    echo "control write failed"
    failed=1
fi
exit "$failed"
SH
as_guest "bash /tmp/goldfish-lock-check.sh" || fail "guest can change a locked setting"
# Another dconf profile (DCONF_PROFILE, as a user could set it) does not help:
# dconf reads /run/dconf/user/<uid> first.
[ "$(vm_ssh readlink /run/dconf/user/1000)" = /etc/dconf/profile/guest ] || fail "guest has no mandatory dconf profile"
escape=$(as_guest "DCONF_PROFILE=user gsettings writable org.gnome.desktop.screensaver lock-enabled; DCONF_PROFILE=user gsettings get org.gnome.desktop.screensaver lock-enabled")
echo "guest with DCONF_PROFILE=user: ${escape//$'\n'/ }"
[ "$escape" = "false
false" ] || fail "guest escapes the locks with DCONF_PROFILE=user"
as_guest "gnome-extensions disable dash-to-panel@jderose9.github.com" || true
# GNOME Shell turns the extension back on, which rebuilds the taskbar; while
# it does, gnome-extensions may not reach the Shell. Ask up to 30 seconds.
taskbar_state=unknown
for _ in $(seq 10); do
    sleep 3
    taskbar_state=$(as_guest "env LC_ALL=C.UTF-8 gnome-extensions info dash-to-panel@jderose9.github.com" 2>&1 | sed -n 's/^ *State: //p' || true)
    [ -n "$taskbar_state" ] && break
done
echo "Dash to Panel after guest tried to switch it off: ${taskbar_state:-no answer}"
[ "$taskbar_state" = ACTIVE ] || fail "guest could switch off Dash to Panel"
pass "check 11: guest cannot change the locked settings (not even with DCONF_PROFILE=user) or switch off the taskbar"

# The admin account reads the normal profile "user" (no /run/dconf/user file
# of its own): GNOME's lock screen, nothing locked. Read the way the admin's
# own programs do (dconf needs no session for reading); a graphical admin
# session is not started by the test.
admin_dconf=$(vm_ssh "test ! -e /run/dconf/user/\$(id -u) && gsettings get org.gnome.desktop.screensaver lock-enabled &&
    gsettings writable org.gnome.desktop.screensaver lock-enabled &&
    gsettings get org.gnome.desktop.lockdown disable-lock-screen &&
    gsettings writable org.gnome.desktop.background picture-uri &&
    gsettings get org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type") || fail "could not read admin's settings"
echo "admin: ${admin_dconf//$'\n'/ }"
[ "$admin_dconf" = "true
true
false
true
'nothing'" ] || fail "admin has no lock screen, or a setting is locked for admin"
pass "check 11: admin keeps the lock screen (lock-enabled true and writable), the wallpaper is not locked for admin, no suspend on mains power"

settings=$(as_guest "gsettings get org.gnome.desktop.wm.preferences button-layout; gsettings get org.gnome.desktop.interface gtk-theme; gsettings get org.gnome.desktop.interface enable-hot-corners; gsettings get org.gnome.desktop.screensaver lock-enabled; gsettings get org.gnome.desktop.peripherals.touchpad tap-to-click; gsettings get org.gnome.desktop.background picture-uri; gsettings get org.gnome.desktop.input-sources sources; gsettings get org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type")
echo "$settings"
[ "$settings" = "'appmenu:minimize,maximize,close'
'adw-gtk3'
false
false
true
'file:///run/goldfish/wallpaper.jpg'
[('xkb', '${gnome_source}')]
'nothing'" ] || fail "the desktop settings of guest are not the defaults"
[ "$(vm_ssh readlink /run/goldfish/wallpaper.jpg)" = /usr/share/goldfish/wallpaper.jpg ] ||
    fail "the wallpaper is not the default from the image"
pass "check 11: window buttons, adw-gtk3, no hot corner, no lock screen, tap-to-click, wallpaper from the image, keyboard ${gnome_source}, no suspend on mains power"

log "check 11b: pointer speeds from school.env (TOUCHPAD_SPEED, MOUSE_SPEED) and desktop.json"
# The state of the mouse and touchpad settings in guest's session, for
# the record (which are set, which are locked).
# shellcheck disable=SC2016 # expanded in the VM
as_guest 'for schema in org.gnome.desktop.peripherals.touchpad org.gnome.desktop.peripherals.mouse; do
    for key in $(gsettings list-keys $schema); do
        echo "$schema $key $(gsettings get $schema $key) writable=$(gsettings writable $schema $key)"
    done
done' | sort > "$artifacts/pointer-settings.txt"
cat "$artifacts/pointer-settings.txt"
# The build writes the speeds with build/pointer-speed.sh. Run it on the
# device with a school.env that sets them: guest's running session must
# get them; then the device's own state is put back.
vm_ssh "cat > /tmp/goldfish-pointer-speed.sh" < "$here/../../build/pointer-speed.sh"
printf '%s\n' 'TOUCHPAD_SPEED=0.4' 'MOUSE_SPEED="-0.5"' | vm_ssh "cat > /tmp/goldfish-pointer.env"
printf '%s\n' 'TOUCHPAD_SPEED=1.5' | vm_ssh "cat > /tmp/goldfish-pointer-invalid.env"
vm_root "bash /tmp/goldfish-pointer-speed.sh /tmp/goldfish-pointer.env / && dconf update"
sleep 2
speeds=$(as_guest "gsettings get org.gnome.desktop.peripherals.touchpad speed; gsettings get org.gnome.desktop.peripherals.mouse speed")
echo "$speeds"
pointer_invalid=$(vm_root "bash /tmp/goldfish-pointer-speed.sh /tmp/goldfish-pointer-invalid.env /tmp/goldfish-pointer-root 2>&1 && echo accepted || echo refused")
echo "$pointer_invalid"
vm_root "rm -rf /etc/dconf/db/guest.d/50-goldfish-pointer /tmp/goldfish-pointer* && dconf update"
sleep 2
speeds_after=$(as_guest "gsettings get org.gnome.desktop.peripherals.touchpad speed; gsettings get org.gnome.desktop.peripherals.mouse speed")
# The touchpad speed of the device's desktop.json (-0.3) wins over
# TOUCHPAD_SPEED; the mouse speed is the school's.
[ "$speeds" = "-0.29999999999999999
-0.5" ] || [ "$speeds" = "-0.3
-0.5" ] || fail "the pointer speeds of desktop.json and school.env did not arrive in guest's session (${speeds//$'\n'/ })"
if ! grep -q "TOUCHPAD_SPEED='1.5' in config/school.env is not a number from -1.0 to 1.0" <<< "$pointer_invalid" ||
    ! grep -q refused <<< "$pointer_invalid"; then
    fail "an invalid TOUCHPAD_SPEED does not fail the build"
fi
[ "$speeds_after" = "-0.29999999999999999
0.0" ] || [ "$speeds_after" = "-0.3
0.0" ] || fail "without TOUCHPAD_SPEED and MOUSE_SPEED the speeds are not desktop.json's touchpad speed and GNOME's default (${speeds_after//$'\n'/ })"
pass "check 11b: MOUSE_SPEED=-0.5 arrives in guest's session, the touchpad speed -0.3 of desktop.json wins over TOUCHPAD_SPEED=0.4, 1.5 fails the build, without them desktop.json's speed and GNOME's default 0 (pointer-settings.txt)"

screenshot desktop-start.png
cp "$artifacts/desktop-start.png" "$artifacts/screenshot-desktop.png"

log "check 11: the Super key opens the start menu"
press meta_l
sleep 3
screenshot startmenu.png
cp "$artifacts/startmenu.png" "$artifacts/screenshot-startmenu.png"
press esc
sleep 2

log "a window with minimise, maximise and close"
vm_root "systemd-run --quiet --user --machine=guest@.host --unit=goldfish-test-files nautilus --new-window"
sleep 6
screenshot window-buttons.png
vm_root "systemctl --user --machine=guest@.host stop goldfish-test-files" || true

log "Settings -> About in the system language"
vm_root "systemd-run --quiet --user --machine=guest@.host --unit=goldfish-test-about-1 gnome-control-center system about"
sleep 10
screenshot settings-about-1.png
vm_root "systemctl --user --machine=guest@.host stop goldfish-test-about-1" || true
sleep 2

log "check 12: fonts"
while IFS='|' read -r font expected; do
    got=$(vm_ssh "fc-match --format '%{family[0]}' '${font}'")
    echo "fc-match '${font}': ${got}"
    [ "$got" = "$expected" ] || fail "fc-match '${font}' gives '${got}', expected '${expected}'"
done <<'FONTS'
Aptos|Intos
Calibri|Carlito
Cambria|Caladea
Arial|Liberation Sans
Times New Roman|Liberation Serif
Courier New|Liberation Mono
Arial Narrow|Liberation Sans Narrow
FONTS
vm_ssh "test -f /usr/share/licenses/intos/LICENSE.txt && ! ls /usr/share/fonts | grep -i -E 'msttcore|microsoft'" ||
    fail "Intos licence missing or Microsoft fonts present"
pass "check 12: Aptos -> Intos, Calibri -> Carlito, Cambria -> Caladea, Arial/Times New Roman/Courier New/Arial Narrow -> Liberation"

log "check 13: firewall and printers"
vm_root "firewall-cmd --get-default-zone; firewall-cmd --list-all; firewall-cmd --info-service=goldfish-localsend" |
    tee "$artifacts/firewall.txt"
# Exactly what the zone goldfish allows; "ssh" is added by this test only
# (see the top of this file), the image's own zone file has no ssh.
[ "$(vm_root "firewall-cmd --get-default-zone")" = goldfish ] || fail "the default firewall zone is not goldfish"
[ "$(vm_root "firewall-cmd --list-services")" = "dhcpv6-client goldfish-localsend mdns ssh" ] ||
    fail "the firewall allows other services than dhcpv6-client, goldfish-localsend, mdns (and the test's ssh)"
[ "$(vm_root "firewall-cmd --list-ports")" = "7236/tcp 7250/tcp" ] || fail "the firewall opens other ports than 7236/tcp and 7250/tcp"
rich_rules=$(vm_root "firewall-cmd --list-rich-rules")
# Five for Chromecast, five for the classroom management (47100/tcp,
# classroom/), five for the school server (47110-47111/tcp: server and cache,
# server/).
if [ "$(grep -c . <<< "$rich_rules")" != 15 ] ||
    grep -v -e 'port port="32768-60999" protocol="tcp" accept' -e 'port port="47100" protocol="tcp" accept' \
        -e 'port port="47110-47111" protocol="tcp" accept' <<< "$rich_rules" ||
    [ "$(grep -c 'port port="47100" protocol="tcp" accept' <<< "$rich_rules")" != 5 ] ||
    [ "$(grep -c 'port port="47110-47111" protocol="tcp" accept' <<< "$rich_rules")" != 5 ]; then
    fail "the firewall has other rules than the five for Chromecast, the classroom management and the school server"
fi
[ "$(vm_root_succeeds "grep -q ssh /usr/lib/firewalld/zones/goldfish.xml")" = no ] || fail "the image's zone goldfish allows ssh"
[ "$(vm_root "ls /etc/firewalld/zones")" = goldfish.xml ] || fail "/etc/firewalld/zones has other files than the test's goldfish.xml"
vm_root "firewall-cmd --info-service=goldfish-localsend" | grep -q "ports: 53317/tcp 53317/udp" ||
    fail "the LocalSend service does not open 53317/tcp and 53317/udp"
[ "$(vm_root "firewall-cmd --zone=P2P-WiFi-Display --list-ports")" = 7236/tcp ] || fail "the zone P2P-WiFi-Display is missing"
pass "check 13: default zone goldfish allows exactly dhcpv6-client, mdns, goldfish-localsend (53317/tcp+udp), 7236/tcp, 7250/tcp, the Chromecast range, the classroom management's 47100/tcp and the school server's 47110/tcp from private networks; P2P-WiFi-Display exists"
# rpm answers in the system language, so only its exit code is used.
for package in gnome-remote-desktop gnome-user-share rygel; do
    [ "$(vm_root_succeeds "rpm -q --quiet ${package}")" = no ] || fail "${package} is installed"
done
pass "check 13: gnome-remote-desktop, gnome-user-share and rygel are not installed"
# systemd's own SSH sockets (systemd-ssh-generator; a VM would get both).
[ -z "$(vm_root "systemctl list-units --all --plain --no-legend 'sshd-unix*' 'sshd-vsock*'")" ] ||
    fail "systemd-ssh-generator made SSH sockets"
pass "check 13: systemd makes no SSH sockets of its own"
# Feedback 9: Parental Controls ("Kindersicherung") is not in the start menu.
parental_controls_check() {
    [ "$(vm_root_succeeds "rpm -q --quiet malcontent-control")" = no ] || fail "malcontent-control is installed"
    [ "$(vm_root_succeeds "test -e /usr/share/applications/org.freedesktop.MalcontentControl.desktop")" = no ] ||
        fail "the launcher of Parental Controls is still installed"
    pass "check 13: Parental Controls (malcontent-control) is not installed and has no launcher"
}
run_check parental-controls parental_controls_check
# Feedback 7 and 8: Connections starts without its welcome assistant and may
# take the keyboard shortcuts without asking (guest's permission store,
# set at login by an autostart entry).
connections_check() {
    vm_root "grep -qx 'first-run=false' /var/home/guest/.var/app/org.gnome.Connections/config/glib-2.0/settings/keyfile" ||
        fail "guest's home has no Connections setting first-run=false"
    # The autostart entry runs as a unit of guest's user manager (systemd-xdg-autostart-generator).
    vm_root "systemctl --user --machine=guest@.host status --no-pager --all 'app-*KeyboardShortcuts*'" \
        > "$artifacts/connections-shortcuts-unit.txt" 2>&1 || true
    # The entry may come a little after the session (autostart); up to 60 s.
    local deadline=$((SECONDS + 60))
    until as_guest "gdbus call --session --dest org.freedesktop.impl.portal.PermissionStore --object-path /org/freedesktop/impl/portal/PermissionStore --method org.freedesktop.impl.portal.PermissionStore.Lookup gnome shortcuts-inhibitor 2>&1" |
        tee "$artifacts/connections-shortcuts.txt" | grep "'org.gnome.Connections.desktop': \['GRANTED'\]" |
        grep -q "'io.github.wi_wissen.GoldfishOS.Classroom.desktop': \['GRANTED'\]"; do
        [ $SECONDS -lt $deadline ] ||
            fail "the permission store of guest does not let Connections and Klassenraum take the keyboard shortcuts (connections-shortcuts.txt, connections-shortcuts-unit.txt)"
        sleep 5
    done
    pass "check 13: Connections has first-run=false; Connections and Klassenraum (\"Steuern\") may take the keyboard shortcuts in guest's session"
}
run_check connections connections_check
vm_ssh "systemctl is-active avahi-daemon.service cups-browsed.service cups.socket" || fail "a printer discovery service is not running"
vm_ssh "grep -x -c -e 'BrowseRemoteProtocols dnssd' -e 'CreateIPPPrinterQueues Driverless' /etc/cups/cups-browsed.conf" | grep -qx 2 ||
    fail "cups-browsed does not browse DNS-SD or does not create driverless queues"
vm_root "grep -x -c -e 'PreserveJobHistory No' -e 'PreserveJobFiles No' /etc/cups/cupsd.conf" | grep -qx 2 ||
    fail "CUPS keeps the history or the files of finished print jobs"
pass "check 13: Avahi, CUPS and cups-browsed are running; BrowseRemoteProtocols dnssd, CreateIPPPrinterQueues Driverless, PreserveJobHistory No, PreserveJobFiles No"

log "check 13: a BitLocker stick is plugged in"
monitor "drive_add 0 if=none,id=bitlk,format=raw,file=${bitlk_image}"
monitor "device_add usb-storage,bus=xhci.0,drive=bitlk,id=bitlkstick,removable=on"
sleep 10
screenshot bitlocker-prompt.png
log "typing the password into the prompt"
# shellcheck disable=SC2046 # one key per letter
press $(fold -w 1 <<< "$bitlk_password") ret
sleep 10
mounts=$(vm_root "findmnt --list --noheadings --output SOURCE,TARGET,FSTYPE | grep ' /run/media/guest/'" || true)
if [ -z "$mounts" ]; then
    screenshot bitlocker-files.png
    vm_root "lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINTS; journalctl -b --no-pager -n 50 -u udisks2.service" || true
    fail "the BitLocker stick was not opened after the password prompt"
fi
echo "$mounts"
vm_root "lsblk -o NAME,SIZE,TYPE,FSTYPE,LABEL,MOUNTPOINTS"
# The files on cryptsetup's test image are not meant to be read (random
# names); what matters is that the volume is unlocked and mounted.
mountpoint=$(awk '{print $2}' <<< "$mounts" | head -n 1)
vm_root "systemd-run --quiet --user --machine=guest@.host --unit=goldfish-test-bitlk nautilus --new-window ${mountpoint}"
sleep 6
screenshot bitlocker-files.png
vm_root "systemctl --user --machine=guest@.host stop goldfish-test-bitlk" || true
pass "check 13: after the password prompt the BitLocker stick is unlocked and mounted for guest (${mounts})"
vm_root "pkill -u guest -x nautilus" || true
monitor "device_del bitlkstick"
sleep 3

# --- Stage 4: the apps in guest's session -------------------------------------

fi # section desktop
if section apps; then
log "check 17: every app of the list starts in guest's session"
coredump_since=$(vm_ssh date +%s)
wake_screen
screenshot apps-baseline.png
for app in "${app_ids[@]}"; do
    # The theme is no app; Marmota Office has its own check (21).
    [[ "$app" == org.gtk.Gtk3theme.* || "$app" == net.wi7.MarmotaOffice ]] && continue
    desktop=/var/lib/flatpak/exports/share/applications/${app}.desktop
    vm_ssh "test -f ${desktop}" || fail "${app} has no menu entry (${desktop})"
    in_session "goldfish-test-app-${app//./-}" flatpak run "$app"
    changed=0
    for wait in 10 10 10; do
        sleep "$wait"
        screenshot "app-${app}.png"
        changed=$(image_tool changed "$artifacts/apps-baseline.png" "$artifacts/app-${app}.png")
        awk -v c="$changed" 'BEGIN { exit !(c > 0.03) }' && break
    done
    running=$(as_guest "flatpak ps --columns=application" | sort -u | tr '\n' ' ')
    echo "${app}: screen changed ${changed}; running: ${running}"
    if ! grep -qw "$app" <<< "$running" && [ "$app" = "$known_crash_app" ]; then
        app_unit="goldfish-test-app-${app//./-}.service"
        app_exit=$(vm_root "journalctl --no-pager -o cat --since @${coredump_since} | grep -v 'COMMAND=' | grep -F '${app_unit}: Main process exited' | tail -n 1" || true)
        known_abort=$(vm_root "journalctl --no-pager -o cat --since @${coredump_since} | grep -v 'COMMAND=' | grep -F \"${known_crash_signature}\" | tail -n 1" || true)
        if grep -q 'status=134' <<< "$app_exit" && [ -n "$known_abort" ]; then
            echo "${app} aborted with the known libpulse assertion; starting it once more"
            vm_root "systemctl --user --machine=guest@.host reset-failed ${app_unit}" > /dev/null 2>&1 || true
            in_session "goldfish-test-app-${app//./-}" flatpak run "$app"
            for wait in 10 10 10; do
                sleep "$wait"
                screenshot "app-${app}.png"
                changed=$(image_tool changed "$artifacts/apps-baseline.png" "$artifacts/app-${app}.png")
                awk -v c="$changed" 'BEGIN { exit !(c > 0.03) }' && break
            done
            running=$(as_guest "flatpak ps --columns=application" | sort -u | tr '\n' ' ')
            echo "${app} (second start): screen changed ${changed}; running: ${running}"
            if grep -qw "$app" <<< "$running"; then
                warn "known issue, see issues/2: ${app} aborted at its first start (${known_abort}), the second start runs (${known_crash_issue})"
                known_crash_seen=1
            fi
        fi
    fi
    if ! grep -qw "$app" <<< "$running"; then
        # Name the cause: the app's exit status and the line of its crash
        # (signal, the assertion it aborted on) from the journal.
        app_unit="goldfish-test-app-${app//./-}.service"
        # sudo logs each of these commands with its pattern (COMMAND=...);
        # those lines would match themselves and hide the real ones.
        app_exit=$(vm_root "journalctl --no-pager -o cat --since @${coredump_since} | grep -v 'COMMAND=' | grep -F '${app_unit}: Main process exited' | tail -n 1" || true)
        app_abort=$(vm_root "journalctl --no-pager -o cat --since @${coredump_since} | grep -v 'COMMAND=' | grep -E 'Assertion|Aborting|dumped core' | tail -n 2 | tr '\\n' ' '" || true)
        fail "${app} is not running after the start; ${app_exit:-no exit status found}; ${app_abort:-no crash in the journal}"
    fi
    awk -v c="$changed" 'BEGIN { exit !(c > 0.03) }' || fail "${app} did not show a window (app-${app}.png)"
    close_app "$app"
done
coredumps=$(vm_root "coredumpctl --no-pager --no-legend list --since=@${coredump_since} 2> /dev/null" || true)
# The one core dump of the known issue (see known_crash_app) is not counted
# again; any other core dump fails.
if [ -n "${known_crash_seen:-}" ]; then
    known_dumps=$(grep -cF " ${known_crash_exe} " <<< "$coredumps" || true)
    [ "$known_dumps" -le 1 ] || fail "${known_crash_app} crashed more than once: ${coredumps}"
    coredumps=$(grep -vF " ${known_crash_exe} " <<< "$coredumps" || true)
fi
[ -z "$coredumps" ] || fail "an app crashed: ${coredumps}"
# Apps that store a secret (through the secret portal) must not stop at a
# password prompt: guest's login keyring is open without a password.
keyring=$(as_guest "gdbus call --session --dest org.freedesktop.secrets --object-path /org/freedesktop/secrets/aliases/default --method org.freedesktop.DBus.Properties.Get org.freedesktop.Secret.Collection Locked")
echo "login keyring of guest, locked: ${keyring}"
[ "$keyring" = "(<false>,)" ] || fail "guest's login keyring is locked; apps would ask for a keyring password"
pass "check 17: every app of the list started in guest's session and showed a window, without a crash or a keyring password prompt (app-*.png)"

log "check 17b: Parabolic starts without its copyright notice"
# config/home-template/ carries Parabolic's setting as config.json; Parabolic
# imports that file into its database at the first start and deletes it.
parabolic_config="/var/home/guest/.var/app/org.nickvision.tubeconverter/config/Nickvision Parabolic"
vm_root "test ! -e '${parabolic_config}/config.json' && test -f '${parabolic_config}/app.db'" ||
    fail "Parabolic did not import config.json from the home template"
parabolic_text=$(ocr app-org.nickvision.tubeconverter.png)
if grep -q -i -E "Copyright|Ich verstehe|I understand|Disclaimer" <<< "$parabolic_text"; then
    fail "Parabolic shows its copyright notice (app-org.nickvision.tubeconverter.png)"
fi
pass "check 17b: Parabolic imported the setting from the home template and showed no copyright notice (app-org.nickvision.tubeconverter.png)"

log "check 26a: LocalSend tells other devices the device name (test-01) as its alias"
# The reset wrote the alias into LocalSend's settings at this (the first)
# boot, before LocalSend was installed; LocalSend has run once since (check
# 17) and must have kept it.
localsend_alias_check test-01 localsend-alias-1.png
pass "check 26a: LocalSend announces test-01 (multicast and HTTP API) and keeps it in its settings after its first start (localsend-alias-1.png, localsend-alias-1-settings.json)"

log "check 18: Video Player plays H.264, H.265 and VP9 (the default app for videos)"
"$here/make-test-videos.sh" "$work/videos"
# Asked in guest's user manager, whose environment (XDG_DATA_DIRS with the
# Flatpak apps) is that of the session; a plain runuser shell lacks it.
vm_root "systemd-run --quiet --user --machine=guest@.host --wait --collect --setenv=LC_ALL=C.UTF-8 \
    --property=StandardOutput=truncate:/var/tmp/goldfish-test-mime sh -c 'gio mime video/mp4; gio mime application/pdf;
    gio mime application/vnd.openxmlformats-officedocument.wordprocessingml.document'"
mime=$(vm_root "cat /var/tmp/goldfish-test-mime")
echo "$mime"
grep -q "Default application for .*video/mp4.*: org.gnome.Showtime.desktop" <<< "$mime" || fail "Video Player is not the default app for MP4"
grep -q "Default application for .*application/pdf.*: org.gnome.Papers.desktop" <<< "$mime" || fail "Papers is not the default app for PDF"
grep -q "wordprocessingml.document.*: net.wi7.MarmotaOffice.Documents.desktop" <<< "$mime" || fail "Marmota Office is not the default app for DOCX"
mkdir -p "$artifacts/video"
# The codecs Video Player uses come from the Flatpak runtime and its codecs
# extension (H.264 and AAC through FFmpeg in org.freedesktop.Platform.codecs-extra).
vm_ssh "flatpak info --show-runtime org.gnome.Showtime; flatpak list --runtime --columns=application,branch | grep -i -E 'codecs|ffmpeg'" |
    tee "$artifacts/video/codecs.txt" || true
grep -q "^org.freedesktop.Platform.codecs-extra" "$artifacts/video/codecs.txt" ||
    fail "the codecs extension org.freedesktop.Platform.codecs-extra is not installed (video/codecs.txt)"
for file in test-h264.mp4 test-h265.mkv test-vp9.webm; do
    put_guest "$work/videos/$file" "Videos/$file"
    # As a double click does: the file is handed over through the document
    # portal. Started with a file, Video Player sometimes stays without a
    # window in the VM (no 3D graphics there; its GPU set-up fails and falls
    # back to software). Then it is started without a file first, as from the
    # menu (that always works, check 17), and opens the file in a new window
    # (a running Video Player opens files only with --new-window).
    shown=no
    for attempt in 1 2; do
        wake_screen
        if [ "$attempt" = 1 ]; then
            in_session "goldfish-test-video-${file%%.*}-1" flatpak run --file-forwarding org.gnome.Showtime @@ "/var/home/guest/Videos/${file}" @@
        else
            in_session "goldfish-test-video-${file%%.*}-window" flatpak run org.gnome.Showtime
            sleep 8
            in_session "goldfish-test-video-${file%%.*}-2" flatpak run --file-forwarding org.gnome.Showtime --new-window @@ "/var/home/guest/Videos/${file}" @@
            sleep 3
        fi
        for _ in 1 2 3 4 5 6; do
            sleep 1
            screenshot "video/${file}-start.png"
            changed=$(image_tool changed "$artifacts/apps-baseline.png" "$artifacts/video/${file}-start.png")
            if awk -v c="$changed" 'BEGIN { exit !(c > 0.03) }'; then
                shown=yes
                break
            fi
        done
        [ "$shown" = yes ] && break
        echo "Video Player showed no window for ${file} (attempt ${attempt}, started with the file)"
        close_app org.gnome.Showtime
    done
    echo "${file}: Video Player window after attempt ${attempt}"
    [ "$shown" = yes ] || fail "Video Player showed no window for ${file}"
    # The sound track (AAC, Opus): while the video plays, Video Player has an
    # audio stream linked to the sound card (the VM's sound card discards it).
    sound=no
    for _ in 1 2 3 4 5 6 7 8; do
        sleep 1
        as_guest "wpctl status" > "$artifacts/video/${file}-audio.txt" || true
        if python3 -c '
import sys
text = open(sys.argv[1]).read()
# The audio part of the listing ends at the line "Video" (the stream itself
# may be called "Videowiedergabe").
streams = text.split("\nVideo\n", 1)[0].split("Streams:", 1)[1] if "Streams:" in text else ""
print("audio streams:", " ".join(streams.split()) or "none")
sys.exit(0 if "output_" in streams else 1)' "$artifacts/video/${file}-audio.txt"; then
            sound=yes
            break
        fi
    done
    [ "$sound" = yes ] || fail "Video Player plays no sound for ${file} (video/${file}-audio.txt)"
    colours=()
    last=none
    pressed=no
    playing_shot=08
    for shot in $(seq -w 1 16); do
        screenshot "video/${file}-${shot}.png"
        read -r colour _ < <(image_tool colour "$artifacts/video/${file}-${shot}.png")
        if [ "$colour" != other ] && [ "$colour" != "$last" ]; then
            colours+=("$colour")
            last=$colour
            # The first picture after a colour change: the video is playing.
            [ "${#colours[@]}" = 2 ] && playing_shot=$shot
        fi
        # Not playing on its own: press play once, like a person would.
        if [ "$shot" = 06 ] && [ "${#colours[@]}" -lt 2 ] && [ "$pressed" = no ]; then
            press spc
            pressed=yes
        fi
    done
    echo "${file}: colours in order: ${colours[*]} (play pressed: ${pressed})"
    # At least two colours one after the other in the order of the file
    # (after the end, the player may start again with red).
    in_order=$(python3 -c '
import sys
order = ["red", "green", "blue", "yellow"]
seen = [order.index(c) for c in sys.argv[1:]]
n = 1 if seen else 0
while n < len(seen) and seen[n] == seen[n - 1] + 1:
    n += 1
print(n)' "${colours[@]}")
    [ "$in_order" -ge 2 ] || fail "Video Player did not play ${file} (colours seen: ${colours[*]:-none})"
    cp "$artifacts/video/${file}-${playing_shot}.png" "$artifacts/video-${file%%.*}.png"
    close_app org.gnome.Showtime
done
pass "check 18: Video Player decoded and played the H.264/AAC MP4, the H.265/AAC MKV and the VP9/Opus WebM file (colours in order, an audio stream to the sound card; video-*.png); defaults: Video Player for videos, Papers for PDF, Writer for DOCX"

log "check 19: Concat cuts and exports a video"
vm_ssh "cat > /tmp/goldfish-concat-export.py" < "$here/concat-export.py"
put_guest "$work/videos/concat-h264.mp4" Videos/concat-h264.mp4
as_guest "python3 /tmp/goldfish-concat-export.py /var/home/guest/Videos/concat-h264.mp4 /var/home/guest/Videos/concat-export.mp4" \
    > "$artifacts/concat-export.log" 2>&1 || { tail -n 30 "$artifacts/concat-export.log"; fail "Concat could not cut and export the video"; }
grep -E "^(clips after|exported)" "$artifacts/concat-export.log"
vm_root "cat /var/home/guest/Videos/concat-export.mp4" > "$work/concat-export.mp4"
export_info=$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height -show_entries format=duration -of default=nw=1 "$work/concat-export.mp4")
echo "$export_info"
duration=$(sed -n 's/^duration=//p' <<< "$export_info")
awk -v d="$duration" 'BEGIN { exit !(d > 1.8 && d < 2.2) }' || fail "the exported video is ${duration} s long, expected 2 s"
ffmpeg -v error -y -ss 1 -i "$work/concat-export.mp4" -frames:v 1 "$work/concat-frame.png"
read -r colour _ < <(image_tool colour-file "$work/concat-frame.png")
[ "$colour" = red ] || fail "the exported video does not show the first part of the test video (${colour})"
# The project in Concat's window.
wake_screen
in_session goldfish-test-concat flatpak run app.concat.editor --project /var/home/guest/Videos/Concat-Test
sleep 15
screenshot concat-project.png
close_app app.concat.editor
# Concat's language does not follow LANG: the home template sets "locale"
# in its settings.json (Concat keeps the value when it rewrites the file).
concat_settings=/var/home/guest/.var/app/app.concat.editor/config/app.concat.editor/settings.json
vm_root "cat ${concat_settings}" > "$artifacts/concat-settings.json" || true
[ "$(jq -r .locale "$artifacts/concat-settings.json" 2> /dev/null)" = de ] ||
    fail "Concat's settings.json does not have the locale de of the home template (concat-settings.json)"
wake_screen
in_session goldfish-test-concat-de flatpak run app.concat.editor
sleep 15
screenshot concat-start.png
concat_text=$(ocr concat-start.png)
close_app app.concat.editor
grep -q -E "Willkommen|Projekt ?.?ffnen|Tastenk" <<< "$concat_text" || fail "Concat does not start in German (concat-start.png)"
pass "check 19: Concat starts in German (locale de from the home template, concat-start.png)"
pass "check 19: Concat imported the test video, split it at 2 s, deleted the rest and exported 2 s of H.264 (concat-export.log; its window with the project: concat-project.png)"

log "Files with the home folder of guest (for the website)"
wake_screen
in_session goldfish-test-files-home nautilus --new-window /var/home/guest
sleep 6
screenshot files-home.png
vm_root "pkill -TERM -u guest -x nautilus" || true
sleep 2

fi # section apps
if section firefox; then
log "check 20: Firefox with uBlock Origin, Unhook and QR Beam"
wake_screen
in_session goldfish-test-firefox flatpak run org.mozilla.firefox
sleep 15
screenshot firefox-start.png
# The first page after the reset is German too (it was English while
# Firefox registered the add-ons of the template profile again at the start).
start_text=$(ocr firefox-start.png)
grep -q "Neuer Tab" <<< "$start_text" && grep -q "Suche oder Adresse" <<< "$start_text" ||
    fail "the first new tab page of Firefox is not German (firefox-start.png)"
# The Flatpak keeps the profile below ~/.var/app/org.mozilla.firefox.
firefox_home=/var/home/guest/.var/app/org.mozilla.firefox/config/mozilla/firefox
firefox_profile=$(vm_root "sed -n 's/^Default=//p' ${firefox_home}/installs.ini | head -n 1")
[ -n "$firefox_profile" ] || fail "Firefox has no default profile for its installation"
profile_dir=${firefox_home}/${firefox_profile}
firefox_tab() { # url screenshot
    vm_root "systemd-run --quiet --user --machine=guest@.host --wait --collect timeout 30 flatpak run org.mozilla.firefox --new-tab '$1'" || true
    sleep 6
    wake_screen
    screenshot "$2"
}
firefox_tab about:addons firefox-addons.png
addons_text=$(ocr firefox-addons.png)
# QR Beam's name in its manifest is "QRbeam"; "Erweiterungen" shows the German UI.
for name in "uBlock Origin" "Unhook" "QR ?beam" "care about cookies" "Erweiterungen"; do
    grep -q -i -E "$name" <<< "$addons_text" || fail "about:addons does not show '${name}' (firefox-addons.png)"
done
unhook_uuid=$(vm_root "grep -o 'myallychou@gmail.com[^,]*' ${profile_dir}/prefs.js | grep -o '[0-9a-f]\{8\}-[0-9a-f-]\{27\}'")
firefox_tab "moz-extension://${unhook_uuid}/popup.html" firefox-unhook.png
firefox_tab about:policies firefox-policies.png
policies_text=$(ocr firefox-policies.png)
grep -q "ExtensionSettings" <<< "$policies_text" || fail "about:policies does not show the policies (firefox-policies.png)"
# A policy that Firefox cannot apply adds the page "Fehler" (errors).
if grep -q -w -E "Fehler|Errors" <<< "$policies_text"; then
    fail "about:policies reports errors in the policies (firefox-policies.png)"
fi
vm_ssh "jq -e '.policies | (.PasswordManagerEnabled == false) and (.OfferToSaveLogins == false)
    and (.AutofillCreditCardEnabled == false) and (.AutofillAddressEnabled == false)
    and (.SanitizeOnShutdown | .Cookies and .Sessions and .Cache and .FormData and .History and .Locked)
    and (.Preferences[\"browser.translations.neverTranslateLanguages\"].Value == \"en\")
    and (.Preferences[\"browser.sessionstore.resume_from_crash\"] == {\"Value\": false, \"Status\": \"locked\"})
    and (.Preferences[\"browser.sessionstore.max_resumed_crashes\"] == {\"Value\": 0, \"Status\": \"locked\"})
    and (.Preferences[\"browser.warnOnQuitShortcut\"].Value == false)
    and (.BlockAboutConfig == true) and (.ExtensionSettings[\"*\"].installation_mode == \"blocked\")
    and (.DisableAccounts == true) and (.DisplayBookmarksToolbar == \"newtab\")' ${firefox_policy}" > /dev/null ||
    fail "the device's Firefox policy lacks the password, autofill, clear-on-close, translation, crash recovery, extension, account or toolbar settings"
# Passwords: about:logins is blocked; Settings shows passwords and autofill
# switched off, and the history settings with clearing on close.
firefox_tab about:logins firefox-logins.png
firefox_tab about:preferences#passwordsAutofill firefox-settings-passwords.png
firefox_tab about:preferences#history firefox-settings-history.png
# An English page (from a small web server in the VM) gets no translation
# offer; it also sets a cookie that would last a day.
vm_ssh "cat > /tmp/goldfish-test-web.py" < "$here/test-web.py"
vm_root "systemd-run --quiet --collect --unit=goldfish-test-web python3 /tmp/goldfish-test-web.py 8099"
sleep 2
firefox_tab http://127.0.0.1:8099/cookie firefox-english.png
sleep 10
screenshot firefox-english.png
english_text=$(ocr firefox-english.png)
grep -q "water cycle" <<< "$english_text" || fail "the English test page did not open (firefox-english.png)"
if grep -q -i -E "bersetz|translat" <<< "$english_text"; then
    fail "Firefox offers to translate the English page (firefox-english.png)"
fi
# A search from the address bar goes to DuckDuckGo (the policy's engine, by
# POST): results centred, no ads, and the search term not in the history.
press ctrl-t
sleep 2
# Letters that are at the same place on German and English keyboards.
for letter in w a s s e r k r e i s l a u f; do press "$letter"; done
press ret
sleep 10
wake_screen
screenshot firefox-search.png
search_text=$(ocr firefox-search.png)
grep -q -i "duckduckgo" <<< "$search_text" || fail "the search from the address bar did not go to DuckDuckGo (firefox-search.png)"
grep -q -i "wasserkreislauf" <<< "$search_text" || fail "DuckDuckGo shows no results for the search (firefox-search.png)"
history=$(vm_root "rm -rf /tmp/goldfish-places && mkdir /tmp/goldfish-places && cp ${profile_dir}/places.sqlite* /tmp/goldfish-places/ &&
    python3 -c 'import sqlite3; [print(r[0]) for r in sqlite3.connect(\"/tmp/goldfish-places/places.sqlite\").execute(\"select url from moz_places\")]'")
echo "history: $(tr '\n' ' ' <<< "$history")"
# The English test page opened before is there, so the history is recorded.
grep -q "127.0.0.1:8099" <<< "$history" || fail "Firefox records no history, so the history check proves nothing"
if grep -q -i "wasserkreislauf" <<< "$history"; then
    fail "the search term is in Firefox's history"
fi
test_cookies() { # prints the number of goldfish_test cookies in guest's profile
    vm_root "rm -rf /tmp/goldfish-cookies && mkdir /tmp/goldfish-cookies && cp ${profile_dir}/cookies.sqlite* /tmp/goldfish-cookies/ &&
        python3 -c 'import sqlite3; print(sqlite3.connect(\"/tmp/goldfish-cookies/cookies.sqlite\").execute(\"select count(*) from moz_cookies where name = ?\", (\"goldfish_test\",)).fetchone()[0])'"
}
cookies_open=$(test_cookies)
echo "test cookie while Firefox is open: ${cookies_open}"
[ "$cookies_open" = 1 ] || fail "the test page could not set its cookie, so the clear-on-close check proves nothing"
history_count() { # prints the number of history entries of the test pages
    vm_root "rm -rf /tmp/goldfish-places && mkdir /tmp/goldfish-places && cp ${profile_dir}/places.sqlite* /tmp/goldfish-places/ &&
        python3 -c 'import sqlite3; print(sqlite3.connect(\"/tmp/goldfish-places/places.sqlite\").execute(\"select count(*) from moz_places where url like ?\", (\"http://127.0.0.1:8099%\",)).fetchone()[0])'"
}
# The Flatpak's main process is /app/lib/firefox/firefox, named firefox-bin.
firefox_running() { [ "$(vm_root_succeeds "pgrep -u guest -x firefox-bin > /dev/null")" = yes ]; }
# Waits up to 30 s for Firefox to end; fails if it is still running.
wait_firefox_closed() { # what-was-done screenshot
    local _
    for _ in $(seq 30); do firefox_running || return 0; sleep 1; done
    screenshot "$2"
    fail "Firefox did not end within 30 s after $1 ($2)"
}
# Firefox for the probe (firefox-probe.py): Marionette on, allowed to read the
# browser window, and without Marionette's own preferences (which would, for
# example, switch off restoring tabs after a crash). The file user.js is a
# test-only change in guest's home; it is gone at the next boot.
vm_ssh "cat > /tmp/goldfish-firefox-probe.py" < "$here/firefox-probe.py"
printf 'user_pref("remote.prefs.recommended", false);\n' > "$work/user.js"
put_guest "$work/user.js" "${profile_dir#/var/home/guest/}/user.js"
probe() { vm_root "timeout 300 python3 /tmp/goldfish-firefox-probe.py $*"; }
start_probe_firefox() { # unit
    wake_screen
    in_session "$1" flatpak run --env=MOZ_REMOTE_ALLOW_SYSTEM_ACCESS=1 org.mozilla.firefox --marionette
    sleep 15
}
# Exactly one tab with the start page, none of the pages opened before.
check_one_start_tab() { # situation
    local tabs
    tabs=$(probe tabs) || fail "the probe could not read Firefox's tabs"
    echo "tabs after ${1}: ${tabs}"
    [ "$tabs" = '["about:home"]' ] || fail "after ${1} Firefox opened ${tabs} instead of one tab with the start page"
}

# Closed as a pupil does, with Ctrl+Q. No dialog may hold Firefox open (no
# warning on quitting), so it must end by itself, without being killed.
press ctrl-q
wait_firefox_closed "Ctrl+Q" firefox-close-failed.png
cookies_closed=$(test_cookies)
history_closed=$(history_count)
echo "after Ctrl+Q, before reopening: test cookie ${cookies_closed}, history entries of the test pages ${history_closed}"
[ "$cookies_closed" = 0 ] || fail "the cookie is still in the profile after Firefox was closed"
[ "$history_closed" = 0 ] || fail "the history is still in the profile after Firefox was closed"
pass "check 20: Ctrl+Q closed Firefox within 30 s without a dialog; before it was opened again, the cookie and the history of the test pages were deleted"

log "check 20: Firefox again, after it deleted cookies and site data on closing"
start_probe_firefox goldfish-test-firefox-again
screenshot firefox-restart.png
restart_text=$(ocr firefox-restart.png)
check_one_start_tab "closing with Ctrl+Q"
grep -q "LernSax" <<< "$restart_text" || fail "the bookmarks are gone after reopening Firefox (firefox-restart.png)"
pass "check 20: reopened, Firefox shows one tab with the start page and the bookmarks from the device setup (firefox-restart.png)"

log "check 20: Firefox is killed (as by a crash) with pages open"
probe open http://127.0.0.1:8099/cookie http://127.0.0.1:8099/kill-test || fail "the probe could not open the test pages"
# Firefox saves the open tabs for crash recovery every 15 s while the user
# is active; the VM has no input, so Firefox counts the user as idle and
# would save only once an hour. The probe makes it save now.
saved=$(probe save-session) || fail "the probe could not make Firefox save the session"
echo "save-session: ${saved}" | tee "$artifacts/firefox-session-before-kill.json"
jq -e '.saved == true and .writtenAfterRequest == true' <<< "$saved" > /dev/null ||
    fail "Firefox did not write its session file (firefox-session-before-kill.json)"
jq -e '.memoryTabs | any(test("127.0.0.1:8099/kill-test"))' <<< "$saved" > /dev/null ||
    fail "Firefox's session does not contain the test page before the kill"
if jq -e '.fileTabs | any(test("127.0.0.1:8099/kill-test"))' <<< "$saved" > /dev/null; then
    kill_file_note="its session file, written just before, named the test page"
else
    kill_file_note="its session file, written just before, did not contain the open pages"
fi
echo "before the kill: ${kill_file_note}"
sleep 2
[ "$(test_cookies)" = 1 ] || fail "the test page could not set its cookie before the kill"
vm_root "pkill -KILL -u guest -x firefox-bin" || fail "Firefox was not running"
wait_firefox_closed "kill -9" firefox-kill-failed.png
# Firefox cannot delete anything when it is killed; it finishes the deletion
# when it is started again (a pending sanitization, by design).
echo "after kill -9, before reopening: test cookie $(test_cookies), history entries of the test pages $(history_count)"
start_probe_firefox goldfish-test-firefox-after-kill
screenshot firefox-after-kill.png
check_one_start_tab "a kill"
sleep 5
cookies_after_kill=$(test_cookies)
history_after_kill=$(history_count)
echo "after reopening: test cookie ${cookies_after_kill}, history entries of the test pages ${history_after_kill}"
[ "$cookies_after_kill" = 0 ] || fail "the cookie set before the kill is still there after reopening Firefox"
[ "$history_after_kill" = 0 ] || fail "the history from before the kill is still there after reopening Firefox"
pass "check 20: after Firefox was killed with pages open (${kill_file_note}), it reopened with one tab with the start page (no tabs restored, firefox-after-kill.png); cookie and history were deleted when it started again"

log "check 20: translation offers (English never, French still)"
translations=$(probe translations http://127.0.0.1:8099/en-test http://127.0.0.1:8099/fr) || fail "the probe could not load the translation test pages"
echo "$translations" | tee "$artifacts/firefox-translations.json"
jq -e '.en.docLang == "en" and .en.neverTranslateThisLanguage == true and .en.offerOpen == false
    and .fr.docLang == "fr" and .fr.neverTranslateThisLanguage == false and .fr.supported == true and .fr.buttonShown == true' \
    <<< "$translations" > /dev/null ||
    fail "English is not a never-translate language, or French cannot be translated (firefox-translations.json)"
pass "check 20: English pages get no translation offer (never-translate language, no offer opened); French pages can be translated (button shown); the address bar button on English pages: shown=$(jq .en.buttonShown <<< "$translations") (Firefox 162 shows it for every supported language, see README)"

log "check 20: no further extensions, no about:config"
blocked=$(probe install-blocked https://addons.mozilla.org/firefox/downloads/latest/darkreader/latest.xpi) ||
    fail "the probe could not try to install an extension"
echo "$blocked" | tee "$artifacts/firefox-install-blocked.json"
jq -e '.active == false and (.installed == false or .appDisabled == true)' <<< "$blocked" > /dev/null ||
    fail "an extension from addons.mozilla.org could be installed and is active (firefox-install-blocked.json)"
about_config=$(probe about-config) || fail "the probe could not open about:config"
echo "$about_config"
jq -e '.blocked == true' <<< "$about_config" > /dev/null || fail "about:config is not blocked"
pass "check 20: an extension installed from addons.mozilla.org stays disabled by the policy (firefox-install-blocked.json); about:config is blocked"

log "check 20: bookmarks toolbar only on the new tab page, no account button (maintainer's instruction of 13 Dec)"
newtab_ui=$(probe toolbars-newtab) || fail "the probe could not open a new tab"
echo "$newtab_ui" | tee "$artifacts/firefox-toolbars-newtab.json"
screenshot firefox-start-page-toolbar.png
page_ui=$(probe toolbars-page http://127.0.0.1:8099/en-test) || fail "the probe could not load a page"
echo "$page_ui" | tee "$artifacts/firefox-toolbars-page.json"
screenshot firefox-normal-page.png
jq -e '.bookmarksToolbarShown == true and .bookmarkItems == 2' <<< "$newtab_ui" > /dev/null ||
    fail "the new tab page does not show the bookmarks toolbar with the two bookmarks of the device setup (firefox-toolbars-newtab.json)"
jq -e '.bookmarksToolbarShown == false' <<< "$page_ui" > /dev/null ||
    fail "the bookmarks toolbar is shown on a normal page (firefox-toolbars-page.json)"
jq -e -s 'all(.[]; .accountButtonShown == false and .accountsEnabled == false)' <<< "${newtab_ui}${page_ui}" > /dev/null ||
    fail "the account button is shown in the toolbar (firefox-toolbars-*.json)"
# The cookie extension's button, pinned so that it can be switched off for a
# site it breaks: its menu offers that for the page shown (127.0.0.1).
cookie_button=$(probe click-button idcac-pub_guus_ninja-browser-action) || fail "the probe could not click the cookie extension's button"
echo "$cookie_button"
jq -e '.found == true and .shown == true' <<< "$cookie_button" > /dev/null || fail "the cookie extension's button is not shown in the toolbar"
sleep 3
screenshot firefox-cookie-extension.png
# "Deaktiviere die Erweiterung für 127.0.0.1"; tesseract misreads the small
# menu text now and then (run 49086772275: "Deakivire"), so the verb may vary.
# The menu's text also runs together with the page's lines beside it
# (run 49144146331), so the part of the screen with the menu is read too.
image_tool enlarge-box "$artifacts/firefox-cookie-extension.png" "$work/ocr-menu.png" 1150 100 1650 450
cookie_menu_text="$(ocr firefox-cookie-extension.png; ocr_inverted firefox-cookie-extension.png;
    tesseract "$work/ocr-menu.png" - -l deu+eng 2> /dev/null | tee "$artifacts/firefox-cookie-extension-menu.txt")"
grep -q -E "De[a-z]+ die Erweiterung f" <<< "$cookie_menu_text" ||
    fail "the cookie extension's menu does not offer to switch it off for the site (firefox-cookie-extension.png)"
press esc
pass "check 20: the button of I still don't care about cookies is in the toolbar; its menu offers to switch it off for the current site (firefox-normal-page.png, firefox-cookie-extension.png)"
policy_errors=$(probe policy-errors) || fail "the probe could not read the policy errors"
echo "$policy_errors" | tee "$artifacts/firefox-policy-errors.json"
jq -e '.failures == {} and .messages == []' <<< "$policy_errors" > /dev/null ||
    fail "about:policies would list errors (firefox-policy-errors.json)"
pass "check 20: the bookmarks toolbar with the device's two bookmarks is shown on the new tab page (firefox-start-page-toolbar.png) and not on a normal page (firefox-normal-page.png); no account button in the toolbar; about:policies has no errors"

vm_root "systemctl stop goldfish-test-web" || true
press ctrl-q
wait_firefox_closed "Ctrl+Q" firefox-close-failed-2.png
# The extensions' own data (moz-extension storage) is not site data and stays.
vm_root "ls -d ${profile_dir}/storage/default/moz-extension* | wc -l" | tee "$work/extension-storage-count"
[ "$(cat "$work/extension-storage-count")" -ge 1 ] || fail "the extensions' storage is gone after closing Firefox"
vm_root "jq -c '.addons[] | select(.location == \"app-profile\") | {id, version, active, userDisabled}' ${profile_dir}/extensions.json" |
    tee "$artifacts/firefox-extensions.txt"
for id in uBlock0@raymondhill.net myallychou@gmail.com qrbeam@wi-wissen.github.io idcac-pub@guus.ninja classroom-webfilter@wi-wissen.github.io; do
    grep -q "\"id\":\"${id}\",.*\"active\":true" "$artifacts/firefox-extensions.txt" || fail "${id} is not active in guest's Firefox"
done
# I still don't care about cookies is pinned to one reviewed version
# (README, "Firefox"): the installed version is the one of the policy's
# install_url, and its updates are switched off.
idcac_policy=$(vm_root "jq -c '.policies.ExtensionSettings[\"idcac-pub@guus.ninja\"]' ${firefox_policy}")
echo "idcac policy: ${idcac_policy}"
idcac_wanted=$(jq -r '.install_url' <<< "$idcac_policy" | sed -n -E 's/.*-([0-9][0-9.]*)\.xpi$/\1/p')
idcac_installed=$(grep '"id":"idcac-pub@guus.ninja"' "$artifacts/firefox-extensions.txt" | jq -r .version)
[ -n "$idcac_wanted" ] && [ "$idcac_installed" = "$idcac_wanted" ] ||
    fail "I still don't care about cookies is version ${idcac_installed}, the policy pins ${idcac_wanted}"
[ "$(jq -r .updates_disabled <<< "$idcac_policy")" = true ] || fail "the updates of I still don't care about cookies are not switched off"
# The buttons of uBlock Origin and Unhook sit in the toolbar ("default_area":
# "navbar" in the policy), not only in the extensions menu.
vm_root "cat ${profile_dir}/prefs.js" > "$work/firefox-prefs.js"
python3 - "$work/firefox-prefs.js" <<'PY' || fail "the extension buttons are not in Firefox's toolbar"
import json, re, sys
line = next(l for l in open(sys.argv[1]) if '"browser.uiCustomization.state"' in l)
state = json.loads(json.loads(re.search(r'user_pref\("browser.uiCustomization.state", (".*")\);', line).group(1)))
navbar = state["placements"]["nav-bar"]
# QR Beam has no toolbar button: its button sits in the address bar of web pages.
wanted = ["ublock0_raymondhill_net-browser-action", "myallychou_gmail_com-browser-action",
          "idcac-pub_guus_ninja-browser-action"]
print("toolbar:", navbar)
sys.exit(0 if all(w in navbar for w in wanted) else 1)
PY
vm_root "python3 -c 'import sqlite3, sys; print(sqlite3.connect(sys.argv[1]).execute(\"select data from storage_sync_data where ext_id = ?\", (\"myallychou@gmail.com\",)).fetchone()[0])' ${profile_dir}/storage-sync-v2.sqlite" \
    > "$artifacts/unhook-storage.json"
python3 - "$artifacts/unhook-storage.json" "$here/../../config/firefox/extension-settings.json" <<'PY' || fail "the Unhook switches are not those of config/firefox/extension-settings.json"
import json, sys
stored = json.load(open(sys.argv[1]))
wanted = json.load(open(sys.argv[2]))["myallychou@gmail.com"]
wrong = {k: stored.get(k) for k, v in wanted.items() if stored.get(k) != v}
print(f"Unhook: {len(wanted)} switches checked; wrong: {wrong}")
sys.exit(1 if wrong else 0)
PY
pass "check 20: address bar search on DuckDuckGo by POST, search term not in the history (firefox-search.png); no password saving (about:logins blocked), no card or address autofill, no translation offer for English, cookies gone after closing and reopening Firefox, bookmarks kept (firefox-logins.png, firefox-settings-*.png, firefox-english.png, firefox-restart.png)"
pass "check 20: Firefox shows uBlock Origin, Unhook, QR Beam and I still don't care about cookies, all active (German about:addons, firefox-addons.png; uBlock Origin, Unhook and the cookie extension in the toolbar, QR Beam in the address bar), the Unhook popup (firefox-unhook.png) and the policies (firefox-policies.png); the Unhook switches in guest's profile are those of the configuration; I still don't care about cookies is the pinned version ${idcac_installed} without updates"

# shellcheck source=check-firefox-flatpak.sh
source "$here/check-firefox-flatpak.sh"
fi # section firefox
if section office; then
office_app=net.wi7.MarmotaOffice
# Without check 16 (office-fast-test.sh) the installation of the first boot
# may still go on. The start menu shows the new apps only when goldfish-apps
# has installed the whole list.
deadline=$((SECONDS + 2700))
until vm_ssh "flatpak info --system ${office_app} > /dev/null 2>&1" &&
    vm_root "journalctl --no-pager -o cat -u goldfish-apps.service | grep -q 'apps of the list are installed'"; do
    [ $SECONDS -lt $deadline ] || fail "goldfish-apps did not install ${office_app} and the other apps within 45 minutes"
    sleep 10
done
sleep 5
put_guest "$here/marmota-probe.py" Documents/office-test/marmota-probe.py
office_probe() { # command [argument]
    as_guest "python3 -I /var/home/guest/Documents/office-test/marmota-probe.py $1 '${2:-}'"
}
# Starts Marmota Office as its menu entry does, with Chromium's DevTools for
# marmota-probe.py. ARGUMENT: a file or --app=KIND.
office_start() { # unit argument [option of flatpak run...]
    wake_screen
    in_session "goldfish-test-office-$1" flatpak run "${@:3}" "$office_app" --remote-debugging-port=9222 "$2"
}
office_stop() { close_app "$office_app"; }
# Succeeds if the text has all the words (patterns of whole words).
shows_words() { # text word...
    local text=$1 word
    shift
    for word in "$@"; do
        grep -qw "$word" <<< "$text" || return 1
    done
}

log "check 21: the taskbar and the start menu show the three office apps"
wake_screen
press esc esc
sleep 2
mkdir -p "$artifacts/site-shots"
# Without the dot beside the clock: closes the messages of goldfish-apps.
as_guest 'for id in $(seq 60); do gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications --method org.freedesktop.Notifications.CloseNotification "$id"; done' > /dev/null 2>&1 || true
sleep 2
screenshot site-shots/desktop.png
press meta_l
sleep 3
screenshot site-shots/startmenu.png
# Read a second time as scattered words: names below icons are no paragraphs,
# and the first reading sometimes leaves one out.
startmenu_text=$(
    ocr site-shots/startmenu.png
    tesseract "$work/ocr.png" - -l deu+eng --psm 11 2> /dev/null | tee -a "$artifacts/site-shots/startmenu.txt"
)
press esc
sleep 2
# The menu breaks the long name: "Präsentation-en".
shows_words "$startmenu_text" Texte Tabellen 'Pr.\{1,2\}sentation\(en\)\?' ||
    fail "the start menu does not show Texte, Tabellen and Präsentationen (site-shots/startmenu.png)"
for kind in Documents Spreadsheets Presentations; do
    vm_ssh "test -f /var/lib/flatpak/exports/share/applications/${office_app}.${kind}.desktop" ||
        fail "Marmota Office has no menu entry ${kind}"
    grep -q "'${office_app}.${kind}.desktop'" <<< "$(as_guest "gsettings get org.gnome.shell favorite-apps")" ||
        fail "${kind} is not on the taskbar"
done
! vm_ssh "flatpak info --system org.libreoffice.LibreOffice > /dev/null 2>&1" || fail "LibreOffice is still installed"
office_override=$(vm_ssh "flatpak override --system --show ${office_app}")
grep -q "^filesystems=.*home" <<< "$office_override" || fail "Marmota Office has no home folder override"
pass "check 21: Texte, Tabellen and Präsentationen are on the taskbar and in the start menu (site-shots/desktop.png, site-shots/startmenu.png); no LibreOffice; override ${office_override//$'\n'/ }"

log "check 21: Marmota Office keeps the page breaks of Word files with Aptos, Calibri and Arial"
python3 "$here/make-test-docx.py" "$work/docx"
for name in test reference control; do
    put_guest "$work/docx/${name}.docx" "Documents/office-test/${name}.docx"
    office_start "$name" "/var/home/guest/Documents/office-test/${name}.docx"
    office_probe pages > "$artifacts/office-pages-${name}.txt" ||
        { screenshot "office-pages-${name}.png"; fail "Marmota Office did not open ${name}.docx (office-pages-${name}.png)"; }
    screenshot "office-pages-${name}.png"
    echo "${name}.docx: $(head -n 1 "$artifacts/office-pages-${name}.txt") pages"
    office_stop
done
[ "$(head -n 1 "$artifacts/office-pages-reference.txt")" -gt 3 ] || fail "reference.docx has too few pages for a comparison"
cmp "$artifacts/office-pages-test.txt" "$artifacts/office-pages-reference.txt" ||
    fail "test.docx does not keep the page breaks of the reference (office-pages-*.txt)"
! cmp -s "$artifacts/office-pages-control.txt" "$artifacts/office-pages-reference.txt" ||
    fail "the control document has the same page breaks; the comparison proves nothing"
pass "check 21: Marmota Office lays out test.docx (Aptos, Calibri, Arial) with the same page breaks as the same text set in Intos, Carlito, Liberation Sans, so the substitute fonts are used; a control font changes the breaks, so the comparison can fail (office-pages-*.txt). This does not show that the layout matches Word: that is checked at the school"

log "check 21: the three office apps start in German with an empty file, without a first-start dialog"
# The profile as after a restart of the device.
vm_root "rm -rf /var/home/guest/.var/app/${office_app}"
for kind in documents spreadsheets presentations; do
    office_start "new-${kind}" "--app=${kind}"
    office_probe saved > /dev/null || { screenshot "office-new-${kind}.png"; fail "${kind} did not start (office-new-${kind}.png)"; }
    sleep 3
    screenshot "office-new-${kind}.png"
    # Tesseract reads the "ü" of "Einfügen" as one or two letters.
    shows_words "$(ocr "office-new-${kind}.png")" Datei Start 'Einf.\{1,2\}gen' ||
        fail "${kind} does not show its ribbon in German (office-new-${kind}.png)"
    office_stop
done
pass "check 21: Texte, Tabellen and Präsentationen start with their ribbon in German and an empty file (office-new-*.png)"

log "check 21: Word, Excel and PowerPoint files, opened as by a double click"
for file in "$here"/office-samples/*; do
    put_guest "$file" "Downloads/${file##*/}"
done
for shot in documents:Wasserkreislauf.docx spreadsheets:Klassenfahrt.xlsx presentations:Wasserkreislauf.pptx; do
    kind=${shot%%:*}
    wake_screen
    # The default app of the file type (config/mimeapps.list).
    in_session "goldfish-test-office-open-${kind}" gio open "/var/home/guest/Downloads/${shot#*:}"
    for _ in 1 2 3 4 5 6; do
        sleep 5
        screenshot "office-${kind}.png"
        shows_words "$(ocr "office-${kind}.png")" "${shot#*:}" 'Einf.\{1,2\}gen' && break
    done
    shows_words "$(cat "$artifacts/office-${kind}.txt")" "${shot#*:}" 'Einf.\{1,2\}gen' ||
        fail "a double click does not open ${shot#*:} in Marmota Office (office-${kind}.png)"
    office_stop
done
# For the website: the window as it opens, without a message bar.
office_site_shot() { # name file [option of flatpak run...]
    office_start "site-$1" "/var/home/guest/Downloads/$2" "${@:3}"
    office_probe dismiss || { screenshot "site-shots/office-$1.png"; fail "$2 did not open, or its message bar stays (site-shots/office-$1.png)"; }
    sleep 4
    screenshot "site-shots/office-$1.png"
    office_stop
}
office_site_shot documents Wasserkreislauf.docx
office_site_shot spreadsheets Klassenfahrt.xlsx
office_site_shot presentations Wasserkreislauf.pptx
# The English pages show the app in English.
office_site_shot documents-en Water-cycle.docx --env=LANG=en_GB.UTF-8 --env=LANGUAGE=en
office_site_shot spreadsheets-en Class-trip.xlsx --env=LANG=en_GB.UTF-8 --env=LANGUAGE=en
office_site_shot presentations-en Water-cycle.pptx --env=LANG=en_GB.UTF-8 --env=LANGUAGE=en
shows_words "$(ocr site-shots/office-documents-en.png)" File Home Insert ||
    fail "Marmota Office is not in English with an English system language (site-shots/office-documents-en.png)"
cp "$artifacts/site-shots/office-documents.png" "$artifacts/screenshot-office.png"
pass "check 21: DOCX, XLSX and PPTX files open in Marmota Office; with LANG=en_GB.UTF-8 it is in English (office-*.png, site-shots/office-*.png)"

log "check 21: the text fills the window after maximising"
office_start maximised /var/home/guest/Downloads/Wasserkreislauf.docx
office_probe dismiss || fail "Wasserkreislauf.docx did not open"
sleep 5
press meta_l-up
sleep 5
screenshot office-maximised-5s.png
office_probe fills | tee "$artifacts/office-maximised.txt" || true
sleep 20
screenshot office-maximised-25s.png
office_probe fills | tee -a "$artifacts/office-maximised.txt" ||
    fail "the text does not fill the maximised window of Marmota Office (office-maximised-25s.png, office-maximised.txt)"
pass "check 21: after maximising the text fills the window (office-maximised-25s.png, office-maximised.txt)"
office_stop

log "check 21: a changed Word file is saved in its place"
office_start save /var/home/guest/Downloads/Wasserkreislauf.docx
office_probe type "Von Goldfish OS. " || fail "marmota-probe.py could not write into the document"
press ctrl-s
office_probe saved || { screenshot office-save.png; fail "Ctrl+S did not save the document (office-save.png)"; }
screenshot office-save.png
office_stop
vm_root "cat /var/home/guest/Downloads/Wasserkreislauf.docx" > "$work/saved.docx"
unzip -p "$work/saved.docx" word/document.xml | grep -q "Von Goldfish OS" || fail "the saved file does not have the new text"
pass "check 21: Ctrl+S writes the change into the DOCX file (office-save.png)"
vm_root "cd /var/home/guest/Downloads && rm -f Wasserkreislauf.* Klassenfahrt.xlsx Water-cycle.* Class-trip.xlsx && rm -rf /var/home/guest/Documents/office-test"

fi # section office
if [[ ",${GOLDFISH_TEST_ONLY:-}," == *",pictures,"* ]]; then
    # Only on request: pictures for the website, see site-pictures.sh.
    # shellcheck source=site-pictures.sh
    source "$here/site-pictures.sh"
fi # section pictures
if [[ ",${GOLDFISH_TEST_ONLY:-}," == *",officedav,"* ]]; then
    # Only on request: Marmota Office on WebDAV drives, see office-dav-checks.sh.
    # shellcheck source=office-dav-checks.sh
    source "$here/office-dav-checks.sh"
fi # section officedav
if section netdrives; then
    # check 30: the optional part "My files" (netdrives/): see netdrives-test.sh.
    # shellcheck source=netdrives-test.sh
    source "$here/netdrives-test.sh"
fi # section netdrives
if section classroom; then
    # check 32: the classroom management (classroom/): see classroom-test.sh.
    # shellcheck source=classroom-test.sh
    source "$here/classroom-test.sh"
fi # section classroom
if section login || section reset; then
    # shellcheck source=login-lib.sh
    source "$here/login-lib.sh"
fi
if section reset; then
    # check 35: signing out resets the shared account: see reset-test.sh.
    # shellcheck source=reset-test.sh
    source "$here/reset-test.sh"
fi # section reset
if section login; then
    # check 33: signing in on the login screen, its power button: see login-test.sh.
    # shellcheck source=login-test.sh
    source "$here/login-test.sh"
fi # section login
if section stick; then
    # check 34: Device setup's page USB stick: see stick-test.sh.
    # shellcheck source=stick-test.sh
    source "$here/stick-test.sh"
    # Check 34b applied the stick's admin.json: the same password, but a new
    # salt in the boot menu's hash. Check 7 compares with the hash from here on.
    grub_hash_1=$(vm_root "grep '^GRUB2_PASSWORD=' /boot/grub2/user.cfg")
fi # section stick
if section layout; then
    # check 35: the desktop layouts taskbar and dock: see layout-test.sh.
    # shellcheck source=layout-test.sh
    source "$here/layout-test.sh"
fi # section layout
if section system; then
log "check 5: accounts and timers"
root_password=$(vm_root "getent shadow root | cut -d: -f2")
case "$root_password" in
    '!'* | '*'*) fail "root has no password: the main password opens nothing" ;;
    "$(vm_root "getent shadow admin | cut -d: -f2")") pass "check 5: root has the admin password of the installer's package until one of them is changed" ;;
    *) fail "root has another password than the one of the installer's package" ;;
esac
# English messages, whatever the system language.
sudo_guest=$(vm_root "LC_ALL=C.UTF-8 sudo -l -U guest" || true)
echo "$sudo_guest"
grep -q "not allowed" <<< "$sudo_guest" || fail "guest may use sudo"
guest_groups=$(vm_ssh id -nG guest) || fail "could not read the groups of guest"
echo "groups of guest: ${guest_groups}"
! grep -qw wheel <<< "$guest_groups" || fail "guest is in wheel"
pass "check 5: guest has no sudo and is not in wheel"
[ "$(vm_root_succeeds "runuser -u guest -- test -x /run/goldfish/admin/goldfish-update-now")" = no ] ||
    fail "guest can run the admin tools"
vm_ssh "test -x /run/goldfish/admin/goldfish-update-now" || fail "admin has no menu entry Update now"
pass "check 5: guest cannot run the admin tools, admin can"
[ "$(vm_ssh systemctl is-enabled bootc-fetch-apply-updates.timer || true)" = masked ] ||
    fail "bootc-fetch-apply-updates.timer is not masked"
[ "$(vm_ssh systemctl is-active bootc-fetch-apply-updates.timer || true)" != active ] ||
    fail "bootc-fetch-apply-updates.timer is active"
[ "$(vm_ssh systemctl is-active goldfish-update.timer)" = active ] || fail "goldfish-update.timer is not active"
vm_ssh systemctl list-timers goldfish-update.timer bootc-fetch-apply-updates.timer --all
timers=$(vm_ssh systemctl show goldfish-update.timer --property=TimersMonotonic --value)
echo "$timers"
grep -q "OnBootUSec=2min" <<< "$timers" || fail "goldfish-update.timer does not run 2 minutes after boot"
grep -q "OnUnitActiveUSec=3h" <<< "$timers" || fail "goldfish-update.timer does not repeat every 3h (UPDATE_INTERVAL)"
pass "check 5: bootc-fetch-apply-updates.timer masked and inactive, goldfish-update.timer active (2min after boot, then every 3h)"

log "check 22: random delays of the update timers"
# A time span in microseconds, as systemd reads it (so that 2h and 120min compare equal).
# (systemd writes "μs" in a UTF-8 locale, "us" otherwise.)
usec() { vm_ssh "systemd-analyze timespan '$1'" | sed -n -E 's/^ *(μ|u)s: *//p'; }
timer_props() { # timer
    vm_ssh "systemctl show $1 --property=RandomizedDelayUSec,FixedRandomDelay,Persistent,TimersMonotonic,TimersCalendar,LastTriggerUSecMonotonic,NextElapseUSecMonotonic"
}
update_delay=$(school_value UPDATE_RANDOM_DELAY)
apps_delay=$(school_value APPS_UPDATE_RANDOM_DELAY)
for timer in goldfish-update.timer goldfish-update-check.timer goldfish-apps-update.timer; do
    [ "$(vm_ssh systemctl is-active "$timer")" = active ] || fail "${timer} is not active"
    timer_props "$timer" | tee "$artifacts/${timer}.txt"
    [ "$(sed -n 's/^FixedRandomDelay=//p' "$artifacts/${timer}.txt")" = no ] || fail "${timer} has a fixed random delay"
done
delay_of() { usec "$(sed -n 's/^RandomizedDelayUSec=//p' "$artifacts/$1.txt")"; }
[ "$(delay_of goldfish-update.timer)" = "$(usec "$update_delay")" ] ||
    fail "goldfish-update.timer does not have the random delay UPDATE_RANDOM_DELAY=${update_delay}"
[ "$(delay_of goldfish-apps-update.timer)" = "$(usec "$apps_delay")" ] ||
    fail "goldfish-apps-update.timer does not have the random delay APPS_UPDATE_RANDOM_DELAY=${apps_delay}"
[ "$(delay_of goldfish-update-check.timer)" = "$(usec 3min)" ] || fail "goldfish-update-check.timer does not have a random delay of 3min"
grep -q "OnBootUSec=2min" "$artifacts/goldfish-update-check.timer.txt" || fail "goldfish-update-check.timer does not run 2 minutes after boot"
grep -qx "Persistent=yes" "$artifacts/goldfish-apps-update.timer.txt" || fail "goldfish-apps-update.timer does not catch up a missed run"
# The first download of this boot: two minutes after boot plus the random
# delay, so between 2min and 2min + UPDATE_RANDOM_DELAY (+ AccuracySec).
first_low=$(usec 2min)
first_high=$(( $(usec 2min) + $(usec "$update_delay") + $(usec 10s) ))
last=$(sed -n 's/^LastTriggerUSecMonotonic=//p' "$artifacts/goldfish-update.timer.txt")
next=$(sed -n 's/^NextElapseUSecMonotonic=//p' "$artifacts/goldfish-update.timer.txt")
if [ -z "$last" ] || [ "$last" = 0 ]; then
    first=$(usec "$next")
    echo "goldfish-update.timer has not run yet in this boot; its first run is ${next} after boot"
else
    first=$(usec "$last")
    echo "goldfish-update.timer first ran ${last} after boot"
fi
[ "$first" -ge "$first_low" ] && [ "$first" -le "$first_high" ] ||
    fail "the first download of goldfish-update.timer ($((first / 1000000)) s after boot) is not between 2min and 2min + ${update_delay}"
pass "check 22: goldfish-update.timer has RandomizedDelaySec=${update_delay} (first download $((first / 1000000)) s after boot), goldfish-apps-update.timer ${apps_delay} (Persistent), the check after boot 2min + up to 3min; no fixed delays"

log "lid switch (maintainer's instruction of 13 Dec)"
vm_root "systemd-analyze cat-config systemd/logind.conf | grep -E '^(# /|HandleLidSwitch)'" | tee "$artifacts/logind-lid.txt"
for key in HandleLidSwitch=suspend HandleLidSwitchExternalPower=ignore HandleLidSwitchDocked=ignore; do
    value=$(vm_ssh "busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager ${key%%=*}")
    echo "${key%%=*}: ${value}"
    [ "$value" = "s \"${key#*=}\"" ] || fail "logind has ${key%%=*} ${value}, expected ${key#*=}"
done
pass "lid switch: logind suspends on battery and ignores a closed lid on external power (HandleLidSwitchExternalPower=ignore, logind-lid.txt); QEMU has no lid, so the behaviour itself is a check on a real laptop"

log "check 3a: the check without download two to five minutes after boot"
deadline=$((SECONDS + 300))
# The check of this boot: earlier sections may have restarted the VM, so the
# state file can be from an earlier boot.
until vm_ssh test -s /var/lib/goldfish/update-state.json &&
    vm_root "journalctl -b --no-pager -o cat -u goldfish-update-check.service | grep -q '^Check only: '"; do
    [ $SECONDS -lt $deadline ] || fail "goldfish-update did not run within 5 minutes after boot"
    sleep 10
done
state=$(vm_ssh cat /var/lib/goldfish/update-state.json)
echo "$state"
[ "$(json_value .result "$state")" = ok ] || fail "the first update check failed"
[ "$(json_value .update_staged "$state")" = false ] || fail "an update was staged although none exists"
[ "$(json_value .update_available "$state")" = false ] || fail "an update is reported as available although none exists"
vm_root "journalctl -b --no-pager -o cat -u goldfish-update-check.service" | tee "$artifacts/goldfish-update-check.log"
grep -q "^Check only: update available: false." "$artifacts/goldfish-update-check.log" ||
    fail "goldfish-update-check.service did not check after boot"
check_started=$(vm_ssh systemctl show goldfish-update-check.service --property=ExecMainStartTimestampMonotonic --value)
echo "goldfish-update-check.service started $((check_started / 1000000)) s after boot"
[ "$check_started" -ge 120000000 ] && [ "$check_started" -le 330000000 ] ||
    fail "the check after boot did not start between 2 and 5 minutes after boot"
pass "check 3: goldfish-update-check ran $((check_started / 1000000)) s after boot (bootc upgrade --check, no download); no update available yet"

log "check 4a: Device Info before the update"
info=$(vm_ssh goldfish-device-info --json)
echo "$info"
vm_ssh goldfish-device-info --text
[ "$(json_value .version "$info")" = "$version" ] || fail "Device Info shows version $(json_value .version "$info"), expected ${version}"
[ "$(json_value .device_name "$info")" = test-01 ] || fail "Device Info shows the wrong device name"
pass "check 4: Device Info shows version ${version} and device name test-01"

log "check 2a: files before the restart"
vm_root "runuser -u guest -- bash -c 'echo test > /var/home/guest/created-by-guest.txt; mkdir -p /var/home/guest/Downloads; echo test > /var/home/guest/Downloads/download.txt; echo test > /var/tmp/guest-was-here.txt'"
# Check 31b: the note comes back after the restart even if deleted.
vm_root "rm '/var/home/guest/Downloads/0 BITTE LESEN.txt'"
vm_ssh "echo keep > ~/created-by-admin.txt"
vm_root "ls -la /var/home/guest /var/home/guest/Downloads /var/tmp/guest-was-here.txt /var/home/admin/created-by-admin.txt"

log "check 6a: what polkit allows guest's graphical session"
for action in \
    org.freedesktop.login1.set-self-linger \
    org.freedesktop.login1.set-user-linger \
    org.freedesktop.login1.set-reboot-to-firmware-setup \
    org.freedesktop.login1.set-reboot-to-boot-loader-menu \
    org.freedesktop.NetworkManager.settings.modify.system \
    org.freedesktop.fwupd.update-internal-trusted \
    org.freedesktop.fwupd.modify-device \
    org.freedesktop.Flatpak.app-install \
    org.freedesktop.sysupdate1.update \
    org.fedoraproject.FirewallD1.config \
    org.fedoraproject.FirewallD1.all \
    org.freedesktop.color-manager.install-system-wide; do
    answer=$(polkit_check "$action")
    echo "${action}: ${answer}"
    [ "$answer" = no ] || fail "polkit does not deny ${action} to guest (${answer})"
done
for action in \
    org.freedesktop.udisks2.filesystem-mount \
    org.freedesktop.udisks2.encrypted-unlock \
    org.freedesktop.login1.reboot \
    org.freedesktop.login1.power-off \
    org.freedesktop.NetworkManager.network-control \
    org.freedesktop.NetworkManager.settings.modify.own \
    org.fedoraproject.FirewallD1.config.info; do
    answer=$(polkit_check "$action")
    echo "${action}: ${answer}"
    [ "$answer" = yes ] || fail "polkit does not allow ${action} to guest (${answer})"
done
pass "check 6: polkit denies lingering, firmware and boot menu restarts, system network settings, firewall changes, system-wide colour profiles, firmware updates, software installs and Goldfish's other actions to guest; mounting and unlocking USB sticks, restart, shutdown, own network connections and reading the firewall settings stay allowed"

# Feedback 11: Device setup is in guest's menu too and asks for the admin
# password (every time) before it shows anything.
device_setup_guest_check() {
    local answer
    answer=$(polkit_check io.github.wi_wissen.GoldfishOS.device-setup)
    echo "io.github.wi_wissen.GoldfishOS.device-setup: ${answer}"
    [ "$answer" = auth ] || fail "polkit does not ask guest for the admin password for Device setup (${answer})"
    [ "$(vm_root "stat -c %a /usr/bin/goldfish-device-setup")" = 755 ] || fail "goldfish-device-setup is not executable for guest"
    as_guest "python3 -c 'from gi.repository import Gio; print(any(a.get_id() == \"io.github.wi_wissen.GoldfishOS.DeviceSetup.desktop\" for a in Gio.AppInfo.get_all()))'" |
        grep -qx True || fail "Device setup is not in guest's menu"
    # What the window could read before the password: no secret is readable by guest.
    for secret in /etc/goldfish/config/classroom.json /etc/NetworkManager/system-connections/goldfish-wifi.nmconnection /etc/shadow; do
        [ "$(vm_root_succeeds "test ! -e ${secret} || ! runuser -u guest -- head -c 1 ${secret} > /dev/null 2>&1")" = yes ] ||
            fail "guest can read ${secret}"
    done
    pass "check 6: Device setup is in guest's menu and asks for the admin password (polkit: auth); guest cannot read the school key, the Wi-Fi connection or /etc/shadow"
}
run_check device-setup-guest device_setup_guest_check

# "Check for updates now" goes through goldfish-check-now.socket, so polkit
# allows guest nothing of systemd's units: a start through polkit would let
# the caller choose the job mode, which polkit does not see.
vm_root "test -s /usr/share/polkit-1/rules.d/10-goldfish.rules" || fail "the polkit rules of Goldfish OS are missing"
! vm_root "grep -v '^ *//' /usr/share/polkit-1/rules.d/10-goldfish.rules | grep -q goldfish-check-now" ||
    fail "the polkit rules still mention goldfish-check-now"
while read -r unit verb; do
    answer=$(polkit_check org.freedesktop.systemd1.manage-units --detail unit "$unit" --detail verb "$verb")
    echo "manage-units ${verb} ${unit}: ${answer}"
    [ "$answer" != yes ] || fail "polkit lets guest ${verb} ${unit} without a password"
done <<'UNITS'
goldfish-check-now@1.service start
goldfish-check-now.service start
goldfish-check-now.socket stop
goldfish-update.service start
goldfish-apps-update.service start
goldfish-update.service stop
goldfish-update-check.service start
goldfish-update.timer stop
sshd.service start
gdm.service restart
UNITS
for action in org.freedesktop.systemd1.manage-unit-files org.freedesktop.systemd1.reload-daemon org.freedesktop.systemd1.set-environment; do
    answer=$(polkit_check "$action")
    echo "${action}: ${answer}"
    [ "$answer" != yes ] || fail "polkit allows ${action} to guest without a password"
done
pass "check 6: polkit lets guest start, stop or restart no unit without a password (not the check, the update services, its socket or other units), and not enable unit files, reload systemd or change its environment; the polkit rules have no rule for the check"

log "check 6b: the Wi-Fi password stays secret"
[ "$(vm_root "nmcli -s -g 802-11-wireless-security.psk connection show goldfish-wifi")" = test-wifi-password ] ||
    fail "root cannot read the Wi-Fi password (the check below would prove nothing)"
psk_runuser=$(vm_root "runuser -u guest -- nmcli -s -g 802-11-wireless-security.psk connection show goldfish-wifi 2>&1 || true") ||
    fail "the VM did not answer"
# The same from a program in guest's graphical session (its user manager).
vm_root "systemd-run --quiet --user --machine=guest@.host --wait --property=StandardOutput=truncate:/var/tmp/goldfish-test-psk \
    nmcli -s -g 802-11-wireless-security.psk connection show goldfish-wifi || true"
psk_session=$(vm_root "cat /var/tmp/goldfish-test-psk") || fail "nmcli did not run in guest's session"
echo "as guest: '${psk_runuser}' / in guest's session: '${psk_session}'"
! grep -q test-wifi-password <<< "${psk_runuser}${psk_session}" || fail "guest can read the Wi-Fi password"
pass "check 6: guest cannot read the Wi-Fi password, neither with runuser nor in its session"

log "check 6: guest cannot give itself a password"
shadow_before=$(vm_root "getent shadow guest | cut -d: -f2")
echo "guest's password field: ${shadow_before}"
for call in "SetPassword ss goldfishtest hint" "SetPasswordMode i 2"; do
    answer=$(as_guest "busctl --system call --allow-interactive-authorization=no org.freedesktop.Accounts /org/freedesktop/Accounts/User1000 org.freedesktop.Accounts.User ${call} 2>&1; echo exit=\$?" || true)
    echo "AccountsService ${call%% *}: ${answer//$'\n'/ }"
    grep -q "^exit=0" <<< "$answer" && fail "guest could call ${call%% *} on its own account"
done
answer=$(as_guest "printf 'x\nGoldfish-Test-7\nGoldfish-Test-7\n' | passwd 2>&1; echo exit=\$?" || true)
echo "passwd: ${answer//$'\n'/ }"
grep -q "^exit=0" <<< "$answer" && fail "guest could change its password with passwd"
[ "$(vm_root "getent shadow guest | cut -d: -f2")" = "$shadow_before" ] || fail "guest's password field changed"
# Settings -> Users in guest's session, for the record.
in_session goldfish-test-users gnome-control-center system users
sleep 8
screenshot settings-users.png
vm_root "systemctl --user --machine=guest@.host stop goldfish-test-users" || true
pass "check 6: guest cannot set a password, neither with AccountsService (SetPassword, SetPasswordMode) nor with passwd; its password field stays '${shadow_before}' (settings-users.png)"

log "check 6c: things guest could keep over a restart"
linger=$(vm_root "runuser -u guest -- loginctl enable-linger 2>&1; echo \"exit=\$?\"") || fail "the VM did not answer"
echo "$linger"
grep -q '^exit=[1-9]' <<< "$linger" || fail "guest could switch on lingering"
[ "$(vm_root_succeeds "test -e /var/lib/systemd/linger/guest")" = no ] || fail "the linger file of guest exists"
# A device where lingering was switched on before the polkit rule existed,
# with a service of guest that would start at boot.
vm_root "touch /var/lib/systemd/linger/guest"
units=/var/home/guest/.config/systemd/user
vm_root "runuser -u guest -- bash -c 'mkdir -p ${units}/default.target.wants &&
    printf \"[Service]\nExecStart=/usr/bin/touch /var/tmp/guest-service-ran\n[Install]\nWantedBy=default.target\n\" > ${units}/goldfish-test.service &&
    ln -s ../goldfish-test.service ${units}/default.target.wants/goldfish-test.service'"
# The real name, changed the way Settings does it (AccountsService).
vm_root "runuser -u guest -- busctl call org.freedesktop.Accounts /org/freedesktop/Accounts/User1000 org.freedesktop.Accounts.User SetRealName s 'Somebody Else'"
[ "$(vm_root "getent passwd guest | cut -d: -f5")" = "Somebody Else" ] || fail "the real name of guest could not be changed for the test"
# A network connection made by guest the way GNOME makes one when a pupil
# joins a Wi-Fi network: in its session, for itself only. And one made by
# root (as the admin would), which must stay.
vm_root "systemd-run --quiet --user --machine=guest@.host --wait \
    nmcli connection add type ethernet ifname eth9 con-name guest-test connection.permissions guest" ||
    fail "guest could not add a network connection for itself"
vm_root "nmcli connection add type ethernet ifname eth8 con-name admin-test > /dev/null" || fail "root could not add a network connection"
vm_root "grep -H '^permissions=' /etc/NetworkManager/system-connections/guest-test.nmconnection" | tee "$artifacts/guest-connection.txt"
grep -q 'permissions=user:guest' "$artifacts/guest-connection.txt" || fail "the connection of guest is not restricted to guest"
# Files of guest outside its home, a file in /var/tmp under a user ID of a
# user namespace (as rootless containers or systemd-nsresourced use them) and
# one of root, a crash dump, Wi-Fi switched off, a paired Bluetooth device.
vm_root "install -o guest -g guest -m 0644 /dev/null /var/lib/goldfish-test-of-guest &&
    install -o guest -g guest -d /etc/goldfish-test-of-guest &&
    install -o 600000 -g 600000 -d /var/tmp/goldfish-test-userns && touch /var/tmp/goldfish-test-userns/file &&
    install -m 0644 /dev/null /var/tmp/goldfish-test-of-root &&
    mkdir -p /var/lib/systemd/coredump && touch /var/lib/systemd/coredump/core.test.1000.0123.42.1700000000000000.zst &&
    nmcli radio wifi off &&
    mkdir -p /var/lib/bluetooth/00:11:22:33:44:55/66:77:88:99:AA:BB &&
    touch /var/lib/bluetooth/00:11:22:33:44:55/settings /var/lib/bluetooth/00:11:22:33:44:55/66:77:88:99:AA:BB/info"
[ "$(vm_ssh nmcli radio wifi)" = disabled ] || fail "Wi-Fi could not be switched off for the test"

log "check 3d: an older version under the same tag is refused"
sudo podman push --tls-verify=false "${registry_host}/${repo}:older" "docker://${registry_host}/${repo}:latest"
signing_sign "${registry_host}/${repo}:latest" "${registry_guest}/${repo}"
! vm_ssh systemctl start goldfish-update.service || fail "goldfish-update went back to an older version"
vm_root "journalctl -b -u goldfish-update.service --no-pager -o cat -n 20; cat /var/lib/goldfish/update-state.json; goldfish-device-info --json" > "$artifacts/older-version.txt"
grep -q "offers version 2020.1.1.1, which is older than ${version}" "$artifacts/older-version.txt" || fail "the older version was refused for another reason (older-version.txt)"
[ "$(vm_ssh "jq -r '[.result, .update_staged] | @tsv' /var/lib/goldfish/update-state.json")" = "$(printf 'failed\tfalse')" ] ||
    fail "the refused older version is staged or not reported (older-version.txt)"
pass "check 3d: goldfish-update refuses the signed older version 2020.1.1.1 under the tag the device follows (older-version.txt)"

log "check 3b: a newer image appears in the registry"
sudo podman push --tls-verify=false "${registry_host}/${repo}:next" "docker://${registry_host}/${repo}:latest"

log "check 3c: the newer image without a valid signature is refused"
refused() { # WHAT FILE REASON
    ! vm_ssh systemctl start goldfish-update.service || fail "goldfish-update accepted the image $1"
    vm_root "journalctl -b -u goldfish-update.service --no-pager -o cat -n 20; cat /var/lib/goldfish/update-state.json" > "$artifacts/$2"
    [ "$(vm_ssh "jq -r '[.result, .update_staged] | @tsv' /var/lib/goldfish/update-state.json")" = "$(printf 'failed\tfalse')" ] ||
        fail "the image $1 was not refused ($2)"
    grep -q "$3" "$artifacts/$2" || fail "the image $1 was refused for another reason ($2)"
}
refused "without a signature" signature-missing.txt "signature was required"
signing_sign "${registry_host}/${repo}:latest" "${registry_guest}/${repo}" spare
refused "signed with a key the device does not know" signature-wrong.txt "signature verification failed"
vm_root "mv /etc/containers/policy.json /root/policy.json.test"
refused "of a registry the image's own rules do not know" signature-unknown.txt "rejected by policy"
vm_root "mv /root/policy.json.test /etc/containers/policy.json && restorecon /etc/containers/policy.json"
signing_sign "${registry_host}/${repo}:latest" "${registry_guest}/${repo}"
pass "check 3c: goldfish-update refuses the newer image without a signature, signed with an unknown key and from a registry its rules do not know; nothing is staged (signature-*.txt)"

log "check 24: a device that is on only briefly downloads a found update from its third boot on"
# The check counts the boots on which it found an update that was not
# downloaded (once per boot). A count from earlier boots is planted.
plant_pending() { # count
    vm_root "jq '.pending_boots = $1 | .pending_boot_id = \"an-earlier-boot\"' /var/lib/goldfish/update-state.json > /tmp/goldfish-state &&
        cat /tmp/goldfish-state > /var/lib/goldfish/update-state.json"
}
plant_pending 1
catchup_since=$(vm_ssh date +%s)
vm_root "systemctl start goldfish-update-check.service && systemctl start goldfish-update-check.service" ||
    fail "goldfish-update-check.service failed"
[ "$(vm_ssh "jq -r .pending_boots /var/lib/goldfish/update-state.json")" = 2 ] ||
    fail "two checks in the same boot did not count this boot exactly once"
! vm_root "journalctl --no-pager -o cat -u goldfish-update-check.service --since=@${catchup_since} | grep -q 'downloading it now'" ||
    fail "the update was downloaded at once on the second boot"
[ "$(vm_ssh "jq -r .update_staged /var/lib/goldfish/update-state.json")" = false ] || fail "an update was staged on the second boot"
plant_pending 2
catchup_since=$(vm_ssh date +%s)
vm_root "systemctl start goldfish-update-check.service" || fail "goldfish-update-check.service failed"
vm_root "journalctl --no-pager -o cat -u goldfish-update-check.service --since=@${catchup_since}" | tee "$artifacts/catch-up-image.log"
grep -q "^The update was found on 3 boots without a download; downloading it now instead of after the random delay." "$artifacts/catch-up-image.log" ||
    fail "the check did not start the download on the third boot"
deadline=$((SECONDS + 900))
until vm_root "journalctl --no-pager -o cat -u goldfish-update.service --since=@${catchup_since} | grep -q '^Notified guest'"; do
    [ $SECONDS -lt $deadline ] || fail "the download started by the check did not stage the update within 15 minutes"
    sleep 1
done
screenshot update-notification.png
[ "$(vm_ssh "jq -r '[.update_staged, .pending_boots] | @tsv' /var/lib/goldfish/update-state.json")" = "$(printf 'true\t0')" ] ||
    fail "the staged update did not set the count of boots back to 0"
pass "check 24: the check counts a boot once (two checks: count 2, nothing downloaded); on the third boot it downloads the update at once and the staged update sets the count back to 0 (catch-up-image.log)"

log "check 3b: Update now starts goldfish-update"
# As admin, without sudo: the polkit rule lets admin start the service (this
# is what the "Update now" tool does).
vm_ssh systemctl start goldfish-update.service || fail "goldfish-update.service failed"
state=$(vm_ssh cat /var/lib/goldfish/update-state.json)
echo "$state"
[ "$(json_value .update_staged "$state")" = true ] || fail "no update staged"
[ "$(json_value .staged_version "$state")" = "$next_version" ] || fail "the staged version is not ${next_version}"
bootc_status=$(vm_root "bootc status --format json")
[ "$(json_value .status.staged.image.version "$bootc_status")" = "$next_version" ] ||
    fail "bootc status shows no staged ${next_version}"
vm_root "bootc status"
vm_root "journalctl -b -u goldfish-update.service --no-pager" | tee "$artifacts/goldfish-update.log"
grep -q "Notified guest" "$artifacts/goldfish-update.log" || fail "guest was not notified"
pass "check 3: goldfish-update staged ${next_version} with bootc upgrade and notified guest (update-notification.png); Update now as admin works; no restart"
# goldfish-update drops a staged version it must not keep with this command;
# the next run stages the newer version again.
vm_root "ostree admin undeploy 0" || fail "ostree admin undeploy does not drop a staged deployment"
[ "$(json_value .status.staged "$(vm_root "bootc status --format json")")" = null ] || fail "the staged deployment is still there after ostree admin undeploy"
vm_ssh systemctl start goldfish-update.service || fail "goldfish-update.service failed after the staged version was dropped"
[ "$(json_value .status.staged.image.version "$(vm_root "bootc status --format json")")" = "$next_version" ] ||
    fail "${next_version} is not staged again"
# Another check finds the same staged version and does not notify again.
vm_ssh systemctl start goldfish-update.service || fail "another run of goldfish-update.service failed"
vm_root "journalctl -b -u goldfish-update.service --no-pager" > "$artifacts/goldfish-update.log"
[ "$(grep -c "Notified guest" "$artifacts/goldfish-update.log")" = 1 ] || fail "guest was notified twice about ${next_version}"
grep -q "already been told about ${next_version}" "$artifacts/goldfish-update.log" || fail "the second run did not recognise the notified version"
pass "check 3: a second check does not notify guest again about ${next_version}"

info=$(vm_ssh goldfish-device-info --json)
echo "$info"
[ "$(json_value .update_staged "$info")" = true ] && [ "$(json_value .staged_version "$info")" = "$next_version" ] ||
    fail "Device Info does not show the staged update"
pass "check 4: Device Info shows that ${next_version} waits for a restart"
device_info_screenshot device-info-1.png
# Feedback 15: with a staged update Device Info offers "Jetzt neu starten".
restart_button_check() {
    ocr device-info-1.png > /dev/null
    ocr_inverted device-info-1.png > /dev/null
    if cat "$artifacts/device-info-1.txt" "$artifacts/device-info-1-inverted.txt" | grep -q -i "neu starten"; then
        pass "check 4: Device Info shows the button Jetzt neu starten with a staged update (device-info-1.png)"
    else
        echo "note: OCR did not find 'Jetzt neu starten' on device-info-1.png; look at the screenshot"
    fi
}
run_check device-info-restart restart_button_check

log "check 23: Check for updates now, as guest, without a password"
# What the button does, from guest's session (its user manager, where the
# apps of the session run): twice at the same time, as a double press would.
check_as_guest() { # numbers...
    # One transient unit that starts the presses at the same time: several
    # systemd-run --machine calls in parallel fail in the transport.
    local n cmd=""
    for n in "$@"; do
        cmd+="( LANG=de_DE.UTF-8 goldfish-device-info --check-updates --text; echo exit=\$? ) > /var/tmp/goldfish-test-check-${n} 2>&1 & "
    done
    vm_root "systemd-run --quiet --user --machine=guest@.host --wait --collect bash -c '${cmd} wait'" || true
    for n in "$@"; do
        vm_root "cat /var/tmp/goldfish-test-check-${n}" | tee "$artifacts/check-updates-${n}.txt"
    done
}
update_runs() { vm_root "journalctl -b --no-pager -o cat -u goldfish-update.service | grep -c '^Checking '" || true; }
apps_runs() { vm_root "journalctl -b --no-pager -o cat -u goldfish-apps-update.service | grep -c '^+ flatpak update '" || true; }
# What the presses must do is in goldfish-check-now's journal: one check,
# the other press waits for it. The units also have other starters, the
# timers (goldfish-update.timer: 2min plus up to 30min after boot). In build
# 50317657563 goldfish-update.service ran a second time 5 ms after the
# check's run, while goldfish-check-now had started it once. A run of a
# timer that triggered meanwhile is not a press; it is allowed on top of
# the expected count, any other extra run fails.
timer_trigger() { vm_ssh "systemctl show $1 --property=LastTriggerUSecMonotonic --value"; }
# Runs of a unit since BEFORE: exactly EXPECTED, or EXPECTED + 1 if the
# unit's timer triggered meanwhile (the timer's run, not merged into the
# check's).
runs_ok() { # before now expected timer-before timer-now
    [ "$2" = $(($1 + $3)) ] || { [ "$4" != "$5" ] && [ "$2" = $(($1 + $3 + 1)) ]; }
}
journal_cursor() { vm_root "journalctl -n 1 --show-cursor --no-pager -o cat" | sed -n 's/^-- cursor: //p'; }
# What goldfish-check-now (the service behind the button) did since CURSOR.
check_now_log() { vm_root "journalctl --after-cursor='$1' --no-pager -o cat -t goldfish-check-now" || true; }
update_runs_before=$(update_runs)
apps_runs_before=$(apps_runs)
update_timer_before=$(timer_trigger goldfish-update.timer)
apps_timer_before=$(timer_trigger goldfish-apps-update.timer)
cursor=$(journal_cursor)
check_as_guest 1 2
for n in 1 2; do
    grep -qx "exit=0" "$artifacts/check-updates-${n}.txt" || fail "Check for updates now (run ${n}) did not succeed"
    grep -q "^image: staged: System: Update bereit – bitte neu starten: Version ${next_version} " "$artifacts/check-updates-${n}.txt" ||
        fail "Check for updates now (run ${n}) does not report the staged update ${next_version}"
    grep -q -E "^apps: (none|updated): Apps: " "$artifacts/check-updates-${n}.txt" ||
        fail "Check for updates now (run ${n}) does not report the app update"
done
check_now_log "$cursor" | tee "$artifacts/check-now-presses.log"
# Everything systemd did meanwhile (who else started the units: a timer, a
# reload that drew a new random delay), for the record.
vm_root "journalctl --after-cursor='${cursor}' --no-pager -o short-monotonic _PID=1" > "$artifacts/check-now-presses-systemd.log" 2>&1 || true
update_timer_now=$(timer_trigger goldfish-update.timer)
apps_timer_now=$(timer_trigger goldfish-apps-update.timer)
echo "timers (last trigger after boot): goldfish-update.timer ${update_timer_before:-never} -> ${update_timer_now:-never}, goldfish-apps-update.timer ${apps_timer_before:-never} -> ${apps_timer_now:-never}"
[ "$(grep -c '^Request from guest' "$artifacts/check-now-presses.log")" = 2 ] &&
    [ "$(grep -c '^Starting goldfish-update.service and goldfish-apps-update.service' "$artifacts/check-now-presses.log")" = 1 ] &&
    [ "$(grep -c '^A check is running; waiting for it' "$artifacts/check-now-presses.log")" = 1 ] ||
    fail "two presses at the same time did not give one check and one press that waits for it (check-now-presses.log)"
runs_ok "$update_runs_before" "$(update_runs)" 1 "$update_timer_before" "$update_timer_now" &&
    runs_ok "$apps_runs_before" "$(apps_runs)" 1 "$apps_timer_before" "$apps_timer_now" ||
    fail "two presses at the same time did not run the image update and the app update exactly once (runs: image ${update_runs_before} -> $(update_runs), apps ${apps_runs_before} -> $(apps_runs); check-now-presses.log)"
pass "check 23: guest pressed Check for updates now twice at the same time without a password: one check (the second press waited for it), one run of the image update and of the app update, both presses report the staged ${next_version} and the app update (check-updates-1.txt, check-updates-2.txt, check-now-presses.log)"
# A third press right after: within five minutes nothing is started again.
update_runs_before=$(update_runs)
apps_runs_before=$(apps_runs)
update_timer_before=$(timer_trigger goldfish-update.timer)
apps_timer_before=$(timer_trigger goldfish-apps-update.timer)
cursor=$(journal_cursor)
check_as_guest 3
check_now_log "$cursor" | tee "$artifacts/check-now-press-3.log"
update_timer_now=$(timer_trigger goldfish-update.timer)
apps_timer_now=$(timer_trigger goldfish-apps-update.timer)
grep -qx "exit=0" "$artifacts/check-updates-3.txt" || fail "Check for updates now (run 3) did not succeed"
grep -q "^image: cooldown: .*Gerade erst geprüft; eine neue Suche ist in [1-5] Min. möglich." "$artifacts/check-updates-3.txt" ||
    fail "a press right after a check is not refused with the waiting time"
grep -q "^The last check ended [0-9]* s ago; not starting another" "$artifacts/check-now-press-3.log" &&
    ! grep -q '^Starting goldfish-update.service' "$artifacts/check-now-press-3.log" ||
    fail "a press right after a check started the updates again (check-now-press-3.log)"
runs_ok "$update_runs_before" "$(update_runs)" 0 "$update_timer_before" "$update_timer_now" &&
    runs_ok "$apps_runs_before" "$(apps_runs)" 0 "$apps_timer_before" "$apps_timer_now" ||
    fail "a press right after a check started the updates again"
pass "check 23: a press right after a check starts nothing and says when the next check is possible (check-updates-3.txt)"
# The same mechanism must not start, stop or restart anything else.
while read -r verb unit; do
    answer=$(vm_root "systemd-run --quiet --user --machine=guest@.host --wait --collect \
        --property=StandardOutput=truncate:/var/tmp/goldfish-test-deny --property=StandardError=truncate:/var/tmp/goldfish-test-deny \
        systemctl ${verb} --no-ask-password ${unit} > /dev/null 2>&1; echo \$?; cat /var/tmp/goldfish-test-deny")
    echo "guest: systemctl ${verb} ${unit}: ${answer//$'\n'/ }"
    [ "$(head -n 1 <<< "$answer")" != 0 ] || fail "guest could ${verb} ${unit}"
done <<'UNITS'
start goldfish-update.service
start goldfish-apps-update.service
start goldfish-update-check.service
start goldfish-check-now@1.service
start --job-mode=replace-irreversibly goldfish-check-now@1.service
start --job-mode=replace-irreversibly goldfish-update.service
start --job-mode=flush goldfish-update.service
start --job-mode=isolate goldfish-update.service
stop goldfish-check-now.socket
stop goldfish-update.timer
stop goldfish-apps-update.timer
UNITS
[ "$(vm_ssh systemctl is-active goldfish-update.timer goldfish-apps-update.timer goldfish-check-now.socket | sort -u)" = active ] ||
    fail "an update timer or the socket of the check was stopped by guest"
# Not even root can start the check's service directly (RefuseManualStart):
# it runs only for a connection to the socket.
[ "$(vm_root_succeeds "systemctl start goldfish-check-now@1.service 2> /dev/null")" = no ] ||
    fail "goldfish-check-now@1.service could be started directly"
# The service answers only root, guest and admin.
refused=$(vm_root "runuser -u nobody -- python3 -c 'import socket; s = socket.socket(socket.AF_UNIX); s.connect(\"/run/goldfish/check-now.sock\"); print(s.makefile().read().strip().splitlines()[-1])'")
echo "nobody: ${refused}"
[ "$(json_value .refused "$refused")" = true ] || fail "the check did not refuse the account nobody"
# The waiting time counts from the end of the last check, on the clock since boot.
[ "$(vm_ssh "jq -r '.finished_uptime >= .started_uptime and .finished_uptime > 0' /run/goldfish/check-now.json")" = true ] ||
    fail "the result of the check has no end time on the clock since boot"
pass "check 23: guest cannot start the update services or the check's service directly (in any job mode: replace-irreversibly, flush, isolate) or stop its socket and the timers; root cannot start the check's service directly; the account nobody is refused; the waiting time counts from the end of the last check"
# The window, in the system language, after pressing the button. The result
# of the earlier presses is removed first, so that this is a full check.
vm_root "rm -f /run/goldfish/check-now.json /var/tmp/goldfish-info-report.json"
wake_screen
vm_root "systemd-run --quiet --user --machine=guest@.host --unit=goldfish-test-device-info-check --setenv=GOLDFISH_INFO_REPORT=/var/tmp/goldfish-info-report.json goldfish-device-info --check-updates"
check_text=""
for _ in $(seq 24); do
    sleep 5
    screenshot device-info-check.png
    check_text=$(ocr device-info-check.png)
    grep -q "Update bereit" <<< "$check_text" && grep -q -E "aktuell|aktualisiert" <<< "$check_text" &&
        ! grep -q "werden aktualisiert" <<< "$check_text" && break
done
# The window writes its report (check device-info-size) 1.5 s after the
# result; it is not stopped before.
for _ in $(seq 10); do
    vm_root "test -s /var/tmp/goldfish-info-report.json" && break
    sleep 1
done
vm_root "systemctl --user --machine=guest@.host stop goldfish-test-device-info-check" || true
grep -q "Jetzt nach Updates suchen" <<< "$(ocr_inverted device-info-check.png)" || fail "Device Info has no button Jetzt nach Updates suchen (device-info-check.png)"
# The status rows as the window reports them (test hook), next to the OCR
# text: tesseract sometimes drops a whole line of the screenshot.
check_text+=$'\n'$(vm_root "jq -r '.rows // {} | .[]' /var/tmp/goldfish-info-report.json 2> /dev/null" || true)
grep -q "Update bereit" <<< "$check_text" || fail "Device Info does not show the staged update after the check (device-info-check.png)"
grep -q -E "Alle sind aktuell|aktualisiert" <<< "$check_text" || fail "Device Info does not show the result of the app update (device-info-check.png)"
pass "check 23: Device Info shows the button and the result in German: system update ready, apps up to date or updated (device-info-check.png)"

# Feedback 27: the window grows with the results of the check; the last
# status row is inside the window, or the window takes the screen's height
# and scrolls (report of the window, written after the check).
device_info_size_check() {
    local report
    report=$(vm_root "cat /var/tmp/goldfish-info-report.json 2> /dev/null; rm -f /var/tmp/goldfish-info-report.json" || true)
    echo "$report" | tee "$artifacts/device-info-size.json"
    [ -n "$report" ] || fail "Device Info wrote no report after the check (device-info-size.json)"
    if [ "$(jq -r .last_row_visible <<< "$report")" != true ]; then
        [ "$(jq -r .scrollable <<< "$report")" = true ] &&
            [ "$(jq -r '.window_height >= .screen_height - 2' <<< "$report")" = true ] ||
            fail "the last status row of Device Info is outside the window, which neither fills the screen nor scrolls (device-info-size.json)"
    fi
    pass "check 23: the last status row of Device Info is visible, or the window fills the screen and scrolls (device-info-size.json)"
}
run_check device-info-size device_info_size_check

log "check 24: the app update catches up from the third boot on which it is due"
# The update of check 23 completed: the count is 0 and the time is recent.
[ "$(vm_ssh "jq -r '(.update_pending_boots // 0 | tostring) + \" \" + ((now - .last_update) < 3600 | tostring)' /var/lib/goldfish/apps-state.json")" = "0 true" ] ||
    fail "the completed app update did not record its time and set the count to 0 ($(vm_ssh cat /var/lib/goldfish/apps-state.json))"
plant_apps_pending() { # count
    vm_root "jq '.last_update = (now - 2 * 86400 | floor) | .update_pending_boots = $1 | .update_pending_boot_id = \"an-earlier-boot\"' /var/lib/goldfish/apps-state.json > /tmp/goldfish-state &&
        cat /tmp/goldfish-state > /var/lib/goldfish/apps-state.json"
}
wait_apps_run() { # since
    local deadline=$((SECONDS + 300))
    until vm_root "journalctl --no-pager -o cat -u goldfish-apps.service --since=@$1 | grep -q '^All ${app_count} apps of the list are installed.'"; do
        [ $SECONDS -lt $deadline ] || fail "goldfish-apps did not confirm the apps within 5 minutes"
        sleep 5
    done
    sleep 3
}
plant_apps_pending 1
apps_since=$(vm_ssh date +%s)
vm_root "systemctl restart goldfish-apps.service"
wait_apps_run "$apps_since"
vm_root "journalctl --no-pager -o cat -u goldfish-apps.service --since=@${apps_since}" | tee "$artifacts/catch-up-apps-2.log"
grep -q "^The app update is due (2 boot(s) without a completed update)." "$artifacts/catch-up-apps-2.log" ||
    fail "goldfish-apps did not count the second boot with a due app update"
! grep -q "^Starting the app update now" "$artifacts/catch-up-apps-2.log" || fail "the app update was started at once on the second boot"
plant_apps_pending 2
apps_since=$(vm_ssh date +%s)
vm_root "systemctl restart goldfish-apps.service"
wait_apps_run "$apps_since"
vm_root "journalctl --no-pager -o cat -u goldfish-apps.service --since=@${apps_since}" | tee "$artifacts/catch-up-apps-3.log"
grep -q "^Starting the app update now instead of after the random delay." "$artifacts/catch-up-apps-3.log" ||
    fail "goldfish-apps did not start the app update on the third boot with a due update"
deadline=$((SECONDS + 900))
until [ "$(vm_ssh "jq -r '.update_pending_boots // 0' /var/lib/goldfish/apps-state.json")" = 0 ]; do
    [ $SECONDS -lt $deadline ] || fail "the app update started by goldfish-apps did not complete within 15 minutes"
    sleep 5
done
[ "$(vm_ssh "jq -r '(now - .last_update) < 3600' /var/lib/goldfish/apps-state.json")" = true ] ||
    fail "the app update did not record its time"
pass "check 24: the app update, due for two days, is counted once per boot (count 2: not started); on the third boot goldfish-apps starts it at once, and the completed update sets the count to 0 (catch-up-apps-*.log)"

log "check 16b: a new start of goldfish-apps finds every app installed"
apps_since=$(vm_ssh date +%s)
vm_root "systemctl restart goldfish-apps.service"
deadline=$((SECONDS + 300))
until vm_root "journalctl --no-pager -o cat -u goldfish-apps.service --since=@${apps_since} | grep -q '^All ${app_count} apps of the list are installed.'"; do
    [ $SECONDS -lt $deadline ] || fail "goldfish-apps did not confirm the apps within 5 minutes"
    sleep 5
done
! vm_root "journalctl --no-pager -o cat -u goldfish-apps.service --since=@${apps_since} | grep -q -e '^Notified' -e '^+ flatpak install'" ||
    fail "goldfish-apps installed or notified again although every app is installed"
pass "check 16: started again with every app installed, goldfish-apps had nothing to install and showed no notification"

log "check 14a: a wallpaper from the installer stick (reading the stick)"
# A plain orange picture stands in for the school's wallpaper.jpg on the
# stick; desktop.json names it and keeps the bookmarks.
vm_root "cp /root/netdrives.json.firstboot /etc/goldfish/config/netdrives.json"
stick_from_config
vm_root "python3 -c 'import gi; gi.require_version(\"GdkPixbuf\", \"2.0\"); from gi.repository import GdkPixbuf; p = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 1920, 1080); p.fill(0xF5821FFF); p.savev(\"/root/stick/wallpaper.jpg\", \"jpeg\", [], [])' &&
    jq '.wallpaper = \"wallpaper.jpg\"' /etc/goldfish/config/desktop.json > /root/stick/desktop.json"
read_stick read-stick-wallpaper.txt || fail "reading the stick with a wallpaper failed"
vm_root "rm -rf /root/stick"
vm_ssh "test -s /etc/goldfish/config/wallpaper.jpg" || fail "the wallpaper was not copied to /etc/goldfish/config/wallpaper.jpg"
[ "$(vm_ssh "jq -r .wallpaper /etc/goldfish/config/desktop.json")" = wallpaper.jpg ] || fail "desktop.json does not name the wallpaper"
vm_ssh "jq -e '.policies.Bookmarks | length == 2' ${firefox_policy}" > /dev/null || fail "reading the stick lost the bookmarks"
[ "$(vm_ssh "jq -r '.services[0].name' /etc/goldfish/config/netdrives.json")" = Schulserver ] || fail "reading the stick lost netdrives.json"
# Without My files again before the next session starts (see check 29a).
vm_root "rm /etc/goldfish/config/netdrives.json"
[ "$(vm_ssh hostname)" = test-01 ] || fail "reading the stick changed the device name"
# The staged update is written to /boot at the shutdown. An automount on /boot
# (systemd-gpt-auto-generator) would take the bind mount of /boot away first.
vm_root "findmnt -o TARGET,SOURCE,FSTYPE,VFS-OPTIONS /boot; systemctl is-enabled boot.automount || true;
    unshare --mount --propagation private -- mount -o remount,rw /boot && echo 'remounting /boot read-write works'" || true
if vm_root "findmnt --noheadings --types autofs /boot" | grep -q .; then
    fail "there is an automount on /boot; ostree could not finalize the staged update at the shutdown"
fi
# Without the automount bootupd still reaches the EFI system partition: it
# mounts the partition itself while it works (bootc issue #1673).
vm_root "bootupctl status" | tee "$artifacts/bootupctl-status.txt" || fail "bootupctl status failed with boot.automount masked"
vm_root "bootupctl update" | tee "$artifacts/bootupctl-update.txt" || fail "bootupctl update failed with boot.automount masked"
grep -q -i "efi" "$artifacts/bootupctl-status.txt" || fail "bootupctl status does not show the EFI component"
esp=$(vm_root "lsblk --noheadings --raw --paths -o NAME,PARTTYPE | awk 'tolower(\$2) == \"c12a7328-f81f-11d2-ba4b-00a0c93ec93b\" { print \$1 }'")
[ -n "$esp" ] || fail "no EFI system partition found"
[ -z "$(vm_root "findmnt --noheadings --source ${esp} -o TARGET" || true)" ] || fail "the EFI system partition ${esp} stays mounted after bootupctl"
pass "check 14: with boot.automount masked, bootupctl status and update work (they mount the EFI system partition while they need it; bootupctl-status.txt, bootupctl-update.txt), and the partition is not mounted afterwards"

# What root (or a gap) could leave in guest's account; the reset at boot
# must put it back as sysusers defines it.
vm_root "usermod --password goldfish-planted-hash --append --groups audio --shell /bin/sh guest && getent shadow guest | cut -d: -f1,2 && id guest"

log "check 6e: a power mode, waiting print jobs and switched-off radios, for the reset"
# The power mode as Settings switches it (tuned-ppd's D-Bus interface).
power_profile() { # [new profile]
    local name answer
    for name in org.freedesktop.UPower.PowerProfiles net.hadess.PowerProfiles; do
        if [ $# -eq 0 ]; then
            # busctl answers: s "balanced"
            answer=$(vm_root "busctl get-property ${name} /${name//.//} ${name} ActiveProfile 2> /dev/null" || true)
            if [[ $answer =~ ^s\ \"(.+)\"$ ]]; then
                echo "${BASH_REMATCH[1]}"
                return 0
            fi
        else
            vm_root "busctl set-property ${name} /${name//.//} ${name} ActiveProfile s $1 2> /dev/null" && return 0
        fi
    done
    return 1
}
power_before=$(power_profile) || fail "the power mode could not be read"
[ -n "$power_before" ] || fail "the power mode could not be read"
power_planted=power-saver
[ "$power_before" != power-saver ] || power_planted=balanced
power_profile "$power_planted" || fail "the power mode could not be switched to ${power_planted}"
sleep 2
[ "$(power_profile)" = "$power_planted" ] || fail "the power mode did not change to ${power_planted}"
vm_root "grep -H . /etc/tuned/ppd_base_profile /etc/tuned/active_profile /etc/tuned/profile_mode || true" | tee "$artifacts/power-profile-planted.txt"
echo "power mode: ${power_before}, switched to ${power_planted}"
# A print job waiting in the queue, as CUPS keeps it.
vm_root "install -o root -g lp -m 0600 /dev/null /var/spool/cups/c09999 &&
    printf 'goldfish test' > /var/spool/cups/d09999-001 && chown root:lp /var/spool/cups/d09999-001 && chmod 0640 /var/spool/cups/d09999-001"
# systemd-rfkill would switch radios off again that someone switched off.
[ "$(vm_ssh systemctl is-enabled systemd-rfkill.service systemd-rfkill.socket 2> /dev/null | sort -u)" = masked ] ||
    fail "systemd-rfkill.service and .socket are not masked"

log "check 23b: the device restarts while a check runs"
old_boot_23b=$(boot_id)
# The app update of the check is held for 15 minutes (a drop-in in /run,
# gone after the restart), and guest presses the button.
vm_root "mkdir -p /run/systemd/system/goldfish-apps-update.service.d &&
    printf '[Service]\nExecStartPre=/usr/bin/sleep 900\n' > /run/systemd/system/goldfish-apps-update.service.d/goldfish-test-slow.conf &&
    systemctl daemon-reload && rm -f /run/goldfish/check-now.json"
vm_root "systemd-run --quiet --user --machine=guest@.host --unit=goldfish-test-check-busy goldfish-device-info --check-updates --text"
deadline=$((SECONDS + 300))
until vm_ssh "systemctl list-units --no-legend --state=active 'goldfish-check-now@*' | grep -q . &&
    [ \"\$(systemctl show goldfish-apps-update.service --property=ActiveState --value)\" = activating ]"; do
    [ $SECONDS -lt $deadline ] || fail "the check did not start the (held) app update within 5 minutes"
    sleep 3
done
vm_ssh "systemctl list-units --no-legend 'goldfish-check-now@*' goldfish-apps-update.service"

log "check 25a: Restart in guest's session acts at once, without the countdown dialog"
wake_screen
[ "$(as_guest "gsettings get org.gnome.SessionManager logout-prompt")" = false ] ||
    fail "logout-prompt is not false in guest's session"
# Ctrl+Alt+Del would now log out at once; it does nothing.
shell_pid=$(vm_ssh pgrep -u guest -x gnome-shell)
monitor "sendkey ctrl-alt-delete"
sleep 5
screenshot ctrl-alt-delete.png
if shows_countdown ctrl-alt-delete.png; then
    press esc
    fail "Ctrl+Alt+Del brought up the log out dialog (ctrl-alt-delete.png)"
fi
[ "$(vm_ssh pgrep -u guest -x gnome-shell || true)" = "$shell_pid" ] || fail "Ctrl+Alt+Del ended guest's session"
pass "check 25a: Ctrl+Alt+Del does nothing in guest's session (ctrl-alt-delete.png)"
# Control: with GNOME's default (logout-prompt true) the same request brings
# up the dialog that restarts after a countdown; Escape cancels it. This
# shows that the screenshot below would show the dialog if it came.
as_guest "gsettings set org.gnome.SessionManager logout-prompt true"
session_end_request Reboot > /dev/null
sleep 5
screenshot restart-dialog-default.png
dialog_shown=no
if shows_countdown restart-dialog-default.png; then dialog_shown=yes; fi
press esc
sleep 3
as_guest "gsettings reset org.gnome.SessionManager logout-prompt"
[ "$dialog_shown" = yes ] ||
    fail "control: with logout-prompt true the countdown dialog was not found on restart-dialog-default.png"
[ "$(as_guest "gsettings get org.gnome.SessionManager logout-prompt")" = false ] ||
    fail "logout-prompt is not false again after the control"
[ "$(boot_id)" = "$old_boot_23b" ] || fail "the VM restarted although the dialog was cancelled"
pass "check 25a control: with GNOME's default the restart request shows the countdown dialog (restart-dialog-default.png); Escape cancels it"

restart_started=$SECONDS
restart_requested=$(session_end_request Reboot)
sleep 3
# The VM may already have switched the display off or restarted; then there
# is nothing to read.
if screenshot restart-no-dialog.png && shows_countdown restart-no-dialog.png; then
    fail "the countdown dialog is shown after Restart (restart-no-dialog.png)"
fi
sleep 10
wait_for_ssh "$old_boot_23b"
restart_seconds=$((SECONDS - restart_started))
echo "the restart took ${restart_seconds} s"
[ "$restart_seconds" -lt 400 ] || fail "the restart while a check ran took ${restart_seconds} s"
restart_delay=$(end_request_delay "$restart_requested" restart-request.log)
echo "logind started the restart ${restart_delay} s after the request"
[ "$(echo "$restart_delay < 15" | bc)" = 1 ] || fail "the restart started ${restart_delay} s after the request (the countdown dialog takes 60 s)"
pass "check 25a: Restart from guest's session (the call of the system menu and the start menu) started the restart after ${restart_delay} s, without a dialog (restart-no-dialog.png, restart-request.log)"
pass "check 23b: the device restarted in ${restart_seconds} s while a check ran (its app update held), so a running check does not block a restart"

log "after the restart"
wait_for_desktop
sleep 20
screenshot desktop-2.png

log "check 14b: the device's wallpaper is used after the restart"
[ "$(vm_ssh readlink /run/goldfish/wallpaper.jpg)" = /etc/goldfish/config/wallpaper.jpg ] ||
    fail "the wallpaper of this device is not used"
[ "$(as_guest "gsettings get org.gnome.desktop.background picture-uri")" = "'file:///run/goldfish/wallpaper.jpg'" ] ||
    fail "the wallpaper setting changed"
vm_root "journalctl -b -u goldfish-wallpaper.service --no-pager"
pass "check 14: the wallpaper from the installer stick replaces the default (desktop-2.png shows it)"

log "check 16c: the update changed the app list: Text Editor removed, two apps that cannot be installed"
deadline=$((SECONDS + 300))
until vm_root "journalctl -b --no-pager -o cat -u goldfish-apps.service | grep -q '^Error: not installed: org.example.GoldfishTestDoesNotExist'"; do
    [ $SECONDS -lt $deadline ] || fail "goldfish-apps did not try the new list within 5 minutes after the restart"
    sleep 5
done
vm_root "journalctl -b --no-pager -o cat -u goldfish-apps.service" | tee "$artifacts/goldfish-apps-changed-list.log"
grep -q "^org.gnome.TextEditor is no longer in the list and was uninstalled." "$artifacts/goldfish-apps-changed-list.log" ||
    fail "goldfish-apps did not uninstall Text Editor, which the update removed from the list"
[ "$(vm_root_succeeds "flatpak info --system org.gnome.TextEditor > /dev/null 2>&1")" = no ] || fail "Text Editor is still installed"
# Further attempts follow; the users are told once (as soon as guest's
# session is there), and a failure after that does not tell them again.
deadline=$((SECONDS + 900))
until vm_root "journalctl -b --no-pager -o cat -u goldfish-apps.service | grep -q '^The users were already told today that apps are missing.'"; do
    [ $SECONDS -lt $deadline ] || fail "goldfish-apps did not try again after telling the users"
    sleep 10
done
vm_root "journalctl -b --no-pager -o cat -u goldfish-apps.service" > "$artifacts/goldfish-apps-changed-list.log"
[ "$(grep -c '^Notified guest: Apps noch nicht installiert: ' "$artifacts/goldfish-apps-changed-list.log")" = 1 ] ||
    fail "guest was not told exactly once that apps could not be installed"
# The notice names each source that cannot be reached, why, and its apps;
# and each app that failed for another reason. For the source with the
# untrusted certificate Flatpak itself only says "No such ref", so
# goldfish-apps must find the real cause (remote-ls, the host check of
# required-hosts.json) and log it.
notice=$(grep '^Notified guest: Apps noch nicht installiert: ' "$artifacts/goldfish-apps-changed-list.log")
echo "$notice"
grep -q 'Die Quelle untrusted.goldfish.test ist nicht erreichbar: das Zertifikat von untrusted.goldfish.test wurde abgelehnt (vermutlich prüft ein Webfilter die verschlüsselten Verbindungen). Betroffene Apps: Goldfish Test. Der Webfilter der Schule muss untrusted.goldfish.test durchlassen.' <<< "$notice" ||
    fail "the notice does not say that the certificate of the source untrusted.goldfish.test was rejected"
grep -q 'GoldfishTestDoesNotExist wurde an ihrer Quelle nicht gefunden.' <<< "$notice" ||
    fail "the notice does not say that the app that does not exist was not found"
grep -q '^Problem: The source untrusted.goldfish.test cannot be reached: the certificate of untrusted.goldfish.test was rejected' "$artifacts/goldfish-apps-changed-list.log" ||
    fail "the journal does not name the source, the reason and the host"
grep -q 'While fetching https://untrusted.goldfish.test:8443/summary.idx: \[60\]' "$artifacts/goldfish-apps-changed-list.log" ||
    fail "the journal does not contain Flatpak's own error about the certificate"
# Device Info shows the same, in both accounts' languages.
as_guest "goldfish-device-info --text" | tee "$artifacts/device-info-missing-apps.txt"
if ! grep -q '^Noch nicht installierte Apps: ' "$artifacts/device-info-missing-apps.txt" ||
    ! grep -q 'Grund: Der Webfilter lehnt das Zertifikat von untrusted.goldfish.test ab.' "$artifacts/device-info-missing-apps.txt" ||
    ! grep -q -F 'Freizugeben: untrusted.goldfish.test (für Goldfish Test): untrusted.goldfish.test' "$artifacts/device-info-missing-apps.txt"; then
    fail "Device Info does not show the source that cannot be reached and why"
fi
vm_ssh "LANG=en_US.UTF-8 goldfish-device-info --text" | tee -a "$artifacts/device-info-missing-apps.txt" |
    grep -q 'Why: The web filter rejects the certificate of untrusted.goldfish.test.' ||
    fail "Device Info in English does not show the source that cannot be reached and why"
[ "$(vm_ssh cat /var/lib/goldfish/apps-failure-shown)" = "$(vm_ssh date +%F)" ] || fail "the day of the failure notice is not recorded"
[ "$(vm_ssh systemctl show goldfish-apps.service --property=SubState --value)" = auto-restart ] ||
    fail "goldfish-apps.service does not wait to try again"
next_restart=$(vm_ssh systemctl show goldfish-apps.service --property=RestartUSecNext --value)
echo "goldfish-apps.service: next attempt after ${next_restart}"
[ "$(usec "$next_restart")" -gt "$(usec 1min)" ] || fail "the pause before the next attempt does not grow (${next_restart})"
pass "check 16: after an update that changed the app list, Text Editor was uninstalled although two other apps could not be installed; guest was told once which source cannot be reached and why (the rejected certificate of untrusted.goldfish.test, with its app) and which app was not found, and Device Info shows the same (device-info-missing-apps.txt); the next attempt waits ${next_restart} (goldfish-apps-changed-list.log)"

log "check 2b: reset"
vm_root "ls -laZ /var/home/guest; ls -la /var/home/admin"
vm_root "test ! -e /var/home/guest/created-by-guest.txt" || fail "the file of guest survived the restart"
vm_root "test ! -e /var/home/guest/Downloads/download.txt" || fail "the download of guest survived the restart"
vm_root "test ! -e /var/tmp/guest-was-here.txt" || fail "the file of guest in /var/tmp survived the restart"
vm_root "test -f /var/home/admin/created-by-admin.txt" || fail "the file of admin is gone"
[ "$(vm_root "stat -c '%U %a' /var/home/guest")" = "guest 700" ] || fail "the new home of guest has the wrong owner or mode"
vm_root "ls -Zd /var/home/guest" | grep -q user_home_dir_t || fail "the new home of guest has the wrong SELinux label"
vm_root "journalctl -b -u goldfish-reset-home.service --no-pager" | tee "$artifacts/goldfish-reset-home.log"
pass "check 2: the files of guest are gone after the restart, the file of admin stays; new home owned by guest, mode 700, labelled user_home_dir_t"

log "check 31b: after the restart the deleted note is back; without netdrives.json it names a USB stick"
sleep 20
home_folders_check after-restart "USB-Stick"
pass "check 31b: the note deleted before the restart is back, now without netdrives.json naming a USB stick or a cloud; still only Downloads among the standard folders (home-folders-after-restart.txt)"

log "check 6d: nothing of guest survived the restart"
shadow_after=$(vm_root "getent shadow guest | cut -d: -f2")
[ "$shadow_after" = '*' ] || fail "guest's password field is '${shadow_after}' after the restart, not '*'"
# The reset must have done this without a warning (chage of shadow-utils 4.20
# refused --mindays, so the expiry fields stayed and every reset warned), in
# this boot and in every earlier one; and no expiry data is left.
reset_warnings=$(vm_root "journalctl --no-pager -o cat -u goldfish-reset-home.service | grep -i -E 'chage|could not lock the password' || true")
[ -z "$reset_warnings" ] || fail "goldfish-reset-home warned about the password of guest: ${reset_warnings//$'\n'/ | }"
vm_root "journalctl -b --no-pager -o cat -u goldfish-reset-home.service" | grep -q "^Password of guest set to '\*'" ||
    fail "goldfish-reset-home did not report that it reset the planted password of guest"
shadow_aging=$(vm_root "getent shadow guest | cut -d: -f3-8")
[ "$shadow_aging" = ':::::' ] || fail "guest's account has password expiry data after the restart: '${shadow_aging}'"
[ "$(vm_ssh "id -nG guest")" = guest ] || fail "guest is still in other groups after the restart: $(vm_ssh "id -nG guest")"
[ "$(vm_ssh "getent passwd guest | cut -d: -f6,7")" = /var/home/guest:/bin/bash ] || fail "guest's home or shell was not restored"
vm_ssh "loginctl list-sessions --no-legend" | awk '$3 == "guest"' | grep -q . || fail "guest is not logged in automatically after the reset of its account"
pass "check 6: a password hash, a group and a shell planted into guest's account are gone after the restart (password field '${shadow_after}', no expiry data, no warning of the reset in any boot, only group guest, /bin/bash); guest still logs in automatically"
for path in /var/lib/systemd/linger/guest /var/home/guest/.config/systemd/user/goldfish-test.service \
    /var/tmp/guest-service-ran /var/lib/goldfish-test-of-guest /etc/goldfish-test-of-guest \
    /var/lib/systemd/coredump/core.test.1000.0123.42.1700000000000000.zst \
    /etc/NetworkManager/system-connections/guest-test.nmconnection /var/tmp/goldfish-test-userns \
    /var/lib/bluetooth/00:11:22:33:44:55/66:77:88:99:AA:BB; do
    [ "$(vm_root_succeeds "test -e $path")" = no ] || fail "${path} survived the restart"
done
[ "$(vm_root_succeeds "test -e /var/lib/bluetooth/00:11:22:33:44:55/settings")" = no ] ||
    fail "the settings of the Bluetooth adapter (name, visibility) survived the restart"
[ "$(vm_root_succeeds "test -e /var/spool/cups/c09999 || test -e /var/spool/cups/d09999-001")" = no ] ||
    fail "the waiting print job survived the restart"
[ "$(vm_root_succeeds "test -d /var/spool/cups")" = yes ] || fail "the print spool directory is gone"
deadline=$((SECONDS + 60))
until [ "$(power_profile || true)" = "$power_before" ]; do
    [ $SECONDS -lt $deadline ] || fail "the power mode is $(power_profile || true) after the restart, not ${power_before}"
    sleep 5
done
[ "$(vm_root_succeeds "test -e /etc/NetworkManager/system-connections/admin-test.nmconnection && test -e /var/tmp/goldfish-test-of-root")" = yes ] ||
    fail "the network connection made by root or root's file in /var/tmp was removed"
vm_root "nmcli --get-values connection.id connection show goldfish-wifi" > /dev/null || fail "the device's Wi-Fi connection was removed"
[ "$(vm_root "getent passwd guest | cut -d: -f5")" = Gast ] || fail "the real name of guest was not restored"
[ "$(vm_ssh nmcli radio wifi)" = enabled ] || fail "Wi-Fi is still switched off after the restart"
[ "$(vm_root "systemctl show user@1000.service --property=ActiveEnterTimestampMonotonic --value")" -gt \
  "$(vm_root "systemctl show goldfish-reset-home.service --property=ActiveEnterTimestampMonotonic --value")" ] ||
    fail "the user manager of guest started before the reset had finished"
[ "$(vm_root_succeeds "ls /var/log/journal/*/user-1000*.journal")" = no ] || fail "guest has its own journal file"
vm_root "systemd-analyze cat-config systemd/journald.conf" | grep -q '^SplitMode=none' || fail "journald does not keep guest's messages in the system journal"
pass "check 6: after the restart lingering, guest's user service, its files in /var and /etc, a /var/tmp directory of a user namespace ID, the crash dump, its network connection (made with nmcli in its session), the paired Bluetooth device and the adapter's settings, the waiting print job and the changed real name are gone; the power mode is ${power_before} again; root's connection, goldfish-wifi and root's /var/tmp file stay; Wi-Fi is on (systemd-rfkill masked); guest has no readable journal file"

log "check 3c / 4b: the new version is active"
bootc_status=$(vm_root "bootc status --format json")
vm_root "bootc status"
if [ "$(json_value .status.booted.image.version "$bootc_status")" != "$next_version" ]; then
    # What happened to the staged deployment at the shutdown before.
    vm_root "journalctl -b -1 --no-pager -o short-monotonic -u ostree-finalize-staged.service -u ostree-finalize-staged-hold.service -u goldfish-update.service | tail -n 60; ls -l /boot/loader/entries; df -h /boot" || true
    fail "the booted version is not ${next_version}"
fi
[ "$(json_value .status.rollback.image.version "$bootc_status")" = "$version" ] || fail "the previous version is not kept for rollback"
pass "check 3: ${next_version} is active after the restart; ${version} is kept as rollback"
[ "$(vm_root "grep '^GRUB2_PASSWORD=' /boot/grub2/user.cfg")" = "$grub_hash_1" ] ||
    fail "the boot menu password did not survive the update"
pass "check 7: the device booted the update unattended, and the boot menu password survived it"
info=$(vm_ssh goldfish-device-info --json)
echo "$info"
vm_ssh goldfish-device-info --text
vm_ssh "LANG=de_DE.UTF-8 goldfish-device-info --text"
[ "$(json_value .version "$info")" = "$next_version" ] || fail "Device Info shows version $(json_value .version "$info"), expected ${next_version}"
[ "$(json_value .update_staged "$info")" = false ] || fail "Device Info still shows a waiting update"
vm_ssh "grep '^PRETTY_NAME=' /usr/lib/os-release" | grep -q "$next_version" || fail "PRETTY_NAME does not show the version"
pass "check 4: Device Info shows version ${next_version} and no waiting update"
device_info_screenshot device-info-2.png

# Feedback 3 and 5: a version that is already running is never shown as
# waiting: the state of the check before the restart into it, and a check
# that found the running version (a device that follows its local image).
stale_state_check() {
    local planted
    vm_root "cp /var/lib/goldfish/update-state.json /root/update-state.json.test"
    for planted in "an-earlier-boot" "\(\$boot)"; do
        vm_root "boot=\$(cat /proc/sys/kernel/random/boot_id) && jq --arg boot \"\$boot\" '.update_available = true | .available_version = \"${next_version}\" | .update_staged = false | .staged_version = \"\" | .boot_id = \"${planted}\"' /root/update-state.json.test > /var/lib/goldfish/update-state.json"
        info=$(vm_ssh goldfish-device-info --json)
        vm_ssh "LANG=de_DE.UTF-8 goldfish-device-info --text" | tee -a "$artifacts/device-info-stale.txt"
        [ "$(json_value .update_available "$info")" = false ] ||
            fail "Device Info shows the running version ${next_version} as waiting (boot ${planted}; device-info-stale.txt)"
    done
    vm_root "cat /root/update-state.json.test > /var/lib/goldfish/update-state.json && rm /root/update-state.json.test"
    grep -q "wird bald" "$artifacts/device-info-stale.txt" && fail "Device Info says the running version is downloaded soon (device-info-stale.txt)"
    pass "check 4: Device Info never shows the running version ${next_version} as waiting, neither from the state before the restart nor from a check in this boot (device-info-stale.txt)"
}
restore_update_state() {
    vm_root "test ! -e /root/update-state.json.test || cat /root/update-state.json.test > /var/lib/goldfish/update-state.json"
}
run_check device-info-stale stale_state_check restore_update_state

log "Settings -> About (OS name and version from os-release)"
vm_root "systemd-run --quiet --user --machine=guest@.host --unit=goldfish-test-about gnome-control-center system about"
sleep 10
screenshot settings-about.png
vm_root "systemctl --user --machine=guest@.host stop goldfish-test-about" || true

log "check 15: logos"
# rpm answers in the system language, so only its exit code is used.
vm_ssh "rpm -q generic-logos" || fail "generic-logos is not installed"
[ "$(vm_root_succeeds "rpm -q --quiet fedora-logos")" = no ] || fail "fedora-logos is installed"
vm_root "lsinitrd -f usr/share/plymouth/themes/spinner/watermark.png /usr/lib/modules/*/initramfs.img | cmp - /usr/share/plymouth/themes/spinner/watermark.png" ||
    fail "the boot screen in the initramfs does not have the Goldfish watermark"
# The initramfs's os-release (initrd-release, shown by systemd while it
# starts) names Goldfish OS, not Fedora.
initrd_name=$(vm_root "lsinitrd -f usr/lib/initrd-release /usr/lib/modules/*/initramfs.img | sed -n 's/^NAME=//p'")
echo "initramfs: NAME=${initrd_name}"
[ "$initrd_name" = "\"$(vm_ssh ". /usr/lib/os-release && echo \"\$NAME\"")\"" ] ||
    fail "the initramfs's os-release names ${initrd_name}, not the system's NAME"
pass "check 15: generic-logos instead of fedora-logos; the initramfs's boot screen has the Goldfish watermark and its os-release names ${initrd_name} (settings-about.png shows the logo)"

log "Goldfish's own texts in the system language (no LANG set by the test)"
vm_ssh "goldfish-device-info --text"
vm_root "systemd-run --quiet --user --machine=guest@.host --unit=goldfish-test-de goldfish-device-info"
sleep 8
screenshot device-info-de.png
vm_root "systemctl --user --machine=guest@.host stop goldfish-test-de" || true

log "admin tools (shown as root on the session screen)"
show_as_root goldfish-test-update-now goldfish-update-now
sleep 25
screenshot update-now.png
stop_as_root goldfish-test-update-now
# Device setup: one screenshot per page (the tool's --page option). A new
# window does not wake the screen: GNOME blanks it after 5 minutes without
# input (idle-delay 300 s), as in run 50862470844 from the page Lesezeichen
# on, 5 min 7 s after the last login ("Display output is not active").
for page in device network apps desktop bookmarks rooms netdrives; do
    show_as_root "goldfish-test-device-setup-${page}" "goldfish-device-setup --page ${page}"
    sleep 6
    wake_screen
    screenshot "device-setup-${page}.png"
    stop_as_root "goldfish-test-device-setup-${page}"
done
# Page Device: both choices of At the start are shown in full (information:
# the page may need scrolling on a small screen).
ocr device-setup-device.png > /dev/null
for text in "Gast automatisch anmelden" "Anmeldebildschirm zeigen"; do
    grep -q -F "$text" "$artifacts/device-setup-device.txt" ||
        echo "note: OCR did not find '${text}' on device-setup-device.png"
done
# Secrets are never shown: not even the Wi-Fi password's length.
ocr device-setup-network.png > /dev/null
grep -q -F test-wifi-password "$artifacts/device-setup-network.txt" && fail "Device setup shows the Wi-Fi password"
grep -q "Goldfish Test" "$artifacts/device-setup-network.txt" || echo "note: OCR did not find the Wi-Fi name on device-setup-network.png"
# The bookmarks are a list: one row per bookmark with its title and address
# (no "Title|URL; ..." text), and a row to add one.
ocr device-setup-bookmarks.png > /dev/null
# (The first title may be selected, as the field has the focus; its address
# stands for the row.)
for text in "lernsax.de" "Example" "example.org" "Lesezeichen hinzuf"; do
    grep -q -F "$text" "$artifacts/device-setup-bookmarks.txt" ||
        fail "Device setup's page Lesezeichen does not show ${text} (device-setup-bookmarks.png)"
done
grep -q -F "LernSax|" "$artifacts/device-setup-bookmarks.txt" &&
    fail "Device setup shows the bookmarks as one text 'Title|URL' (device-setup-bookmarks.png)"
pass "Device setup's page Lesezeichen lists the two bookmarks as rows with title and address and offers 'Lesezeichen hinzufügen' (device-setup-bookmarks.png)"

# Feedback 14: after reading the stick and Apply the window showed the bars
# but no page. "Übernehmen" on the page USB stick applies the device's own
# files (nothing changes), and the window must show its page afterwards.
device_setup_apply_check() {
    stick_from_config
    local report deadline
    vm_root "rm -f /root/device-setup-report.json"
    show_as_root goldfish-test-device-setup-apply "env GOLDFISH_SETUP_REPORT=/root/device-setup-report.json goldfish-device-setup --read-stick /root/stick --confirm"
    deadline=$((SECONDS + 120))
    until [ "$(vm_root_succeeds "test -s /root/device-setup-report.json")" = yes ]; do
        [ $SECONDS -lt $deadline ] || break
        sleep 3
    done
    screenshot device-setup-after-apply.png
    stop_as_root goldfish-test-device-setup-apply
    report=$(vm_root "cat /root/device-setup-report.json 2> /dev/null; rm -rf /root/stick /root/device-setup-report.json" || true)
    echo "$report" | tee "$artifacts/device-setup-after-apply.json"
    [ -n "$report" ] || fail "Device setup did not report its window after Übernehmen on the page USB stick (goldfish-test-device-setup-apply.log)"
    [ "$(jq -r .content_shown <<< "$report")" = true ] ||
        fail "Device setup shows no page after Übernehmen on the page USB stick (device-setup-after-apply.json, .png)"
    [ "$(jq '.titles | length' <<< "$report")" -ge 3 ] ||
        fail "the page of Device setup has almost no rows after Übernehmen on the page USB stick (device-setup-after-apply.json)"
    pass "Device setup shows its page $(jq -r .page <<< "$report") with $(jq '.titles | length' <<< "$report") groups and rows after Übernehmen on the page USB stick (device-setup-after-apply.json, .png)"
}
run_check device-setup-apply device_setup_apply_check

log "Device setup applies new answers (same script and stdin interface as the tool)"
apply_json '{"device": {"version": 1, "room": "test", "number": "02"},
    "desktop": {"version": 1, "wallpaper": "wallpaper.jpg", "pointer": {"touchpad_speed": -0.3}}}'
[ "$(vm_ssh hostname)" = test-02 ] || fail "Device setup did not rename the device to test-02"
vm_ssh "jq -e '(.policies.Bookmarks == null) and .policies.DisplayBookmarksToolbar == \"never\"' ${firefox_policy}" > /dev/null ||
    fail "Device setup did not remove the bookmarks"
vm_ssh "cat /etc/goldfish/config/device.json /etc/goldfish/config/desktop.json"
[ "$(vm_ssh readlink /run/goldfish/wallpaper.jpg)" = /etc/goldfish/config/wallpaper.jpg ] ||
    fail "removing the bookmarks also removed the device's wallpaper"
pass "Device setup: device renamed to test-02, bookmarks removed, toolbar hidden, wallpaper kept"

log "check 29b: broken files on the stick are refused, with file and line, and nothing changes"
stick_from_config
vm_root "printf '{\n  \"version\": 1,\n  \"apps\": [\"org.mozilla.firefox\",]\n}\n' > /root/stick/apps.json &&
    echo 'not a picture' > /root/stick/wallpaper.jpg && cp -a /etc/goldfish/config /root/config.before"
if read_stick read-stick-broken.txt; then
    fail "reading the stick accepted a broken apps.json and a wallpaper that is no picture"
fi
grep -q 'apps.json, line [34]: ' "$artifacts/read-stick-broken.txt" || fail "the broken apps.json was not named with its line"
grep -q 'desktop.json, line [0-9]*: .*wallpaper.jpg' "$artifacts/read-stick-broken.txt" || fail "the wallpaper that is no picture was not named"
vm_root "diff -r /root/config.before /etc/goldfish/config" || fail "the refused package changed /etc/goldfish/config"
vm_root "rm -rf /root/stick /root/config.before"
[ "$(vm_ssh readlink /run/goldfish/wallpaper.jpg)" = /etc/goldfish/config/wallpaper.jpg ] ||
    fail "a refused package replaced the device's wallpaper"
# Device setup's interface refuses the same.
if apply_json '{"device": {"version": 1, "room": "R 2.04", "number": "02"}}' 2> "$artifacts/apply-invalid-room.txt"; then
    fail "goldfish-apply-setup accepted the room \"R 2.04\""
fi
cat "$artifacts/apply-invalid-room.txt"
[ "$(vm_ssh hostname)" = test-02 ] || fail "an invalid room changed the device name"
pass "check 29: a package with a broken apps.json and a wallpaper that is no picture is refused with file and line (read-stick-broken.txt) and changes nothing; an invalid room from Device setup is refused"

log "Device setup: back to the image's wallpaper"
apply_json '{"desktop": {"version": 1, "pointer": {"touchpad_speed": -0.3}}}'
[ "$(vm_root_succeeds "test -e /etc/goldfish/config/wallpaper.jpg")" = no ] || fail "removing the wallpaper from desktop.json did not remove the device's wallpaper"
[ "$(vm_ssh readlink /run/goldfish/wallpaper.jpg)" = /usr/share/goldfish/wallpaper.jpg ] ||
    fail "removing the wallpaper did not switch to the image's wallpaper"
pass "Device setup: without a wallpaper in desktop.json the device's wallpaper is removed and the image's used at once"

fi # section system
if section printers; then
log "check 27: rooms.json sets up the printers of the device's room"
# Two IPP Everywhere printers on the runner (ippeveprinter of CUPS, without
# DNS-SD), which the VM reaches at 10.0.2.2. Room "test" gets Goldfish-A,
# a room not in the list ("default_printers") Goldfish-B. "teacher_pc" is
# a key this image does not know: it must be ignored, not refused.
mkdir -p "$work/ipp-a" "$work/ipp-b"
ippeveprinter -p 8631 -r off -k -d "$work/ipp-a" "Goldfish A" > "$artifacts/ippeveprinter-a.log" 2>&1 &
ippeveprinter -p 8632 -r off -k -d "$work/ipp-b" "Goldfish B" > "$artifacts/ippeveprinter-b.log" 2>&1 &
sleep 2
# Goldfish-B by its Bonjour (mDNS) name, as a printer without a fixed
# address: the VM's Avahi announces goldfish-test-b.local for 10.0.2.2
# (mdns-publish.py), and CUPS must resolve it (nss-mdns) to set it up.
vm_ssh "cat > /tmp/goldfish-mdns-publish.py" < "$here/mdns-publish.py"
vm_root "systemd-run --quiet --collect --unit=goldfish-test-mdns python3 -I /tmp/goldfish-mdns-publish.py goldfish-test-b.local 10.0.2.2"
mdns_ok=false
for _ in $(seq 10); do
    vm_ssh "getent hosts goldfish-test-b.local" && { mdns_ok=true; break; }
    sleep 2
done
if ! $mdns_ok; then
    vm_root "systemctl status goldfish-test-mdns.service; grep ^hosts: /etc/nsswitch.conf; rpm -q nss-mdns avahi" || true
    fail "goldfish-test-b.local (announced by Avahi on the VM) does not resolve"
fi
for port in 8631 8632; do
    timeout 5 bash -c "exec 3<> /dev/tcp/127.0.0.1/${port}" || fail "ippeveprinter does not listen on port ${port} (ippeveprinter-*.log)"
done
rooms_json='{"version": 1,
  "rooms": [
    {"name": "test", "printers": ["Goldfish-A"], "teacher_pc": "test-01"},
    {"name": "r204", "printers": ["Goldfish-B", "Goldfish-A"]},
    {"name": "library"}
  ],
  "printers": [
    {"name": "Goldfish-A", "uri": "ipp://10.0.2.2:8631/ipp/print", "description": "Printer A", "location": "Room test"},
    {"name": "Goldfish-B", "uri": "ipp://goldfish-test-b.local:8632/ipp/print", "description": "Printer B"}
  ],
  "default_printers": ["Goldfish-B"]}'
# Waits until goldfish-printers.service has run since a moment and prints the queues.
wait_printers() { # since what
    local deadline=$((SECONDS + 180))
    until vm_root "journalctl --no-pager -o cat -u goldfish-printers.service --since=@$1 | grep -q -e '^Room ' -e '^No rooms.json' -e '^rooms.json lists no printers'"; do
        [ $SECONDS -lt $deadline ] || {
            vm_root "journalctl -b --no-pager -u goldfish-printers.service" > "$artifacts/goldfish-printers.log" 2>&1 || true
            fail "goldfish-printers.service did not finish within 3 minutes ($2; goldfish-printers.log)"
        }
        sleep 3
    done
    vm_root "journalctl --no-pager -o cat -u goldfish-printers.service --since=@$1"
}
lp_queues() { vm_ssh "LC_ALL=C lpstat -v 2> /dev/null | sed -n 's/^device for \([^:]*\): .*/\1/p' | sort | tr '\n' ' '"; }
since=$(vm_ssh date +%s)
stick_from_config
printf '%s\n' "$rooms_json" | vm_ssh "cat > /tmp/goldfish-rooms.json"
vm_root "mv /tmp/goldfish-rooms.json /root/stick/rooms.json"
read_stick read-stick-rooms.txt || fail "reading the stick with rooms.json (a room with the unknown key teacher_pc) failed"
[ "$(vm_ssh "jq -r '.rooms[0].teacher_pc' /etc/goldfish/config/rooms.json")" = test-01 ] ||
    fail "rooms.json was not stored as it is on the stick"
wait_printers "$since" "rooms.json for room test" | tee "$artifacts/printers-room-test.log"
queues=$(lp_queues)
vm_ssh "LC_ALL=C lpstat -v; LC_ALL=C lpstat -d; LC_ALL=C lpoptions -p Goldfish-A" | tee "$artifacts/printers-room-test.txt" || true
[ "$queues" = "Goldfish-A " ] || fail "the queues are '${queues}', expected only Goldfish-A (printers-room-test.txt)"
vm_ssh "LC_ALL=C lpstat -v Goldfish-A" | grep -q 'ipp://10.0.2.2:8631/ipp/print' || fail "Goldfish-A does not print to ipp://10.0.2.2:8631/ipp/print"
vm_ssh "LC_ALL=C lpstat -d" | grep -q 'Goldfish-A' || fail "Goldfish-A is not the default printer"
[ "$(vm_ssh systemctl is-active cups-browsed.service || true)" != active ] || fail "cups-browsed still runs although rooms.json lists the printers"
vm_root "systemctl start cups-browsed.service" || true
[ "$(vm_ssh systemctl is-active cups-browsed.service || true)" != active ] || fail "cups-browsed can be started although rooms.json lists printers"
vm_ssh "test -e /var/lib/goldfish/printer-discovery-off" || fail "no discovery-off flag although rooms.json lists printers"
# A print job reaches the printer (information: the queue's setup decides).
vm_ssh "lp -d Goldfish-A -t goldfish-test /usr/share/cups/data/testprint" || true
for _ in $(seq 20); do [ -n "$(ls -A "$work/ipp-a")" ] && break; sleep 3; done
find "$work/ipp-a" -type f | tee "$artifacts/ippeveprinter-a-jobs.txt"
if [ -n "$(ls -A "$work/ipp-a")" ]; then echo "the test page reached ippeveprinter A"; else echo "note: no job file at ippeveprinter A"; fi
pass "check 27: rooms.json (a room with the unknown key teacher_pc accepted and kept) for room test set up exactly Goldfish-A (ipp://10.0.2.2:8631/ipp/print, driverless, default printer); cups-browsed is off and does not start (printers-room-test.txt)"
# Device setup's page Rooms (German UI): this device's room, its printers
# and the room list.
mkdir -p "$artifacts/site-shots"
wake_screen
show_as_root goldfish-test-device-setup-rooms "goldfish-device-setup --page rooms"
sleep 8
screenshot device-setup-rooms-test.png
stop_as_root goldfish-test-device-setup-rooms
cp "$artifacts/device-setup-rooms-test.png" "$artifacts/site-shots/device-setup-rooms.png"
ocr device-setup-rooms-test.png > /dev/null
# Also the middle of the screen (the window) alone: the wallpaper beside it
# can run into the rows and make tesseract drop them.
image_tool enlarge-box "$artifacts/device-setup-rooms-test.png" "$work/ocr.png" 400 80 1520 950
tesseract "$work/ocr.png" - -l deu+eng 2> /dev/null >> "$artifacts/device-setup-rooms-test.txt" || true
# The printer by its description (Printer A); the queue name below it is small
# grey text that OCR does not read reliably.
for text in "Räume" "Printer A" "library"; do
    grep -q "$text" "$artifacts/device-setup-rooms-test.txt" || fail "Device setup's page Rooms does not show ${text} (device-setup-rooms-test.png)"
done
pass "check 27: Device setup's page Rooms shows the device's room, its printer Printer A (Goldfish-A) and the room list (device-setup-rooms-test.png)"

log "check 27: a fake printer in the network"
# Another network inside the VM: a laptop that announces printers and a device
# of the classroom management (mdns-printer.py), on an interface of its own,
# so that its packets come in from outside like those of a real network.
cat "$here/../test-printers/mdns-printer.py" | vm_ssh "cat > /tmp/goldfish-mdns-printer.py"
vm_root "ip netns add gf-laptop; ip link add gf-dev type veth peer name gf-lap netns gf-laptop
    nmcli device set gf-dev managed no || true
    ip addr add 10.98.0.1/24 dev gf-dev; ip link set gf-dev up
    ip -n gf-laptop addr add 10.98.0.2/24 dev gf-lap; ip -n gf-laptop link set gf-lap up; ip -n gf-laptop link set lo up
    ip -n gf-laptop route add 224.0.0.0/4 dev gf-lap"
# What the device hears: Avahi's services and CUPS' list of printers, without
# the device itself (its own classroom management, if that already runs).
fake_printers_heard() {
    vm_root "timeout 12 avahi-browse -p _ipp._tcp > /tmp/gf-ipp & timeout 12 avahi-browse -p _goldfish-classroom._tcp > /tmp/gf-room &
        sleep 3; for kind in plain case query fragments classroom; do
            ip netns exec gf-laptop python3 -I /tmp/goldfish-mdns-printer.py \$kind; sleep 0.3; done; wait
        { cut -d ';' -f 4 /tmp/gf-ipp /tmp/gf-room; LC_ALL=C timeout 8 lpstat -e; } | grep -vxF \"\$(hostname)\" | sort -u | tr '\n' ' '"
}
heard=$(fake_printers_heard)
echo "with the printers of rooms.json: ${heard}"
[[ " $heard" == *" classroom "* ]] || fail "the device does not hear the other network inside the VM (nothing to test): ${heard}"
for name in plain case query fragments; do
    [[ " $heard" != *" ${name}"* ]] || fail "the printer ${name}, which nobody released, appears: ${heard}"
done
[[ " $heard" == *" Goldfish-A "* ]] || fail "the released printer does not appear: ${heard}"
[ -n "$(ls -A "$work/ipp-a")" ] || fail "the released printer Goldfish-A did not print the test page"
since=$(vm_ssh date +%s)
apply_json '{"rooms": {"version": 1, "only_released_printers": true}}'
wait_printers "$since" "only released printers, none yet" > /dev/null
[ -z "$(lp_queues)" ] || fail "with \"only_released_printers\" and no printers there are the queues '$(lp_queues)'"
heard=$(fake_printers_heard)
[ "$heard" = "classroom " ] || fail "with an empty list of released printers the device shows: ${heard}"
vm_root "/usr/libexec/goldfish/goldfish-apply-setup --find-printers" | tee "$artifacts/printers-found.json"
vm_root "journalctl -b --no-pager -o cat | grep -v COMMAND= | grep -i 'avc:.*denied' | grep -E 'iptables|printer' || true" | tee "$artifacts/printers-avc.txt"
vm_root "ausearch -m avc,user_avc -ts boot -i" > "$artifacts/printers-ausearch.txt" 2>&1 || true
[ ! -s "$artifacts/printers-avc.txt" ] || fail "SELinux denied something of the printer filter (printers-avc.txt)"
since=$(vm_ssh date +%s)
vm_root "/usr/libexec/goldfish/goldfish-apply-setup --reset rooms" > /dev/null
wait_printers "$since" "without rooms.json" > /dev/null
sleep 3
heard=$(fake_printers_heard)
[[ " $heard" == *" plain "* ]] || fail "without the switch a new printer is not found: ${heard}"
vm_root "ip netns delete gf-laptop; ip link delete gf-dev 2> /dev/null; true"
since=$(vm_ssh date +%s)
printf '%s\n' "$rooms_json" | jq '{rooms: .}' > "$work/rooms-package.json"
apply_json "$(cat "$work/rooms-package.json")"
wait_printers "$since" "rooms.json again" > /dev/null
pass "check 27: a printer that nobody released appears neither in Avahi nor in CUPS' list, while Goldfish-A prints; with \"only_released_printers\" and an empty list there is no network printer; without it a new one is found; the classroom management is found all the time"

log "check 27: a room not in the list gets \"default_printers\""
# Avahi has just restarted: until it knows the printer's name again.
vm_ssh "for _ in \$(seq 15); do getent hosts goldfish-test-b.local && exit 0; sleep 2; done; exit 1" ||
    fail "goldfish-test-b.local does not resolve any more after Avahi's restart"
since=$(vm_ssh date +%s)
apply_json '{"device": {"version": 1, "room": "lab", "number": "02"}}'
wait_printers "$since" "room lab" > "$artifacts/printers-room-lab.log"
queues=$(lp_queues)
[ "$queues" = "Goldfish-B " ] || fail "in room lab the queues are '${queues}', expected only Goldfish-B"
vm_ssh "LC_ALL=C lpstat -v Goldfish-B" | grep -q 'ipp://goldfish-test-b.local:8632/ipp/print' ||
    fail "Goldfish-B does not print to its mDNS name ipp://goldfish-test-b.local:8632/ipp/print"
since=$(vm_ssh date +%s)
apply_json '{"device": {"version": 1, "room": "test", "number": "02"}}'
wait_printers "$since" "back in room test" > /dev/null
[ "$(lp_queues)" = "Goldfish-A " ] || fail "back in room test the queues are '$(lp_queues)', expected only Goldfish-A"
pass "check 27: renamed into room lab (not in the list) the device has only Goldfish-B (default_printers; set up by its mDNS name goldfish-test-b.local), back in room test only Goldfish-A"

log "check 27: rooms.json with rooms only (no printers): automatic discovery again"
since=$(vm_ssh date +%s)
stick_from_config
printf '%s\n' "$rooms_json" | jq 'del(.printers, .default_printers) | .rooms |= map(del(.printers))' |
    vm_ssh "cat > /tmp/goldfish-rooms.json"
vm_root "mv /tmp/goldfish-rooms.json /root/stick/rooms.json"
read_stick read-stick-rooms-only.txt || fail "reading the stick with a rooms.json without printers failed"
wait_printers "$since" "rooms.json without printers" > "$artifacts/printers-rooms-only.log"
[ -z "$(lp_queues)" ] || fail "with a rooms.json without printers the queues '$(lp_queues)' are left"
sleep 5
[ "$(vm_ssh systemctl is-active cups-browsed.service || true)" = active ] || fail "cups-browsed does not run with a rooms.json that lists no printers"
vm_ssh "test ! -e /var/lib/goldfish/printer-discovery-off" || fail "the discovery-off flag is left although rooms.json lists no printers"
pass "check 27: reading the stick with a rooms.json without printers removed Goldfish-A and started cups-browsed again"

log "check 27: a stick without rooms.json keeps it (feedback 13); Reset to default removes it"
stick_from_config
vm_root "rm /root/stick/rooms.json"
read_stick read-stick-no-rooms.txt || fail "reading the stick without rooms.json failed"
vm_ssh "test -s /etc/goldfish/config/rooms.json" || fail "reading the stick without rooms.json removed the device's rooms.json"
pass "check 27: reading the stick without rooms.json keeps the device's rooms.json"
since=$(vm_ssh date +%s)
vm_root "/usr/libexec/goldfish/goldfish-apply-setup --reset rooms 2>&1" | tee "$artifacts/reset-rooms.txt" || fail "Reset to default of rooms.json failed"
vm_ssh "test ! -e /etc/goldfish/config/rooms.json" || fail "Reset to default did not remove rooms.json"
wait_printers "$since" "without rooms.json" > "$artifacts/printers-none.log"
[ -z "$(lp_queues)" ] || fail "without rooms.json the queues '$(lp_queues)' are left"
sleep 5
[ "$(vm_ssh systemctl is-active cups-browsed.service || true)" = active ] || fail "cups-browsed does not run without rooms.json"
vm_root "rm -rf /root/stick"
kill %ippeveprinter 2> /dev/null || pkill -f 'ippeveprinter -p 863' || true
vm_root "systemctl stop goldfish-test-mdns.service" || true
pass "check 27: after Reset to default of rooms.json: no queues, cups-browsed runs"

fi # section printers
if section system; then
log "check 28: apps.json removes an app of the image's list"
since=$(vm_ssh date +%s)
stick_from_config
vm_root "echo '{\"version\": 1, \"remove\": [\"org.gnome.Calculator\"]}' > /root/stick/apps.json"
read_stick read-stick-apps.txt || fail "reading the stick with apps.json failed"
vm_root "systemctl restart --no-block goldfish-apps.service"
deadline=$((SECONDS + 600))
until vm_root "journalctl --no-pager -o cat -u goldfish-apps.service --since=@${since} | grep -q '^org.gnome.Calculator is no longer in the list and was uninstalled.'"; do
    [ $SECONDS -lt $deadline ] || fail "goldfish-apps did not uninstall Calculator within 10 minutes after apps.json removed it"
    sleep 5
done
vm_root "journalctl --no-pager -o cat -u goldfish-apps.service --since=@${since}" | tee "$artifacts/apps-json-remove.log" |
    grep -q '^App list: .*(apps.json+image)' || fail "goldfish-apps did not use apps.json with the image's list"
[ "$(vm_root_succeeds "flatpak info --system org.gnome.Calculator > /dev/null 2>&1")" = no ] || fail "Calculator is still installed"
stick_from_config
vm_root "rm /root/stick/apps.json"
read_stick read-stick-no-apps.txt || fail "reading the stick without apps.json failed"
vm_ssh "test -s /etc/goldfish/config/apps.json" || fail "reading the stick without apps.json removed the device's apps.json"
since=$(vm_ssh date +%s)
vm_root "/usr/libexec/goldfish/goldfish-apply-setup --reset apps 2>&1" | tee "$artifacts/reset-apps.txt" || fail "Reset to default of apps.json failed"
vm_ssh "test ! -e /etc/goldfish/config/apps.json" || fail "Reset to default did not remove apps.json"
vm_root "systemctl restart --no-block goldfish-apps.service"
deadline=$((SECONDS + 900))
until [ "$(vm_root_succeeds "flatpak info --system org.gnome.Calculator > /dev/null 2>&1")" = yes ]; do
    [ $SECONDS -lt $deadline ] || fail "Calculator was not installed again within 15 minutes after apps.json was removed"
    sleep 10
done
vm_root "rm -rf /root/stick"
vm_root "journalctl --no-pager -o cat -u goldfish-apps.service --since=@${since}" > "$artifacts/apps-json-restore.log"
grep -q '^App list: .*(image)' "$artifacts/apps-json-restore.log" || fail "without apps.json goldfish-apps did not use the image's list"
pass "check 28: apps.json with \"remove\" uninstalled Calculator (apps-json-remove.log); a stick without apps.json kept it; after Reset to default it was installed again from the image's list (apps-json-restore.log)"

log "website screenshots: default wallpaper, no notification, names as at a school"
# Only pictures for the website (site-*.png), no checks. goldfish-apps keeps
# trying the app of check 16c that cannot be installed, and its notification
# would be on every picture: it is stopped and its notifications are closed,
# and started again afterwards. The device's configuration package and name
# are replaced by those of a device r204-07 for the pictures only and put
# back afterwards (written directly, without applying them: no printer is
# set up, no app changes).
vm_root "systemctl stop goldfish-apps.service;
    for id in \$(jq -r '.[]' /run/goldfish/apps-notifications.json 2> /dev/null); do
        runuser -u guest -- env DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus gdbus call --session \
            --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications \
            --method org.freedesktop.Notifications.CloseNotification \$id > /dev/null;
    done" || true
# The apps of config/flatpaks.list that this device has (the update of
# check 16c removed Text Editor and added two test apps).
site_apps=$(grep -v -e '^#' -e '^$' -e '^org.gnome.TextEditor$' -e '^org.gtk.Gtk3theme' "$here/../../config/flatpaks.list" | jq -R . | jq -s -c .)
mkdir -p "$work/site-config"
echo '{"version": 1, "room": "r204", "number": "07"}' > "$work/site-config/device.json"
echo '{"version": 1, "wifi": {"ssid": "Schule", "hidden": false}}' > "$work/site-config/network.json"
echo "{\"version\": 1, \"apps\": ${site_apps}}" > "$work/site-config/apps.json"
cat > "$work/site-config/desktop.json" <<'JSON'
{"version": 1,
 "bookmarks": [{"title": "LernSax", "url": "https://www.lernsax.de"}, {"title": "Stundenplan", "url": "https://example.org/plan"}],
 "pointer": {"touchpad_speed": 0.3}}
JSON
cat > "$work/site-config/rooms.json" <<'JSON'
{"version": 1,
 "rooms": [
   {"name": "r204", "printers": ["Raum-204", "Lehrerzimmer"]},
   {"name": "r205", "printers": ["Raum-205", "Lehrerzimmer"]},
   {"name": "bibliothek", "printers": ["Lehrerzimmer"]}
 ],
 "printers": [
   {"name": "Raum-204", "uri": "ipp://192.168.10.25/ipp/print", "description": "Drucker Raum 204", "location": "Raum 204"},
   {"name": "Raum-205", "uri": "ipp://192.168.10.26/ipp/print", "description": "Drucker Raum 205", "location": "Raum 205"},
   {"name": "Lehrerzimmer", "uri": "ipps://drucker-lz.schule.example/ipp/print", "description": "Drucker Lehrerzimmer", "location": "Lehrerzimmer"}
 ],
 "default_printers": ["Lehrerzimmer"]}
JSON
cat > "$work/site-config/netdrives.json" <<'JSON'
{"version": 1, "services": [{"name": "Schulserver", "domain": "SCHULE", "drives": [
  {"name": "Eigene Dateien", "url": "smb://schulserver/{user}$"},
  {"name": "Tauschordner", "url": "smb://schulserver/tausch"}]}]}
JSON
tar -C "$work/site-config" -cf - . | vm_ssh "rm -rf /tmp/site-config && mkdir /tmp/site-config && tar -C /tmp/site-config -xf -"
vm_root "cp -a /etc/goldfish/config /root/config.site && hostname > /root/hostname.site &&
    install -m 0644 /tmp/site-config/*.json /etc/goldfish/config/ && rm -f /etc/goldfish/config/wallpaper.jpg &&
    hostnamectl hostname r204-07 && /usr/libexec/goldfish/goldfish-apply-setup --firefox-policy-only &&
    install -d -m 0700 /root/stick-site && cp /tmp/site-config/*.json /root/stick-site/ && rm /root/stick-site/device.json &&
    echo '{\"version\": 1, \"password\": \"placeholder-not-shown\"}' > /root/stick-site/admin.json &&
    rm -rf /tmp/site-config" || true
sleep 10
wake_screen
for page in device network apps desktop rooms netdrives; do
    show_as_root "goldfish-site-device-setup-${page}" "goldfish-device-setup --page ${page}"
    sleep 8
    screenshot "site-device-setup-${page}.png"
    stop_as_root "goldfish-site-device-setup-${page}"
done
cp "$artifacts/site-device-setup-device.png" "$artifacts/site-device-setup.png"
# The page USB stick with the files of a stick, and the message for a broken file.
show_as_root goldfish-site-read-stick "goldfish-device-setup --read-stick /root/stick-site"
sleep 10
screenshot site-device-setup-stick.png
stop_as_root goldfish-site-read-stick
vm_root "printf '{\n  \"version\": 1,\n  \"printers\": [\n    {\"name\": \"Raum-204\", \"uri\": \"ipp://192.168.10.25/ipp/print\",}\n  ]\n}\n' > /root/stick-site/rooms.json"
show_as_root goldfish-site-read-stick-error "goldfish-device-setup --read-stick /root/stick-site --confirm"
sleep 10
screenshot site-device-setup-stick-error.png
stop_as_root goldfish-site-read-stick-error
vm_root "rm -rf /root/stick-site"
device_info_screenshot site-device-info.png
# Concat with a project of the test video under a neutral name.
if [ -f "$work/videos/concat-h264.mp4" ]; then
    vm_ssh "cat > /tmp/goldfish-concat-export.py" < "$here/concat-export.py"
    put_guest "$work/videos/concat-h264.mp4" Videos/wasserkreislauf.mp4
    as_guest "CONCAT_PROJECT=Wasserkreislauf python3 /tmp/goldfish-concat-export.py /var/home/guest/Videos/wasserkreislauf.mp4 /var/home/guest/Videos/wasserkreislauf-export.mp4" \
        > "$artifacts/site-concat.log" 2>&1 || true
    wake_screen
    in_session goldfish-site-concat flatpak run app.concat.editor
    sleep 15
    screenshot site-concat-start.png
    close_app app.concat.editor
    in_session goldfish-site-concat-project flatpak run app.concat.editor --project /var/home/guest/Videos/Wasserkreislauf
    sleep 15
    screenshot site-concat.png
    close_app app.concat.editor
fi
# Firefox as guest starts it (without Marionette, so without the striped
# address bar of remote control), on its start page.
wake_screen
in_session goldfish-site-firefox flatpak run org.mozilla.firefox
sleep 15
screenshot site-firefox.png
close_app org.mozilla.firefox
vm_root "rm -rf /etc/goldfish/config && mv /root/config.site /etc/goldfish/config && hostnamectl hostname \$(cat /root/hostname.site) &&
    rm /root/hostname.site && /usr/libexec/goldfish/goldfish-apply-setup --firefox-policy-only &&
    systemctl start --no-block goldfish-apps.service" ||
    fail "the settings changed for the website screenshots could not be put back"
[ "$(vm_ssh hostname)" = test-02 ] || fail "the device name was not put back after the website screenshots"

log "Device setup: the main password and the admin password, one after the other"
main_password=$(openssl rand -hex 16)
echo "::add-mask::${main_password}"
[ "$(vm_root "jq .same /var/lib/goldfish/password-state.json")" = true ] || fail "a device installed with one password does not say that the two are the same"
apply_json "{\"admin\": {\"version\": 1, \"root_password\": \"${main_password}\"}}"
[ "$(vm_root "jq .same /var/lib/goldfish/password-state.json")" = false ] || fail "the two passwords still count as the same"
grub_hash_2=$(vm_root "grep '^GRUB2_PASSWORD=grub.pbkdf2' /boot/grub2/user.cfg") || fail "user.cfg is gone"
[ "$grub_hash_2" != "$grub_hash_1" ] || fail "the boot menu password did not change with the main password"
new_admin_password=$(openssl rand -hex 16)
echo "::add-mask::${new_admin_password}"
# The school's key is encrypted with the admin password: with the old one the
# key is encrypted anew, with a wrong one nothing changes.
apply_json "{\"admin\": {\"version\": 1, \"password\": \"${new_admin_password}\"}, \"current_admin_password\": \"falsch-falsch-falsch\"}" > "$artifacts/admin-password-wrong.txt" 2>&1 &&
    fail "the admin password changed although the old one was wrong (admin-password-wrong.txt)"
apply_json "{\"admin\": {\"version\": 1, \"password\": \"${new_admin_password}\"}, \"current_admin_password\": \"${admin_password}\"}"
admin_password=$new_admin_password
[ "$(vm_ssh hostname)" = test-02 ] || fail "changing only the password changed the device name"
grub_hash_3=$(vm_root "grep '^GRUB2_PASSWORD=grub.pbkdf2' /boot/grub2/user.cfg") || fail "the new admin password does not work, or user.cfg is gone"
[ "$grub_hash_3" = "$grub_hash_2" ] || fail "the boot menu password changed with the admin password"
pass "Device setup: the main password changed alone, and the boot menu password with it; then the admin password alone, and the boot menu password stayed"

log "the two passwords: rights-probe.py with the device's own polkit, PAM and logind"
sshpass -p "$admin_password" scp -P 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "$here/rights-probe.py" admin@127.0.0.1:/tmp/rights-probe.py ||
    fail "rights-probe.py could not be copied to the VM"
# The test's own sudo for admin is a right no device has: away while it runs.
# The probe's sessions have consoles of their own; guest's desktop comes back
# afterwards (it is on console 2: the login screen would start on console 1).
vm_root "desktop=\$(sed s/tty// /sys/class/tty/tty0/active)
    mv /etc/sudoers.d/goldfish-test /root/goldfish-test.sudoers
    trap 'mv /root/goldfish-test.sudoers /etc/sudoers.d/goldfish-test; chvt \$desktop' EXIT
    ADMIN_PW=$(printf '%q' "$admin_password") MAIN_PW=$(printf '%q' "$main_password") python3 -B /tmp/rights-probe.py --separate" > "$artifacts/rights.txt" 2>&1 ||
    fail "a password opens what it should not, or does not open what it should ($(grep '^FAIL' "$artifacts/rights.txt" | head -n 3); rights.txt)"
pass "the admin password opens the desktop, the apps and Klassenraum only; everything else takes the main password ($(tail -n 1 "$artifacts/rights.txt"))"

log "Device setup: a new Wi-Fi name without a password keeps the saved password"
apply_json '{"network": {"version": 1, "wifi": {"ssid": "Goldfish Other"}}}'
wifi_ssid=$(vm_root "nmcli -g 802-11-wireless.ssid connection show goldfish-wifi")
wifi_psk=$(vm_root "nmcli -s -g 802-11-wireless-security.psk connection show goldfish-wifi")
[ "$wifi_ssid" = "Goldfish Other" ] || fail "the Wi-Fi name is '${wifi_ssid}', not 'Goldfish Other'"
[ "$wifi_psk" = test-wifi-password ] || fail "the saved Wi-Fi password was not kept"
pass "Device setup: Wi-Fi name changed, saved password kept"

log "check 8: the update channel Test (device.json), goldfish-update switches with bootc switch"
apply_json '{"device": {"version": 1, "room": "test", "number": "02", "updates": "testing"}}' > "$artifacts/channel-apply.txt" 2>&1 ||
    fail "Device setup's change to the channel testing failed (channel-apply.txt)"
vm_ssh systemctl start goldfish-update.service || fail "goldfish-update.service failed"
# The whole journal of this boot: bootc logs more than 20 lines per run.
vm_root "journalctl -b -u goldfish-update.service --no-pager" | tee "$artifacts/goldfish-update-switch.log" |
    grep -q "switching to registry:${registry_guest}/${repo}:testing" || fail "goldfish-update did not switch to the channel testing"
bootc_status=$(vm_root "bootc status --format json")
[ "$(json_value .spec.image.image "$bootc_status")" = "${registry_guest}/${repo}:testing" ] &&
    [ "$(json_value .spec.image.transport "$bootc_status")" = registry ] ||
    fail "bootc does not follow ${registry_guest}/${repo}:testing from the registry"
[ "$(json_value .status.staged.image.version "$bootc_status")" = "$version" ] || fail "${version} is not staged after the switch"
pass "check 8: device.json \"updates\": \"testing\" makes goldfish-update follow :testing with bootc switch; ${version} is staged"

log "check 25b: Power Off in guest's session acts at once, without the countdown dialog"
wait_for_desktop
wake_screen
qemu_pid=$(sudo cat "$work/qemu.pid")
poweroff_started=$SECONDS
poweroff_requested=$(session_end_request Shutdown)
sleep 3
if screenshot poweroff-no-dialog.png && shows_countdown poweroff-no-dialog.png; then
    fail "the countdown dialog is shown after Power Off (poweroff-no-dialog.png)"
fi
until ! sudo kill -0 "$qemu_pid" 2> /dev/null; do
    [ $((SECONDS - poweroff_started)) -lt 300 ] || fail "the VM did not power off within 5 minutes after Power Off"
    sleep 1
done
poweroff_seconds=$((SECONDS - poweroff_started))
echo "the VM was off ${poweroff_seconds} s after the request"
# Switch it on again, as a person would; the serial log of the boots so far
# is kept.
sudo cp "$artifacts/serial.log" "$artifacts/serial-before-poweroff.log"
start_vm
wait_for_ssh
poweroff_delay=$(end_request_delay "$poweroff_requested" poweroff-request.log)
echo "logind started the power off ${poweroff_delay} s after the request"
[ "$(echo "$poweroff_delay < 15" | bc)" = 1 ] || fail "the power off started ${poweroff_delay} s after the request (the countdown dialog takes 60 s)"
# The update staged by check 8 was written to the boot loader during the
# power off and is running now.
booted=$(json_value .status.booted.image.version "$(vm_root "bootc status --format json")")
[ "$booted" = "$version" ] || fail "after Power Off and switching on, ${booted} runs instead of the staged ${version}"
wait_for_desktop
pass "check 25b: Power Off from guest's session (the call of the system menu and the start menu) started the power off after ${poweroff_delay} s, without a dialog; the VM was off after ${poweroff_seconds} s, and the staged update ${version} runs after switching on (poweroff-no-dialog.png, poweroff-request.log)"

log "check 26b: after the device was renamed (test-02) and restarted, LocalSend uses the new name"
localsend_alias_check test-02 localsend-alias-2.png
jq -e '.whats_new != null' "$artifacts/localsend-alias-2-settings.json" > /dev/null ||
    fail "the reset did not write LocalSend's installed version (flutter.ls_whats_new)"
vm_root "journalctl -b -u goldfish-reset-home.service --no-pager -o cat" | grep "LocalSend alias" ||
    fail "the reset did not log LocalSend's alias"
pass "check 26b: after Device setup renamed the device and a restart, LocalSend announces test-02 (multicast and HTTP API) in guest's fresh home (localsend-alias-2.png, localsend-alias-2-settings.json)"

# --- 3. Failures at boot and the boot menu (last restart) ------------------

log "check 9a: preparing a failing reset and a failing first-boot setup"
# The layer of guest's home cannot be taken away: the reset fails.
vm_root "chattr +i /var/lib/goldfish/home"
# Installer settings with an invalid room make the first-boot setup fail.
vm_root "install -d -m 0700 /var/lib/goldfish/setup && printf '{\"version\": 1, \"room\": \"no-good!\", \"number\": \"01\"}' > /var/lib/goldfish/setup/device.json"

log "check 7b: preparing the boot menu for the test (serial console, shown for 60 s once)"
vm_root "unshare --mount --propagation private -- sh -c 'mount -o remount,rw /boot &&
    printf \"serial --unit=0 --speed=115200\nterminal_input console serial\nterminal_output console serial\n\" > /boot/grub2/console.cfg &&
    grub2-editenv /boot/grub2/grubenv set menu_show_once_timeout=60'"

# Waits until a text has appeared at least COUNT times on the serial console
# since $mark (GRUB redraws its screen, so texts repeat).
wait_serial() { # text count seconds
    local deadline=$((SECONDS + $3))
    until [ "$(serial_since "$mark" | grep -c -F -- "$1")" -ge "$2" ]; do
        [ $SECONDS -lt $deadline ] || return 1
        sleep 0.5
    done
}

mark=$(serial_mark)
old_boot=$(boot_id)
log "restarting the VM"
vm_root "systemctl reboot" || true
wait_serial "ostree:0" 1 180 || fail "the boot menu did not appear on the serial console"
sleep 2
screenshot grub-menu.png
monitor "sendkey e"
wait_serial "Enter username" 1 15 || {
    serial_since "$mark" > "$artifacts/serial-grub.log"
    fail "the boot menu let an entry be edited without asking for a user name"
}
screenshot grub-username.png
pass "check 7: pressing e in the boot menu asks for a user name"

# Wrong (empty) user name and password: access denied.
monitor "sendkey ret"
wait_serial "Enter password" 1 15 || fail "the boot menu did not ask for a password"
monitor "sendkey ret"
# Fedora's GRUB 2.12 answers "error: Authentication error." here.
wait_serial "Authentication error" 1 30 || {
    serial_since "$mark" > "$artifacts/serial-grub.log"
    fail "the boot menu did not deny access to an empty user name"
}
sleep 3
if serial_since "$mark" | grep -q -F "Press any key"; then
    monitor "sendkey esc"
    sleep 2
fi
pass "check 7: an empty user name and password are denied"

# The real user name and the main password (GRUB has the US keyboard
# layout; the generated password only has digits and a-f): the editor opens.
# The time GRUB needs to check the PBKDF2 hash is measured.
monitor "sendkey e"
wait_serial "Enter username" 2 15 || fail "the boot menu did not ask for a user name the second time"
press r o o t ret
wait_serial "Enter password" 2 15 || fail "the boot menu did not ask for the password the second time"
# shellcheck disable=SC2046 # one key per letter
press $(fold -w 1 <<< "$main_password")
started=$(date +%s.%N)
monitor "sendkey ret"
wait_serial "Emacs-like" 1 120 || {
    serial_since "$mark" > "$artifacts/serial-grub.log"
    screenshot grub-password.png
    fail "the boot menu did not open the editor with user root and the main password"
}
grub_seconds=$(echo "$(date +%s.%N) - ${started}" | bc)
screenshot grub-editor.png
pass "check 7: user root with the main password opens the entry editor; GRUB needed ${grub_seconds} s to check the password (200000 PBKDF2 rounds, in the VM)"

# Back to the menu without changes, then start the second entry (the
# previous version) without any password.
monitor "sendkey esc"
sleep 3
monitor "sendkey down"
sleep 1
screenshot grub-menu-second.png
monitor "sendkey ret"
serial_since "$mark" > "$artifacts/serial-grub.log"
wait_for_ssh "$old_boot"
booted=$(json_value .status.booted.image.version "$(vm_root "bootc status --format json")")
[ "$booted" = "$next_version" ] || fail "the second boot menu entry did not start the previous version ${next_version} (booted: ${booted})"
pass "check 7: the second entry (previous version ${next_version}) starts without a password"

log "check 9b: after the failed reset and setup"
sleep 30
[ "$(vm_ssh systemctl is-active goldfish-reset-home.service || true)" = failed ] || fail "goldfish-reset-home.service did not fail"
[ "$(vm_ssh systemctl is-active goldfish-firstboot-setup.service || true)" = failed ] || fail "goldfish-firstboot-setup.service did not fail"
[ "$(vm_ssh systemctl is-active gdm.service || true)" != active ] || fail "the login screen started although the reset failed"
[ -z "$(vm_ssh "loginctl list-sessions --no-legend | awk '\$3 == \"guest\"'")" ] || fail "guest is logged in although the reset failed"
[ "$(vm_ssh systemctl is-active getty@tty1.service || true)" = active ] || fail "the text console with the message is not running"
vm_root "cat /etc/issue.d/50-goldfish-goldfish-reset-home.issue /etc/issue.d/50-goldfish-goldfish-firstboot-setup.issue" |
    tee "$artifacts/boot-failure-messages.txt"
grep -q "could not be reset" "$artifacts/boot-failure-messages.txt" || fail "no message about the failed reset"
grep -q "konnte nicht zurückgesetzt werden" "$artifacts/boot-failure-messages.txt" || fail "no German message about the failed reset"
grep -q "could not be applied" "$artifacts/boot-failure-messages.txt" || fail "no message about the failed setup"
grep -q 'device.json, line 1: "room"' "$artifacts/boot-failure-messages.txt" || fail "the setup message does not show the error with file and line"
screenshot boot-failure.png
pass "check 9: with a failed reset and setup, guest is not logged in, the login screen does not start, and tty1 shows the messages in English and German"

fi # section system
echo
# The checks run with run_check went on after a failure: fail now (finish
# lists them).
[ "${#failed_checks[@]}" -eq 0 ] || exit 1
if [ "${#warnings[@]}" -gt 0 ]; then
    echo "${#warnings[@]} warning(s) for known issues:"
    printf 'WARN: %s\n' "${warnings[@]}"
fi
if [ -n "${GOLDFISH_TEST_ONLY:-}" ]; then
    echo "The checks of ${GOLDFISH_TEST_ONLY} passed (only these groups ran)."
else
    echo "All checks passed."
fi
