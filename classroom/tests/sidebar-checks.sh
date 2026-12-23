# shellcheck shell=bash disable=SC2015,SC2154 # sourced by in-container.sh: pass, fail, out, src
# The pane "Alle Geräte" of the app Klassenraum (app-sidebar.py, eight
# made-up devices, seven of them connected): its switches set every device, the count "N von M" of
# the devices that differ, the menu "Geräte" while the pane is hidden or the
# window narrow. Sourced by in-container.sh after the other checks.

echo "== the pane Alle Geräte (app-sidebar.py, about 30 seconds)"
printf '%s\n' 'echo r204-lehrer > /proc/sys/kernel/hostname' \
    "exec env LANG=de_DE.UTF-8 GOLDFISH_CLASSROOM_TEST_STATE=/tmp/app-state7.json python3 $src/classroom/tests/app-sidebar.py \"\$1\"" \
    > /tmp/app7.sh
for run in wide narrow; do
    XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 timeout 120 unshare --uts sh /tmp/app7.sh "$run" \
        >> "$out/sidebar-app.txt" 2>> "$out/sidebar-app.log" || true
done
sstep() { grep "^STEP $1 " "$out/sidebar-app.txt" | head -n 1 | cut -d ' ' -f 3-; }
scheck() { # step condition text (Python: s the state, b the pane, d the devices, all(KEY) every device has KEY)
    if python3 -c "
import json, sys
s = json.loads(sys.argv[1]); b = s['sidebar']; d = [x for x in s['devices'].values() if x['connection'] == 'connected']
def every(key): return all(x[key] for x in d)
def none(key): return not any(x[key] for x in d)
sys.exit(0 if ($2) else 1)" "$(sstep "$1")" 2> /dev/null; then
        pass "pane Alle Geräte: $3"
    else
        fail "pane Alle Geräte: $3: $(sstep "$1" | python3 -c 'import json, sys; s = json.load(sys.stdin); print(s["sidebar"], s["tiles"])' 2>&1 | cut -c 1-700) ($out/sidebar-app.txt, $out/sidebar-app.log)"
    fi
}
scheck wide "b['shown'] and b['toggle'] and not b['devices_button'] and b['counts'] == {'locked': '1 von 7', 'internet': '', 'webfilter': '2 von 7', 'drives': '4 von 7', 'localsend': '2 von 7', 'storage': '2 von 7', 'media': '2 von 7'} and b['switches'] == {'locked': False, 'internet': True, 'webfilter': False, 'drives': False, 'localsend': False, 'storage': False, 'media': False} and b['webfilter'] == 'KI, Spiele' and b['show'] == ['Zeigen als', 'Bildschirm zeigen'] and b['clear_signs_sensitive'] and s['tiles']['per_line'] >= 3 and s['tiles']['width'] >= s['tiles']['natural']" \
    "beside the tiles at the default size (no menu Geräte); a switch on when every device has it; \"N von M\" where devices differ (connected devices with the block in force, of all connected devices of the room); no tile narrower than it needs ($out/sidebar-wide.png)"
scheck storage "b['switches']['storage'] and b['counts']['storage'] == '' and every('storage')" \
    "USB-Sticks on: all seven connected devices, no count"
scheck single "b['switches']['storage'] and b['counts']['storage'] == '6 von 7' and not s['devices']['r204-05']['storage']" \
    "one device off in its tile's menu: \"6 von 7\" (the device that is off is not counted) ($out/sidebar-mixed.png)"
scheck lock "b['switches']['locked'] and b['counts']['locked'] == '' and every('locked')" \
    "Bildschirme on: every device locked"
scheck unlock "not b['switches']['locked'] and b['counts']['locked'] == '' and none('locked')" \
    "Bildschirme off: no device locked, also the one locked before by itself"
scheck storageoff "not b['switches']['storage'] and b['counts']['storage'] == '' and none('storage')" \
    "USB-Sticks off: no device, also the six"
scheck menu "b['switches']['storage'] and every('storage') and s['menus']['switches'][0] == 'Bildschirme gesperrt'" \
    "the switch USB-Sticks gesperrt of the menu Geräte: the pane follows"
scheck webfilter "b['switches']['webfilter'] and b['counts']['webfilter'] == '' and every('webfilter') and b['webfilter'] == 'KI, 1 Seite' and s['webfilter_settings'] == {'mode': 'block', 'categories': ['ai'], 'block': ['example.org'], 'allow': ['wikipedia.org', 'klexikon.zum.de', 'schulki.de']}" \
    "Webfilter on, a page added and games switched off in its settings: the row says so; an entry that is no website is refused ($out/webfilter-block.png)"
scheck webfilterallow "b['webfilter'] == 'Nur 2 Seiten erlaubt' and s['webfilter_settings']['mode'] == 'allow' and s['webfilter_settings']['allow'] == ['wikipedia.org', 'klexikon.zum.de']" \
    "only certain pages allowed, one of them removed ($out/webfilter-allow.png)"
scheck webfilterclosed "any('r204-02' in t and 'ohne Webfilter' in t for t in s['toasts'])" \
    "a Firefox closed because it ran without the web filter: a message"
scheck hidden "not b['shown'] and b['devices_button'] and not b['toggle'] and b['content_width'] >= s['header']['width'] - 2" \
    "the pane hidden by its toggle: the menu Geräte is back, the tiles take the whole width"
scheck narrow "b['narrow'] and not b['shown'] and b['devices_button'] and not b['toggle'] and s['header']['width'] <= 720 and s['tiles']['width'] >= s['tiles']['natural']" \
    "a narrow window (700 px): no pane, no toggle, the menu Geräte ($out/sidebar-narrow.png)"
