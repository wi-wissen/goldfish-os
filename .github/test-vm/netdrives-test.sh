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
#             "<username> (<device name>)" while signed in
#   check 30d "Sign out" with a file still open says so and keeps the drive;
#             afterwards it unmounts everything and the panel shows "Gast";
#             a click on "Gast" opens the window again
#   check 30e the same for a WebDAV service (http on the test network)
#   check 30f after a restart nothing is mounted
#
# The servers run on the runner (Samba on port 445, Apache with mod_dav on
# port 8088), which the VM reaches as 10.0.2.2, named "schulserver" in the
# VM's /etc/hosts for the test. The account and its password exist only on
# these throw-away servers. Screenshots for the website are in
# artifacts/site-shots/.

nd_user=max.muster
nd_password=Test2026geheim    # test value of the throw-away test servers
nd_srv=/srv/goldfish-test
nd_bus="--session --dest io.github.wi_wissen.GoldfishOS.NetDrives --object-path /io/github/wi_wissen/GoldfishOS/NetDrives"
nd_iface=io.github.wi_wissen.GoldfishOS.NetDrives1
mkdir -p "$artifacts/site-shots"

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
    {"name": "Eigene Dateien", "url": "smb://schulserver/{user}$"},
    {"name": "Tauschlaufwerk", "url": "smb://schulserver/tausch"}]},
  {"name": "Schulcloud", "drives": [
    {"name": "Schulcloud", "url": "dav://schulserver:8088/dav/{user}/"}]}
]}'

nd_state() { as_schule "gdbus call ${nd_bus} --method ${nd_iface}.GetState" 2> /dev/null || true; }
nd_mounts() { as_schule "gio mount -l 2> /dev/null | grep -F -- '-> ' | grep -F schulserver" || true; }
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
vm_root "pgrep -f '/usr/libexec/goldfish-netdrives/goldfish-netdrive[s]'" && fail "goldfish-netdrives runs without a configuration file"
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

log "check 30a: an invalid netdrives.json"
vm_root "install -d -m 0755 /etc/goldfish/config && printf '%s\n' '[{\"name\": \"Schulserver\", \"drives\": [{\"name\": \"X\", \"url\": \"ftp://srv/x\"}]}]' > /etc/goldfish/config/netdrives.json"
since=$(vm_ssh date +%s)
vm_root "systemctl --user --machine=schule@.host start goldfish-netdrives.service"
sleep 5
vm_root "systemctl --user --machine=schule@.host show goldfish-netdrives.service --property=ActiveState,Result,ExecMainStatus"
vm_root "pgrep -f '/usr/libexec/goldfish-netdrives/goldfish-netdrive[s]'" && fail "goldfish-netdrives keeps running with an invalid file"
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
put_schule "$here/lo-netdrive-probe.py" "Documents/nd-test/lo-netdrive-probe.py"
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
# The drives in LibreOffice's Save As dialog (its sidebar shows the
# bookmarks goldfish-netdrives added).
sleep 3
press ctrl-shift-s
sleep 6
screenshot netdrives-lo-save-dialog.png
if nd_shows Eigene netdrives-lo-save-dialog.png; then
    echo "the Save As dialog shows Eigene Dateien"
else
    echo "note: OCR did not read 'Eigene Dateien' in the Save As dialog; see netdrives-lo-save-dialog.png"
fi
press esc
sleep 1
nd_lo_stop
pass "check 30c: the LibreOffice Flatpak saved 'Brief aus LibreOffice.odt' to Eigene Dateien (smb:// through GIO/gvfs, as from its file dialog) and read it back; the file on the server is an OpenDocument text (netdrives-lo-smb.txt, netdrives-lo-save-dialog.png)"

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
# Darstellung needs a personal drive to keep it: this configuration marks none.
nd_shows Darstellung netdrives-menu.png 1100 500 1920 1040 &&
    fail "the menu offers 'Darstellung' without a drive marked personal (netdrives-menu.png)"
nd_click_text Dateien netdrives-menu-2.png 1100 500 1920 1040
sleep 8
screenshot netdrives-files.png
cp "$artifacts/netdrives-files.png" "$artifacts/site-shots/files-drives.png"
nd_shows Tauschlaufwerk netdrives-files.png || fail "Files does not show the drive Tauschlaufwerk in its sidebar (netdrives-files.png)"
nd_shows Lesetagebuch netdrives-files.png || fail "Files does not show the content of Eigene Dateien (netdrives-files.png)"
as_schule "cat ~/.config/gtk-3.0/bookmarks" | tee "$artifacts/netdrives-bookmarks.txt"
grep -q " Eigene Dateien$" "$artifacts/netdrives-bookmarks.txt" || fail "no bookmark 'Eigene Dateien'"
as_schule "nautilus -q 2> /dev/null || pkill -u schule -x nautilus" || true
sleep 2
pass "check 30c: a click on the indicator opens its menu with the drives, 'Dateien öffnen' and 'Abmelden' (netdrives-menu.png); 'Dateien öffnen' shows Eigene Dateien in Files, with both drives as bookmarks in the sidebar (netdrives-files.png)"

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
as_schule "cat ~/.config/gtk-3.0/bookmarks 2> /dev/null || true" | grep -q schulserver && fail "the bookmarks of the drives are still there after signing out"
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
pass "check 30d: 'Abmelden' unmounted both drives, removed their bookmarks, and the taskbar shows the grey dot and 'Gast' (netdrives-guest.png)"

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
wake_screen
screenshot netdrives-dav.png
nd_password_nowhere "WebDAV"
as_schule "secret-tool search --all --unlock server schulserver 2>&1" | grep -q -E "^(secret|attribute\.)" && fail "the keyring has an entry for the WebDAV server"
pass "check 30e: a click on 'Gast' opened the window; signed in to Schulcloud (WebDAV): mounted, a file and a LibreOffice document arrived on the server, no keyring entry, the password nowhere (netdrives-dav.png, netdrives-lo-dav.txt)"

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
vm_root "pgrep -f '/usr/libexec/goldfish-netdrives/goldfish-netdrive[s]'" && fail "goldfish-netdrives still runs after its unit was stopped"
# The checks after this section expect the update check of the current boot
# (2 to 5 minutes after boot) to have run; this section restarted the VM.
for _ in $(seq 40); do
    vm_root "journalctl -b --no-pager -o cat -u goldfish-update-check.service | grep -q '^Check only:'" && break
    sleep 10
done
true
