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
#      once and are stored with the account on the server
#   3. "Abmelden": the school's defaults again (the wallpaper database empty)
#   4. the same person signed in on the second device gets the values there
#   5. another account neither reads nor changes them; the server refuses
#      unknown keys and values; nothing of it is in the session of schule
#   6. a restart of the device clears everything
#   8. Anordnung: the layout of the account (Taskleiste, Dock) in the window,
#      switched 22 times in one session with open windows, at the sign-in
#      and back to the device's at the sign-out; after each switch exactly
#      the layout's extensions on, none in ERROR, its settings, the panel
#      where it belongs; no GNOME Shell crash, no JS error of a layout
#      extension; every wallpaper chosen in the window is on the screen at
#      once (each screenshot nearest to its own picture), light and dark,
#      with the dock over it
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
vm_root device "systemctl --user --machine=schule@.host stop look-settings" > /dev/null 2>&1 || true
pass "wallpaper ${first_id}, accent colour teal and the dark style chosen in the window, the pointer speeds set in GNOME Settings' way: all apply at once in the session (look-2-device.json, look-window-dark.png) and are stored with the account on the server (look-2-stored.json); schule still cannot set a wallpaper itself; GNOME Settings' Appearance (look-settings-appearance.png)"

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
xy=$(python3 "$here/netdrives-tool.py" text "$artifacts/look-8-window-top.png" Akzentfarbe) ||
    fail "the window Darstellung did not open (look-8-window-top.png)"
# shellcheck disable=SC2086 # x and y
sudo python3 "$here/netdrives-tool.py" scroll "$work/qmp-device.sock" $xy 15
sleep 2
look_shot device look-window-layout.png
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
[ "$(look_stored server lena.look | jq -r .layout)" = taskbar ] || fail "the server did not keep the last choice taskbar ($(look_stored server lena.look))"
cpu_taskbar=$(lay_cpu device)
# The last choice is the dock, kept with the account.
lay_pick "$lay_shot" dock "switch to the dock before the sign-out"
lay_count=$((lay_count + 1))
lay_wait device "$lay_since" "$lay_count" "switch to the dock before the sign-out"
lay_check device dock "switch to the dock before the sign-out"
cpu_dock=$(lay_cpu device)
echo "GNOME Shell without input: ${cpu_taskbar} % of a CPU in the taskbar, ${cpu_dock} % in the dock (static blur)"
for _ in $(seq 10); do [ "$(look_stored server lena.look | jq -r .layout)" = dock ] && break; sleep 1; done
[ "$(look_stored server lena.look | jq -r .layout)" = dock ] || fail "the server did not keep the layout dock ($(look_stored server lena.look))"
want=$(jq -c '. + {layout: "dock"}' <<< "$want")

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
look_helper device "$(jq -nc --arg w "$probe_id" --argjson v "$(look_stored server lena.look)" '{command: "appearance", appearance: ($v + {wallpaper: $w})}')" > /dev/null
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
look_helper device "$(jq -nc --argjson v "$want" '{command: "appearance", appearance: $v}')" > /dev/null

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
pass "Anordnung in Darstellung (look-window-layout.png); ${switches} switches in one session with two Files windows and Darstellung open, each with the layout's extensions on and the others off, none in ERROR, buttons, scrolling and tiling popup right, the panel where the layout puts it (look-layout-dock-live.png, look-layout-taskbar-live.png); a switch took $(head -n1 <<< "$own_sorted")-$(tail -n1 <<< "$own_sorted") s in Meine Dateien ($(head -n1 <<< "$sorted")-$(tail -n1 <<< "$sorted") s from the click to the test seeing it); the choice is kept with the account; Abmelden brings the device's taskbar, the next sign-in her dock; no GNOME Shell crash, no JS error of a layout extension ($(grep -c 'JS ERROR' "$artifacts/look-8-js-errors.log" || true) other JS errors, look-8-js-errors.log); every wallpaper chosen in the window shown at once and the right picture, dark and light (look-8-wallpaper-match.txt, look-dock-wallpapers.png); the sign-in helper's database alone, without Meine Dateien's notify: ${probe_id} set, ${probe_shown:-?} on the screen (look-8-probe-helper-only.png); GNOME Shell without input ${cpu_taskbar} % of a CPU in the taskbar, ${cpu_dock} % in the dock"

# After stage S7: the values moved with the backup to r14-01.
look_after_restore() {
    log "Look check 7: the appearance is kept by backup and restore"
    [ "$(look_stored fresh lena.look | jq -S -c .)" = "$(jq -S -c . <<< "$want")" ] ||
        fail "r14-01 does not hold lena.look's appearance after the restore ($(look_stored fresh lena.look))"
    pass "backup and restore keep the appearance: r14-01 holds lena.look's $(jq -c . <<< "$want")"
}
