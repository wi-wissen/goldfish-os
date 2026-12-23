# shellcheck shell=bash disable=SC2015,SC2086,SC2154 # sourced by in-container.sh: pass, fail, peer, prop, schule, bus, out, src, shell_probe, shell_shows
# The large view and stage 2 together, in the container: what the pupil's
# indicator shows in each combination (viewed, controlled, internet blocked,
# drives locked, locked), and that "Melden" stays in its menu while the
# device is controlled. Sourced by in-container.sh after liveview-test.sh
# and stage2-checks.sh (it uses their helpers).

signs='["Frage", "Daumen hoch", "Daumen runter", "Fertig", "Pause", "Bitte langsamer", "Bitte schneller"]'

echo "== together: controlled, blocked, Melden, lock"
# One controlling device: blocks, then a large view in mode control, then
# lock and unlock while it controls.
peer combo 'send:{"cmd":"internet","on":true}' 'send:{"cmd":"drives","on":true}' \
    'send:{"cmd":"localsend","on":true}' wait:16 lock wait:5 unlock \
    wait:5 'send:{"cmd":"internet","on":false}' 'send:{"cmd":"drives","on":false}' \
    'send:{"cmd":"localsend","on":false}' 'send:{"cmd":"clear-sign"}' wait:3 &
combo=$!
sleep 4
shell_shows 8 "p['indicator'] and 'Fernansicht aktiv' in p['indicator'] and not p['controlled'] and [b['text'] for b in p['blocks']] == ['Internet gesperrt', 'Netzlaufwerke gesperrt', 'LocalSend gesperrt'] and [b['icon'] for b in p['blocks']] == p['block_icons'] and p['blocks_placed'] and p['block_icons'] == ['network-offline-symbolic', 'io.github.wi_wissen.GoldfishOS.Classroom-drives-locked-symbolic', 'io.github.wi_wissen.GoldfishOS.Classroom-localsend-locked-symbolic']" &&
    pass "viewed, internet, drives and LocalSend blocked: \"Fernansicht aktiv\"; the three blocks as icons in Quick Settings' indicators (internet, drives and LocalSend struck through) and named in rows at the top of its menu" ||
    fail "viewed and blocked: $(cat $shell_probe)"
python3 "$src/classroom/tests/rfb-probe.py" client "$out/school_key" r204-07 47100 control 18 "$out/combo-control" \
    > "$out/combo-control.txt" 2>&1 &
control=$!
if shell_shows 10 "p['indicator'] and 'Fernsteuerung aktiv' in p['indicator'] and p['controlled'] and [b['text'] for b in p['blocks']] == ['Internet gesperrt', 'Netzlaufwerke gesperrt', 'LocalSend gesperrt'] and [b['icon'] for b in p['blocks']] == p['block_icons'] and p['block_icons'] == ['network-offline-symbolic', 'io.github.wi_wissen.GoldfishOS.Classroom-drives-locked-symbolic', 'io.github.wi_wissen.GoldfishOS.Classroom-localsend-locked-symbolic']"; then
    pass "controlled, internet, drives and LocalSend blocked: the orange \"Fernsteuerung aktiv\"; the three blocks as white icons among the system indicators and the rows \"Internet gesperrt\", \"Netzlaufwerke gesperrt\" and \"LocalSend gesperrt\" with the same icons at the top of Quick Settings"
else
    fail "controlled and blocked: $(cat $shell_probe)"
fi
raised=$(schule busctl call $bus SetSign s question 2>&1 || true)
touch /tmp/goldfish-shell-probe-open
if shell_shows 6 "p['open'] and p['controlled'] and [i['text'] for i in p['menu']][:1] == ['Melden'] and [i['text'] for i in p['menu']][1:] == $signs and any(i['text'] == 'Frage' and i['ornament'] == 2 for i in p['menu'])"; then
    pass "controlled: the menu of \"Fernsteuerung aktiv\" has \"Melden\" (no blocks); a sign raised meanwhile is checked ($raised)"
else
    fail "the menu while controlled: $(cat $shell_probe) (SetSign: $raised)"
fi
cp $shell_probe "$out/combo-menu.json"
rm -f /tmp/goldfish-shell-probe-open
# The lock comes first: the control ends while it lasts.
for _ in $(seq 30); do [ "$(prop Locked)" = "b true" ] && break; sleep 0.5; done
sleep 2
locked_controlled=$(prop Controlled)
locked_shell=$(cat $shell_probe)
[ "$(prop Locked)" = "b true" ] && [ "$locked_controlled" = "b false" ] &&
    python3 -c "import json, sys; p = json.loads(sys.argv[1]); sys.exit(0 if 'Fernansicht aktiv' in p['indicator'] and not p['controlled'] else 1)" "$locked_shell" &&
    pass "locked while controlled: the lock wins (Controlled false, the indicator under the cover says \"Fernansicht aktiv\")" ||
    fail "locked while controlled: Locked $(prop Locked), Controlled $locked_controlled, $locked_shell"
