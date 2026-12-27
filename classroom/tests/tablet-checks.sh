# shellcheck shell=bash disable=SC2015,SC2154 # sourced by in-container.sh: pass, fail, out, src
# Tablets with Android in the app Klassenraum (app-tablet.py: made-up
# devices, one of them a tablet) and what a device offers
# (features-test.py). Sourced by in-container.sh after the other checks.

echo "== what a device offers, reset and kiosk (features-test.py)"
if python3 "$src/classroom/tests/features-test.py" > "$out/features-test.txt" 2>&1; then
    grep "^PASS" "$out/features-test.txt"
else
    cat "$out/features-test.txt"; fail "features-test.py ($out/features-test.txt)"
fi

echo "== a tablet with Android in the room (app-tablet.py, about 20 seconds)"
printf '%s\n' 'echo r204-lehrer > /proc/sys/kernel/hostname' \
    "exec env LANG=de_DE.UTF-8 OUT=$out GOLDFISH_CLASSROOM_TEST_STATE=/tmp/app-state8.json python3 $src/classroom/tests/app-tablet.py \"\$1\"" \
    > /tmp/app8.sh
for run in tablet none keeps; do
    XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/1000} WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-wayland-0} timeout 60 unshare --uts sh /tmp/app8.sh "$run" \
        > "$out/tablet-app-$run.txt" 2>> "$out/tablet-app.log" || true
done
tcheck() { # run step condition text (Python: s the state, d the devices, t the tablet's menu, l a laptop's)
    if python3 -c "
import json, sys
line = next(line for line in open(sys.argv[1]) if line.startswith('STEP ' + sys.argv[2] + ' '))
s = json.loads(line.split(' ', 2)[2]); d = s['devices']; t = s['tablet_menu']; l = s['laptop_menu']
sys.exit(0 if ($3) else 1)" "$out/tablet-app-$1.txt" "$2" 2>> "$out/tablet-app.log"; then
        pass "tablet: $4"
    else
        fail "tablet: $4 ($out/tablet-app-$1.txt, $out/tablet-app.log)"
    fi
}
tcheck tablet start "'Ausschalten' not in t and 'Einschalten' not in t and {'Ansehen', 'Steuern', 'Sperren', 'Webfilter', 'Neu starten', 'Zurücksetzen', 'Apps einschränken …', 'Einschränkung beenden'} <= set(t)" \
    "its menu has Zurücksetzen and Apps einschränken, but no Ausschalten and Einschalten"
tcheck tablet start "{'Ausschalten', 'Einschalten', 'Neu starten'} <= set(l) and not {'Zurücksetzen', 'Apps einschränken …'} & set(l)" \
    "a laptop's menu is as before"
tcheck tablet start "s['sidebar']['tablets'] and 'Alle Tablets zurücksetzen' in s['devices_menu']" \
    "the pane and the menu Geräte have entries for all tablets ($out/tablet-room.png)"
tcheck tablet own "s['sent'] == [['r204-04', {'cmd': 'kiosk', 'packages': ['org.example.maths'], 'addresses': ['https://anton.example'], 'minutes': 60}]] and d['r204-04']['restricted'] == 'Mathe, ANTON' and s['kiosk_mark'] and not s['kiosk_label']" \
    "an own choice of an app and a website for 60 minutes, with a mark on its tile ($out/tablet-kiosk.png)"
tcheck tablet home "s['sent'] == [['r204-04', {'cmd': 'kiosk', 'home': True, 'minutes': 60}]] and s['kiosk_label'] == 'Nur Startseite'" \
    "only the start page"
tcheck tablet empty "s['sent'] == [['r204-04', {'cmd': 'kiosk', 'set': 'Leer', 'minutes': 60}]] and not s['kiosk_mark'] and any('Nicht eingeschränkt' in x and 'r204-04' in x for x in s['toasts'])" \
    "a list of which the tablet has nothing: the teacher hears that it is not restricted"
