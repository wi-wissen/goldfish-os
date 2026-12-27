# shellcheck shell=bash
# shellcheck disable=SC2154 # ip, work, artifacts, admin_password: set by server-test.sh
# shellcheck disable=SC2015 # "A && B || fail": fail ends the test
# VM test of "Darstellung" (docs/SPEC.md, "Appearance of a signed-in
# person"): style, accent colour, wallpaper, pointer speeds and layout of a
# person with a personal drive (the own folder on the school server). Sourced by server-test.sh after the checks
# of stage S5 (or after those of stage S1 alone, SERVER_STAGES=look,
# server-look-only.sh), before those of stage S7; uses its VMs, variables and
# helpers: r12-01 the school server, r12-02 the device, and the third VM as a
# second device (r12-03 since stage S5; set up here as such when S5 did not run).
# look_after_restore runs after stage S7.
#
# Checks "Look check N" (PASS/FAIL lines; the first FAIL ends the test;
# artifacts start with look-):
#   1. a Schüler:in signed in through Meine Dateien finds "Darstellung" in the
#      menu next to the clock (between "Dateien öffnen" and "Passwort
#      ändern"); it opens the window with Stil, Anordnung, Akzentfarbe,
#      Hintergrund and (scrolled) Zeiger; GNOME Settings offers no wallpaper of GNOME or Fedora
#   2. the four values changed (in the window: wallpaper, accent colour,
#      style; in GNOME Settings' way, gsettings: the pointer speeds) apply at
#      once and are stored in .goldfish.json in the person's own folder on
#      the server (written through the drive, owned by the account); the window has
#      its own icon in the taskbar (GNOME Settings', not Meine Dateien's),
#      also in Alt+Tab and the overview (screenshots)
#   3. "Abmelden": the school's defaults again (the wallpaper database empty)
#   4. the same person signed in on the second device gets the values there
#   5. hostile files (a path or address as wallpaper, wrong types, too
#      large, not JSON, a link to another account's file) change nothing and
#      are not rewritten; the server keeps no appearance (no endpoint, no
#      value in its store)
#   5b. a read-only share (below the free-space limit): a change applies in
#      the session but is not saved, the window keeps working, the next
#      sign-in has the file's values
#   5c. a drive of netdrives.json marked "personal": true (the same share,
#      as a foreign server) keeps Darstellung; not marked: no "Darstellung"
#   6. a restart of the device clears everything
#   7. desktop.json "appearance" from the school server is the device's
#      default from the next start; a person's own wins while signed in,
#      Abmelden brings the default back; Device setup's page Desktop has the
#      pickers of Darstellung, the page Lesezeichen the bookmarks, and
#      "Übernehmen" sits in the header bar (screenshots)
#   8. Anordnung: the layout of the account (Taskleiste, Dock) in the window,
#      switched 22 times in one session with open windows, at the sign-in
#      and back to the device's at the sign-out; after each switch exactly
#      the layout's extensions on, none in ERROR, its settings, the panel
#      where it belongs; no GNOME Shell crash, no JS error of a layout
#      extension; every wallpaper chosen in the window is on the screen at
#      once (each screenshot nearest to its own picture), light and dark,
#      with the dock over it
#   after stage S7 (look_after_restore): the file is back in the own folder
#   on the server that took the backup over (r14-01), as part of the files

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
look_bus="--session --dest io.github.wi_wissen.GoldfishOS.NetDrives --object-path /io/github/wi_wissen/GoldfishOS/NetDrives"
look_iface=io.github.wi_wissen.GoldfishOS.NetDrives1

