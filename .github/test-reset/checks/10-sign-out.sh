#!/usr/bin/env bash
# Signing out: files, programs, a planted service and the device's settings
# are reset, without a restart, and the account can sign in again.
set -euo pipefail
source /repo/.github/test-reset/lib.sh

boot_id=$(cat /proc/sys/kernel/random/boot_id)
note="$home/Downloads/0 BITTE LESEN.txt"

# --- after the start
[ "$(findmnt --noheadings --output FSTYPE --mountpoint "$home")" = overlay ] || fail "the home is no overlay"
[ "$(stat -c '%U %a' "$home")" = "guest 700" ] || fail "the home has the wrong owner or mode"
[ "$(find "$home" ! -user guest | wc -l)" = 0 ] || fail "files in the home do not belong to guest"
[ "$(stat -c '%U %a' "$layers")" = "root 700" ] || fail "the layers are not private to root"
[ -f "$note" ] || fail "no note in Downloads"
jq -e '.["flutter.ls_alias"] == "r310-01"' \
    "$home/.var/app/org.localsend.localsend_app/data/org.localsend.localsend_app/shared_preferences.json" > /dev/null || fail "LocalSend has no name"
# Only what depends on the device is in the layer, not the template.
[ "$(du -sm "$layers/current/files" | cut -f 1)" -lt 2 ] || fail "the template was copied into the layer"
umount "$home"
runuser -u guest -- touch "$home/x" 2> /dev/null && fail "guest can write below the overlay"
mount -t overlay goldfish-home -o "lowerdir=$(echo "$layers"/template-*),upperdir=$layers/current/files,workdir=$layers/current/work,redirect_dir=on" "$home"
pass "after the start the home is an empty layer over the template"

may_sign_in guest || fail "guest cannot sign in after the start"

# --- a session that leaves things behind
# shellcheck disable=SC2016 # runs in the session
sign_in '
    cd ~
    echo secret > Downloads/essay.txt
    echo secret > .hidden
    mv .var/app apps-renamed
    rm .bashrc "Downloads/0 BITTE LESEN.txt"
    echo planted > .bash_profile
    echo x > /tmp/of-guest; echo x > /var/tmp/of-guest; echo x > /dev/shm/of-guest
    # A program that does not end when it is asked, in the session ...
    setsid bash -c "trap \"\" TERM HUP INT; exec -a stubborn-in-session python3 -c \"import signal,time
for s in (1,2,15): signal.signal(s, signal.SIG_IGN)
time.sleep(600)\"" &
    # ... and a service of the user manager that starts again and again.
    mkdir -p .config/systemd/user
    printf "[Service]\nExecStart=/usr/bin/python3 -c \"import signal,time; signal.signal(15, signal.SIG_IGN); time.sleep(601)\"\nRestart=always\nRestartSec=1\nTimeoutStopSec=300\n" > .config/systemd/user/planted.service
    for _ in $(seq 100); do [ -S $XDG_RUNTIME_DIR/systemd/private ] && break; sleep 0.1; done
    systemctl --user daemon-reload
    systemctl --user start planted.service
' || fail "guest could not sign in"
[ "$(systemctl is-active goldfish-guest-session.service)" = active ] || fail "goldfish-guest-session.service does not run in a session"
pgrep -u guest -f 'time.sleep\(601\)' > /dev/null || fail "the planted service does not run (nothing to test)"
pgrep -u guest -f 'time.sleep\(600\)' > /dev/null || fail "the stubborn program does not run (nothing to test)"
[ -d "$home/apps-renamed/org.mozilla.firefox" ] || fail "a folder of the template could not be renamed"

