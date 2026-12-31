#!/usr/bin/env bash
# Keeping files that were saved only in the shared account (goldfish-home-
# cleanup): off by default; on, the visible files of a session can be read by
# root and neither by admin nor by guest, also after a restart without a sign-out (the next
# script); too large a session and old ones are not there.
set -euo pipefail
source /repo/.github/test-reset/lib.sh

kept=/var/lib/goldfish/kept-files
config=/etc/goldfish/config
note="$home/Downloads/0 BITTE LESEN.txt"
rm -rf "$kept"

wait_cleaned() {
    for _ in $(seq 100); do
        [ -n "$(ls -A "$layers/old")" ] || [ "$(systemctl is-active goldfish-home-cleanup.service)" = activating ] || return 0
        sleep 0.1
    done
    fail "the old layer was not deleted"
}
bookmarks=/var/home/admin/.config/gtk-3.0/bookmarks
entry="admin://$kept Aufgehobene Dateien"
runuser -u admin -- bash -c 'mkdir -p ~/.config/gtk-3.0; echo "file:///var/home/admin/Own Mine" > ~/.config/gtk-3.0/bookmarks'

# --- off, as delivered
sign_in 'echo essay > ~/Downloads/essay.txt' || fail "guest cannot sign in"
sign_out
wait_cleaned
[ ! -e "$kept" ] || fail "files were kept although it is off"
grep -q aufgehoben "$note" && fail "the note says that files are kept"
pass "without the setting nothing is kept"

# --- on for the school (desktop.json): from the next session
mkdir -p "$config"
echo '{"version": 1, "keep_files": {"keep": "on", "session_mb": 5, "days": 14, "disk_percent": 10}}' > "$config/desktop.json"
sign_in 'echo essay > ~/Downloads/essay.txt'
sign_out
wait_cleaned
[ -z "$(ls -A "$kept")" ] || fail "a session was kept that had been told the opposite"
grep -q 'noch 14 Tage aufgehoben' "$note" || fail "the note does not say that files are kept"
grep -q '{days}' "$note" && fail "the note names no number"

# shellcheck disable=SC2016 # runs in the session
sign_in '
    cd ~
    echo essay > "Downloads/My essay.txt"
    mkdir -p "Downloads/Project/.git" "Downloads/Empty" Work
    echo part > Downloads/Project/part.txt
    echo x > Downloads/Project/.git/config
    echo home > "Work/in the home.txt"
    echo history > .var/app/history
    mkdir -p .hidden-folder; echo x > .hidden-folder/visible.txt; echo x > .hidden.txt
    ln -s /etc/shadow Downloads/shadow
    ln -s ../.var Downloads/browser
    mkfifo Downloads/pipe
    printf "#!/bin/sh\n" > Downloads/run.sh; chmod 6777 Downloads/run.sh
    setfacl -m u:guest:rwx Downloads/run.sh 2> /dev/null || true
    touch "Downloads/$(printf "a\nline")"
