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

echo "== the root helper ends with its connections (signout-test.py)"
python3 "$src/classroom/tests/signout-test.py" || fail "signout-test.py"

echo "== a tablet with Android in the room (app-tablet.py, about 20 seconds)"
printf '%s\n' 'echo r204-lehrer > /proc/sys/kernel/hostname' \
    "exec env LANG=de_DE.UTF-8 OUT=$out GOLDFISH_CLASSROOM_TEST_STATE=/tmp/app-state8.json python3 $src/classroom/tests/app-tablet.py \"\$1\"" \
    > /tmp/app8.sh
for run in tablet none; do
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
tcheck tablet own "s['kiosk_list'] == [['ANTON', True], ['Mathe', False], ['Textverarbeitung', True]] and s['asked'] == [['r204-04', {'cmd': 'kiosk-icons', 'packages': ['org.example.maths', 'org.example.text'], 'addresses': ['https://anton.example']}]]" \
    "apps and websites in one list by name, with the icons the tablet has"
tcheck tablet website "s['sent'] == [['r204-04', {'cmd': 'kiosk', 'packages': [], 'addresses': ['https://anton.example'], 'minutes': 60}]] and d['r204-04']['restricted'] == 'ANTON' and s['kiosk_mark']" \
    "a single website and no app ($out/tablet-website.png)"
tcheck tablet website "s['asked'] and all(x[1]['packages'] == ['org.example.maths'] and not x[1]['addresses'] for x in s['asked']) and s['kiosk_list'][0] == ['ANTON', True]" \
    "an icon it knows is not asked for again"
tcheck tablet home "s['sent'] == [['r204-04', {'cmd': 'kiosk', 'home': True, 'minutes': 60}]] and s['kiosk_label'] == 'Nur Startseite'" \
    "only the start page"
tcheck tablet empty "s['sent'] == [['r204-04', {'cmd': 'kiosk', 'set': 'Leer', 'minutes': 60}]] and not s['kiosk_mark'] and any('Nicht eingeschränkt' in x and 'r204-04' in x for x in s['toasts'])" \
    "a list of which the tablet has nothing: the teacher hears that it is not restricted"
tcheck tablet kiosk "s['sent'] == [['r204-04', {'cmd': 'kiosk', 'set': 'Klassenarbeit', 'minutes': 60}]] and s['kiosk_mark'] and s['kiosk_label'] == 'Klassenarbeit'" \
    "a list of the school, for all tablets, with its name on the tile ($out/tablet-in-kiosk.png)"
tcheck tablet restarted "s['sent'] == [['r204-04', {'cmd': 'kiosk', 'set': 'Klassenarbeit', 'minutes': 59}]] and any('Apps wieder eingeschränkt' in x for x in s['toasts'])" \
    "after a restart it is restricted again, for the time that is left"
tcheck tablet lifted "s['sent'] == []" \
    "lifted by somebody else before the restart: it is not put back"
tcheck tablet kioskend "s['sent'] == [['r204-04', {'cmd': 'kiosk', 'packages': []}]] and not d['r204-04']['restricted'] and not s['kiosk_mark'] and not s['kiosk_label']" \
    "Einschränkung beenden"
tcheck tablet reset "s['sent'] == [['r204-04', {'cmd': 'reset'}]] and any('zurückgesetzt' in x for x in s['toasts'])" \
    "Zurücksetzen after a question ($out/tablet-reset.png)"
tcheck tablet all "s['sent'] == [['r204-04', {'cmd': 'reset'}]]" \
    "Alle Tablets zurücksetzen reaches the tablet only"
tcheck tablet gap "'Datei' in s['gap'] and any('nicht vollständig gesperrt' in x and 'r204-04' in x for x in s['toasts'])" \
    "a tablet that cannot stop Android's app for files: a warning on its tile and a message ($out/tablet-gap.png)"
tcheck tablet gap "s['files_hint']" \
    "the dialog says what is missing without Meine Dateien ($out/tablet-files-hint.png)"
tcheck tablet gapnew "not s['files_hint'] and s['gap']" \
    "not with it chosen; a reason this app does not know still warns"
tcheck tablet gapless "s['gap'] == ''" \
    "the warning goes with the restriction"
tcheck tablet old0 "s['kiosk_list'] == [['Mathe', False]] and s['asked'] == [] and s['sent'] == [['r204-04', {'cmd': 'kiosk', 'packages': ['org.example.maths'], 'minutes': 60}]]" \
    "an older tablet, which knows only apps: the dialog has only them, and the command is the one from before"
tcheck tablet oldset "s['sent'] == []" \
    "and it is never sent a list: it would take it for the end"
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
