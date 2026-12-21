# shellcheck shell=bash
# shellcheck disable=SC2154 # ip, work, artifacts, admin_password: set by server-test.sh
# shellcheck disable=SC2015 # "A && B || fail": fail ends the test
# VM test of "Darstellung" (docs/SPEC.md, "Appearance of a signed-in
# person"): style, accent colour, wallpaper and pointer speeds of a person
# signed in to the school server. Sourced by server-test.sh after the checks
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
#      ändern"); it opens the window with Stil, Akzentfarbe, Hintergrund and
#      Zeiger; GNOME Settings offers no wallpaper of GNOME or Fedora
#   2. the four values changed (in the window: wallpaper, accent colour,
#      style; in GNOME Settings' way, gsettings: the pointer speeds) apply at
#      once and are stored with the account on the server; the window has
#      its own icon in the taskbar (GNOME Settings', not Meine Dateien's),
#      also in Alt+Tab and the overview (screenshots)
#   3. "Abmelden": the school's defaults again (the wallpaper database empty)
#   4. the same person signed in on the second device gets the values there
#   5. another account neither reads nor changes them; the server refuses
#      unknown keys and values; nothing of it is in the session of schule
#   6. a restart of the device clears everything
#   7. desktop.json "appearance" from the school server is the device's
#      default from the next start; a person's own wins while signed in,
#      Abmelden brings the default back; Device setup's page Desktop has the
#      pickers of Darstellung, the page Lesezeichen the bookmarks, and
#      "Übernehmen" sits in the header bar (screenshots)
#   after stage S7: the values are still with the account on the server
#   that took the backup over (r14-01)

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
# The values on the server, with the account (the store itself).
look_stored() { # VM USERNAME
    vm_root "$1" "jq -c --arg u '$2' '.accounts[] | select(.username == \$u) | .appearance // {}' /var/lib/goldfish-server/accounts.json"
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
look_sign_in() { # VM USERNAME PASSWORD TAG: through the window of Meine Dateien
    local vm=$1 since journal
    look_schule "$vm" "gdbus call ${look_bus} --method ${look_iface}.ShowSignIn" > /dev/null 2>&1 || {
        vm_root "$vm" "systemctl --user --machine=schule@.host restart goldfish-netdrives.service"
        sleep 5
        look_schule "$vm" "gdbus call ${look_bus} --method ${look_iface}.ShowSignIn" > /dev/null 2>&1 || true
    }
    sleep 6
    look_click_text "$vm" Benutzername "look-$4-window.png" 0 0 1920 1040 ||
        echo "the label 'Benutzername' was not read on look-$4-window.png; typing into the field with the focus"
    since=$(vm_ssh "$vm" date +%s)
    look_type "$vm" "$2"
    look_press "$vm" ret
    look_type "$vm" "$3"
    look_press "$vm" ret
    for _ in $(seq 40); do
        journal=$(vm_root "$vm" "journalctl --no-pager -o cat --since=@${since} _SYSTEMD_USER_UNIT=goldfish-netdrives.service" || true)
        grep -q "signed in to Schulserver" <<< "$journal" && break
        sleep 2
    done
    echo "$journal" > "$artifacts/look-$4-journal.txt"
    grep -q "signed in to Schulserver" <<< "$journal" || {
        look_shot "$vm" "look-$4-failed.png"
        fail "$2 could not sign in on ${vm} (look-$4-journal.txt, look-$4-failed.png)"
    }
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
    sed -n 2p <<< "$answers" | jq -e '.appearance == {}' > /dev/null || fail "a new account has an appearance ($(sed -n 2p <<< "$answers" | jq -c .appearance))"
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
for word in Dunkel Akzentfarbe Hintergrund Zeiger Mausgeschwindigkeit; do
    python3 "$here/netdrives-tool.py" text "$artifacts/look-window.png" "$word" > /dev/null ||
        fail "the window Darstellung has no '${word}' (look-window.png)"
done
site_shot device meine-dateien-darstellung
lists=$(vm_ssh device "ls /usr/share/gnome-background-properties/ 2> /dev/null | grep -c '\.xml$' || true")
[ "$lists" = 0 ] || fail "the image still lists ${lists} wallpapers of GNOME or Fedora for Settings"
[ "$(vm_ssh device "jq length /usr/share/backgrounds/goldfish/wallpapers.json")" = "$(find "$here/../../config/wallpapers" -name '*.jpg' | wc -l)" ] ||
    fail "the image does not hold the selection of config/wallpapers/"
pass "Darstellung in the menu next to the clock between 'Dateien öffnen' and 'Passwort ändern' (meine-dateien-menu-darstellung.png); the window has Stil, Akzentfarbe, Hintergrund, Zeiger (look-window.png); no wallpaper list of GNOME or Fedora in the image, the selection of config/wallpapers/ is"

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
    fail "the server did not store ${want} with lena.look (look-2-stored.json)"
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
pass "wallpaper ${first_id}, accent colour teal and the dark style chosen in the window, the pointer speeds set in GNOME Settings' way: all apply at once in the session (look-2-device.json, look-window-dark.png) and are stored with the account on the server (look-2-stored.json); schule still cannot set a wallpaper itself; GNOME Settings' Appearance (look-settings-appearance.png); the window has GNOME Settings' icon in the taskbar (look-2-icon.txt), Alt+Tab (look-alt-tab.png) and the overview (look-overview.png)"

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

# --- 5. Only the own account; refused values ---------------------------------------------------

log "Look check 5: no other account, no unknown values"
lena_id=$(look_admin server '{"command": "accounts"}' | jq -r '.accounts[] | select(.username == "lena.look") | .id')
lena_before=$(look_stored server lena.look)
look_helper device "$(jq -nc --arg p "${look_pw[tom]}" '{command: "signin", username: "tom.look", password: $p}')" |
    jq -e '.result == "ok" and .appearance == {}' > /dev/null || fail "tom.look could not sign in, or got an appearance"
answer=$(look_api /v1/account/appearance "$(jq -nc --arg id "$lena_id" '{account: $id, username: "lena.look", appearance: {accent: "red"}}')")
echo "$answer" > "$artifacts/look-5-other.json"
jq -e '.status == 200 and .answer.appearance == {accent: "red"}' <<< "$answer" > /dev/null || fail "tom.look's request did not change tom.look's own appearance (look-5-other.json)"
[ "$(look_stored server lena.look)" = "$lena_before" ] || fail "tom.look's request changed lena.look's appearance (look-5-other.json)"
[ "$(look_stored server tom.look)" = '{"accent":"red"}' ] || fail "tom.look's appearance was not stored"
: > "$artifacts/look-5-refused.txt"
for bad in '{"font": "big"}' '{"wallpaper": "../../etc/passwd"}' '{"wallpaper": "own.jpg"}' '{"mouse_speed": 3}' \
    '{"style": "blue"}' '{"accent": "black"}' '{"touchpad_speed": "0.2"}'; do
    answer=$(look_api /v1/account/appearance "{\"appearance\": ${bad}}")
    echo "${bad}: ${answer}" >> "$artifacts/look-5-refused.txt"
    [ "$(jq -r .status <<< "$answer")" = 400 ] || fail "the server did not refuse ${bad} (look-5-refused.txt)"
done
look_helper device '{"command": "appearance", "appearance": {"font": "big"}}' | jq -e '.result == "refused"' > /dev/null ||
    fail "the sign-in helper did not report the refusal"
[ "$(look_stored server tom.look)" = '{"accent":"red"}' ] || fail "a refused request changed the stored appearance"
answer=$(look_api /v1/account/appearance '{"session": "", "appearance": {"accent": "red"}}')
[ "$(jq -r .status <<< "$answer")" = 401 ] || fail "the server answered a request without a session ($answer)"
answer=$(look_api /v1/account/appearance '{"session": "ausgedacht", "appearance": {"accent": "red"}}')
[ "$(jq -r .status <<< "$answer")" = 401 ] || fail "the server answered a request with a made-up session ($answer)"
look_helper device '{"command": "signout"}' > /dev/null
vm_root device "runuser -u schule -- cat /run/goldfish/server-session.json" > /dev/null 2>&1 && fail "schule can read the person's session"
pass "a session changes only its own account: tom.look's request naming lena.look changed tom.look's, lena.look's stayed $(jq -c . <<< "$lena_before") (look-5-other.json); the server refuses unknown keys and values (400, look-5-refused.txt) and requests without or with a made-up session (401); schule cannot read the session"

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
look_ocr look-setup-desktop.png
for word in Anordnung Taskleiste Dock Akzentfarbe Hintergrund bernehmen; do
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

look_after_restore() {
    log "Look check 7: the appearance is kept by backup and restore"
    [ "$(look_stored fresh lena.look | jq -S -c .)" = "$(jq -S -c . <<< "$want")" ] ||
        fail "r14-01 does not hold lena.look's appearance after the restore ($(look_stored fresh lena.look))"
    pass "backup and restore keep the appearance: r14-01 holds lena.look's $(jq -c . <<< "$want")"
}