look_admin() { # VM JSON: a command of the app's root helper
    vm_root "$1" "printf '%s\n' $(printf '%q' "$2") | /usr/libexec/goldfish-server/goldfish-server-admin | tail -n 1"
}
look_helper() { # VM LINES: requests to the sign-in helper (server-session-probe.py)
    { printf '%s\n' "$admin_password"; printf '%s\n' "$2"; } |
        vm_ssh "$1" "sudo -S -p '' python3 /root/server-session-probe.py helper"
}
look_api() { # PATH JSON: straight to the server with the device's token and the helper's session
    { printf '%s\n' "$admin_password"; printf '%s\n' "$2"; } |
        vm_ssh device "sudo -S -p '' python3 /root/server-session-probe.py api $1"
}
look_schule() { # VM COMMAND as schule in its session
    vm_root "$1" "runuser -u schule -- env XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus bash -c $(printf '%q' "$2")"
}
# The four values as schule's session has them now, as one line of JSON.
look_now() { # VM
    look_schule "$1" "printf '{\"style\": \"%s\", \"accent\": \"%s\", \"mouse_speed\": %s, \"touchpad_speed\": %s, \"wallpaper\": \"%s\"}' \
        \"\$(gsettings get org.gnome.desktop.interface color-scheme | tr -d \"'\")\" \
        \"\$(gsettings get org.gnome.desktop.interface accent-color | tr -d \"'\")\" \
        \"\$(gsettings get org.gnome.desktop.peripherals.mouse speed)\" \
        \"\$(gsettings get org.gnome.desktop.peripherals.touchpad speed)\" \
        \"\$(gsettings get org.gnome.desktop.background picture-uri | tr -d \"'\")\""
}
# The values in the file on the person's own folder on the server ({} without one).
look_file() { echo "/var/srv/goldfish/eigene/$1/.goldfish.json"; }
look_stored() { # VM USERNAME
    vm_root "$1" "jq -c . $(look_file "$2") 2> /dev/null || echo '{}'"
}
# Puts CONTENT (from stdin) as the file of USERNAME on the server, owned by
# the account like a file written over SMB.
look_put() { # USERNAME
    local dir=/var/srv/goldfish/eigene/$1
    base64 -w0 | { read -r data; vm_root server "rm -f $(look_file "$1") && base64 -d <<< '${data}' > $(look_file "$1") &&
        chown --reference=${dir} $(look_file "$1") && chmod 0600 $(look_file "$1")"; } ||
        fail "the file of $1 could not be put on the server"
}
look_press() { # VM KEYS...
    local vm=$1 key
    shift
    for key in "$@"; do
        echo "sendkey ${key}" | sudo socat - "UNIX-CONNECT:${work}/monitor-${vm}.sock" > /dev/null
        sleep 0.3
    done
}
look_type() { # VM TEXT (German layout: y and z are swapped)
    local i c keys=()
    for ((i = 0; i < ${#2}; i++)); do
        c=${2:i:1}
        case "$c" in
            y) keys+=(z) ;;
            z) keys+=(y) ;;
            [a-z0-9]) keys+=("$c") ;;
            [A-Z])
                c=${c,,}
                case "$c" in y) c=z ;; z) c=y ;; esac
                keys+=("shift-$c")
                ;;
            .) keys+=(dot) ;;
            -) keys+=(slash) ;;
            *) fail "look_type cannot type '${c}'" ;;
        esac
    done
    look_press "$1" "${keys[@]}"
}
look_shot() { # VM FILE: a screenshot without the overview
    look_press "$1" shift
    look_schule "$1" "gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.freedesktop.DBus.Properties.Set org.gnome.Shell OverviewActive '<false>'" > /dev/null 2>&1 || true
    sleep 1
    screenshot "$1" "$2"
}
look_click() { # VM X Y
    sudo python3 "$here/netdrives-tool.py" click "$work/qmp-$1.sock" "$2" "$3" || fail "the click at $2 $3 on $1 failed"
    sleep 1
}
look_click_text() { # VM WORD SCREENSHOT [box]
    local xy
    look_shot "$1" "$3"
    xy=$(python3 "$here/netdrives-tool.py" text "$artifacts/$3" "$2" "${@:4}") || return 1
    # shellcheck disable=SC2086 # x and y
    look_click "$1" $xy
}
# The middle of the Nth of COUNT equal shapes in a row below a heading of the
# window (the accent colours, the wallpapers): the first band of pixel rows
# below the heading that holds exactly COUNT runs of WIDTH pixels that differ
# from the card's colour.
look_shape() { # SCREENSHOT HEADING COUNT N MIN-WIDTH MAX-WIDTH
    local xy
    xy=$(python3 "$here/netdrives-tool.py" text "$artifacts/$1" "$2") || return 1
    python3 - "$artifacts/$1" "$xy" "$3" "$4" "$5" "$6" << 'EOF'
import sys
from PIL import Image
image = Image.open(sys.argv[1]).convert("RGB")
x, y = map(int, sys.argv[2].split())
count, n, low, high = map(int, sys.argv[3:7])
pixels = image.load()
width, height = image.size

def runs(row, background):
    found, start = [], None
    # From the heading's middle a little to the left (the card's edge) to the window's right.
    for column in range(max(0, x - 40), min(width, x + 525)):
        differs = sum(abs(a - b) for a, b in zip(pixels[column, row], background)) > 60
        if differs and start is None:
            start = column
        elif not differs and start is not None:
            found.append((start, column))
            start = None
    if start is not None:
        found.append((start, min(width, x + 525)))
    return [r for r in found if low <= r[1] - r[0] <= high]

band = []
for row in range(y + 15, min(height, y + 220)):
    background = pixels[x, y + 28]           # the card's top padding below the heading
    if len(runs(row, background)) == count:
        band.append(row)
    elif band:
        break
if len(band) < 4:
    sys.exit(f"no row of {count} shapes below the heading at {x} {y}")
middle = band[len(band) // 2]
start, end = runs(middle, pixels[x, y + 28])[n - 1]
print((start + end) // 2, middle)
EOF
}
look_sign_in() { # VM USERNAME PASSWORD TAG [SERVICE]: through the window of Meine Dateien
    local vm=$1 since journal
    look_schule "$vm" "gdbus call ${look_bus} --method ${look_iface}.ShowSignIn" > /dev/null 2>&1 || {
        vm_root "$vm" "systemctl --user --machine=schule@.host restart goldfish-netdrives.service"
        sleep 5
        look_schule "$vm" "gdbus call ${look_bus} --method ${look_iface}.ShowSignIn" > /dev/null 2>&1 || true
    }
    sleep 6
    if [ -n "${5:-}" ]; then
        look_click_text "$vm" "$5" "look-$4-services.png" 0 0 1920 1040 || fail "the window offers no service $5 (look-$4-services.png)"
    fi
    look_click_text "$vm" Benutzername "look-$4-window.png" 0 0 1920 1040 ||
        echo "the label 'Benutzername' was not read on look-$4-window.png; typing into the field with the focus"
    since=$(vm_ssh "$vm" date +%s)
    look_type "$vm" "$2"
    look_press "$vm" ret
    look_type "$vm" "$3"
    look_press "$vm" ret
    for _ in $(seq 40); do
        journal=$(vm_root "$vm" "journalctl --no-pager -o cat --since=@${since} _SYSTEMD_USER_UNIT=goldfish-netdrives.service" || true)
        grep -q "signed in to ${5:-Schulserver}" <<< "$journal" && break
        sleep 2
    done
    echo "$journal" > "$artifacts/look-$4-journal.txt"
    grep -q "signed in to ${5:-Schulserver}" <<< "$journal" || {
        look_shot "$vm" "look-$4-failed.png"
        fail "$2 could not sign in on ${vm} (look-$4-journal.txt, look-$4-failed.png)"
    }
    # The file on the own drive is read after the sign-in.
    for _ in $(seq 15); do
        grep -q "appearance applied" <<< "$journal" && break
        sleep 1
        journal=$(vm_root "$vm" "journalctl --no-pager -o cat --since=@${since} _SYSTEMD_USER_UNIT=goldfish-netdrives.service" || true)
    done
    echo "$journal" > "$artifacts/look-$4-journal.txt"
    sleep 3
}
look_sign_out() { # VM
    look_schule "$1" "gdbus call ${look_bus} --method ${look_iface}.SignOut" > /dev/null
    for _ in $(seq 20); do
        [ "$(look_schule "$1" "gdbus call ${look_bus} --method ${look_iface}.GetState" | grep -o "'signed-in': <[a-z]*>")" = "'signed-in': <false>" ] && return 0
        sleep 2
    done
    fail "the sign-out on $1 did not end"
}

# --- Preparation ---------------------------------------------------------------------

log "Look: preparation (the school server, two devices, two accounts)"
if [ "$(vm_ssh server "jq -r .server /var/lib/goldfish/server-roles.json")" != true ]; then
    printf '%s\n%s\n' "$admin_password" '{"device": {"version": 1, "room": "r12", "number": "01", "server": true}}' |
        vm_ssh server "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -" > "$artifacts/look-0-role.txt" 2>&1 ||
        fail "the role Schulserver could not be switched on on r12-01 (look-0-role.txt)"
fi
for _ in $(seq 120); do
    vm_ssh server "systemctl is-active goldfish-samba.service" > /dev/null 2>&1 && vm_ssh server "ss -ltn | grep -q ':445 '" && break
    sleep 10
done
vm_ssh server "ss -ltn | grep -q ':445 '" || fail "Samba does not run on r12-01"
server_fp=$(vm_ssh server cat /var/lib/goldfish-server/fingerprint)
look_pair() { # VM: paired with r12-01 by the admin password, unless it is
    if [ "$(vm_root "$1" "jq -r .fingerprint /var/lib/goldfish/server/pairing.json 2> /dev/null")" != "$server_fp" ]; then
        vm_root "$1" "rm -rf /var/lib/goldfish/server /var/lib/goldfish/server-status.json"
        printf '%s\n%s\n' "$admin_password" "$admin_password" |
            vm_ssh "$1" "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup --pair-server ${ip[server]} ${server_fp}" > "$artifacts/look-0-pair-$1.txt" 2>&1 ||
            fail "$1 could not pair with r12-01 (look-0-pair-$1.txt)"
    fi
    vm_root "$1" "base64 -d > /root/server-session-probe.py <<< $(base64 -w0 "$here/server-session-probe.py")"
}
# The device: a session of schule (stage S2 set the login screen).
if ! vm_ssh device "loginctl list-sessions --no-legend | awk '\$3 == \"schule\"' | grep -q ."; then
    printf '%s\n%s\n' "$admin_password" '{"device": {"version": 1, "room": "r12", "number": "02", "login": "automatic"}}' |
        vm_ssh device "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -" > "$artifacts/look-0-login.txt" 2>&1 || true
    vm_root device "systemctl reboot" > /dev/null 2>&1 || true
    sleep 30
    wait_for_ssh device
fi
wait_for_desktop device
look_pair device
# The second device: the third VM, as a device without a role (stage S5 made it r12-03).
if ! sudo kill -0 "$(sudo cat "$work/qemu-second.pid" 2> /dev/null)" 2> /dev/null; then
    start_vm second
fi
wait_for_ssh second
if [ "$(vm_ssh second hostname)" != r12-03 ]; then
    printf '%s\n%s\n' "$admin_password" '{"device": {"version": 1, "room": "r12", "number": "03", "server": false}}' |
        vm_ssh second "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -" > "$artifacts/look-0-second.txt" 2>&1 ||
        fail "the third VM could not be set up as r12-03 (look-0-second.txt)"
    vm_root second "rm -rf /var/lib/goldfish/server /var/lib/goldfish/server-status.json; systemctl reboot" > /dev/null 2>&1 || true
    sleep 30
    wait_for_ssh second
fi
wait_for_desktop second
look_pair second
# Earlier stages may leave a person signed in (S5: tom.fuenf on r12-02).
for vm in device second; do
    if look_schule "$vm" "gdbus call ${look_bus} --method ${look_iface}.GetState" 2> /dev/null | grep -q "'signed-in': <true>"; then
        look_sign_out "$vm"
    fi
done
# The drives are at the address the device paired with: r12-01.local when
# it paired by the key (stage S1), the IP address when look_pair paired it.
look_paired=$(vm_root device "jq -r .address /var/lib/goldfish/server/pairing.json")
[ -n "$look_paired" ] && [ "$look_paired" != null ] || fail "r12-02 has no paired address"
# Two accounts with their own passwords (the first sign-in sets them).
declare -A look_pw
for who in lena:pupil tom:teacher; do
    first=${who%%:*}
    look_admin server "$(jq -nc --arg f "${first^}" --arg r "${who#*:}" '{command: "create_account", first_name: $f, last_name: "Look", role: $r}')" > "$artifacts/look-0-$first.json"
    jq -e '.account.username' "$artifacts/look-0-$first.json" > /dev/null || fail "the account ${first} could not be made (look-0-$first.json)"
    first_password=$(jq -r .password "$artifacts/look-0-$first.json")
    echo "::add-mask::${first_password}"
    look_pw[$first]="Look$(openssl rand -hex 5)x"
    echo "::add-mask::${look_pw[$first]}"
    answers=$(look_helper device "$(jq -nc --arg u "${first}.look" --arg p "$first_password" '{command: "signin", username: $u, password: $p}')
$(jq -nc --arg p "${look_pw[$first]}" '{command: "set_password", new_password: $p}')
{\"command\": \"signout\"}")
    [ "$(sed -n 2p <<< "$answers" | jq -r .result)" = ok ] || fail "${first}.look could not set an own password"
    sed -n 2p <<< "$answers" | jq -e 'has("appearance") | not' > /dev/null || fail "the server still gives an appearance at the sign-in"
    sed -n 2p <<< "$answers" | jq -e --arg u "smb://${look_paired}/${first}.look" '[.drives[] | select(.personal == true) | .url] == [$u]' > /dev/null ||
        fail "the own folder of ${first}.look is not the only drive marked personal ($(sed -n 2p <<< "$answers" | jq -c .drives))"
done
defaults_device=$(look_now device)
defaults_second=$(look_now second)
echo "$defaults_device" > "$artifacts/look-0-defaults.json"
jq -e '.wallpaper == "file:///run/goldfish/wallpaper.jpg" and .style == "default"' <<< "$defaults_device" > /dev/null ||
    fail "the device does not start with the school's defaults (look-0-defaults.json)"

# --- 1. The menu item and the window ---------------------------------------------------

log "Look check 1: Darstellung in the menu and its window"
look_sign_in device lena.look "${look_pw[lena]}" lena
look_shot device look-indicator.png
xy=$(python3 "$here/netdrives-tool.py" dot "$artifacts/look-indicator.png" green) || fail "no green dot next to the clock (look-indicator.png)"
# shellcheck disable=SC2086 # x and y
look_click device $xy
sleep 2
screenshot device meine-dateien-menu-darstellung.png
site_shot device meine-dateien-menu-darstellung
read -r _ y_open < <(python3 "$here/netdrives-tool.py" text "$artifacts/meine-dateien-menu-darstellung.png" Dateien 1000 400 1920 1040) ||
    fail "the menu has no 'Dateien öffnen' (meine-dateien-menu-darstellung.png)"
read -r x_look y_look < <(python3 "$here/netdrives-tool.py" text "$artifacts/meine-dateien-menu-darstellung.png" Darstellung 1000 400 1920 1040) ||
    fail "the menu has no 'Darstellung' (meine-dateien-menu-darstellung.png)"
read -r _ y_pw < <(python3 "$here/netdrives-tool.py" text "$artifacts/meine-dateien-menu-darstellung.png" Passwort 1000 400 1920 1040) ||
    fail "the menu has no 'Passwort ändern' (meine-dateien-menu-darstellung.png)"
[ "$y_open" -lt "$y_look" ] && [ "$y_look" -lt "$y_pw" ] || fail "'Darstellung' is not between 'Dateien öffnen' and 'Passwort ändern' (meine-dateien-menu-darstellung.png)"
look_click device "$x_look" "$y_look"
sleep 4
look_shot device look-window.png
for word in Dunkel Anordnung Taskleiste Akzentfarbe Hintergrund; do
    python3 "$here/netdrives-tool.py" text "$artifacts/look-window.png" "$word" > /dev/null ||
        fail "the window Darstellung has no '${word}' (look-window.png)"
done
# Zeiger is last and scrolls into view; then back to the top for check 2.
read -r x_acc y_acc < <(python3 "$here/netdrives-tool.py" text "$artifacts/look-window.png" Akzentfarbe)
sudo python3 "$here/netdrives-tool.py" scroll "$work/qmp-device.sock" "$x_acc" "$y_acc" 15
sleep 2
look_shot device look-window-bottom.png
for word in Zeiger Mausgeschwindigkeit; do
    python3 "$here/netdrives-tool.py" text "$artifacts/look-window-bottom.png" "$word" > /dev/null ||
        fail "the window Darstellung has no '${word}' below (look-window-bottom.png)"
done
sudo python3 "$here/netdrives-tool.py" scroll "$work/qmp-device.sock" "$x_acc" "$y_acc" -30
sleep 2
look_shot device look-window.png
site_shot device meine-dateien-darstellung
lists=$(vm_ssh device "ls /usr/share/gnome-background-properties/ 2> /dev/null | grep -c '\.xml$' || true")
[ "$lists" = 0 ] || fail "the image still lists ${lists} wallpapers of GNOME or Fedora for Settings"
[ "$(vm_ssh device "jq length /usr/share/backgrounds/goldfish/wallpapers.json")" = "$(find "$here/../../config/wallpapers" -name '*.jpg' | wc -l)" ] ||
    fail "the image does not hold the selection of config/wallpapers/"
pass "Darstellung in the menu next to the clock between 'Dateien öffnen' and 'Passwort ändern' (meine-dateien-menu-darstellung.png); the window has Stil, Anordnung, Akzentfarbe, Hintergrund (look-window.png) and, scrolled, Zeiger (look-window-bottom.png); no wallpaper list of GNOME or Fedora in the image, the selection of config/wallpapers/ is"

# --- 2. The four values ---------------------------------------------------------------------

log "Look check 2: the four values change and apply at once"
# Wallpaper: the second picture (the first of the selection); accent colour: the second (teal).
xy=$(look_shape look-window.png Hintergrund 4 2 80 200) || fail "the wallpapers were not found below 'Hintergrund' (look-window.png)"
# shellcheck disable=SC2086 # x and y
look_click device $xy
xy=$(look_shape look-window.png Akzentfarbe 9 2 24 60) || fail "the accent colours were not found below 'Akzentfarbe' (look-window.png)"
# shellcheck disable=SC2086 # x and y
look_click device $xy
look_click_text device Dunkel look-window-2.png || fail "'Dunkel' was not found in the window (look-window-2.png)"
# The pointer speeds as GNOME Settings sets them: they are the account's too.
look_schule device "gsettings set org.gnome.desktop.peripherals.mouse speed 0.5; gsettings set org.gnome.desktop.peripherals.touchpad speed -0.4"
first_id=$(jq -r '.[0].id' <<< "$(vm_ssh device cat /usr/share/backgrounds/goldfish/wallpapers.json)")
want=$(jq -nc --arg w "$first_id" '{style: "dark", accent: "teal", wallpaper: $w, mouse_speed: 0.5, touchpad_speed: -0.4}')
for _ in $(seq 20); do
    [ "$(look_stored server lena.look | jq -S -c .)" = "$(jq -S -c . <<< "$want")" ] && break
    sleep 2
done
look_stored server lena.look > "$artifacts/look-2-stored.json"
[ "$(jq -S -c . "$artifacts/look-2-stored.json")" = "$(jq -S -c . <<< "$want")" ] ||
    fail "${want} is not in lena.look's .goldfish.json on the server (look-2-stored.json)"
vm_root server "stat -c '%u %a' $(look_file lena.look); stat -c '%u' /var/srv/goldfish/eigene/lena.look" > "$artifacts/look-2-owner.txt"
[ "$(sed -n 1p "$artifacts/look-2-owner.txt" | cut -d' ' -f1)" = "$(sed -n 2p "$artifacts/look-2-owner.txt")" ] ||
    fail "the file is not owned by lena.look's account like her folder (look-2-owner.txt)"
vm_root server "jq -e '.accounts[] | select(has(\"appearance\"))' /var/lib/goldfish-server/accounts.json" > /dev/null 2>&1 &&
    fail "the server's store still keeps an appearance"
now=$(look_now device)
echo "$now" > "$artifacts/look-2-device.json"
jq -e --arg w "file:///usr/share/backgrounds/goldfish/$(jq -r '.[0].file' <<< "$(vm_ssh device cat /usr/share/backgrounds/goldfish/wallpapers.json)")" \
    '.style == "prefer-dark" and .accent == "teal" and (.mouse_speed * 100 | round) == 50 and (.touchpad_speed * 100 | round) == -40 and .wallpaper == $w' <<< "$now" > /dev/null ||
    fail "the session of schule does not show the chosen values (look-2-device.json)"
look_schule device "gsettings set org.gnome.desktop.background picture-uri file:///tmp/x.jpg" > /dev/null 2>&1 || true
[ "$(look_now device | jq -r .wallpaper)" = "$(jq -r .wallpaper <<< "$now")" ] || fail "schule could change the wallpaper itself"
sleep 2
look_shot device look-window-dark.png
site_shot device meine-dateien-darstellung-dunkel
vm_root device "systemd-run --quiet --user --machine=schule@.host --unit=look-settings gnome-control-center background"
sleep 8
look_shot device look-settings-appearance.png
# The window's own icon: its taskbar slot (the last one, focused in
# look-window-dark.png) looks like that of GNOME Settings (focused here),
# not like that of Meine Dateien' window (look-lena-window.png).
look_slot() { python3 "$here/image-tool.py" taskbar-icons "$artifacts/$1" | tail -n 1; }
# shellcheck disable=SC2046 # the slot's two columns
same=$(python3 "$here/image-tool.py" slot-diff "$artifacts/look-window-dark.png" $(look_slot look-window-dark.png) \
    "$artifacts/look-settings-appearance.png" $(look_slot look-settings-appearance.png))
# shellcheck disable=SC2046
other=$(python3 "$here/image-tool.py" slot-diff "$artifacts/look-window-dark.png" $(look_slot look-window-dark.png) \
    "$artifacts/look-lena-window.png" $(look_slot look-lena-window.png))
echo "taskbar icon of Darstellung: differs by ${same} from GNOME Settings', by ${other} from Meine Dateien'" | tee "$artifacts/look-2-icon.txt"
python3 -c "import sys; sys.exit(not (float(sys.argv[1]) < 8 and float(sys.argv[2]) > 15))" "$same" "$other" ||
    fail "the window Darstellung does not have GNOME Settings' icon in the taskbar (look-2-icon.txt, look-window-dark.png, look-settings-appearance.png)"
# Alt+Tab (held for four seconds) and the overview with both windows.
echo "sendkey alt-tab 4000" | sudo socat - "UNIX-CONNECT:${work}/monitor-device.sock" > /dev/null
sleep 1.5
echo "screendump ${artifacts}/look-alt-tab.png -f png" | sudo socat - "UNIX-CONNECT:${work}/monitor-device.sock" > /dev/null
sleep 4
sudo chown "$(id -u):$(id -g)" "$artifacts/look-alt-tab.png"
look_schule device "gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.freedesktop.DBus.Properties.Set org.gnome.Shell OverviewActive '<true>'" > /dev/null 2>&1 || true
sleep 2
screenshot device look-overview.png
look_schule device "gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.freedesktop.DBus.Properties.Set org.gnome.Shell OverviewActive '<false>'" > /dev/null 2>&1 || true
vm_root device "systemctl --user --machine=schule@.host stop look-settings" > /dev/null 2>&1 || true
pass "wallpaper ${first_id}, accent colour teal and the dark style chosen in the window, the pointer speeds set in GNOME Settings' way: all apply at once in the session (look-2-device.json, look-window-dark.png) and are written to .goldfish.json in lena.look's own folder, owned by her account (look-2-stored.json, look-2-owner.txt), not to the server's store; schule still cannot set a wallpaper itself; GNOME Settings' Appearance (look-settings-appearance.png); the window has GNOME Settings' icon in the taskbar (look-2-icon.txt), Alt+Tab (look-alt-tab.png) and the overview (look-overview.png)"

# --- 3. Abmelden -------------------------------------------------------------------------------

log "Look check 3: Abmelden brings back the school's defaults"
look_sign_out device
sleep 3
now=$(look_now device)
echo "$now" > "$artifacts/look-3-device.json"
[ "$(jq -S -c . <<< "$now")" = "$(jq -S -c . <<< "$defaults_device")" ] ||
    fail "after Abmelden the device does not show the school's defaults (look-3-device.json, look-0-defaults.json)"
vm_root device "grep -q picture-uri /run/goldfish/dconf/goldfish-account.d/50-account" && fail "the wallpaper database still holds the person's wallpaper after Abmelden"
look_shot device look-signed-out.png
pass "Abmelden: style, accent colour, wallpaper and pointer speeds are the school's defaults again, the wallpaper database is empty (look-3-device.json, look-signed-out.png)"

# --- 4. The second device ------------------------------------------------------------------------

log "Look check 4: the same person on the second device"
look_sign_in second lena.look "${look_pw[lena]}" lena-second
now=$(look_now second)
echo "$now" > "$artifacts/look-4-second.json"
first_file=$(vm_ssh second "jq -r '.[0].file' /usr/share/backgrounds/goldfish/wallpapers.json")
jq -e --arg w "file:///usr/share/backgrounds/goldfish/${first_file}" \
    '.style == "prefer-dark" and .accent == "teal" and (.mouse_speed * 100 | round) == 50 and (.touchpad_speed * 100 | round) == -40 and .wallpaper == $w' <<< "$now" > /dev/null ||
    fail "the second device does not show lena.look's values (look-4-second.json)"
look_shot second look-second-device.png
look_sign_out second
[ "$(jq -S -c . <<< "$(look_now second)")" = "$(jq -S -c . <<< "$defaults_second")" ] || fail "after Abmelden the second device does not show its defaults"
pass "lena.look signed in on r12-03 gets her style, accent colour, wallpaper and pointer speeds there (look-4-second.json, look-second-device.png); Abmelden brings back the defaults"

# --- 5. Hostile files -------------------------------------------------------------------

log "Look check 5: hostile files change nothing"
look_good=$(look_stored server lena.look)
echo "$look_good" > "$artifacts/look-5-good.json"
[ "$(look_api /v1/account/appearance '{"appearance": {"accent": "red"}}' | jq -r .status)" != 200 ] ||
    fail "the server still answers /v1/account/appearance"
# A valid file outside lena.look's share (/data in the Samba container).
vm_root server "printf '%s' '{\"style\": \"dark\", \"accent\": \"red\"}' > /var/srv/goldfish/look-elsewhere.json"
second_file=$(jq -r '.[1].file' <<< "$(vm_ssh device cat /usr/share/backgrounds/goldfish/wallpapers.json)")
: > "$artifacts/look-5-hostile.txt"
for case in path url types large json link; do
    case "$case" in
        path) printf '{"wallpaper": "/usr/share/backgrounds/goldfish/%s", "font": "big"}' "$second_file" | look_put lena.look ;;
        url) printf '{"wallpaper": "https://example.org/x.jpg"}' | look_put lena.look ;;
        types) printf '{"style": 1, "accent": ["red"], "wallpaper": {"id": "beach"}, "mouse_speed": "0.5", "touchpad_speed": true}' | look_put lena.look ;;
        large) { printf '{"style": "dark", "accent": "red", "x": "'; head -c 6000 /dev/zero | tr '\0' a; printf '"}'; } | look_put lena.look ;;
        json) printf 'style: dark\naccent = red\n' | look_put lena.look ;;
        link) vm_root server "rm -f $(look_file lena.look) && ln -s ../../look-elsewhere.json $(look_file lena.look)" ;;
    esac
    before=$(vm_root server "sha256sum < $(look_file lena.look) 2> /dev/null; readlink $(look_file lena.look) || true")
    look_sign_in device lena.look "${look_pw[lena]}" "lena-hostile-${case}"
    now=$(look_now device)
    echo "${case}: ${now}" >> "$artifacts/look-5-hostile.txt"
    [ "$(jq -S -c . <<< "$now")" = "$(jq -S -c . <<< "$defaults_device")" ] ||
        fail "the hostile file (${case}) changed the session of schule (look-5-hostile.txt)"
    vm_root device "grep -q picture-uri /run/goldfish/dconf/goldfish-account.d/50-account" &&
        fail "the hostile file (${case}) set a wallpaper"
    look_schule device "gdbus call ${look_bus} --method ${look_iface}.GetState" | grep -q "'appearance-label': <'Darstellung'>" ||
        fail "with the hostile file (${case}) the menu offers no Darstellung"
    look_sign_out device
    [ "$(vm_root server "sha256sum < $(look_file lena.look) 2> /dev/null; readlink $(look_file lena.look) || true")" = "$before" ] ||
        fail "the hostile file (${case}) was rewritten without a change"
