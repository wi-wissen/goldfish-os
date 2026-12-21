# shellcheck shell=bash disable=SC2015,SC2154 # sourced by in-container.sh: pass, fail, out, src
# The app Klassenraum through what happens in a classroom besides the plain
# commands (app-rejoin.py): a hard power off and the device's return (it is
# found again and locked and blocked again), "Meine Dateien"'s user on the
# tile, a minimised window (no pictures, no "Fernansicht aktiv"), a sign
# as a desktop notification, the large view and the overview, standby.
# Sourced by in-container.sh after the other checks.

echo "== rejoin, minimised, standby (app-rejoin.py, about 2 minutes)"
printf '%s\n' 'echo r204-lehrer > /proc/sys/kernel/hostname' \
    "exec env GOLDFISH_CLASSROOM_TEST_STATE=/tmp/app-state3.json python3 $src/classroom/tests/app-rejoin.py" > /tmp/app3.sh
XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 timeout 300 unshare --uts sh /tmp/app3.sh \
    > "$out/rejoin-app.txt" 2> "$out/rejoin-app.log" || true
nft delete table inet gftest 2> /dev/null || true
pgrep -f goldfish-classroomd > /dev/null || ($libexec/goldfish-classroomd >> "$out/daemon.log" 2>&1 &)
rstep() { grep "^STEP $1 " "$out/rejoin-app.txt" | head -n 1 | cut -d ' ' -f 3-; }
rcheck() { # step condition text
    if python3 -c "import json, sys; s = json.loads(sys.argv[1]); d = s['devices'].get('r204-07', {}); p = s['probe']; sys.exit(0 if ($2) else 1)" "$(rstep "$1")" 2> /dev/null; then
        pass "app: $3"
    else
        fail "app: $3: $(rstep "$1" | cut -c 1-600) ($out/rejoin-app.txt, $out/rejoin-app.log)"
    fi
}
rcheck locked "d['locked'] and d['internet'] and d['drives'] and d['localsend'] and s['switch_locked']" \
    "\"Alle sperren\" and three switches: r204-07 locked and blocked"
rcheck off "p['noticed'] is not None and p['noticed'] <= 25 and d['connection'] != 'connected'" \
    "hard power off (half-open connection, no goodbye): the app notices it within 25 s"
rcheck rejoined "p['back'] is not None and p['back'] <= 30 and p['locked'] and p['internet'] and p['drives'] and p['localsend'] and d['mark'] == 'restarted' and any('locked again' in t and 'internet' in t and 'drives' in t and 'LocalSend' in t for t in s['notifications'])" \
    "after the hard power off the device is found again without a new Avahi event, marked restarted, and locked, internet, drives and LocalSend are put back, announced as a desktop notification"
rcheck user "d['user'] == 'anna'" "the user signed in to \"Meine Dateien\" shows on the tile"
rcheck hidden "p['viewed_before'] and p['stopped'] is not None and not p['viewed'] and p['connected'] and not p['capture'] and d['pictures'] is False" \
    "minimised: no pictures (no capture agent), Viewed false (no \"Fernansicht aktiv\"), still connected"
rcheck signhidden "any('Question' in n or 'Frage' in n for n in s['notifications'])" \
    "a sign raised while the window is minimised comes as a desktop notification"
rcheck shown "p['resumed'] is not None and p['viewed']" "restored: pictures and \"Fernansicht aktiv\" again"
rcheck viewopen "p['viewed'] and d['pictures'] is False and s['view']['updates'] > 0" \
    "large view open: no overview pictures for the room, the device in the large view stays viewed"
rcheck asleep "p['asleep'] is not None and p['asleep'] <= 5 and not d['picture']" \
    "standby (PrepareForSleep): the tile says \"Bereitschaft\" at once, no stale picture"
rcheck awake "p['awake'] is not None and d['connection'] == 'connected'" "woken up: the device is back in the room"
echo "INFO: a real minimise is seen by the app: $(rstep minimize | python3 -c 'import json, sys; print(json.load(sys.stdin)["probe"])' 2>&1)"