for _ in $(seq 30); do [ "$(prop Locked)" = "b false" ] && break; sleep 0.5; done
shell_shows 8 "p['indicator'] and 'Fernsteuerung aktiv' in p['indicator'] and p['controlled']" &&
    pass "unlocked: the view controls again (\"Fernsteuerung aktiv\")" ||
    fail "after unlocking: Controlled $(prop Controlled), $(cat $shell_probe)"
wait $control || true
wait $combo || true
shell_shows 8 "p['indicator'] is None and not p['blocks']" && [ "$(prop Sign)" = 's ""' ] &&
    [ "$(prop InternetBlocked)" = "b false" ] && [ "$(prop DrivesLocked)" = "b false" ] && [ "$(prop LocalSendBlocked)" = "b false" ] &&
    pass "afterwards: no indicator, no block, no sign" ||
    fail "afterwards: $(cat $shell_probe), Sign $(prop Sign), internet $(prop InternetBlocked), drives $(prop DrivesLocked)"

echo "== the app's menus"
# Read from the app's test hook: the tile's menu and "Geräte" (the first
# app run) and the large view's menu (the run with "Steuern").
menus=$(python3 - "$out/app-state.json" "$out/app-control.txt" <<'PY'
import json, sys
state = json.load(open(sys.argv[1]))
view = json.loads(open(sys.argv[2]).read().strip().splitlines()[-1]).get("view") or {}
en = {"tile": ["View", "Control", "|", "Lock", "Unlock", "|", "Internet blocked", "Web filter", "Network drives locked", "LocalSend blocked", "USB sticks blocked", "Media devices blocked", "|",
               "Show screen", "Show in a window", "Stop showing", "|", "Remove sign", "|", "Switch on", "Restart", "Switch off"],
      "devices": ["[locked-switch]", "[internet-switch]", "[webfilter-switch]", "[drives-switch]", "[localsend-switch]", "[storage-switch]", "[media-switch]", "|", "Show screen", "Show in a window",
                  "Stop showing", "|", "Remove all signs", "|", "Switch on all devices", "Restart all devices", "Switch off all devices"],
      "switches": ["Screens locked", "Internet blocked", "Web filter", "Network drives locked", "LocalSend blocked", "USB sticks blocked", "Media devices blocked"],
      "view": ["Internet blocked", "Web filter", "Network drives locked", "LocalSend blocked", "USB sticks blocked", "Media devices blocked", "|", "Show screen", "Show in a window", "Stop showing", "|",
               "Remove sign", "|", "Switch on", "Restart", "Switch off"]}
de = {"tile": ["Ansehen", "Steuern", "|", "Sperren", "Entsperren", "|", "Internet gesperrt", "Webfilter", "Netzlaufwerke gesperrt", "LocalSend gesperrt", "USB-Sticks gesperrt", "Mediengeräte gesperrt",
               "|", "Bildschirm zeigen", "Im Fenster zeigen", "Zeigen beenden", "|", "Meldung entfernen", "|", "Einschalten", "Neu starten", "Ausschalten"],
      "devices": ["[locked-switch]", "[internet-switch]", "[webfilter-switch]", "[drives-switch]", "[localsend-switch]", "[storage-switch]", "[media-switch]", "|", "Bildschirm zeigen", "Im Fenster zeigen",
                  "Zeigen beenden", "|", "Alle Meldungen entfernen", "|", "Alle Geräte einschalten", "Alle Geräte neu starten", "Alle Geräte ausschalten"],
      "switches": ["Bildschirme gesperrt", "Internet gesperrt", "Webfilter", "Netzlaufwerke gesperrt", "LocalSend gesperrt", "USB-Sticks gesperrt", "Mediengeräte gesperrt"],
      "view": ["Internet gesperrt", "Webfilter", "Netzlaufwerke gesperrt", "LocalSend gesperrt", "USB-Sticks gesperrt", "Mediengeräte gesperrt", "|", "Bildschirm zeigen", "Im Fenster zeigen", "Zeigen beenden", "|",
               "Meldung entfernen", "|", "Einschalten",
               "Neu starten", "Ausschalten"]}
got = {"tile": state["menus"]["tile"], "devices": state["menus"]["devices"], "switches": state["menus"]["switches"],
       "view": view.get("menu")}
print("ok" if got in (en, de) and view.get("control_enabled") else json.dumps(got))
PY
)
[ "$menus" = ok ] &&
    pass "app: the tile's menu (view, control, lock, blocks, sign, power), \"Geräte\" (switches, signs, power) and the large view's menu (blocks, sign, power) in that order" ||
    fail "app menus: $menus"