done
vm_root server "rm -f $(look_file lena.look) /var/srv/goldfish/look-elsewhere.json"
look_put lena.look <<< "$look_good"
pass "hostile files in lena.look's own folder change nothing (look-5-hostile.txt): a path and an address as wallpaper, wrong types, 6 kB, not JSON, a link to a valid file outside her share; each signs in with the device's defaults, no wallpaper, Darstellung still offered, the file untouched; the server answers no appearance requests and keeps none"

# --- 5b. A read-only share ----------------------------------------------------------------

log "Look check 5b: the server's shares read-only below the free-space limit"
look_sign_in device lena.look "${look_pw[lena]}" lena-full
free=$(vm_ssh server "df -B1 --output=avail /var/srv/goldfish | tail -n 1")
vm_root server "fallocate -l $((free - 4 * 1024 ** 3)) /var/lib/goldfish-look-filler"
for _ in $(seq 30); do [ "$(look_admin server '{"command": "status"}' | jq -r .read_only)" = true ] && break; sleep 3; done
[ "$(look_admin server '{"command": "status"}' | jq -r .read_only)" = true ] || fail "the server did not notice that less than 5 GiB are free"
look_schule device "gsettings set org.gnome.desktop.interface accent-color red"
sleep 5
[ "$(look_now device | jq -r .accent)" = red ] || fail "on a read-only share the change does not apply in the session"
[ "$(look_stored server lena.look | jq -S -c .)" = "$(jq -S -c . <<< "$look_good")" ] ||
    fail "the file changed although the share is read-only"
