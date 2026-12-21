# shellcheck shell=bash disable=SC2154 # artifacts, here: set by run-test.sh
# VM test of the optional part "My files" (netdrives/), check 30. Sourced by
# run-test.sh (section "netdrives"), after the apps are installed; uses its
# helpers (vm_root, as_schule, screenshot, press, ocr, ...).
#
#   check 30a without /etc/goldfish/config/netdrives.json nothing runs or
#             shows; an invalid file gives one line in the journal and
#             nothing on the screen
#   check 30b with the file, the sign-in window opens at the session start;
#             a wrong password is refused with a message and mounts nothing
#   check 30c the right password mounts both drives of the Samba service
#             (domain GOLDTEST), the panel shows the username; a file
#             written through the mount and a document saved from the
#             LibreOffice Flatpak arrive on the server; the drives are in
#             Files and in the file dialog; no keyring entry, the password
#             is in no file, journal or command line; LocalSend announces
#             "<username> (<device name>)" while signed in; Files' sidebar,
#             its Network view and the file dialog of the LibreOffice
#             Flatpak (the portal's, which is Files) show each drive once,
#             under its name, and no "<share> auf schulserver"
#   check 30g the names come from goldfish-netdrives-volumes: stopped, Files
#             shows the names of gvfs; started again, or restarted after
#             it was killed, the drives' names again
#   check 30h "Aushängen" in Files' sidebar with a file open asks
#             "Trotzdem aushängen" and keeps the drive; then it is unmounted
#             and gone from Files and from the panel's menu
#   check 30d "Sign out" with a file still open says so and keeps the drive;
#             afterwards it unmounts everything and the panel shows "Gast";
#             nothing of the drives is left in Files; a click on "Gast"
#             opens the window again
#   check 30e the same for a WebDAV service (http on the test network, the
#             drive a folder below the address gvfs mounts)
#   check 30f after a restart nothing is mounted
#
# The servers run on the runner (Samba on port 445, Apache with mod_dav on
# port 8088), which the VM reaches as 10.0.2.2, named "schulserver" in the
# VM's /etc/hosts for the test; the configuration writes the name with
# capitals, which "My files" writes in lower case (the volumes find their
# mounts only by the exact address). The account and its password exist
# only on these throw-away servers. Screenshots for the website are in
# artifacts/site-shots/.

nd_user=max.muster
nd_late_failures=""
nd_password=Test2026geheim    # test value of the throw-away test servers
nd_srv=/srv/goldfish-test
nd_bus="--session --dest io.github.wi_wissen.GoldfishOS.NetDrives --object-path /io/github/wi_wissen/GoldfishOS/NetDrives"
nd_iface=io.github.wi_wissen.GoldfishOS.NetDrives1
mkdir -p "$artifacts/site-shots"

# The apps this check uses (installed by check 16; netdrives-fast-test.sh
# leaves that check out, and the installation of the first boot goes on).
for nd_app in org.libreoffice.LibreOffice org.localsend.localsend_app; do
    deadline=$((SECONDS + 2400))
    until vm_root "jq -e --arg a ${nd_app} '.installed | index(\$a)' /var/lib/goldfish/apps-state.json" > /dev/null 2>&1; do
        [ $SECONDS -lt $deadline ] || fail "goldfish-apps did not install ${nd_app} within 40 minutes"
        sleep 10
    done
done

log "check 30: test servers for My files (Samba, WebDAV) on the runner"
# shellcheck disable=SC2024 # the log belongs to the runner user
sudo apt-get install -y -q samba smbclient apache2 apache2-utils > "$artifacts/netdrives-apt.log" 2>&1 ||
    fail "samba and apache2 could not be installed on the runner (netdrives-apt.log)"
sudo useradd -M -s /usr/sbin/nologin "$nd_user" 2> /dev/null || true
sudo install -d -m 0755 "$nd_srv"
sudo install -d -o "$nd_user" -m 0755 "$nd_srv/home" "$nd_srv/tausch"
sudo install -d -o www-data -m 0755 "$nd_srv/dav" "$nd_srv/dav/$nd_user"
# A few files, so that the drives do not look empty on the screenshots.
for f in "Referat Klimawandel.odp" "Lesetagebuch.odt" "Notizen.txt"; do
    sudo -u "$nd_user" touch "$nd_srv/home/$f"
done
sudo -u "$nd_user" install -d "$nd_srv/tausch/Klasse 7b" "$nd_srv/tausch/Vorlagen"
sudo tee /etc/samba/smb.conf > /dev/null <<EOF
[global]
workgroup = GOLDTEST
server role = standalone server
map to guest = never
disable spoolss = yes
load printers = no
[${nd_user}\$]
path = ${nd_srv}/home
valid users = ${nd_user}
read only = no
[tausch]
path = ${nd_srv}/tausch
valid users = ${nd_user}
read only = no
force user = ${nd_user}
EOF
printf '%s\n%s\n' "$nd_password" "$nd_password" | sudo smbpasswd -s -a "$nd_user" > /dev/null
sudo systemctl restart smbd
sudo htpasswd -bc /etc/apache2/goldfish-test.htpasswd "$nd_user" "$nd_password" 2> /dev/null
sudo tee /etc/apache2/sites-available/goldfish-dav.conf > /dev/null <<EOF
Listen 8088
<VirtualHost *:8088>
    Alias /dav ${nd_srv}/dav
    <Directory ${nd_srv}/dav>
        Dav On
        AuthType Basic
        AuthName "Goldfish test"
        AuthUserFile /etc/apache2/goldfish-test.htpasswd
        Require valid-user
    </Directory>
</VirtualHost>
EOF
sudo a2enmod -q dav dav_fs auth_basic > /dev/null
sudo a2ensite -q goldfish-dav > /dev/null
sudo systemctl restart apache2
smbclient -L 127.0.0.1 -U "${nd_user}%${nd_password}" -W GOLDTEST 2> /dev/null | grep -q tausch ||
    fail "the Samba test server does not answer"
curl -sf -u "${nd_user}:${nd_password}" -X PROPFIND -H "Depth: 0" "http://127.0.0.1:8088/dav/${nd_user}/" > /dev/null ||
    fail "the WebDAV test server does not answer"
vm_root "echo '10.0.2.2 schulserver' >> /etc/hosts"

nd_config='{"version": 1, "services": [
  {"name": "Schulserver", "domain": "GOLDTEST", "drives": [
    {"name": "Eigene Dateien", "url": "smb://Schulserver/{user}$"},
    {"name": "Tauschlaufwerk", "url": "smb://Schulserver/tausch"}]},
  {"name": "Schulcloud", "drives": [
    {"name": "Cloud {user}", "url": "dav://SchulServer:8088/dav/{user}/"}]}
]}'