tcheck tablet kiosk "s['sent'] == [['r204-04', {'cmd': 'kiosk', 'set': 'Klassenarbeit', 'minutes': 60}]] and s['kiosk_mark'] and s['kiosk_label'] == 'Klassenarbeit'" \
    "a list of the school, for all tablets, with its name on the tile ($out/tablet-in-kiosk.png)"
tcheck tablet kioskend "s['sent'] == [['r204-04', {'cmd': 'kiosk', 'packages': []}]] and not d['r204-04']['restricted'] and not s['kiosk_mark'] and not s['kiosk_label']" \
    "Einschränkung beenden"
tcheck tablet reset "s['sent'] == [['r204-04', {'cmd': 'reset'}]] and any('zurückgesetzt' in x for x in s['toasts'])" \
    "Zurücksetzen after a question ($out/tablet-reset.png)"
tcheck tablet all "s['sent'] == [['r204-04', {'cmd': 'reset'}]]" \
    "Alle Tablets zurücksetzen reaches the tablet only"
tcheck tablet control "s['view']['control_enabled'] and s['view']['mode'] == 'control' and s['tile_control']" \
    "Steuern in its large view"
tcheck tablet private "not s['view']['control_enabled'] and s['view']['mode'] == 'watch' and not s['tile_control'] and 'Geräte-Einrichtung ist offen' in s['live_text']" \
    "its device setup is open: the large view says so, Steuern ends ($out/tablet-private.png)"
tcheck tablet public "s['view']['control_enabled'] and s['tile_control'] and 'Einrichtung' not in s['live_text']" \
    "the device setup is closed: Steuern is offered again"
tcheck tablet less "s['sent'] and 'r204-04' not in [x[0] for x in s['sent']] and s['sidebar']['switches']['storage'] and not d['r204-04']['storage'] and t == ['Ansehen', '|', 'Sperren', 'Entsperren'] and not s['sidebar']['tablets']" \
    "a device that offers only the lock: the rest is hidden and not sent"
tcheck tablet view "s['view']['menu'] == [] and not s['view']['control_enabled']" \
    "its large view offers neither Steuern nor more"
tcheck tablet off "len(s['sent']) == 6 and 'r204-04' not in [x[0] for x in s['sent']]" \
    "Alle Geräte ausschalten reaches the others only"
tcheck none start "s['tablet_menu'] == s['laptop_menu'] and 'Ausschalten' in t and not s['sidebar']['tablets'] and 'Alle Tablets zurücksetzen' not in s['devices_menu']" \
    "a room without tablets is as before"
tcheck keeps adopted "s['sent'] == [] and d['r204-04']['internet']" \
    "a tablet that keeps its blocks comes with one: it stays"
tcheck keeps lifted-elsewhere "s['sent'] == []" \
    "somebody else has lifted it: it is not put back"
tcheck keeps missed-off "s['sent'] == [['r204-04', {'cmd': 'internet', 'on': False}]] and any('Internetsperre aufgehoben' in x for x in s['toasts'])" \
    "it was off while the room's switch was switched off: it is told"
tcheck keeps newer-on "s['sent'] == []" \
    "switched on by somebody else after that: it stays"
tcheck keeps latecomer "s['sent'] == [['r204-04', {'cmd': 'media', 'on': True}]]" \
    "it comes while the room's switch is on, and nobody has changed it there: it is blocked"
tcheck keeps lifted-later "s['sent'] == []" \
    "lifted by somebody else after that: it is not blocked again"
tcheck keeps kiosk-missed "s['sent'] == [['r204-04', {'cmd': 'kiosk', 'packages': []}]]" \
    "it missed the end of the restriction: it is told"
tcheck keeps kiosk-newer "s['sent'] == []" \
    "restricted by somebody else after that: it stays"
tcheck keeps forgets "s['sent'] == [['r204-04', {'cmd': 'media', 'on': True}]]" \
    "a tablet that forgets its blocks gets them back, as before"