look_schule device "gdbus call ${look_bus} --method ${look_iface}.ShowAppearance" > /dev/null
sleep 4
look_shot device look-full-window.png
python3 "$here/netdrives-tool.py" text "$artifacts/look-full-window.png" Akzentfarbe > /dev/null ||
    fail "the window Darstellung does not open on a read-only share (look-full-window.png)"
vm_root device "journalctl --no-pager -o cat _SYSTEMD_USER_UNIT=goldfish-netdrives.service | tail -n 20" > "$artifacts/look-5b-journal.txt"
grep -q "not written" "$artifacts/look-5b-journal.txt" || fail "the failed write is not in the journal (look-5b-journal.txt)"
look_sign_out device
vm_root server "rm -f /var/lib/goldfish-look-filler"
for _ in $(seq 30); do [ "$(look_admin server '{"command": "status"}' | jq -r .read_only)" = false ] && break; sleep 3; done
look_sign_in device lena.look "${look_pw[lena]}" lena-after-full
[ "$(look_now device | jq -r .accent)" = "$(jq -r .accent <<< "$look_good")" ] || fail "after the read-only time the next sign-in does not have the file's accent colour"
look_sign_out device
pass "below the free-space limit (shares read-only) a change applies in the session but is not saved (only in the journal, look-5b-journal.txt); the window still opens (look-full-window.png); the next sign-in has the file's values"

# --- 5c. A drive of netdrives.json marked personal ----------------------------------------

log "Look check 5c: a drive of netdrives.json marked personal; not marked: no Darstellung"
look_netdrives() { # PERSONAL(true|false): the server's share as a foreign SMB service
    jq -nc --arg u "smb://${ip[server]}/{user}" --argjson p "$1" '{version: 1, services: [{name: "Fremdserver", drives: [{name: "Privat", url: $u, personal: $p}]}]}' |
        vm_ssh device "cat > /tmp/look-netdrives.json"
    vm_root device "rm -rf /root/look-nd && install -d -m 0700 /root/look-nd && install -m 0600 /tmp/look-netdrives.json /root/look-nd/netdrives.json &&
        rm /tmp/look-netdrives.json && /usr/libexec/goldfish/goldfish-apply-setup --package /root/look-nd netdrives; rm -rf /root/look-nd" >> "$artifacts/look-5c-setup.txt" 2>&1 ||
        fail "netdrives.json with \"personal\": $1 was refused (look-5c-setup.txt)"
    vm_root device "systemctl --user --machine=schule@.host restart goldfish-netdrives.service"
    sleep 5
}
vm_root device "rm -rf /root/look-nd-saved && if [ -f /etc/goldfish/config/netdrives.json ]; then install -d -m 0700 /root/look-nd-saved &&
    cp /etc/goldfish/config/netdrives.json /root/look-nd-saved/; fi"
look_netdrives true
look_sign_in device lena.look "${look_pw[lena]}" lena-foreign Fremdserver
now=$(look_now device)
echo "$now" > "$artifacts/look-5c-foreign.json"
jq -e --argjson g "$look_good" '.accent == $g.accent and .style == "prefer-dark"' <<< "$now" > /dev/null ||
    fail "signed in through the marked drive of netdrives.json, the session does not have lena.look's values (look-5c-foreign.json)"
look_schule device "gsettings set org.gnome.desktop.interface accent-color pink"
for _ in $(seq 10); do [ "$(look_stored server lena.look | jq -r .accent)" = pink ] && break; sleep 2; done
[ "$(look_stored server lena.look | jq -r .accent)" = pink ] || fail "a change through the marked drive of netdrives.json is not saved"
look_sign_out device
look_put lena.look <<< "$look_good"
look_netdrives false
look_sign_in device lena.look "${look_pw[lena]}" lena-unmarked Fremdserver
look_schule device "gdbus call ${look_bus} --method ${look_iface}.GetState" > "$artifacts/look-5c-unmarked.txt"
grep -q "'appearance-label': <''>" "$artifacts/look-5c-unmarked.txt" || fail "without a personal drive the menu offers Darstellung (look-5c-unmarked.txt)"
[ "$(jq -S -c . <<< "$(look_now device)")" = "$(jq -S -c . <<< "$defaults_device")" ] || fail "without a personal drive the session does not have the device's defaults"
look_sign_out device
vm_root device "if [ -f /root/look-nd-saved/netdrives.json ]; then /usr/libexec/goldfish/goldfish-apply-setup --package /root/look-nd-saved netdrives
    else /usr/libexec/goldfish/goldfish-apply-setup --reset netdrives; fi; rm -rf /root/look-nd-saved" >> "$artifacts/look-5c-setup.txt" 2>&1 ||
    fail "netdrives.json could not be put back (look-5c-setup.txt)"