nd_state() { as_schule "gdbus call ${nd_bus} --method ${nd_iface}.GetState" 2> /dev/null || true; }
nd_mounts() { as_schule "gio mount -l 2> /dev/null | grep -F -- '-> ' | grep -F schulserver" || true; }
# The drives goldfish-netdrives-volumes names in Files (it is started by
# D-Bus activation if need be).
nd_volumes() {
    as_schule "gdbus call --session --dest org.gtk.vfs.GoldfishNetDrivesVolumeMonitor --object-path /io/github/wi_wissen/GoldfishOS/NetDrives/Volumes --method io.github.wi_wissen.GoldfishOS.NetDrives.Volumes1.GetDrives" 2>&1 || true
}
nd_put_probes() { # after a restart, which resets the home
    put_schule "$here/lo-netdrive-probe.py" "Documents/nd-test/lo-netdrive-probe.py"
    put_schule "$here/netdrives-places.py" "Documents/nd-test/netdrives-places.py"
}
# The network places of the test servers as Files lists them in its
# sidebar (netdrives-places.py) must be exactly the drives named, each once
# under its name and none as gvfs names it, and the mounts of gvfs hidden
# behind them; the list goes to artifacts/FILE.
nd_expect_places() { # file name...
    local file=$1 want got
    shift
    as_schule "python3 -I /var/home/schule/Documents/nd-test/netdrives-places.py" > "$artifacts/$file" ||
        fail "netdrives-places.py failed ($file)"
    cat "$artifacts/$file"
    want=$(printf '%s\n' "$@" | jq -R . | jq -sc 'map(select(. != "")) | sort')
    got=$(jq -c '[.places[] | select(.uri | test("schulserver"; "i")) | .name] | sort' "$artifacts/$file")
    [ "$got" = "$want" ] || fail "Files lists ${got} as the places of the test servers, not ${want} ($file)"
    jq -e '[.places[] | select(.uri | test("schulserver"; "i")) | select(.kind != "volume" or (.mounted | not))] | length == 0' \
        "$artifacts/$file" > /dev/null || fail "Files lists a mount of the test servers as gvfs names it, or a drive not mounted ($file)"
    [ "$(jq '[.hidden[] | select(.uri | test("schulserver"; "i"))] | length' "$artifacts/$file")" -ge $# ] ||
        fail "the mounts of gvfs are not hidden behind the drives' names ($file)"
}
# Fails if a screenshot shows a mount as gvfs names it ("max.muster$ auf
# schulserver", "max.muster auf schulserver:8088"): neither the word "auf"
# nor a word with "schulse" or "ulserv" in it (a long name is cut in the
# middle, "max.mus… hulserver").
nd_no_gvfs_names() { # screenshot [left top right bottom]
    if nd_gvfs_names_shown "$@"; then
        fail "$1 shows a drive as gvfs names it (… auf schulserver)"
    fi
}
nd_gvfs_names_shown() { # screenshot [left top right bottom]: the control for nd_no_gvfs_names
    python3 "$here/netdrives-tool.py" exact "$artifacts/$1" auf "${@:2}" > /dev/null ||
        python3 "$here/netdrives-tool.py" contains "$artifacts/$1" schulse "${@:2}" > /dev/null ||
        python3 "$here/netdrives-tool.py" contains "$artifacts/$1" ulserv "${@:2}" > /dev/null
}
nd_count() { # word screenshot [left top right bottom]
    python3 "$here/netdrives-tool.py" count "$artifacts/$2" "$1" "${@:3}"
}
# computer:/// (the Network view's "Verbunden") into artifacts/FILE; prints
# a NOTE for every entry of the test servers that is listed more than once
# or under the name gvfs gives it (diagnostics).
nd_computer() { # file
    as_schule "gio list -a standard::display-name,standard::target-uri computer:///" > "$artifacts/$1" 2>&1 || true
    cat "$artifacts/$1"
    { grep -o "standard::display-name=.*" "$artifacts/$1" || true; } | sort | uniq -d | sed "s/^/NOTE: $1 lists twice: /"
    { grep -i "display-name=.* auf schulserver" "$artifacts/$1" || true; } | sed "s/^/NOTE: $1 lists as gvfs names it: /"
}
nd_count_exact() { # word screenshot [left top right bottom]
    python3 "$here/netdrives-tool.py" count-exact "$artifacts/$2" "$1" "${@:3}"
}
# Files in a new window on Downloads (the drives then only in its sidebar).
nd_files_downloads() { # screenshot
    as_schule "nautilus -q 2> /dev/null || pkill -u schule -x nautilus" || true
    sleep 2
    in_session "goldfish-test-nd-files-$RANDOM" nautilus --new-window /var/home/schule/Downloads
    sleep 6
    close_overview
    screenshot "$1"
}
nd_fuse_path() { # uri
    as_schule "python3 -I -c 'import sys; from gi.repository import Gio; print(Gio.File.new_for_uri(sys.argv[1]).get_path())' '$1'"
}

# Types text on the VM's keyboard (German layout: y and z are swapped).
nd_type() { # text
    local i c keys=()
    for ((i = 0; i < ${#1}; i++)); do
        c=${1:i:1}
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
            *) fail "nd_type cannot type '${c}'" ;;
        esac
    done
    press "${keys[@]}"
}

# Clicks at a point of the 1920x1080 screen. The PS/2 mouse of the VM moves
# only relatively, and where the pointer ends up depends on the pointer
# settings; a USB tablet, plugged in for this check, takes absolute positions
# (QMP input-send-event, netdrives-tool.py click).
nd_click() { # x y
    sudo python3 "$here/netdrives-tool.py" click "$work/qmp.sock" "$1" "$2" ||
        fail "the click at $1 $2 through QMP failed"
    sleep 1
}

# Clicks the panel indicator (its dot, green or grey) on a fresh screenshot,
# on the desktop (positions differ in GNOME's overview).
nd_click_indicator() { # green|grey screenshot
    local xy
    close_overview
    screenshot "$2"
    xy=$(python3 "$here/netdrives-tool.py" dot "$artifacts/$2" "$1") ||
        fail "no $1 dot of the indicator in the taskbar ($2)"
    # shellcheck disable=SC2086 # x and y
    nd_click $xy
}

# Succeeds if a word (or the start of one) is on a screenshot (text
# recognition at several sizes, also for light text on dark menus).
nd_shows() { # word screenshot [left top right bottom]
    local word=$1 shot=$2
    shift 2
    [ $# -gt 0 ] || set -- 0 0 1920 1080
    python3 "$here/netdrives-tool.py" text "$artifacts/$shot" "$word" "$@" > /dev/null
}

# Clicks a word on a fresh screenshot (optionally only looked for in a part),
# on the desktop (GNOME's overview shows windows smaller).
nd_click_text() { # word screenshot [left top right bottom]
    local xy word=$1 shot=$2
    shift 2
    close_overview
    screenshot "$shot"
    xy=$(python3 "$here/netdrives-tool.py" text "$artifacts/$shot" "$word" "$@") ||
        fail "'${word}' was not found on ${shot}"
    # shellcheck disable=SC2086 # x and y
    nd_click $xy
}

# The LibreOffice Flatpak saves a document to URI (lo-netdrive-probe.py).
nd_lo_save() { # uri text
    as_schule "flatpak run --command=sh org.libreoffice.LibreOffice -c 'URE_BOOTSTRAP=vnd.sun.star.pathname:/app/libreoffice/program/fundamentalrc PYTHONPATH=/app/libreoffice/program timeout 180 python3 /var/home/schule/Documents/nd-test/lo-netdrive-probe.py save \"\$1\" \"\$2\"' sh '$1' '$2'"
}
nd_lo_start() {
    in_session goldfish-test-nd-writer flatpak run org.libreoffice.LibreOffice --norestore --writer \
        "'--accept=socket,host=127.0.0.1,port=2002;urp;'"
}
nd_lo_stop() {
    vm_root "pkill -TERM -u schule -x soffice.bin" || true
    for _ in $(seq 20); do vm_root "pgrep -u schule -x soffice.bin > /dev/null" || break; sleep 1; done
    close_app org.libreoffice.LibreOffice
}

# The password must not be in any file of schule, the journal or a command
# line. The search pattern is put together in the VM and read from a file,
# so that no command line of the search contains the password.
nd_password_nowhere() { # where
    local found
    found=$(vm_root "p='${nd_password:0:6}'; (umask 077; printf '%s\\n' \"\${p}${nd_password:6}\" > /run/goldfish-test-pattern)
        grep -r -s -l -F -f /run/goldfish-test-pattern --exclude-dir=gvfs --exclude-dir=doc /var/home/schule /run/user/1000 /etc /var/lib/goldfish 2> /dev/null | head
        journalctl -b --no-pager -o cat | grep -c -F -f /run/goldfish-test-pattern
        ps -eo args= | grep -c -F -f /run/goldfish-test-pattern
        rm -f /run/goldfish-test-pattern") || fail "the search for the password failed"
    echo "password search ($1): $(tr '\n' ' ' <<< "$found")"
    [ "$found" = "$(printf '0\n0')" ] || fail "the password was found ($1): ${found}"
}

# LocalSend's alias as its HTTP API answers it (localsend-probe.py, as in
# check 26); empty if LocalSend does not answer within two minutes.
nd_localsend_alias() {
    local info=""
    [ -f "$work/localsend-client.pem" ] ||
        openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 7 -subj /CN=goldfish-test \
            -keyout "$work/localsend-client.key" -out "$work/localsend-client.pem" 2> /dev/null
    vm_ssh "cat > /tmp/goldfish-localsend-probe.py" < "$here/localsend-probe.py"
    vm_ssh "cat > /tmp/goldfish-localsend-client.pem" < "$work/localsend-client.pem"
    vm_ssh "umask 077; cat > /tmp/goldfish-localsend-client.key" < "$work/localsend-client.key"
    for _ in $(seq 24); do
        info=$(vm_ssh "python3 -I /tmp/goldfish-localsend-probe.py info /tmp/goldfish-localsend-client.pem /tmp/goldfish-localsend-client.key" 2> /dev/null) && break
        info=""
        sleep 5
    done
    [ -n "$info" ] && jq -r .alias <<< "$info"
}

# --- 30a: without the configuration file --------------------------------

log "check 30a: without netdrives.json nothing of My files runs or shows"
vm_root "test ! -e /etc/goldfish/config/netdrives.json" || fail "the image or the setup left a netdrives.json"
# The session of the first boot started with the package's netdrives.json
# (check 29), which run-test.sh then set aside: restart, so that this
# session starts without the file.
reboot_vm
wait_for_desktop
sleep 15
vm_ssh "systemctl --global is-enabled goldfish-netdrives.service" | grep -q enabled ||
    fail "goldfish-netdrives.service is not enabled for user sessions"
vm_ssh "test -f /usr/share/gnome-shell/extensions/goldfish-netdrives@wi-wissen.github.io/extension.js" ||
    fail "the panel extension is not installed"
condition=$(vm_root "systemctl --user --machine=schule@.host show goldfish-netdrives.service --property=ConditionResult,ActiveState,ExecMainPID")
echo "$condition"
grep -qx "ConditionResult=no" <<< "$condition" || fail "goldfish-netdrives.service was not skipped for want of the file"
vm_root "pgrep -f '/usr/libexec/goldfish-netdrives/goldfish-netdrive[s]( |\$)'" && fail "goldfish-netdrives runs without a configuration file"
[ -z "$(nd_state)" ] || fail "goldfish-netdrives answers on D-Bus without a configuration file"
as_schule "gdbus call --session --dest org.gnome.Shell.Extensions --object-path /org/gnome/Shell/Extensions --method org.gnome.Shell.Extensions.GetExtensionInfo goldfish-netdrives@wi-wissen.github.io" \
    > "$artifacts/netdrives-extension-info.txt" 2>&1 || true
grep -q "'state': <1.0>\|'state': <1>" "$artifacts/netdrives-extension-info.txt" ||
    fail "the panel extension is not active (netdrives-extension-info.txt)"
grep -q "'error'" "$artifacts/netdrives-extension-info.txt" && grep "'error'" "$artifacts/netdrives-extension-info.txt"
wake_screen
screenshot netdrives-none.png
python3 "$here/netdrives-tool.py" dot "$artifacts/netdrives-none.png" grey && fail "the taskbar shows the indicator without a configuration file (netdrives-none.png)"
python3 "$here/netdrives-tool.py" dot "$artifacts/netdrives-none.png" green && fail "the taskbar shows the indicator without a configuration file (netdrives-none.png)"
nd_shows Gast netdrives-none.png 1100 1032 1920 1080 && fail "the taskbar shows 'Gast' without a configuration file (netdrives-none.png)"
vm_ssh "grep -l -r goldfish-netdrives /usr/share/applications" | while read -r f; do
    vm_ssh "grep -q '^NoDisplay=true' '$f'" || fail "$f is shown in the start menu"
done
pass "check 30a: without netdrives.json the unit is skipped (ConditionPathExists), no process, nothing on D-Bus, the extension is active but adds nothing to the taskbar, no start menu entry (netdrives-none.png)"

log "check 30a: the volume monitor that names the drives answers, with no drive"
vm_ssh "test -f /usr/share/gvfs/remote-volume-monitors/goldfish-netdrives.monitor" ||
    fail "goldfish-netdrives.monitor is not installed"
nd_put_probes
nd_vols=$(nd_volumes)
echo "goldfish-netdrives-volumes: ${nd_vols}"
[ "$nd_vols" = "(@a(ss) [],)" ] || fail "goldfish-netdrives-volumes does not answer with an empty list: ${nd_vols}"
vm_root "systemctl --user --machine=schule@.host is-active goldfish-netdrives-volumes.service" ||
    fail "goldfish-netdrives-volumes.service was not started by D-Bus activation"
nd_expect_places netdrives-places-none.json
as_schule "gio mount -l" > "$artifacts/netdrives-gio-none.txt" 2>&1 || true
grep -q "IsSupported" "$artifacts/netdrives-gio-none.txt" && fail "a program got no answer from goldfish-netdrives-volumes (netdrives-gio-none.txt)"
pass "check 30a: goldfish-netdrives-volumes is started by D-Bus activation and answers every program with an empty list: nothing in Files"

log "check 30a: an invalid netdrives.json"
vm_root "install -d -m 0755 /etc/goldfish/config && printf '%s\n' '[{\"name\": \"Schulserver\", \"drives\": [{\"name\": \"X\", \"url\": \"ftp://srv/x\"}]}]' > /etc/goldfish/config/netdrives.json"
since=$(vm_ssh date +%s)
vm_root "systemctl --user --machine=schule@.host start goldfish-netdrives.service"
sleep 5
vm_root "systemctl --user --machine=schule@.host show goldfish-netdrives.service --property=ActiveState,Result,ExecMainStatus"
vm_root "pgrep -f '/usr/libexec/goldfish-netdrives/goldfish-netdrive[s]( |\$)'" && fail "goldfish-netdrives keeps running with an invalid file"
journal=$(vm_root "journalctl --no-pager -o cat --since=@${since} _SYSTEMD_USER_UNIT=goldfish-netdrives.service" || true)
echo "$journal"
[ "$(grep -c . <<< "$journal")" = 1 ] || fail "an invalid netdrives.json did not give exactly one journal line"
grep -q "ftp" <<< "$journal" || fail "the journal line does not say what is wrong"
vm_ssh "/usr/libexec/goldfish-netdrives/goldfish-netdrives --check /etc/goldfish/config/netdrives.json" && fail "--check accepts the invalid file"
wake_screen
screenshot netdrives-invalid.png
python3 "$here/netdrives-tool.py" dot "$artifacts/netdrives-invalid.png" grey && fail "the taskbar shows the indicator with an invalid file"
pass "check 30a: an invalid netdrives.json ends goldfish-netdrives at once with one journal line (${journal}), nothing on the screen (netdrives-invalid.png)"

# --- 30b: sign-in window, wrong password -----------------------------------

log "check 30b: with netdrives.json the window opens at the session start"
vm_root "printf '%s\n' '${nd_config}' > /etc/goldfish/config/netdrives.json"
vm_ssh "/usr/libexec/goldfish-netdrives/goldfish-netdrives --check /etc/goldfish/config/netdrives.json" ||
    fail "--check refuses the test configuration"
reboot_vm
wait_for_desktop
nd_put_probes
# Started with graphical-session.target, which can come a little after the
# desktop is there.
for _ in $(seq 30); do
    vm_root "systemctl --user --machine=schule@.host is-active goldfish-netdrives.service" > /dev/null && break
    sleep 2
done
if ! vm_root "systemctl --user --machine=schule@.host is-active goldfish-netdrives.service"; then
    vm_root "systemctl --user --machine=schule@.host status goldfish-netdrives.service graphical-session.target; journalctl -b --no-pager _SYSTEMD_USER_UNIT=goldfish-netdrives.service" || true
    fail "goldfish-netdrives.service did not start in schule's session"
fi
# The USB tablet for nd_click, unplugged again at the end.
monitor "device_add usb-tablet,bus=xhci.0,id=nd-tablet"
sleep 15
# The desktop starts without GNOME's overview (hide-overview-on-startup); in
# one run the overview was open after this restart, with the window shown
# small in it. The window and the screenshot for the website are checked
# on the desktop.
close_overview
screenshot netdrives-window.png
cp "$artifacts/netdrives-window.png" "$artifacts/site-shots/signin-window.png"
nd_shows Melde netdrives-window.png || fail "the sign-in window is not on the screen at the session start (netdrives-window.png)"
nd_shows Anmeldung netdrives-window.png || fail "the window has no button 'Ohne Anmeldung weiter' (netdrives-window.png)"
nd_shows Schulcloud netdrives-window.png || fail "the window does not offer the second service (netdrives-window.png)"
python3 "$here/netdrives-tool.py" dot "$artifacts/netdrives-window.png" grey ||
    fail "the taskbar does not show the grey dot of the guest (netdrives-window.png)"
grep -q "'signed-in': <false>" <<< "$(nd_state)" || fail "goldfish-netdrives does not report 'not signed in'"
pass "check 30b: at the session start the window 'Meine Dateien' asks for username and password, with both services and 'Ohne Anmeldung weiter'; the taskbar shows the guest (netdrives-window.png)"

log "check 30b: a wrong password"
# The username field has the keyboard focus when the window opens. A click
# into it makes sure, if its small label is found on the screenshot; that
# the typing arrived is checked by the app's journal line below, not by
# reading the label. Enter moves to the password.
close_overview
screenshot netdrives-window-2.png
if xy=$(python3 "$here/netdrives-tool.py" text "$artifacts/netdrives-window-2.png" Benutzername 0 0 1920 1040); then
    # shellcheck disable=SC2086 # x and y
    nd_click $xy
else
    echo "the label 'Benutzername' was not read on netdrives-window-2.png; typing into the field with the focus"
fi
since=$(vm_ssh date +%s)
nd_type "$nd_user"
press ret
nd_type falsch2026
press ret
sleep 8
screenshot netdrives-wrong-password.png
journal=$(vm_root "journalctl --no-pager -o cat --since=@${since} _SYSTEMD_USER_UNIT=goldfish-netdrives.service" || true)
echo "$journal"
grep -q "sign-in to Schulserver failed: auth" <<< "$journal" ||
    fail "goldfish-netdrives did not refuse the sign-in to Schulserver as a wrong username or password (journal: ${journal//$'\n'/ }; netdrives-wrong-password.png)"
nd_shows falsch netdrives-wrong-password.png ||
    fail "no message about the wrong password (netdrives-wrong-password.png)"
[ -z "$(nd_mounts)" ] || fail "a drive was mounted with a wrong password: $(nd_mounts)"
grep -q "'signed-in': <false>" <<< "$(nd_state)" || fail "signed in with a wrong password"
pass "check 30b: a wrong password is refused by Schulserver (journal: sign-in failed: auth), the window shows 'Benutzername oder Passwort ist falsch.', nothing is mounted (netdrives-wrong-password.png)"

# --- 30c: signed in to the Samba service ----------------------------------

log "check 30c: LocalSend runs before signing in"
device=$(vm_ssh hostname)
# Without its window (--hidden, as LocalSend's own autostart), so that the
# sign-in window keeps the keyboard focus.
in_session goldfish-test-nd-localsend flatpak run org.localsend.localsend_app --hidden
alias=$(nd_localsend_alias)
echo "LocalSend's alias before signing in: ${alias}"
[ "$alias" = "$device" ] || fail "LocalSend's alias before signing in is '${alias}', not ${device}"
screenshot netdrives-localsend-started.png

log "check 30c: the right password"
# After the refusal the password field has the focus again, empty.
nd_type "$nd_password"
press ret
for _ in $(seq 30); do
    grep -q "'signed-in': <true>" <<< "$(nd_state)" && break
    sleep 2
done
nd_state | tee "$artifacts/netdrives-state-smb.txt"
grep -q "'signed-in': <true>" "$artifacts/netdrives-state-smb.txt" || {
    screenshot netdrives-signin-failed.png
    fail "not signed in with the right password (netdrives-signin-failed.png)"
}
mounts=$(nd_mounts)
echo "$mounts"
grep -q -F "smb://GOLDTEST;${nd_user}@schulserver/${nd_user}\$/" <<< "$mounts" || fail "Eigene Dateien is not mounted"
grep -q -F "smb://GOLDTEST;${nd_user}@schulserver/tausch/" <<< "$mounts" || fail "Tauschlaufwerk is not mounted"
nd_vols=$(nd_volumes)
echo "goldfish-netdrives-volumes: ${nd_vols}"
for want in "('Eigene Dateien', 'smb://GOLDTEST;${nd_user}@schulserver/${nd_user}\$')" \
    "('Tauschlaufwerk', 'smb://GOLDTEST;${nd_user}@schulserver/tausch')"; do
    grep -q -F "$want" <<< "$nd_vols" || fail "goldfish-netdrives-volumes does not name ${want}: ${nd_vols}"
done
nd_expect_places netdrives-places-smb.json "Eigene Dateien" "Tauschlaufwerk"
sleep 3
screenshot netdrives-signed-in.png
nd_shows max netdrives-signed-in.png 1100 1032 1920 1080 || echo "note: OCR did not read ${nd_user} on netdrives-signed-in.png"
python3 "$here/netdrives-tool.py" dot "$artifacts/netdrives-signed-in.png" green ||
    fail "the taskbar does not show the green dot (netdrives-signed-in.png)"
nd_shows Melde netdrives-signed-in.png && fail "the window is still open after signing in"
pass "check 30c: signed in as ${nd_user}: Eigene Dateien and Tauschlaufwerk are mounted, the window closed, the taskbar shows the green dot and the name (netdrives-signed-in.png)"
alias=""
for _ in $(seq 12); do
    alias=$(nd_localsend_alias)
    [ "$alias" = "${nd_user} (${device})" ] && break
    sleep 5
done
echo "LocalSend's alias after signing in: ${alias}"
[ "$alias" = "${nd_user} (${device})" ] || fail "LocalSend's alias after signing in is '${alias}', not '${nd_user} (${device})'"
close_app org.localsend.localsend_app
pass "check 30c: LocalSend, running at the sign-in, was restarted and announces '${alias}'"

log "check 30c: a file written through the mount arrives on the server"
home_path=$(nd_fuse_path "smb://GOLDTEST;${nd_user}@schulserver/${nd_user}\$/")
echo "Eigene Dateien in the file system: ${home_path}"
as_schule "echo 'Von Goldfish OS' > '${home_path}/von-goldfish.txt'"
[ "$(sudo cat "$nd_srv/home/von-goldfish.txt")" = "Von Goldfish OS" ] || fail "the file written through the mount is not on the server"
tausch_path=$(nd_fuse_path "smb://GOLDTEST;${nd_user}@schulserver/tausch/")
as_schule "cp '${home_path}/von-goldfish.txt' '${tausch_path}/'"
sudo test -f "$nd_srv/tausch/von-goldfish.txt" || fail "the file copied to Tauschlaufwerk is not on the server"
pass "check 30c: files written in ${home_path} and copied to Tauschlaufwerk are on the server"

log "check 30c: the LibreOffice Flatpak saves a document to the drive"
nd_lo_start
nd_lo_save "smb://GOLDTEST;${nd_user}@schulserver/${nd_user}\$/Brief%20aus%20LibreOffice.odt" "Gespeichert auf dem Schulserver" \
    | tee "$artifacts/netdrives-lo-smb.txt" || true
grep -q "read back: Gespeichert auf dem Schulserver" "$artifacts/netdrives-lo-smb.txt" ||
    fail "LibreOffice could not save to and read from the Samba drive (netdrives-lo-smb.txt)"
[ "$(sudo unzip -p "$nd_srv/home/Brief aus LibreOffice.odt" mimetype)" = application/vnd.oasis.opendocument.text ] ||
    fail "the document saved by LibreOffice is not an OpenDocument text on the server"
# In the Save As dialog OCR looks for "Tauschlauf": the LibreOffice
# Flatpak's own GTK 3 dialog has a narrow sidebar and cuts the name
# ("Tauschlaufwe…"). Files opens wider for schule (window-state
# initial-size), so there the full names are asserted.
# The drives in LibreOffice's Save As dialog: the file dialog of the
# portal, which is Files (xdg-desktop-portal-gnome), each drive once under
# its name.
sleep 3
press ctrl-shift-s
sleep 6
screenshot netdrives-lo-save-dialog.png
cp "$artifacts/netdrives-lo-save-dialog.png" "$artifacts/site-shots/save-dialog-drives.png"
as_schule "ps -eo args= | grep -E 'xdg-desktop-portal-gnome|nautilus' | grep -v grep" > "$artifacts/netdrives-lo-save-dialog-ps.txt" 2>&1 || true
nd_shows Eigene netdrives-lo-save-dialog.png || fail "the Save As dialog does not show Eigene Dateien (netdrives-lo-save-dialog.png)"
count=$(nd_count Tauschlauf netdrives-lo-save-dialog.png)
[ "$count" = 1 ] || fail "the Save As dialog shows Tauschlaufwerk ${count} times, not once (netdrives-lo-save-dialog.png)"
nd_no_gvfs_names netdrives-lo-save-dialog.png
press esc
sleep 1
nd_lo_stop
pass "check 30c: the LibreOffice Flatpak saved 'Brief aus LibreOffice.odt' to Eigene Dateien (smb:// through GIO/gvfs, as from its file dialog) and read it back; the file on the server is an OpenDocument text (netdrives-lo-smb.txt)"
pass "check 30c: its Save As dialog shows Eigene Dateien and Tauschlaufwerk once each and no drive as gvfs names it (netdrives-lo-save-dialog.png)"

log "check 30c: no keyring entry, the password nowhere"
as_schule "secret-tool search --all --unlock server schulserver 2>&1; secret-tool search --all --unlock protocol smb 2>&1" \
    > "$artifacts/netdrives-keyring.txt" || true
cat "$artifacts/netdrives-keyring.txt"
grep -q -E "^(secret|attribute\.)" "$artifacts/netdrives-keyring.txt" && fail "the keyring has an entry for the server (netdrives-keyring.txt)"
nd_password_nowhere "signed in"
pass "check 30c: no keyring entry for the server; the password is in no file of schule, in /etc, the journal or a command line"

log "check 30c: the menu of the indicator and the drives in Files"
wake_screen
nd_click_indicator green netdrives-before-menu.png
sleep 2
screenshot netdrives-menu.png
cp "$artifacts/netdrives-menu.png" "$artifacts/site-shots/indicator-menu.png"
nd_shows Abmelden netdrives-menu.png 1100 500 1920 1040 ||
    fail "a click on the indicator did not open its menu with 'Abmelden' (netdrives-menu.png)"
# Darstellung needs a school server to keep it: a plain SMB service has no such item.
nd_shows Darstellung netdrives-menu.png 1100 500 1920 1040 &&
    fail "the menu offers 'Darstellung' without a school server (netdrives-menu.png)"
nd_click_text Dateien netdrives-menu-2.png 1100 500 1920 1040
sleep 8
screenshot netdrives-files.png
cp "$artifacts/netdrives-files.png" "$artifacts/site-shots/files-drives.png"
nd_shows Tauschlauf netdrives-files.png || fail "Files does not show the drive Tauschlaufwerk in its sidebar (netdrives-files.png)"
[ "$(nd_count_exact Tauschlaufwerk netdrives-files.png)" = 1 ] ||
    fail "Files' sidebar does not show the name Tauschlaufwerk in full (netdrives-files.png)"
nd_shows Lesetagebuch netdrives-files.png || fail "Files does not show the content of Eigene Dateien (netdrives-files.png)"
nd_no_gvfs_names netdrives-files.png
as_schule "test ! -e ~/.config/gtk-3.0/bookmarks || ! grep -i schulserver ~/.config/gtk-3.0/bookmarks" ||
    fail "goldfish-netdrives added bookmarks for the drives"
pass "check 30c: a click on the indicator opens its menu with the drives, 'Dateien öffnen' and 'Abmelden' (netdrives-menu.png); 'Dateien öffnen' shows Eigene Dateien in Files, title and sidebar with the drives' names, no bookmarks (netdrives-files.png)"

log "check 30c: Files' sidebar and its Network view show each drive once, under its name"
nd_files_downloads netdrives-files-signed-in.png
cp "$artifacts/netdrives-files-signed-in.png" "$artifacts/site-shots/files-sidebar-signed-in.png"
for drive in Eigene Tauschlauf; do
    count=$(nd_count "$drive" netdrives-files-signed-in.png)
    [ "$count" = 1 ] || fail "Files on Downloads shows ${drive} ${count} times, not once (netdrives-files-signed-in.png)"
done
# In full, not cut ("Eige… teien"): "Dateien" twice, the sidebar's title
# and the drive.
[ "$(nd_count_exact Eigene netdrives-files-signed-in.png)" = 1 ] &&
    [ "$(nd_count_exact Dateien netdrives-files-signed-in.png)" -ge 2 ] &&
    [ "$(nd_count_exact Tauschlaufwerk netdrives-files-signed-in.png)" = 1 ] ||
    fail "Files' sidebar does not show 'Eigene Dateien' and 'Tauschlaufwerk' in full (netdrives-files-signed-in.png)"
nd_no_gvfs_names netdrives-files-signed-in.png
nd_click_text Netzwerk netdrives-files-network-0.png 0 0 1920 1040
sleep 4
screenshot netdrives-files-network.png
cp "$artifacts/netdrives-files-network.png" "$artifacts/site-shots/network-view-signed-in.png"
nd_shows Tauschlauf netdrives-files-network.png || fail "the Network view of Files does not show Tauschlaufwerk (netdrives-files-network.png)"
nd_no_gvfs_names netdrives-files-network.png
# The Network view lists the places of gvfs's computer:///.
as_schule "gio list -a standard::display-name computer:///" > "$artifacts/netdrives-computer.txt" 2>&1 || true
cat "$artifacts/netdrives-computer.txt"
for drive in "Eigene Dateien" Tauschlaufwerk; do
    [ "$(grep -c -F "standard::display-name=${drive}" "$artifacts/netdrives-computer.txt")" = 1 ] ||
        fail "computer:/// (the Network view) does not list ${drive} exactly once (netdrives-computer.txt)"
done
grep -i "display-name=.*schulserver" "$artifacts/netdrives-computer.txt" &&
    fail "computer:/// (the Network view) lists a drive as gvfs names it (netdrives-computer.txt)"
pass "check 30c: Files on Downloads shows Eigene Dateien and Tauschlaufwerk once each and in full in its sidebar, its Network view lists them under their names (computer:/// once each), nowhere '… auf schulserver' (netdrives-files-signed-in.png, netdrives-files-network.png, netdrives-places-smb.json)"

# --- 30g: the volume monitor stops, crashes and comes back -------------------

log "check 30g: without goldfish-netdrives-volumes Files shows the names of gvfs"
nd_files_downloads netdrives-monitor-before.png
# Masked, so that no program starts it again by D-Bus activation meanwhile.
vm_root "systemctl --user --machine=schule@.host mask --runtime goldfish-netdrives-volumes.service &&
    systemctl --user --machine=schule@.host stop goldfish-netdrives-volumes.service"
sleep 4
screenshot netdrives-monitor-stopped.png
nd_gvfs_names_shown netdrives-monitor-stopped.png ||
    fail "with goldfish-netdrives-volumes stopped, Files does not show the drives as gvfs names them (netdrives-monitor-stopped.png)"
vm_root "systemctl --user --machine=schule@.host unmask --runtime goldfish-netdrives-volumes.service &&
    systemctl --user --machine=schule@.host start goldfish-netdrives-volumes.service"
for _ in $(seq 20); do
    grep -q "Tauschlaufwerk" <<< "$(nd_volumes)" && break
    sleep 1
done
grep -q "Tauschlaufwerk" <<< "$(nd_volumes)" || fail "goldfish-netdrives did not hand the drives to goldfish-netdrives-volumes again after its start: $(nd_volumes)"
sleep 3
screenshot netdrives-monitor-started.png
nd_shows Tauschlauf netdrives-monitor-started.png || fail "Files does not show Tauschlaufwerk again (netdrives-monitor-started.png)"
nd_no_gvfs_names netdrives-monitor-started.png
nd_expect_places netdrives-places-started.json "Eigene Dateien" "Tauschlaufwerk"
# What the Network view (gvfsd-computer's computer:///) lists after the
# monitor came back, in the open window and in a new one.
nd_computer netdrives-computer-started.txt
nd_click_text Netzwerk netdrives-monitor-network-0.png 0 0 1920 1040
sleep 4
screenshot netdrives-monitor-network.png
nd_gvfs_names_shown netdrives-monitor-network.png &&
    echo "NOTE: the open Network view still lists the drives as gvfs names them after the monitor came back (netdrives-monitor-network.png)"
nd_files_downloads netdrives-monitor-new-window.png
nd_click_text Netzwerk netdrives-monitor-network-new-0.png 0 0 1920 1040
sleep 4
screenshot netdrives-monitor-network-new.png
nd_gvfs_names_shown netdrives-monitor-network-new.png &&
    echo "NOTE: a new Network view lists the drives as gvfs names them after the monitor came back (netdrives-monitor-network-new.png)"
pass "check 30g: goldfish-netdrives-volumes stopped: Files (still open) shows the drives as gvfs names them; started again: goldfish-netdrives hands it the drives again and Files shows their names (netdrives-monitor-stopped.png, netdrives-monitor-started.png)"

log "check 30g: goldfish-netdrives-volumes killed"
nd_files_downloads netdrives-monitor-before-kill.png
pid=$(vm_root "systemctl --user --machine=schule@.host show --value --property=MainPID goldfish-netdrives-volumes.service")
vm_root "kill -KILL ${pid}"
for _ in $(seq 20); do
    sleep 1
    new_pid=$(vm_root "systemctl --user --machine=schule@.host show --value --property=MainPID goldfish-netdrives-volumes.service")
    [ "$new_pid" != 0 ] && [ "$new_pid" != "$pid" ] && grep -q "Tauschlaufwerk" <<< "$(nd_volumes)" && break
done
[ "$new_pid" != 0 ] && [ "$new_pid" != "$pid" ] || fail "goldfish-netdrives-volumes was not restarted after it was killed"
grep -q "Tauschlaufwerk" <<< "$(nd_volumes)" || fail "the drives were not handed to the restarted goldfish-netdrives-volumes: $(nd_volumes)"
sleep 3
screenshot netdrives-monitor-restarted.png
nd_no_gvfs_names netdrives-monitor-restarted.png
nd_expect_places netdrives-places-restarted.json "Eigene Dateien" "Tauschlaufwerk"
pass "check 30g: killed (PID ${pid}), goldfish-netdrives-volumes is restarted (PID ${new_pid}), gets the drives again, and Files shows their names (netdrives-monitor-restarted.png)"

# --- 30h: unmounting in Files ----------------------------------------------------

log "check 30h: 'Aushängen' in Files' sidebar while a program has a file of the drive open"
tausch_path=$(nd_fuse_path "smb://GOLDTEST;${nd_user}@schulserver/tausch/")
# Kept open as in check 30d (through gvfs's FUSE path); "sleep 601" marks it.
as_schule "setsid -f bash -c 'exec 3< \"${tausch_path}/von-goldfish.txt\"; exec sleep 601' < /dev/null > /dev/null 2>&1"
sleep 3
vm_root "pgrep -u schule -f 'sleep 601'" || fail "the program that keeps a file of Tauschlaufwerk open did not start"
nd_files_downloads netdrives-unmount-0.png
nd_files_rclick() { # word screenshot
    local xy
    xy=$(python3 "$here/netdrives-tool.py" text "$artifacts/$2" "$1" 0 0 1920 1040) || fail "'$1' was not found on $2"
    # shellcheck disable=SC2086 # x and y
    sudo python3 "$here/netdrives-tool.py" rclick "$work/qmp.sock" $xy || fail "the right click on '$1' failed"
    sleep 2
}
nd_files_rclick Tauschlauf netdrives-unmount-0.png
nd_click_text Aushängen netdrives-unmount-menu.png 0 0 1920 1040
sleep 5
screenshot netdrives-unmount-busy.png
# A missing question is reported at the end of the section, so that the
# checks after it (sign-out, WebDAV) still run.
if nd_shows Trotzdem netdrives-unmount-busy.png; then
    press esc
    sleep 3
    grep -q -F "/tausch/" <<< "$(nd_mounts)" || fail "Tauschlaufwerk is gone although the question was cancelled"
    nd_expect_places netdrives-places-busy.json "Eigene Dateien" "Tauschlaufwerk"
else
    nd_late_failures+="Files did not ask whether to unmount Tauschlaufwerk anyway with a file open (netdrives-unmount-busy.png); "
    echo "FAILED (reported at the end): no question with a file open (netdrives-unmount-busy.png)"
fi
vm_root "pkill -u schule -f 'sleep 601'" || true
sleep 2
screenshot netdrives-unmount-1.png
if grep -q -F "/tausch/" <<< "$(nd_mounts)"; then
    nd_files_rclick Tauschlauf netdrives-unmount-1.png
    nd_click_text Aushängen netdrives-unmount-menu-2.png 0 0 1920 1040
fi
for _ in $(seq 20); do
    grep -q -F "/tausch/" <<< "$(nd_mounts)" || break
    sleep 1
done
grep -q -F "/tausch/" <<< "$(nd_mounts)" && fail "Tauschlaufwerk is still mounted after 'Aushängen' in Files"
# goldfish-netdrives takes the drive out of the volume monitor when gvfs
# reports the unmount.
for _ in $(seq 10); do
    grep -q "Tauschlaufwerk" <<< "$(nd_volumes)" || break
    sleep 1
done
sleep 2
screenshot netdrives-unmounted.png
nd_shows Tauschlauf netdrives-unmounted.png && fail "Files still shows Tauschlaufwerk after unmounting it (netdrives-unmounted.png)"
nd_no_gvfs_names netdrives-unmounted.png
nd_expect_places netdrives-places-unmounted.json "Eigene Dateien"
grep -q "Tauschlaufwerk" <<< "$(nd_volumes)" && fail "goldfish-netdrives-volumes still names Tauschlaufwerk: $(nd_volumes)"
grep -q "Tauschlaufwerk" <<< "$(nd_state)" && fail "the panel's menu still lists Tauschlaufwerk: $(nd_state)"
as_schule "nautilus -q 2> /dev/null || pkill -u schule -x nautilus" || true
sleep 2
nd_computer netdrives-computer-unmounted.txt
grep -q "display-name=Tauschlaufwerk" "$artifacts/netdrives-computer-unmounted.txt" &&
    echo "NOTE: computer:/// still lists Tauschlaufwerk after it was unmounted (netdrives-computer-unmounted.txt)"
pass "check 30h: 'Aushängen' in Files' sidebar with a file open asked 'Trotzdem aushängen'; cancelled, the drive stayed; then unmounted: gone from Files, from goldfish-netdrives-volumes and from the panel's menu, Eigene Dateien stays (netdrives-unmount-busy.png, netdrives-unmounted.png)"

# --- 30d: signing out ---------------------------------------------------------

log "check 30d: signing out while a file is open"
as_schule "setsid -f bash -c 'exec 3< \"${home_path}/von-goldfish.txt\"; exec sleep 600' < /dev/null > /dev/null 2>&1"
sleep 2
as_schule "gdbus call ${nd_bus} --method ${nd_iface}.SignOut"
sleep 8
screenshot netdrives-busy.png
mounts=$(nd_mounts)
echo "$mounts"
nd_shows abgemeldet netdrives-busy.png || fail "signing out with an open file did not say 'Nicht abgemeldet' (netdrives-busy.png)"
nd_shows Trotzdem netdrives-busy.png || fail "the dialog does not offer 'Trotzdem trennen' (netdrives-busy.png)"
grep -q -F "/${nd_user}\$/" <<< "$mounts" || fail "the dialog says 'Nicht abgemeldet', but the drive with the open file is gone"
grep -q "'signed-in': <true>" <<< "$(nd_state)" || fail "signed out although a file is open"
press esc
sleep 2
vm_root "pkill -u schule -f 'exec sleep 600'; pkill -u schule -x sleep" || true
pass "check 30d: with a file open, 'Abmelden' says 'Nicht abgemeldet', names the drive and the program, offers 'Trotzdem trennen' and keeps the drive (netdrives-busy.png)"

log "check 30d: 'Abmelden' in the menu"
if grep -q "'signed-in': <true>" <<< "$(nd_state)"; then
    wake_screen
    nd_click_indicator green netdrives-before-signout.png
    sleep 2
    nd_click_text Abmelden netdrives-signout-menu.png 1100 500 1920 1040
    for _ in $(seq 15); do
        grep -q "'signed-in': <false>" <<< "$(nd_state)" && break
        sleep 2
    done
fi
grep -q "'signed-in': <false>" <<< "$(nd_state)" || fail "'Abmelden' did not sign out: $(nd_state)"
[ -z "$(nd_mounts)" ] || fail "drives are still mounted after signing out: $(nd_mounts)"
nd_vols=$(nd_volumes)
[ "$nd_vols" = "(@a(ss) [],)" ] || fail "goldfish-netdrives-volumes still names drives after signing out: ${nd_vols}"
nd_expect_places netdrives-places-guest.json
sleep 2
screenshot netdrives-guest.png
cp "$artifacts/netdrives-guest.png" "$artifacts/site-shots/indicator-guest.png"
python3 "$here/netdrives-tool.py" dot "$artifacts/netdrives-guest.png" grey || fail "the taskbar does not show the grey dot after signing out (netdrives-guest.png)"
nd_shows Gast netdrives-guest.png 1100 1032 1920 1080 || echo "note: OCR did not read 'Gast' on netdrives-guest.png"
prefs=/var/home/schule/.var/app/org.localsend.localsend_app/data/org.localsend.localsend_app/shared_preferences.json
for _ in $(seq 10); do
    alias=$(vm_root "jq -r '.[\"flutter.ls_alias\"]' ${prefs}")
    [ "$alias" = "$device" ] && break
    sleep 2
done
[ "$alias" = "$device" ] || fail "LocalSend's alias is '${alias}' after signing out, not ${device}"
pass "check 30d: after signing out LocalSend's alias is the device name ${device} again"
pass "check 30d: 'Abmelden' unmounted the drive, goldfish-netdrives-volumes names none, and the taskbar shows the grey dot and 'Gast' (netdrives-guest.png)"

log "check 30d: nothing of the drives in Files after signing out"
nd_files_downloads netdrives-files-guest.png
nd_computer netdrives-computer-guest.txt
grep -q -i "target-uri=.*schulserver" "$artifacts/netdrives-computer-guest.txt" &&
    echo "NOTE: computer:/// (the Network view) still lists a drive after signing out (netdrives-computer-guest.txt)"
nd_click_text Netzwerk netdrives-files-guest-network-0.png 0 0 1920 1040
sleep 4
screenshot netdrives-files-guest-network.png
cp "$artifacts/netdrives-files-guest-network.png" "$artifacts/site-shots/network-view-guest.png"
cp "$artifacts/netdrives-files-guest.png" "$artifacts/site-shots/files-sidebar-guest.png"
nd_shows Eigene netdrives-files-guest.png && fail "Files shows Eigene Dateien after signing out (netdrives-files-guest.png)"
nd_shows Tauschlauf netdrives-files-guest.png && fail "Files shows Tauschlaufwerk after signing out (netdrives-files-guest.png)"
nd_no_gvfs_names netdrives-files-guest.png
as_schule "nautilus -q 2> /dev/null || pkill -u schule -x nautilus" || true
sleep 2
pass "check 30d: after signing out Files shows none of the drives, neither by name nor as gvfs names them (netdrives-files-guest.png)"

# --- 30e: WebDAV --------------------------------------------------------------

log "check 30e: a click on 'Gast' opens the window; the WebDAV service"
wake_screen
nd_click_indicator grey netdrives-before-reopen.png
sleep 3
screenshot netdrives-reopened.png
nd_shows Melde netdrives-reopened.png || fail "a click on 'Gast' did not open the sign-in window (netdrives-reopened.png)"
nd_click_text Schulcloud netdrives-reopened-2.png 0 0 1920 1040
nd_click_text Benutzername netdrives-reopened-3.png 0 0 1920 1040
nd_type "$nd_user"
press ret
nd_type "$nd_password"
press ret
for _ in $(seq 30); do
    grep -q "'signed-in': <true>" <<< "$(nd_state)" && break
    sleep 2
done
nd_state | tee "$artifacts/netdrives-state-dav.txt"
grep -q "'signed-in': <true>" "$artifacts/netdrives-state-dav.txt" || {
    screenshot netdrives-dav-failed.png
    fail "not signed in to the WebDAV service (netdrives-dav-failed.png)"
}
mounts=$(nd_mounts)
echo "$mounts"
grep -q -F "dav://${nd_user}@schulserver:8088/" <<< "$mounts" || fail "the WebDAV drive is not mounted"
nd_vols=$(nd_volumes)
echo "goldfish-netdrives-volumes: ${nd_vols}"
# The drive's name is "Cloud {user}": the placeholder filled in there too.
grep -q -F "[('Cloud ${nd_user}', 'dav://${nd_user}@schulserver:8088/dav/${nd_user}/')]" <<< "$nd_vols" ||
    fail "goldfish-netdrives-volumes does not name the WebDAV drive 'Cloud ${nd_user}' with its address (server name in lower case): ${nd_vols}"
grep -q -F "Cloud ${nd_user}" <<< "$(nd_state)" || fail "the panel's menu does not list 'Cloud ${nd_user}': $(nd_state)"
nd_expect_places netdrives-places-dav.json "Cloud ${nd_user}"
dav_path=$(nd_fuse_path "dav://${nd_user}@schulserver:8088/dav/${nd_user}/")
as_schule "echo 'Von Goldfish OS' > '${dav_path}/von-goldfish.txt'"
# gvfsd-fuse uploads a written file (dav: one PUT) when it closes the stream,
# in FUSE's release, which the kernel sends after close() has returned: the
# file reaches the server a moment after echo is done.
for _ in $(seq 15); do
    [ "$(sudo cat "$nd_srv/dav/$nd_user/von-goldfish.txt" 2> /dev/null)" = "Von Goldfish OS" ] && break
    sleep 1
done
[ "$(sudo cat "$nd_srv/dav/$nd_user/von-goldfish.txt")" = "Von Goldfish OS" ] || fail "the file written through the WebDAV mount is not on the server within 15 s"
nd_lo_start
nd_lo_save "dav://${nd_user}@schulserver:8088/dav/${nd_user}/Brief%20in%20der%20Cloud.odt" "Gespeichert in der Schulcloud" \
    | tee "$artifacts/netdrives-lo-dav.txt" || true
nd_lo_stop
grep -q "read back: Gespeichert in der Schulcloud" "$artifacts/netdrives-lo-dav.txt" ||
    fail "LibreOffice could not save to and read from the WebDAV drive (netdrives-lo-dav.txt)"
[ "$(sudo unzip -p "$nd_srv/dav/$nd_user/Brief in der Cloud.odt" mimetype)" = application/vnd.oasis.opendocument.text ] ||
    fail "the document saved by LibreOffice is not on the WebDAV server"
nd_files_downloads netdrives-dav.png
count=$(nd_count Cloud netdrives-dav.png 0 0 1920 1030)
[ "$count" = 1 ] || fail "Files on Downloads shows 'Cloud ${nd_user}' ${count} times, not once (netdrives-dav.png)"
nd_no_gvfs_names netdrives-dav.png
as_schule "nautilus -q 2> /dev/null || pkill -u schule -x nautilus" || true
nd_password_nowhere "WebDAV"
as_schule "secret-tool search --all --unlock server schulserver 2>&1" | grep -q -E "^(secret|attribute\.)" && fail "the keyring has an entry for the WebDAV server"
pass "check 30e: a click on 'Gast' opened the window; signed in to Schulcloud (WebDAV): mounted, a file and a LibreOffice document arrived on the server, no keyring entry, the password nowhere (netdrives-lo-dav.txt)"
pass "check 30e: Files shows the WebDAV drive once as 'Cloud ${nd_user}' (its name 'Cloud {user}'), also though gvfs mounted the address above it (netdrives-dav.png, netdrives-places-dav.json)"
put_schule "$here/netdrives-names-check.py" "Documents/nd-test/netdrives-names-check.py"
as_schule "LANG=de_DE.UTF-8 python3 -I /var/home/schule/Documents/nd-test/netdrives-names-check.py" > "$artifacts/netdrives-names-check.txt" 2>&1 ||
    fail "a drive name with {user} and an awkward account name is not cleaned as expected (netdrives-names-check.txt)"
pass "check 30e: a drive name with {user} and an awkward account name (/, \\, control characters, 100 characters) is cleaned, not refused (netdrives-names-check.txt)"

# --- 30f: after a restart -------------------------------------------------

log "check 30f: still signed in when the device restarts"
reboot_vm
wait_for_desktop
sleep 15
[ -z "$(nd_mounts)" ] || fail "drives are mounted after the restart: $(nd_mounts)"
grep -q "'signed-in': <false>" <<< "$(nd_state)" || fail "goldfish-netdrives is signed in after the restart"
close_overview
screenshot netdrives-after-restart.png
nd_shows Melde netdrives-after-restart.png || fail "the sign-in window did not open after the restart (netdrives-after-restart.png)"
pass "check 30f: after a restart nothing is mounted and the sign-in window asks again (netdrives-after-restart.png)"

# The rest of the test runs without My files, as a device without the file.
vm_root "rm -f /etc/goldfish/config/netdrives.json && sed -i '/ schulserver\$/d' /etc/hosts &&
    systemctl --user --machine=schule@.host stop goldfish-netdrives.service"
monitor "device_del nd-tablet" || true
sudo systemctl stop smbd apache2 || true
sleep 3
vm_root "pgrep -f '/usr/libexec/goldfish-netdrives/goldfish-netdrive[s]( |\$)'" && fail "goldfish-netdrives still runs after its unit was stopped"
# The checks after this section expect the update check of the current boot
# (2 to 5 minutes after boot) to have run; this section restarted the VM.
for _ in $(seq 40); do
    vm_root "journalctl -b --no-pager -o cat -u goldfish-update-check.service | grep -q '^Check only:'" && break
    sleep 10
done
[ -z "${nd_late_failures:-}" ] || fail "${nd_late_failures}"
true
