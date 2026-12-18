# shellcheck shell=bash disable=SC2015,SC2154 # sourced by in-container.sh: pass, fail, out, src
# Klassenraum in "Steuern" takes the keyboard shortcuts without GNOME
# Shell's question (app-shortcuts.py): goldfish-allow-shortcuts, which the
# autostart entry io.github.wi_wissen.GoldfishOS.KeyboardShortcuts.desktop
# runs at every login, grants it in the permission store under the app's
# desktop file ID. Sourced by in-container.sh after the other checks.

echo "== keyboard shortcuts in \"Steuern\" (app-shortcuts.py)"
rm -f "$out/shortcuts-app.txt"
install -D -m 0755 "$src/system/usr/libexec/goldfish/goldfish-allow-shortcuts" /usr/libexec/goldfish/goldfish-allow-shortcuts
for mode in without with; do
    printf '%s\n' 'echo r204-lehrer > /proc/sys/kernel/hostname' \
        "exec env GOLDFISH_CLASSROOM_TEST_STATE=/tmp/app-state6.json python3 $src/classroom/tests/app-shortcuts.py /usr/libexec/goldfish/goldfish-allow-shortcuts $mode" \
        > /tmp/app6.sh
    XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 timeout 120 unshare --uts sh /tmp/app6.sh \
        >> "$out/shortcuts-app.txt" 2>> "$out/shortcuts-app.log" || true
done
kstep() { grep "^STEP $1 " "$out/shortcuts-app.txt" | head -n 1 | cut -d ' ' -f 3-; }
kcheck() { # step condition text
    if python3 -c "import json, sys; s = json.loads(sys.argv[1]); sys.exit(0 if ($2) else 1)" "$(kstep "$1")" 2> /dev/null; then
        pass "shortcuts: $3"
    else
        fail "shortcuts: $3: $(kstep "$1" | cut -c 1-700) ($out/shortcuts-app.txt, $out/shortcuts-app.log)"
    fi
}
kcheck without "s['control'] and s['dialogs'] and any(w['app'] == 'io.github.wi_wissen.GoldfishOS.Classroom.desktop' and w['wayland_app_id'] == 'io.github.wi_wissen.GoldfishOS.Classroom' for w in s['windows'])" \
    "the window is matched to io.github.wi_wissen.GoldfishOS.Classroom.desktop; without the permission the Shell asks (the check of the check)"
kcheck with "s['control'] and not s['dialogs'] and \"'io.github.wi_wissen.GoldfishOS.Classroom.desktop': ['GRANTED']\" in s['store'] and \"'org.gnome.Connections.desktop': ['GRANTED']\" in s['store']" \
    "after goldfish-allow-shortcuts (GRANTED for Klassenraum and Connections) \"Steuern\" takes the shortcuts without a question"