vm_root device "systemctl --user --machine=schule@.host restart goldfish-netdrives.service"
sleep 5
pass "a drive of netdrives.json marked \"personal\": true (the same share as a foreign SMB service) reads and writes lena.look's .goldfish.json (look-5c-foreign.json); not marked: no Darstellung in the menu and the device's defaults (look-5c-unmarked.txt)"

# --- 6. A restart clears everything -------------------------------------------------------------

log "Look check 6: a restart of the device clears everything"
look_sign_in device lena.look "${look_pw[lena]}" lena-restart
vm_root device "grep -q picture-uri /run/goldfish/dconf/goldfish-account.d/50-account" || fail "the wallpaper database is empty while lena.look is signed in"
# The restart must boot the image under test, not one an update check staged.
vm_root device "rpm-ostree cleanup --pending > /dev/null 2>&1 || true"
vm_root device "systemctl reboot" > /dev/null 2>&1 || true
sleep 30
wait_for_ssh device
wait_for_desktop device
sleep 10
now=$(look_now device)
echo "$now" > "$artifacts/look-6-device.json"
[ "$(jq -S -c . <<< "$now")" = "$(jq -S -c . <<< "$defaults_device")" ] || fail "after the restart the device does not show the school's defaults (look-6-device.json)"
vm_root device "test -s /run/goldfish/dconf/goldfish-account && ! grep -q picture-uri /run/goldfish/dconf/goldfish-account.d/50-account 2> /dev/null && test ! -e /run/goldfish/server-session.json" ||
    fail "after the restart the wallpaper database is not empty or a session is left"
pass "after a restart (lena.look was signed in) the device starts with the school's defaults, an empty wallpaper database and no session (look-6-device.json)"

# --- 7. The device's default (desktop.json "appearance") --------------------------------------

log "Look check 7: the device's default from the school server, a person's own over it, Device setup"
look_save_desktop() { # VM: its desktop.json and own wallpaper, to put back later
    vm_root "$1" "rm -rf /root/look-saved && install -d -m 0700 /root/look-saved &&
        if [ -f /etc/goldfish/config/desktop.json ]; then cp /etc/goldfish/config/desktop.json /root/look-saved/; fi &&
        if [ -f /etc/goldfish/config/wallpaper.jpg ]; then cp /etc/goldfish/config/wallpaper.jpg /root/look-saved/; fi"
}
look_restore_desktop() { # VM
    vm_root "$1" "if [ -f /root/look-saved/desktop.json ]; then /usr/libexec/goldfish/goldfish-apply-setup --package /root/look-saved desktop
        else /usr/libexec/goldfish/goldfish-apply-setup --reset desktop; fi; rm -rf /root/look-saved" >> "$artifacts/look-7-restore.txt" 2>&1 ||
        fail "desktop.json of $1 could not be put back (look-7-restore.txt)"
}
look_reboot() { # VM
    vm_root "$1" "rpm-ostree cleanup --pending > /dev/null 2>&1 || true"
    vm_root "$1" "systemctl reboot" > /dev/null 2>&1 || true
    sleep 30
    wait_for_ssh "$1"
    wait_for_desktop "$1"
    sleep 10
}
second_id=$(jq -r '.[1].id' <<< "$(vm_ssh device cat /usr/share/backgrounds/goldfish/wallpapers.json)")
second_file=$(jq -r '.[1].file' <<< "$(vm_ssh device cat /usr/share/backgrounds/goldfish/wallpapers.json)")
vm_ssh device "test -s /usr/share/backgrounds/goldfish/CREDITS.md" || fail "the image has no credits next to the wallpaper selection"
look_save_desktop server
look_save_desktop device
distribute_before=$(vm_ssh server "jq -r '.distribute // false' /var/lib/goldfish-server/settings.json 2> /dev/null || echo false")
look_desktop=$(jq -nc --arg w "$second_id" '{version: 1, bookmarks: [{title: "Schulportal", url: "https://portal.schule.example/"},
    {title: "Mediathek", url: "https://mediathek.schule.example/"}], appearance: {style: "dark", accent: "green", wallpaper: $w}}')
printf '%s\n' "$look_desktop" | vm_ssh server "cat > /tmp/look-desktop.json"
vm_root server "rm -rf /root/look-stick && install -d -m 0700 /root/look-stick && install -m 0600 /tmp/look-desktop.json /root/look-stick/desktop.json &&
    rm /tmp/look-desktop.json && /usr/libexec/goldfish/goldfish-apply-setup --package /root/look-stick desktop; rm -rf /root/look-stick" > "$artifacts/look-7-server.txt" 2>&1 ||
    fail "desktop.json with \"appearance\" was refused on r12-01 (look-7-server.txt)"
vm_root server "/usr/libexec/goldfish/goldfish-apply-setup --server distribute on" >> "$artifacts/look-7-server.txt" 2>&1 ||
    fail "distribution could not be switched on (look-7-server.txt)"
since=$(vm_ssh device "date '+%Y-%m-%d %H:%M:%S'")
vm_root device "timeout 900 systemctl start goldfish-update-check.service" > "$artifacts/look-7-update-check.txt" 2>&1 || true
vm_root device "journalctl --no-pager -o cat -u goldfish-update-check.service -u goldfish-server-client.service --since '$since'; cat /etc/goldfish/config/desktop.json" >> "$artifacts/look-7-update-check.txt" 2>&1 || true
[ "$(vm_root device "jq -S -c .appearance /etc/goldfish/config/desktop.json")" = "$(jq -S -c .appearance <<< "$look_desktop")" ] ||
    fail "the device did not take desktop.json's \"appearance\" from the school server (look-7-update-check.txt)"
look_reboot device
now=$(look_now device)
echo "$now" > "$artifacts/look-7-default.json"
jq -e '.style == "prefer-dark" and .accent == "green" and .wallpaper == "file:///run/goldfish/wallpaper.jpg"' <<< "$now" > /dev/null ||
    fail "after the start the device does not show its default dark, green (look-7-default.json)"
[ "$(vm_ssh device "readlink -f /run/goldfish/wallpaper.jpg")" = "/usr/share/backgrounds/goldfish/${second_file}" ] ||
    fail "the device's wallpaper is not ${second_file} of the selection"
look_shot device look-7-default.png
# A person's own over it, and back after Abmelden.
look_sign_in device lena.look "${look_pw[lena]}" lena-default
now=$(look_now device)
echo "$now" > "$artifacts/look-7-signed-in.json"
jq -e --arg w "file:///usr/share/backgrounds/goldfish/$(jq -r '.[0].file' <<< "$(vm_ssh device cat /usr/share/backgrounds/goldfish/wallpapers.json)")" \
    '.accent == "teal" and .style == "prefer-dark" and .wallpaper == $w' <<< "$now" > /dev/null ||
    fail "lena.look's own appearance does not win over the device's default (look-7-signed-in.json)"
look_sign_out device
sleep 3
now=$(look_now device)
echo "$now" > "$artifacts/look-7-signed-out.json"
jq -e '.style == "prefer-dark" and .accent == "green" and .wallpaper == "file:///run/goldfish/wallpaper.jpg"' <<< "$now" > /dev/null ||
    fail "after Abmelden the device's default is not back (look-7-signed-out.json)"

# Device setup: the page Desktop with the pickers of Darstellung (light and
# dark), the page Lesezeichen, "Übernehmen" in the header bar.
look_setup_shot() { # PAGE FILE [ENV]: Device setup on the device, maximized
    gui device goldfish-test-look-setup "${3:+env $3 }goldfish-device-setup --page $1"
    sleep 8
    look_press device meta_l-up
    sleep 4
    screenshot device "$2"
    gui_stop device goldfish-test-look-setup
    sleep 2
}
look_ocr() { # FILE: the window's text (enlarged, without the taskbar)
    python3 "$here/image-tool.py" enlarge-box "$artifacts/$1" "$work/look-ocr.png" 0 0 1920 1030
    tesseract "$work/look-ocr.png" - -l deu+eng 2> /dev/null > "$artifacts/${1%.png}.txt" || true
}
look_setup_shot desktop look-setup-desktop.png
look_setup_shot desktop look-setup-desktop-dark.png ADW_DEBUG_COLOR_SCHEME=prefer-dark
look_setup_shot bookmarks look-setup-bookmarks.png
look_setup_shot device look-setup-device.png
# "Übernehmen": the suggested-action button in the header bar (white on
# the accent colour, which the OCR of the whole window does not read).
look_header_button() { # FILE: the text of the blue button in the header bar
    python3 - "$artifacts/$1" "$work/look-button.png" << 'EOF2' || return 1
import sys
from PIL import Image, ImageOps
image = Image.open(sys.argv[1]).convert("RGB").crop((960, 0, 1920, 48))
px = image.load()
blue = [(x, y) for x in range(image.width) for y in range(image.height) if px[x, y][2] - px[x, y][0] > 80]
if not blue:
    sys.exit("no suggested-action button in the header bar")
xs, ys = [p[0] for p in blue], [p[1] for p in blue]
button = ImageOps.invert(image.crop((min(xs), min(ys), max(xs) + 1, max(ys) + 1)).convert("L"))
button.resize((button.width * 4, button.height * 4), Image.LANCZOS).save(sys.argv[2])
EOF2
    tesseract "$work/look-button.png" - --psm 7 -l deu 2> /dev/null
}
for shot in look-setup-desktop.png look-setup-desktop-dark.png look-setup-bookmarks.png; do
    look_header_button "$shot" | grep -q "bernehmen" ||
        fail "Device setup has no \"Übernehmen\" in the header bar (${shot})"