# Things guest can change on the device.
# (guest's own rights are checked in the VM test; here root makes the same files.)
nmcli connection add type dummy ifname gfdummy con-name of-guest connection.permissions user:guest > /dev/null
nmcli connection add type dummy ifname gfdummy2 con-name of-root > /dev/null
nmcli networking off
busctl call org.freedesktop.Accounts /org/freedesktop/Accounts/User1000 org.freedesktop.Accounts.User SetRealName s "Somebody Else"
busctl call org.freedesktop.Accounts /org/freedesktop/Accounts/User1000 org.freedesktop.Accounts.User SetLanguage s fr_FR.UTF-8
mkdir -p /var/lib/bluetooth/00:11:22:33:44:55/66:77:88:99:AA:BB
touch /var/lib/bluetooth/00:11:22:33:44:55/settings
lpadmin -p test-printer -E -v file:///dev/null -m raw 2> /dev/null || true
cupsdisable test-printer
job=$(runuser -u guest -- lp -d test-printer /etc/os-release | grep -o 'test-printer-[0-9]*')
job_admin=$(runuser -u admin -- lp -d test-printer /etc/os-release | grep -o 'test-printer-[0-9]*')
lpstat -o | grep -q "^$job " || fail "no print job waits (nothing to test)"
truncate --size 20M /tmp/stick.img
mkfs.xfs -q /tmp/stick.img 2> /dev/null || mkfs.ext4 -q /tmp/stick.img
mkdir -p "/run/media/guest/A stick"
mount -o loop /tmp/stick.img "/run/media/guest/A stick"
# A program of the system that has a file of the old home open.
exec 7< "$home/Downloads/essay.txt"
touch /var/tmp/of-root /tmp/of-root

# --- in the session the account cannot sign in a second time
login_screen guest | grep -q 'message: „Gast“ wird noch abgemeldet' || fail "the login screen does not say why guest is refused"
may_sign_in guest && fail "guest can sign in a second time"
may_sign_in admin || fail "admin cannot sign in while guest is signed in"
pass "during the session the login screen refuses a second sign-in of guest, with a text, and lets admin in"

sign_out
[ "$(cat /proc/sys/kernel/random/boot_id)" = "$boot_id" ] || fail "the device restarted"
[ "$(systemctl show --property=Result --value goldfish-guest-session.service)" = success ] || fail "the reset failed"
pgrep -u guest && fail "programs of guest are still running"
[ ! -e /sys/fs/cgroup/user.slice/user-1000.slice ] || fail "guest's processes are still there"
[ "$(systemctl is-active user@1000.service)" != active ] || fail "guest's user manager still runs"
for path in "$home/Downloads/essay.txt" "$home/.hidden" "$home/apps-renamed" "$home/.config/systemd" \
    /tmp/of-guest /var/tmp/of-guest /dev/shm/of-guest /var/lib/bluetooth/00:11:22:33:44:55/66:77:88:99:AA:BB \
    /var/lib/bluetooth/00:11:22:33:44:55/settings; do
    [ ! -e "$path" ] || fail "${path} is still there"
done
[ -f "$note" ] && [ -f "$home/.bashrc" ] && [ -d "$home/.var/app/org.mozilla.firefox" ] || fail "the new home is not complete"
grep -q planted "$home/.bash_profile" && fail "a changed file of the template stayed changed"
[ -e /var/tmp/of-root ] && [ -e /tmp/of-root ] || fail "files of root were removed"
exec 7<&-
pass "after signing out the programs, the planted service, the files and the changes to the template are gone, without a restart"

nmcli --terse --fields NAME connection | grep -qx of-guest && fail "guest's network connection is still there"
nmcli --terse --fields NAME connection | grep -qx of-root || fail "the device's network connection is gone"
[ "$(nmcli networking)" = enabled ] || fail "the network is still switched off"
[ "$(getent passwd guest | cut -d: -f5)" = Gast ] || fail "the name on the screen was not restored"
[ "$(busctl get-property org.freedesktop.Accounts /org/freedesktop/Accounts/User1000 org.freedesktop.Accounts.User Language)" = 's ""' ] ||
    fail "the language was not reset"
lpstat -o | grep -q "^$job " && fail "guest's print job still waits"
lpstat -o | grep -q "^$job_admin " || fail "the print job of another account was cancelled"
findmnt "/run/media/guest/A stick" > /dev/null && fail "the USB stick is still mounted"
# The only warning is the one about the file this script had open.
[ "$(journalctl -b -u goldfish-guest-session.service -o cat | grep '^Warning')" = "Warning: ${home} is in use, detaching it." ] ||
    fail "the reset warned (see the journal)"
pass "the network, the print queue, the USB stick and the account's settings are reset; those of others stay"

for _ in $(seq 50); do [ -n "$(ls -A "$layers/old")" ] || break; sleep 0.2; done
[ -z "$(ls -A "$layers/old")" ] || fail "the old layer was not deleted"

# --- the next user
may_sign_in guest || fail "guest cannot sign in after the reset: $(login_screen guest)"
sign_in 'true' || fail "guest could not sign in again"
sign_out
may_sign_in guest || fail "guest cannot sign in after the second reset"
pass "guest can sign in again, twice in a row"
cancel -a -x
lpadmin -x test-printer
nmcli connection delete of-root > /dev/null
