# shellcheck shell=bash disable=SC2015,SC2154 # sourced by in-container.sh: pass, fail, out, src
# The seating plan of the app Klassenraum (app-layout.py): "Anordnen",
# dropping tiles on cells and gaps, Alt + arrow keys, columns, kept by the
# helper in /var/lib/goldfish-classroom/layouts.json across a restart of
# the app, a device that appears later, back to seat order.
# Sourced by in-container.sh after the other checks.

echo "== seating plan (app-layout.py, about 30 seconds)"
rm -f /var/lib/goldfish-classroom/layouts.json
avahi-publish-service r204-05 _goldfish-classroom._tcp 47100 v=1 room=r204 seat=05 boot=000000000000 \
    > /dev/null 2>&1 &
seat_five=$!
for run in first second narrow; do
    printf '%s\n' 'echo r204-lehrer > /proc/sys/kernel/hostname' \
        "exec env GOLDFISH_CLASSROOM_TEST_STATE=/tmp/app-state4.json python3 $src/classroom/tests/app-layout.py $run" \
        > /tmp/app4.sh
    XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 timeout 120 unshare --uts sh /tmp/app4.sh \
        >> "$out/layout-app.txt" 2>> "$out/layout-app.log" || true
    if [ "$run" = first ]; then
        layouts_mode=$(stat -c '%U %a' /var/lib/goldfish-classroom/layouts.json 2>&1)
    fi
done
kill "$seat_five" 2> /dev/null || true
lstep() { grep "^STEP $1 " "$out/layout-app.txt" | head -n 1 | cut -d ' ' -f 3-; }
lcheck() { # step condition text
    if python3 -c "import json, sys; s = json.loads(sys.argv[1]); l = s['layout']; o = l['order']; p = s['probe']; sys.exit(0 if ($2) else 1)" "$(lstep "$1")" 2> /dev/null; then
        pass "seating plan: $3"
    else
        fail "seating plan: $3: $(lstep "$1" | python3 -c 'import json, sys; s = json.load(sys.stdin); print(s["layout"], s["probe"])' 2>&1 | cut -c 1-600) ($out/layout-app.txt, $out/layout-app.log)"
    fi
}
E='""'
lcheck seat "o == ['r204-05', 'r204-07', 'r204-09'] and l['cols'] == 0 and not l['arranging'] and p['stored'] is None" \
    "without an arrangement the tiles are sorted by seat number"
lcheck arranging "l['gaps'] == [[True, False, True]] and l['arranging'] and l['bar'] and l['button'] in ('Done', 'Fertig') and l['cols'] == 6 and o == ['r204-05', 'r204-07', 'r204-09'] + [$E] * 9" \
    "\"Anordnen\": 6 columns, the hint bar, a free row to drag into; empty places are drop targets"
lcheck dropped "o[:6] == ['r204-05', $E, 'r204-09', $E, 'r204-07', $E] and p['stored']['cells']['r204-07'] == [4, 0]" \
    "a tile dropped on a gap leaves an aisle behind; the helper keeps the plan"
lcheck keys "o[0] == 'r204-05' and o[4] == 'r204-07' and o[8] == 'r204-09' and len(o) == 18" \
    "Alt + arrow keys: down moves a row, left at the edge does nothing"
lcheck swapped "o[0] == 'r204-07' and o[4] == 'r204-05' and o[8] == 'r204-09'" \
    "a tile dropped on another device: the two swap places"
lcheck cols "l['cols'] == 4 and o[:8] == ['r204-07', $E, $E, $E, $E, $E, 'r204-09', 'r204-05']" \
    "4 columns: devices keep their cells, the one beyond the edge takes the first free cell"
lcheck finished "l['gaps'] == [[False, False, False]] and not l['arranging'] and not l['bar'] and l['cols'] == 4 and o == ['r204-07', $E, $E, $E, $E, $E, 'r204-09', 'r204-05'] and p['stored'] == {'cols': 4, 'cells': {'r204-07': [0, 0], 'r204-09': [2, 1], 'r204-05': [3, 1]}}" \
    "\"Fertig\": the overview keeps the arrangement with its aisles; empty places are inert (no pointer, no focus, insensitive)"
[ "$layouts_mode" = "root 600" ] && [ "$(stat -c '%U %a' /var/lib/goldfish-classroom)" = "root 700" ] &&
    ! runuser -u schule -- cat /var/lib/goldfish-classroom/layouts.json > /dev/null 2>&1 &&
    pass "seating plan: kept in /var/lib/goldfish-classroom/layouts.json (root, 0600; schule cannot read it)" ||
    fail "seating plan: layouts.json: $layouts_mode, $(stat -c '%U %a' /var/lib/goldfish-classroom 2>&1)"
lcheck restored "o == ['r204-07', $E, $E, $E, $E, $E, 'r204-09', 'r204-05']" \
    "after a restart of the app the arrangement is back"
lcheck late "o == ['r204-07', $E, $E, $E, $E, $E, 'r204-09', 'r204-05', 'r204-03']" \
    "a device that appears later and has no place goes to the first free cell at the end"
lcheck narrow "s['header']['compact'] and s['header']['width'] <= 400 and s['header']['min_width'] <= 360 and s['header']['labels'] == [None] * 2 and None not in s['header']['tooltips'] and not s['sidebar']['shown'] and not s['sidebar']['toggle'] and s['sidebar']['devices_button']" \
    "narrow window (360 px): the header's buttons are icons with their words as tooltips, no pane Alle Geräte but the menu Geräte (AdwBreakpoint), the window can be that narrow"
lcheck wideplan "l['cols'] == 8 and s['scroll']['sideways'] and s['scroll']['upper'] > s['scroll']['page'] + 400 and s['scroll']['page'] <= 360 and s['header']['width'] <= 400 and o.index('r204-07') == 6 and p['stored']['cols'] == 8" \
    "narrow window, 8 columns: the grid scrolls sideways instead of being cut off; dropping in the last column and Alt + arrow keys work (layout-narrow-plan.png)"
lcheck seat "not s['header']['compact'] and s['header']['labels'] in (['Arrange', 'Devices'], ['Anordnen', 'Geräte']) and s['sidebar']['shown'] and s['sidebar']['toggle'] and not s['sidebar']['devices_button']" \
    "wide window: the header's buttons have their words; the pane Alle Geräte beside the tiles instead of the menu Geräte"
lcheck reset "o == ['r204-03', 'r204-05', 'r204-07', 'r204-09'] and l['cols'] == 0 and p['stored'] is None" \
    "\"Nach Platznummer\": seat order again, the plan is forgotten"