done
look_ocr look-setup-desktop.png
for word in Anordnung Taskleiste Dock Akzentfarbe Hintergrund; do
    grep -q "$word" "$artifacts/look-setup-desktop.txt" ||
        fail "Device setup's page Desktop does not show \"${word}\" (look-setup-desktop.png, look-setup-desktop.txt)"
done
grep -q "Lesezeichen hinzuf" "$artifacts/look-setup-desktop.txt" && fail "the bookmarks are still on the page Desktop (look-setup-desktop.png)"
look_ocr look-setup-bookmarks.png
for word in Lesezeichen Schulportal mediathek.schule.example "Lesezeichen hinzuf"; do
    grep -q "$word" "$artifacts/look-setup-bookmarks.txt" ||
        fail "Device setup's page Lesezeichen does not show \"${word}\" (look-setup-bookmarks.png, look-setup-bookmarks.txt)"
done
grep -q "Erscheinen in der Firefox" "$artifacts/look-setup-bookmarks.txt" && fail "the page Lesezeichen still has the sentence under its heading"

# Back to how it was: the server's and the device's desktop.json, the
# distribution, and a start with the defaults.
look_restore_desktop server
[ "$distribute_before" = true ] || vm_root server "/usr/libexec/goldfish/goldfish-apply-setup --server distribute off" >> "$artifacts/look-7-restore.txt" 2>&1 || true
look_restore_desktop device
look_reboot device
pass "desktop.json \"appearance\" (dark, green, ${second_id}) came from the school server and applies from the start (look-7-default.json, look-7-default.png); lena.look's own wins while she is signed in, Abmelden brings the device's default back (look-7-signed-in.json, look-7-signed-out.json); the selection's credits are in the image; Device setup's page Desktop has Anordnung, Stil, Akzentfarbe, Hintergrund and Zeiger and Übernehmen in the header bar (look-setup-desktop.png, dark: look-setup-desktop-dark.png), the page Lesezeichen the two bookmarks without the sentence (look-setup-bookmarks.png; page Gerät: look-setup-device.png)"

# --- 8. Anordnung: the layout of the account, switched live ---------------------------------

# The extensions of the two layouts and their states in schule's session.
lay_uuids="dash-to-panel@jderose9.github.com arcmenu@arcmenu.com dash-to-dock@micxgx.gmail.com blur-my-shell@aunetx tiling-assistant@leleat-on-github goldfish-desktop-start@wi-wissen.github.io"
lay_states() { # VM: "uuid=STATE ..." of the layouts' extensions
    look_schule "$1" "for u in ${lay_uuids}; do printf '%s=%s ' \$u \"\$(LC_ALL=C.UTF-8 gnome-extensions info \$u 2> /dev/null | sed -n 's/^ *State: //p')\"; done"
}
# Fails unless exactly the layout's extensions are on, none is in ERROR, and
# the layout's settings hold (window buttons, scrolling, tiling popup).
lay_check() { # VM taskbar|dock WHAT
    local states settings want_on want_off want_settings uuid state
    states=$(lay_states "$1")
    if [ "$2" = dock ]; then
        want_on="dash-to-dock@micxgx.gmail.com blur-my-shell@aunetx"
        want_off="dash-to-panel@jderose9.github.com arcmenu@arcmenu.com"
        want_settings="'close,minimize,maximize:' true false"
    else
        want_on="dash-to-panel@jderose9.github.com arcmenu@arcmenu.com"
        want_off="dash-to-dock@micxgx.gmail.com blur-my-shell@aunetx"
        want_settings="'appmenu:minimize,maximize,close' false true"
    fi
    [[ "$states" != *"=ERROR"* ]] || fail "$3: an extension is in ERROR (${states})"
    for uuid in $want_on tiling-assistant@leleat-on-github goldfish-desktop-start@wi-wissen.github.io; do
        [[ " ${states}" == *" ${uuid}=ACTIVE "* ]] || fail "$3: ${uuid} is not on in the layout $2 (${states})"
    done
    for uuid in $want_off; do
        state=$(sed -E "s/.*${uuid}=([A-Z_]*).*/\1/" <<< " ${states}")
        [ "$state" != ACTIVE ] && [ "$state" != ACTIVATING ] || fail "$3: ${uuid} is still on in the layout $2 (${states})"
    done
    settings=$(look_schule "$1" "gsettings get org.gnome.desktop.wm.preferences button-layout; gsettings get org.gnome.desktop.peripherals.mouse natural-scroll; gsettings get org.gnome.shell.extensions.tiling-assistant enable-tiling-popup" | tr '\n' ' ')
    [ "$settings" = "${want_settings} " ] || fail "$3: the settings of the layout $2 do not hold (${settings})"
}
# Waits for Meine Dateien's journal line about the Nth switch since SINCE.
lay_wait() { # VM SINCE N WHAT
    local journal
    for _ in $(seq 60); do
        journal=$(vm_root "$1" "journalctl --no-pager -o cat --since=@$2 _SYSTEMD_USER_UNIT=goldfish-netdrives.service" || true)
        if grep -q "desktop layout not switched" <<< "$journal"; then
            echo "$journal" > "$artifacts/look-8-journal.txt"
            fail "$4: $(grep -m1 'desktop layout not switched' <<< "$journal") (look-8-journal.txt)"
        fi
        if [ "$(grep -c -E 'desktop layout [a-z]+: (switched|already shown)' <<< "$journal")" -ge "$3" ]; then
            lay_last=$(grep -E 'desktop layout [a-z]+: (switched|already shown)' <<< "$journal" | tail -n1)
            sleep 1
            return 0
        fi
        sleep 0.5
    done
    echo "$journal" > "$artifacts/look-8-journal.txt"
    fail "$4: Meine Dateien did not finish the switch (look-8-journal.txt)"
}
# The panel where the layout puts it: the clock in GNOME's top bar (dock)
# or at the right end of the taskbar at the bottom.
lay_clock() { # SCREENSHOT taskbar|dock
    python3 - "$artifacts/$1" "$2" "$work/lay-clock.png" << 'EOF'
import sys
from PIL import Image, ImageOps
image = Image.open(sys.argv[1]).convert("L")
box = (700, 0, 1220, 32) if sys.argv[2] == "dock" else (1500, 1032, 1920, 1080)
part = ImageOps.invert(image.crop(box))
part.resize((part.width * 4, part.height * 4), Image.LANCZOS).save(sys.argv[3])
EOF
    tesseract "$work/lay-clock.png" - --psm 7 2> /dev/null | grep -q -E '[0-9]{1,2}[:.][0-9]{2}'
}
# How far the strips along the top and bottom left edge of SCREENSHOT are
# from those of REF (mean difference per pixel).
lay_bands() { # SCREENSHOT REF
    python3 - "$artifacts/$1" "$artifacts/$2" << 'EOF'
import sys
from PIL import Image, ImageChops, ImageStat
a, b = (Image.open(p).convert("L") for p in sys.argv[1:3])
total = 0
for box in ((0, 0, 400, 30), (0, 1036, 400, 1080)):
    total += ImageStat.Stat(ImageChops.difference(a.crop(box), b.crop(box))).mean[0]
print(round(total / 2, 1))
EOF
}
# GNOME Shell's share of one CPU over 15 s without input, in percent.
lay_cpu() { # VM
    vm_root "$1" "pid=\$(pgrep -u schule -x gnome-shell | head -n1); a=\$(awk '{print \$14 + \$15}' /proc/\$pid/stat); sleep 15; b=\$(awk '{print \$14 + \$15}' /proc/\$pid/stat); echo \$(( (b - a) * 100 / (15 * \$(getconf CLK_TCK)) ))"
}
lay_pick() { # SCREENSHOT taskbar|dock WHAT: clicks the layout in the window
    local x y
    read -r x y < <(python3 "$here/netdrives-tool.py" text "$artifacts/$1" Taskleiste) ||
        fail "$3: 'Taskleiste' is not in the window ($1)"
    # The two columns are 200 px wide with 24 px between them.
    [ "$2" = dock ] && x=$((x + 224))
    look_click device "$x" "$y"
}

log "Look check 8: Anordnung, the account's layout switched in the running session"
lay_since=$(vm_ssh device date +%s)
lay_count=1
look_sign_in device lena.look "${look_pw[lena]}" lena-layout
lay_wait device "$lay_since" "$lay_count" "sign-in without a layout of her own"
lay_check device taskbar "sign-in without a layout of her own"
# Open windows: two of Files, then the window Darstellung on top.
for n in 1 2; do
    vm_root device "systemd-run --quiet --user --machine=schule@.host --unit=look-files-$n nautilus --new-window /var/home/schule" || true
    sleep 3
done
look_schule device "gdbus call ${look_bus} --method ${look_iface}.ShowAppearance" > /dev/null
sleep 5
look_shot device look-8-window-top.png
python3 "$here/netdrives-tool.py" text "$artifacts/look-8-window-top.png" Akzentfarbe > /dev/null ||
    fail "the window Darstellung did not open (look-8-window-top.png)"
# Anordnung is the second group, below Stil: no scrolling needed.
cp "$artifacts/look-8-window-top.png" "$artifacts/look-window-layout.png"
for word in Anordnung Taskleiste; do
    python3 "$here/netdrives-tool.py" text "$artifacts/look-window-layout.png" "$word" > /dev/null ||
        fail "the window Darstellung has no '${word}' (look-window-layout.png)"