' || fail "guest cannot sign in"
before=$(date '+%Y-%m-%d %H.')
sign_out
wait_cleaned
[ "$(ls "$kept" | wc -l)" = 1 ] || fail "not exactly one session was kept: $(ls "$kept")"
session=$kept/$(ls "$kept")
[[ ${session##*/} =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}\ [0-9]{2}\.[0-9]{2}\ bis\ [0-9]{2}\.[0-9]{2}$ ]] || fail "the folder is called ${session##*/}"
[[ ${session##*/} == "$before"* ]] || fail "the folder ${session##*/} does not name the time"
got=$(cd "$session" && find . -type f -print0 | sort -z | tr '\n\0' '?\n')
want=$'./Downloads/My essay.txt\n./Downloads/Project/part.txt\n./Downloads/a?line\n./Downloads/run.sh\n./Work/in the home.txt'
[ "$got" = "$want" ] || fail "kept was: $got"
[ -z "$(find "$session" ! -type f ! -type d)" ] || fail "something else than files was kept"
[ -z "$(find "$session" -type f ! -perm 0600 -o -type d ! -perm 0700 -o ! -user root -o ! -group root)" ] || fail "wrong rights: $(ls -lR "$session")"
[ "$(cat "$session/Downloads/My essay.txt")" = essay ] || fail "root cannot read a kept file"
[ "$(stat -c %U:%a "$kept")" = root:700 ] || fail "the folder of the kept files is open"
[ "$(cat "$bookmarks")" = "file:///var/home/admin/Own Mine
$entry" ] || fail "the sidebar of admin's Files has: $(cat "$bookmarks")"
[ "$(stat -c %U "$bookmarks")" = admin ] || fail "the bookmarks are not admin's"
for command in "ls $kept" "cat '$session/Downloads/My essay.txt'" "$session/Downloads/run.sh"; do
    for user in guest admin; do
        runuser -u "$user" -- bash -c "$command" > /dev/null 2>&1 && fail "$user can: $command"
    done
done
pass "a session's visible files are kept under its time, for root only, and admin's Files has an entry for them; hidden files, the browser's, links and the note are not"

# --- a session without files leaves nothing, one that is too large neither
sign_in 'true'
sign_out
sign_in 'head -c 3000000 /dev/zero > ~/Downloads/a; head -c 3000000 /dev/zero > ~/Downloads/b; echo x > ~/Downloads/small'
sign_out
wait_cleaned
[ "$(ls "$kept" | wc -l)" = 1 ] || fail "a too large or empty session was kept: $(ls "$kept")"
# The browser's data does not count.
sign_in 'head -c 20000000 /dev/zero > ~/.var/app/cache; echo x > ~/Downloads/small'
sign_out
wait_cleaned
[ "$(ls "$kept" | wc -l)" = 2 ] || fail "hidden files counted for the limit"
pass "a session with more than its limit is not kept at all; hidden files do not count"

# --- time and room
touch -d '15 days ago' "$session"
systemctl start goldfish-home-cleanup.service
[ ! -e "$session" ] || fail "a session older than 14 days is still there"
[ "$(ls "$kept" | wc -l)" = 1 ] || fail "a newer session was deleted"
rm -rf "${kept:?}"/*
total=$(df --output=size --block-size=1M "$kept" | tail -n 1)
part=$((total * 4 / 100))
for number in 1 2 3; do
    mkdir "$kept/session $number"
    fallocate -l "${part}M" "$kept/session $number/file"
    touch -d "$((10 - number)) days ago" "$kept/session $number"
done
systemctl start goldfish-home-cleanup.service
[ "$(ls "$kept" | tr '\n' ,)" = "session 2,session 3," ] || fail "of three sessions with 4 % of the disk each these are left: $(ls "$kept")"
pass "old sessions go after their time, and the oldest when all together use more than their part of the disk"

# --- switched off again: nothing new, and the entry goes with the last file
echo '{"version": 1, "room": "r310", "number": "01", "keep_files": {"keep": "off"}}' > "$config/device.json"
sign_in 'echo x > ~/Downloads/x'
sign_out
wait_cleaned
[ "$(ls "$kept" | tr '\n' ,)" = "session 2,session 3," ] || fail "a session was kept although the device has it off"
rm -rf "${kept:?}"/*
systemctl start goldfish-home-cleanup.service
[ "$(cat "$bookmarks")" = "file:///var/home/admin/Own Mine" ] || fail "admin's Files still has the entry, or lost another: $(cat "$bookmarks")"
grep -q aufgehoben "$note" && fail "the note still says that files are kept"
pass "a device can have its own setting; switched off, nothing new is kept"

# --- for 50-keep-files-restart.sh: the device is switched off in a session
rm "$config/device.json"
sign_in 'true'
sign_out
sign_in 'echo unsaved > ~/Downloads/before-the-power-cut.txt; echo x > ~/.hidden'
cp -r "$config" /var/test-config
sync