done
lay_shot=look-window-layout.png
lay_times=()
lay_own=()
switches=22
for i in $(seq "$switches"); do
    if [ $((i % 2)) = 1 ]; then target=dock other=taskbar; else target=taskbar other=dock; fi
    started=$(date +%s.%N)
    lay_pick "$lay_shot" "$target" "switch ${i} to ${target}"
    lay_count=$((lay_count + 1))
    lay_wait device "$lay_since" "$lay_count" "switch ${i} to ${target}"
    lay_times+=("$(python3 -c "import sys; print(round(float(sys.argv[2]) - float(sys.argv[1]), 1))" "$started" "$(date +%s.%N)")")
    lay_own+=("$(grep -o -E 'switched in [0-9.]+' <<< "$lay_last" | grep -o -E '[0-9.]+$' || echo "?")")
    lay_check device "$target" "switch ${i} to ${target}"
    lay_shot="look-8-switch-$(printf '%02d' "$i")-${target}.png"
    look_shot device "$lay_shot"
    if [ "$i" -le 2 ]; then
        # The references for the later switches, with the panel where it belongs.
        lay_clock "$lay_shot" "$target" || fail "switch ${i}: no clock where the layout ${target} puts its panel (${lay_shot})"
        cp "$artifacts/$lay_shot" "$artifacts/look-layout-${target}-live.png"
    else
        own=$(lay_bands "$lay_shot" "look-layout-${target}-live.png")
        theirs=$(lay_bands "$lay_shot" "look-layout-${other}-live.png")
        echo "switch ${i} to ${target}: ${lay_times[-1]} s in the test, edges ${own} from ${target}, ${theirs} from ${other}; ${lay_last}"
        python3 -c "import sys; a, b = map(float, sys.argv[1:]); sys.exit(not (a < 12 and b > a + 10))" "$own" "$theirs" ||
            fail "switch ${i}: the screen's edges do not show the layout ${target} (${own} from it, ${theirs} from ${other}; ${lay_shot})"
    fi
done
for _ in $(seq 10); do [ "$(look_stored server lena.look | jq -r .layout)" = taskbar ] && break; sleep 1; done
[ "$(look_stored server lena.look | jq -r .layout)" = taskbar ] || fail "the file did not keep the last choice taskbar ($(look_stored server lena.look))"
cpu_taskbar=$(lay_cpu device)
# The last choice is the dock, kept with the account.
lay_pick "$lay_shot" dock "switch to the dock before the sign-out"
lay_count=$((lay_count + 1))
lay_wait device "$lay_since" "$lay_count" "switch to the dock before the sign-out"
lay_check device dock "switch to the dock before the sign-out"
cpu_dock=$(lay_cpu device)
echo "GNOME Shell without input: ${cpu_taskbar} % of a CPU in the taskbar, ${cpu_dock} % in the dock (static blur)"
for _ in $(seq 10); do [ "$(look_stored server lena.look | jq -r .layout)" = dock ] && break; sleep 1; done
[ "$(look_stored server lena.look | jq -r .layout)" = dock ] || fail "the file did not keep the layout dock ($(look_stored server lena.look))"
want=$(look_stored server lena.look)

# The wallpaper chosen in the window, under the dock, dark and light: the
# screen shows each picture at once, and the right one. First the helper
# alone, as before Meine Dateien told the session (notify_account_db): its
# new database changes the setting but not, without the notify, the screen.
vm_ssh device "cat /usr/share/backgrounds/goldfish/wallpapers.json" > "$work/wallpapers.json"
wallpaper_ids="school $(jq -r '.[].id' "$work/wallpapers.json" | tr '\n' ' ')"
mkdir -p "$work/wallpapers"
for id in $wallpaper_ids; do
    [ "$id" = school ] && continue
    file=$(jq -r --arg i "$id" '.[] | select(.id == $i) | .file' "$work/wallpapers.json")
    vm_root device "base64 -w0 /usr/share/backgrounds/goldfish/$(basename "$file")" | base64 -d > "$work/wallpapers/${id}.jpg"
done
lay_wallpaper_source() { # VM ID: the picture GNOME shows for the school's wallpaper
    local uri
    uri=$(look_schule "$1" "gsettings get org.gnome.desktop.background picture-uri" | tr -d "'")
    vm_root "$1" "base64 -w0 '${uri#file://}'" | base64 -d > "$work/wallpapers/$2.jpg"
}
# The middles of the wallpapers in the window (rows of four below 'Hintergrund').
lay_thumbs() { # SCREENSHOT COUNT
    local xy
    xy=$(python3 "$here/netdrives-tool.py" text "$artifacts/$1" Hintergrund) || return 1
    python3 - "$artifacts/$1" "$xy" "$2" << 'EOF'
import sys
from PIL import Image
image = Image.open(sys.argv[1]).convert("RGB")
x, y = map(int, sys.argv[2].split())
total = int(sys.argv[3])
pixels = image.load()
background = pixels[x, y + 28]           # the card's top padding below the heading
left, right = max(0, x - 40), min(image.width, x + 525)

def differs(column, row):
    return sum(abs(a - b) for a, b in zip(pixels[column, row], background)) > 60

def segments(flags, low, high, offset):
    """Runs of True in FLAGS LOW..HIGH long, as (start, end)."""
    found, start = [], None
    for i, flag in enumerate(flags + [False]):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            if low <= i - start <= high:
                found.append((offset + start, offset + i))
            start = None
    return found

# Rows of pictures: bands of pixel rows that hold anything but the card,
# separated by the card's gaps; in each, the pictures: columns with
# anything but the card, separated by the gaps between the pictures.
top, bottom = y + 15, min(image.height, y + 400)
rows = segments([any(differs(c, r) for c in range(left, right)) for r in range(top, bottom)], 40, 200, top)
centres = []
for start, end in rows:
    columns = segments([any(differs(c, r) for r in range(start, end)) for c in range(left, right)], 80, 200, left)
    centres += [((a + b) // 2, (start + end) // 2) for a, b in columns]
    if len(centres) >= total:
        break
if len(centres) != total:
    sys.exit(f"found {len(centres)} of {total} wallpapers below the heading at {x} {y}")
for cx, cy in centres:
    print(cx, cy)
EOF
}
look_schule device "gsettings set org.gnome.desktop.interface color-scheme prefer-dark"
sleep 3
screenshot device look-8-probe-before.png
probe_id=$(awk '{print $NF}' <<< "$wallpaper_ids")
probe_request=$(jq -nc --arg w "$probe_id" '{wallpaper: $w}')
look_schule device "printf '%s\n' $(printf '%q' "$probe_request") | python3 -c 'import socket, sys; s = socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); s.sendall(sys.stdin.buffer.read()); print(s.makefile().readline())' /run/goldfish-account-db.sock" > "$work/probe-helper.txt" 2>&1 || true
jq -e '.result == "ok"' "$work/probe-helper.txt" > /dev/null 2>&1 || fail "the root helper goldfish-account-db did not take the wallpaper ${probe_id} ($(cat "$work/probe-helper.txt"))"
sleep 2
screenshot device look-8-probe-helper-only.png
count=$(wc -w <<< "$wallpaper_ids")
for style in dark light; do
    if [ "$style" = dark ]; then scheme=prefer-dark; else scheme=default; fi
    look_schule device "gsettings set org.gnome.desktop.interface color-scheme ${scheme}"
    look_shot device "look-8-wallpapers-${style}.png"
    thumbs=$(lay_thumbs "look-8-wallpapers-${style}.png" "$count") ||
        fail "the wallpapers were not found in the window (look-8-wallpapers-${style}.png)"
    n=0
    for id in $wallpaper_ids; do
        n=$((n + 1))
        # shellcheck disable=SC2046 # x and y
        look_click device $(sed -n "${n}p" <<< "$thumbs")
        screenshot device "look-8-dock-${style}-${id}.png"
        [ "$id" = school ] && [ ! -s "$work/wallpapers/school.jpg" ] && lay_wallpaper_source device school
    done
done
# Each screenshot against every picture, on the part of the screen that is
# the desktop (what changes between the wallpapers of one style; the top bar
# and the dock with their blur left out): the nearest must be the chosen one.
python3 - "$artifacts" "$work/wallpapers" "$wallpaper_ids" "$probe_id" > "$work/wallpaper-match.txt" << 'EOF' ||
import sys
from PIL import Image, ImageChops, ImageOps, ImageStat
folder, sources, ids, probe = sys.argv[1], sys.argv[2], sys.argv[3].split(), sys.argv[4]
size = (240, 135)
small = lambda image: image.convert("RGB").resize(size, Image.BOX)
expected = {i: small(ImageOps.fit(Image.open(f"{sources}/{i}.jpg").convert("RGB"), (1920, 1080), Image.LANCZOS))
            for i in ids}

def masked(a, b, mask):
    difference = ImageChops.difference(a, b).convert("L")
    return ImageStat.Stat(difference, mask).mean[0]

ok = True
masks = {}
for style in ("dark", "light"):
    shots = {i: small(Image.open(f"{folder}/look-8-dock-{style}-{i}.png")) for i in ids}
    # Desktop: pixels that differ between the shots of one style, below the top bar, above the dock.
    mask = Image.new("L", size, 0)
    grey = [s.convert("L").load() for s in shots.values()]
    for x in range(size[0]):
        for y in range(6, 120):
            values = [g[x, y] for g in grey]
            if max(values) - min(values) > 24:
                mask.putpixel((x, y), 255)
    share = mask.histogram()[255] / (size[0] * size[1])
    masks[style] = mask
    print(f"{style}: the desktop is {share:.0%} of the screen")
    if share < 0.08:
        print(f"FAIL {style}: the screen hardly changed between the wallpapers")
        ok = False
        continue
    for i in ids:
        diffs = {j: masked(shots[i], expected[j], mask) for j in ids}
        best = min(diffs, key=diffs.get)
        others = min(d for j, d in diffs.items() if j != i)
        print(f"{style} {i}: {diffs[i]:.1f} from its picture, nearest other {others:.1f}, nearest {best}")
        if best != i or diffs[i] > 30 or others - diffs[i] < 8:
            print(f"FAIL {style} {i}: the screen does not show the chosen wallpaper")
            ok = False
    for a in ids:
        for b in ids:
            if a < b and masked(shots[a], shots[b], mask) < 8:
                print(f"FAIL {style}: {a} and {b} look the same")
                ok = False
# The helper alone (dark): which picture the screen showed before and after.
for name in ("before", "helper-only"):
    if not masks["dark"].histogram()[255]:
        print(f"probe {name}: shows unknown (no desktop to compare)")
        continue
    shot = small(Image.open(f"{folder}/look-8-probe-{name}.png"))
    diffs = {j: masked(shot, expected[j], masks["dark"]) for j in ids}
    print(f"probe {name}: shows {min(diffs, key=diffs.get)} ({min(diffs.values()):.1f}); the helper set {probe}")
sys.exit(0 if ok else 1)
EOF
    { cat "$work/wallpaper-match.txt"; fail "the screen did not show the chosen wallpapers ($(grep -m1 FAIL "$work/wallpaper-match.txt"); look-8-dock-*.png)"; }
cat "$work/wallpaper-match.txt"
cp "$work/wallpaper-match.txt" "$artifacts/look-8-wallpaper-match.txt"
probe_shown=$(sed -n 's/^probe helper-only: shows \([^ ]*\).*/\1/p' "$work/wallpaper-match.txt")
python3 - "$artifacts" "$wallpaper_ids" << 'EOF'
import sys
from PIL import Image
folder, ids = sys.argv[1], sys.argv[2].split()
crop = (560, 990, 1360, 1080)
sheet = Image.new("RGB", (2 * 800, len(ids) * 90), "white")
for row, ident in enumerate(ids):
    for column, style in enumerate(("light", "dark")):
        shot = Image.open(f"{folder}/look-8-dock-{style}-{ident}.png").convert("RGB")
        sheet.paste(shot.crop(crop), (column * 800, row * 90))
sheet.save(f"{folder}/look-dock-wallpapers.png")
EOF
# Back to her values (dark, her wallpaper, chosen in the window) for the checks after the restore.
look_schule device "gsettings set org.gnome.desktop.interface color-scheme prefer-dark"
look_shot device look-8-wallpapers-back.png
thumbs=$(lay_thumbs look-8-wallpapers-back.png "$count") || fail "the wallpapers were not found in the window (look-8-wallpapers-back.png)"
n=$(( $(tr ' ' '\n' <<< "$wallpaper_ids" | grep -n -x "$(jq -r .wallpaper <<< "$want")" | cut -d: -f1) ))
# shellcheck disable=SC2046 # x and y
look_click device $(sed -n "${n}p" <<< "$thumbs")
sleep 3
for _ in $(seq 10); do [ "$(look_stored server lena.look | jq -S -c .)" = "$(jq -S -c . <<< "$want")" ] && break; sleep 1; done
[ "$(look_stored server lena.look | jq -S -c .)" = "$(jq -S -c . <<< "$want")" ] ||
    fail "after choosing her wallpaper again the file does not hold her values ($(look_stored server lena.look), not ${want})"

# Abmelden: the device's taskbar comes back; signing in brings her dock.
look_sign_out device
lay_count=$((lay_count + 1))
lay_wait device "$lay_since" "$lay_count" "sign-out"
lay_check device taskbar "sign-out"
vm_root device "test ! -e /run/goldfish/dconf/goldfish-account.d/60-layout" || fail "the layout of the account is left after Abmelden"
look_shot device look-8-signed-out.png
lay_clock look-8-signed-out.png taskbar || fail "after Abmelden the taskbar is not at the bottom (look-8-signed-out.png)"
look_sign_in device lena.look "${look_pw[lena]}" lena-layout-again
lay_count=$((lay_count + 1))
lay_wait device "$lay_since" "$lay_count" "sign-in with the dock"
lay_check device dock "sign-in with the dock"
look_shot device look-8-signed-in-dock.png
lay_clock look-8-signed-in-dock.png dock || fail "after the sign-in the top bar of the dock layout is missing (look-8-signed-in-dock.png)"
look_sign_out device
lay_count=$((lay_count + 1))
lay_wait device "$lay_since" "$lay_count" "second sign-out"
lay_check device taskbar "second sign-out"
for n in 1 2; do vm_root device "systemctl --user --machine=schule@.host stop look-files-$n" > /dev/null 2>&1 || true; done

# No crash, no extension in ERROR, no error of the layouts' extensions.
vm_root device "journalctl --no-pager -o short-monotonic --since=@${lay_since} _COMM=gnome-shell + SYSLOG_IDENTIFIER=gnome-shell + SYSLOG_IDENTIFIER=systemd-coredump" \
    > "$artifacts/look-8-shell.log" 2>&1 || true
if crash=$(shell_crash "$artifacts/look-8-shell.log" "$(vm_ssh device id -u schule)" "$artifacts/look-8-shell-crash.log"); then
    fail "${crash} (look-8-shell-crash.log)"
fi
grep -a -A 25 "JS ERROR" "$artifacts/look-8-shell.log" > "$artifacts/look-8-js-errors.log" || true
if grep -a -q -E "extensions/(dash-to-panel|arcmenu|dash-to-dock|tiling-assistant|goldfish-desktop-start)@" "$artifacts/look-8-js-errors.log"; then
    fail "a layout extension threw an error during the switches (look-8-js-errors.log)"
fi
all=$(look_schule device "for u in \$(gnome-extensions list --enabled); do printf '%s=%s ' \$u \"\$(LC_ALL=C.UTF-8 gnome-extensions info \$u | sed -n 's/^ *State: //p')\"; done")
[[ "$all" != *"=ERROR"* ]] || fail "an extension is in ERROR after the switches (${all})"
sorted=$(printf '%s\n' "${lay_times[@]}" | sort -n)
own_sorted=$(printf '%s\n' "${lay_own[@]}" | sort -n)
pass "Anordnung in Darstellung (look-window-layout.png); ${switches} switches in one session with two Files windows and Darstellung open, each with the layout's extensions on and the others off, none in ERROR, buttons, scrolling and tiling popup right, the panel where the layout puts it (look-layout-dock-live.png, look-layout-taskbar-live.png); a switch took $(head -n1 <<< "$own_sorted")-$(tail -n1 <<< "$own_sorted") s in Meine Dateien ($(head -n1 <<< "$sorted")-$(tail -n1 <<< "$sorted") s from the click to the test seeing it); the choice is kept with the account; Abmelden brings the device's taskbar, the next sign-in her dock; no GNOME Shell crash, no JS error of a layout extension ($(grep -c 'JS ERROR' "$artifacts/look-8-js-errors.log" || true) other JS errors, look-8-js-errors.log); every wallpaper chosen in the window shown at once and the right picture, dark and light (look-8-wallpaper-match.txt, look-dock-wallpapers.png); the root helper's database alone, without Meine Dateien's notify: ${probe_id} set, ${probe_shown:-?} on the screen (look-8-probe-helper-only.png); GNOME Shell without input ${cpu_taskbar} % of a CPU in the taskbar, ${cpu_dock} % in the dock"

# Pictures for the website (no check): the window Darstellung with the
# image's wallpaper as the school's, not the test's orange one (stage S2):
# the window reads that picture when it opens, so the image's goes behind
# the desktop first. (1) the window alone, light, taskbar, the school's
# wallpaper chosen; (2) her own values with two Files windows behind it.
if site_pictures_wanted; then
    log "Look: pictures of the window Darstellung for the website"
    site_look_saved=$(look_stored server lena.look)
    site_look_window() { # FILE TAG [files]: signed in with the file's values, the window opened
        look_sign_in device lena.look "${look_pw[lena]}" "$2"
        if [ "${3:-}" = files ]; then
            for n in 1 2; do
                vm_root device "systemd-run --quiet --user --machine=schule@.host --unit=look-site-files-$n nautilus --new-window /var/home/schule" || true
                sleep 3
            done
        fi
        look_schule device "gdbus call ${look_bus} --method ${look_iface}.ShowAppearance" > /dev/null
        sleep 6
        look_press device shift
        sleep 2
        mkdir -p "$artifacts/site-shots"
        screenshot device "site-shots/$1.png"
        python3 "$here/netdrives-tool.py" text "$artifacts/site-shots/$1.png" Akzentfarbe > /dev/null ||
            echo "note: the window Darstellung is not on site-shots/$1.png"
    }
    site_wallpaper device image
    look_put lena.look <<< '{"style": "light", "accent": "blue", "wallpaper": "school", "layout": "taskbar"}'
    site_look_window darstellung-fenster site-window
    look_sign_out device
    jq -c '. + {layout: "taskbar"}' <<< "$site_look_saved" | look_put lena.look
    site_look_window darstellung-dateien site-files files
    for n in 1 2; do vm_root device "systemctl --user --machine=schule@.host stop look-site-files-$n" > /dev/null 2>&1 || true; done
    look_sign_out device
    site_wallpaper device device
    look_put lena.look <<< "$site_look_saved"
fi

# Before stage S7: the file as the backup will find it.
look_backed_up=$(look_stored server lena.look)
look_after_restore() {
    log "Look check 9: .goldfish.json is backed up and restored with the files"
    local restored
    restored=$(fresh_root "jq -c . $(look_file lena.look) 2> /dev/null || echo '{}'")
    [ "$(jq -S -c . <<< "$restored")" = "$(jq -S -c . <<< "$look_backed_up")" ] ||
        fail "r14-01 does not have lena.look's .goldfish.json after the restore (${restored})"
    [ "$(fresh_root "stat -c '%u' $(look_file lena.look)")" = "$(fresh_root "stat -c '%u' /var/srv/goldfish/eigene/lena.look")" ] ||
        fail "the restored .goldfish.json is not owned by lena.look's account"
    pass "backup and restore keep the appearance as a file: r14-01 has lena.look's .goldfish.json $(jq -c . <<< "$restored") in her own folder"
}
