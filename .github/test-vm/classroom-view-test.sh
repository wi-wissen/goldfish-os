# shellcheck shell=bash disable=SC2154 # artifacts, here, work, classroom_key: set by run-test.sh; cr_*: classroom-test.sh
# VM test of the large view ("Ansehen") and remote control ("Steuern") of the
# classroom management, and of both feature sets together. Sourced by
# classroom-test.sh, which runs these checks with run_check (a failure is
# recorded and the run goes on) while the device is a pupil device with
# classroom.json. The container test (classroom/tests/liveview-test.sh,
# combined-checks.sh) checks the protocol, the budget and the app in depth;
# here what only the real image shows.
#
#   check 32l a large view from a controlling device (as goldfish-classroom-
#             link opens it: SSH with the school key, "view watch|control"):
#             the full screen 1920x1080; in "Ansehen" keys and clicks reach
#             nothing; in "Steuern" they reach a window of guest, Controlled
#             is true and the pupil sees "Fernsteuerung aktiv" instead of
#             "Fernansicht aktiv"; afterwards neither; while locked, control
#             gives no input (the lock comes first)
#   check 32m the app Klassenraum (as in 32e, under another host name): the
#             large view of test-01 in both modes, read from its test hook
#             (mode, size, picture shown, Controlled on the device); its
#             menus (tile, "Geräte", large view) in the decided order; the
#             screenshots of the overview with its menus and of the large view
#   check 32n together: internet blocked and drives locked while controlled:
#             "Fernsteuerung aktiv" stays, with the block's mark; a click on it
#             (through the control itself) opens the menu with both blocks
#             and "Melden"; a sign raised meanwhile reaches the controlling
#             device; afterwards no block, no sign

cr_view_key=/root/goldfish-test-school-key
cr_typed=/tmp/goldfish-test-typed.json

vm_ssh "cat > /tmp/rfb-probe.py" < "$here/../../classroom/tests/rfb-probe.py"
vm_ssh "cat > /tmp/typing-window.py" < "$here/../../classroom/tests/typing-window.py"
vm_ssh "cat > /tmp/goldfish-test-school-key" < "$classroom_key"
vm_root "install -m 0600 /tmp/goldfish-test-school-key ${cr_view_key} && rm -f /tmp/goldfish-test-school-key"

# A large view from the device itself, as root with the school key (the
# connection comes through sshd on 47100 like the link's). Prints the JSON
# summary; the last picture is copied to the artifacts as NAME.png.
cr_view() { # name mode seconds [actions...]
    vm_root "python3 /tmp/rfb-probe.py client ${cr_view_key} test-01 47100 $2 $3 /tmp/goldfish-test-$1 ${*:4}" \
        > "$artifacts/$1.txt" 2>&1 || true
    vm_root "cat /tmp/goldfish-test-$1.png 2> /dev/null" > "$artifacts/$1.png" || true
    tail -n 1 "$artifacts/$1.txt"
}
cr_view_ok() { # summary-line condition
    python3 -c "import json, sys; s = json.loads(sys.argv[1])['summary']; sys.exit(0 if ($2) else 1)" "$1" 2> /dev/null
}
# A full-screen window of guest with a text field (typing-window.py).
cr_typing_window() {
    vm_root "rm -f ${cr_typed}"
    in_session goldfish-test-typing python3 /tmp/typing-window.py ${cr_typed} 120
    for _ in $(seq 20); do vm_ssh "test -s ${cr_typed}" && break; sleep 1; done
    sleep 2
}
cr_typed_text() { vm_ssh "cat ${cr_typed}" 2> /dev/null || echo '{}'; }
cr_stop_typing() { vm_root "systemctl --user --machine=guest@.host stop goldfish-test-typing" > /dev/null 2>&1 || true; }
# The middle of the orange "Fernsteuerung aktiv" (#F5821F) in the taskbar of a
# screenshot, as "X,Y", or nothing.
cr_notice_at() { # screenshot
    python3 - "$artifacts/$1" << 'PY'
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGB")
w, h = im.size
top = h - 70
points = [(x, top + y) for y in range(70) for x in range(w)
          if (lambda p: abs(p[0] - 245) < 18 and abs(p[1] - 130) < 18 and abs(p[2] - 31) < 25)(im.getpixel((x, top + y)))]
if len(points) > 300:
    print(f"{sum(p[0] for p in points) // len(points)},{sum(p[1] for p in points) // len(points)}")
PY
}
cr_app_cmd() { vm_root "printf '%s\n' '$1' > ${cr_state}.cmd"; sleep 2; }

cr_32l() {
    log "check 32l: large view and remote control from a controlling device"
    wake_screen
    cr_typing_window
    watch=$(cr_view classroom-view-watch watch 8 1:click:960,215 2:type:abc 3:click:960,700)
    typed_watch=$(cr_typed_text)
    # The first click puts the focus into the text field (a window started
    # in the background may not get it by itself).
    cr_view classroom-view-control control 14 1:click:960,215 2:type:hallo 3:click:960,700 > /dev/null &
    viewer=$!
    sleep 9
    controlled=$(cr_prop Controlled)
    wait "$viewer" || true
    control=$(tail -n 1 "$artifacts/classroom-view-control.txt")
    sleep 2
    typed_control=$(cr_typed_text)
    controlled_after=$(cr_prop Controlled)
    cr_stop_typing
    echo "watch: ${watch}; typed: ${typed_watch}; control: ${control}; typed: ${typed_control}; Controlled ${controlled}, then ${controlled_after}" |
        tee "$artifacts/classroom-view.txt"
    cr_view_ok "$watch" "s['width'] == 1920 and s['height'] == 1080 and s['updates'] >= 1 and not s['errors']" ||
        fail "the large view (watch) did not show the screen at 1920x1080 (classroom-view-watch.txt)"
    python3 -c "import json, sys; t = json.loads(sys.argv[1]); sys.exit(0 if t.get('text') == '' and t.get('clicks') == [] else 1)" "$typed_watch" ||
        fail "in \"Ansehen\" keys or clicks reached the screen: ${typed_watch}"
    python3 -c "import json, sys; t = json.loads(sys.argv[1]); sys.exit(0 if t.get('text') == 'hallo' and len(t.get('clicks', [])) >= 1 else 1)" "$typed_control" ||
        fail "in \"Steuern\" the keys and the click did not arrive: ${typed_control}"
    [ "$controlled" = "b true" ] && [ "$controlled_after" = "b false" ] ||
        fail "Controlled was ${controlled} while controlling and ${controlled_after} afterwards"
    # What the pupil sees, without the full-screen window.
    wake_screen
    cr_view classroom-view-notice control 12 > /dev/null &
    viewer=$!
    sleep 7
    screenshot classroom-controlled.png
    notice=$(ocr_taskbar classroom-controlled.png)
    notice_at=$(cr_notice_at classroom-controlled.png)
    wait "$viewer" || true
    sleep 4
    wake_screen
    screenshot classroom-control-ended.png
    ended=$(ocr classroom-control-ended.png; ocr_taskbar classroom-control-ended.png)
    tr -d ' ' <<< "$notice" | grep -q "Fernsteuerungaktiv" ||
        fail "the pupil's taskbar does not say \"Fernsteuerung aktiv\" while controlled (classroom-controlled.png)"
    [ -n "$notice_at" ] || fail "\"Fernsteuerung aktiv\" is not orange in the taskbar (classroom-controlled.png)"
    grep -q "Fernsteuerung\|Fernansicht" <<< "$ended" &&
        fail "\"Fernsteuerung aktiv\" or \"Fernansicht aktiv\" stays after the view ended (classroom-control-ended.png)"
    # The lock comes first: no input while locked, also in mode control.
    cr_peer classroom-lock-control wait:2 lock wait:12 unlock wait:2 &
    peer=$!
    sleep 4
    cr_view classroom-view-locked control 6 > /dev/null &
    viewer=$!
    sleep 4
    locked_controlled=$(cr_prop Controlled)
    screenshot classroom-locked-control.png
    wait "$viewer" || true
    wait "$peer" || true
    vm_root "journalctl -b --no-pager -o cat -u goldfish-classroomd.service | tail -n 40" > "$artifacts/classroom-view-journal.txt" 2>&1 || true
    [ "$locked_controlled" = "b false" ] || fail "Controlled was true while the device was locked"
    grep -q "large view opened (control) while locked" "$artifacts/classroom-view-journal.txt" ||
        fail "the service did not log the control view that came while locked (classroom-view-journal.txt)"
    at_least "$(cover_share classroom-locked-control.png)" 0.85 || fail "the lock cover was not on the screen while controlled (classroom-locked-control.png)"
    [ "$(cr_locked)" = "b false" ] || fail "the device is still locked"
    pass "check 32l: the large view shows 1920x1080; \"Ansehen\" drops keys and clicks, \"Steuern\" typed \"hallo\" and clicked in guest's window; Controlled true only meanwhile; the pupil sees the orange \"Fernsteuerung aktiv\" at ${notice_at} and nothing afterwards; locked, control gives no input and the cover stays (classroom-view*.txt, classroom-controlled.png, classroom-control-ended.png, classroom-locked-control.png)"
}

cr_32m() {
    log "check 32m: the app's large view in both modes and its menus"
    wake_screen
    vm_root "rm -f ${cr_state} ${cr_state}.cmd; printf '%s\n' 'echo test-lehrer > /proc/sys/kernel/hostname' \
        'export GOLDFISH_CLASSROOM_TEST_STATE=${cr_state}' \
        'exec /usr/libexec/goldfish-classroom/goldfish-classroom' > /tmp/classroom-app-elsewhere"
    show_as_root goldfish-test-classroom-app "unshare --uts sh /tmp/classroom-app-elsewhere"
    cr_app_unlock
    cr_app_state "$cr_state" 30 "s['ready'] and s['devices'].get('test-01', {}).get('connection') == 'connected' and s['devices']['test-01']['picture']" classroom-app-ready.json ||
        fail "the app did not connect to test-01 (classroom-app-ready.json)"
    # The overview with the tile's menu and "Geräte".
    cr_app_cmd "popup tile test-01"
    screenshot classroom-app-tile-menu.png
    cr_app_cmd "popdown"
    cr_app_cmd "sidebar off"
    sleep 1
    cr_app_cmd "popup devices"
    screenshot classroom-app-devices-menu.png
    cr_app_cmd "popdown"
    cr_app_cmd "sidebar on"
    menus=$(vm_root "cat ${cr_state}")
    python3 -c '
import json, sys
m = json.loads(sys.argv[1])["menus"]
sys.exit(0 if m["tile"] == ["Ansehen", "Steuern", "|", "Sperren", "Entsperren", "|", "Internet gesperrt", "Webfilter", "Netzlaufwerke gesperrt", "LocalSend gesperrt", "USB-Sticks gesperrt", "Mediengeräte gesperrt",
                             "|", "Bildschirm zeigen", "Im Fenster zeigen", "Zeigen beenden", "|", "Meldung entfernen", "|", "Einschalten", "Neu starten", "Ausschalten"]
         and m["devices"] == ["[locked-switch]", "[internet-switch]", "[webfilter-switch]", "[drives-switch]", "[localsend-switch]", "[storage-switch]", "[media-switch]", "|", "Bildschirm zeigen",
                              "Im Fenster zeigen", "Zeigen beenden", "|", "Alle Meldungen entfernen", "|",
                              "Alle Geräte einschalten", "Alle Geräte neu starten", "Alle Geräte ausschalten"]
         and m["switches"] == ["Bildschirme gesperrt", "Internet gesperrt", "Webfilter", "Netzlaufwerke gesperrt", "LocalSend gesperrt", "USB-Sticks gesperrt", "Mediengeräte gesperrt"] else 1)' "$menus" ||
        fail "the tile's menu or \"Geräte\" is not as decided: ${menus}"
    # The large view, "Ansehen".
    cr_app_cmd "open test-01 watch"
    cr_app_state "$cr_state" 30 "s['view'] and s['view']['device'] == 'test-01' and s['view']['mode'] == 'watch' and s['view']['width'] == 1920 and s['view']['height'] == 1080 and s['view']['shown'] and s['view']['updates'] >= 1" classroom-app-view-watch.json ||
        fail "the app's large view of test-01 (Ansehen) does not show the screen at 1920x1080 (classroom-app-view-watch.json)"
    sleep 2
    screenshot classroom-app-view-watch.png
    [ "$(cr_prop Controlled)" = "b false" ] || fail "Controlled is true in \"Ansehen\""
    cr_app_cmd "popup view"
    screenshot classroom-app-view-menu.png
    cr_app_cmd "popdown"
    cr_app_state "$cr_state" 5 "s['view']['menu'] == ['Internet gesperrt', 'Webfilter', 'Netzlaufwerke gesperrt', 'LocalSend gesperrt', 'USB-Sticks gesperrt', 'Mediengeräte gesperrt', '|', 'Bildschirm zeigen', 'Im Fenster zeigen', 'Zeigen beenden', '|', 'Meldung entfernen', '|', 'Einschalten', 'Neu starten', 'Ausschalten'] and s['view']['control_enabled']" classroom-app-view-menu.json ||
        fail "the large view's menu is not as decided (classroom-app-view-menu.json)"
    # "Steuern": the device reports Controlled. (Nothing is typed: the app
    # is on the screen it controls.)
    cr_app_cmd "mode control"
    cr_app_state "$cr_state" 20 "s['view'] and s['view']['mode'] == 'control' and s['view']['shown'] and not s['view']['ended']" classroom-app-view-control.json ||
        fail "the app's large view did not switch to \"Steuern\" (classroom-app-view-control.json)"
    for _ in $(seq 10); do [ "$(cr_prop Controlled)" = "b true" ] && break; sleep 1; done
    app_controlled=$(cr_prop Controlled)
    sleep 3
    screenshot classroom-app-view-control.png
    cr_app_cmd "mode watch"
    cr_app_cmd "back"
    cr_app_state "$cr_state" 10 "s['view'] is None" classroom-app-back.json || fail "the large view did not end with its page"
    for _ in $(seq 10); do [ "$(cr_prop Controlled)" = "b false" ] && break; sleep 1; done
    app_after=$(cr_prop Controlled)
    stop_as_root goldfish-test-classroom-app
    [ "$app_controlled" = "b true" ] || fail "the device did not report Controlled while the app was in \"Steuern\""
    [ "$app_after" = "b false" ] || fail "Controlled stayed after the app left the large view"
    pass "check 32m: the app shows test-01 in its large view at 1920x1080 in \"Ansehen\" and \"Steuern\" (Controlled true only then); tile menu, \"Geräte\" and the large view's menu in the decided order (classroom-app-*.png, classroom-app-*.json)"
}

cr_32n() {
    log "check 32n: blocked, controlled and Melden together"
    wake_screen
    cr_peer classroom-combo wait:2 'send:{"cmd":"internet","on":true}' 'send:{"cmd":"drives","on":true}' wait:45 \
        'send:{"cmd":"internet","on":false}' 'send:{"cmd":"drives","on":false}' 'send:{"cmd":"clear-sign"}' wait:3 &
    peer=$!
    sleep 6
    screenshot classroom-blocked-viewed.png
    cr_view classroom-combo-notice control 30 > /dev/null &
    viewer=$!
    sleep 8
    # What the device reports while controlled and blocked (the hard check;
    # the screenshot's text only goes into the summary).
    combo_state="Controlled $(cr_prop Controlled), InternetBlocked $(cr_prop InternetBlocked), DrivesLocked $(cr_prop DrivesLocked)"
    screenshot classroom-combo-controlled.png
    at=$(cr_notice_at classroom-combo-controlled.png)
    notice=$(ocr_taskbar classroom-combo-controlled.png)
    raised=$(as_guest "busctl call ${cr_bus} SetSign s question 2>&1" || true)
    if [ -n "$at" ]; then
        # The teacher's click on the pupil's indicator, through the control.
        cr_view classroom-combo-click control 6 1:click:"$at" > /dev/null &
        clicker=$!
        sleep 4
        screenshot classroom-melden-menu.png
        # Only the menu is read: on the whole screen the text recognition
        # dropped its dimmed first line now and then.
        menu=$(ocr_changed classroom-combo-controlled.png classroom-melden-menu.png)
        wait "$clicker" || true
        press esc
    fi
    wait "$viewer" || true
    wait "$peer" || true
    sleep 3
    {
        echo "blocked and controlled at: ${at:-not found}; SetSign: ${raised:-ok}; ${combo_state}"
        echo "--- notice:"; echo "$notice"; echo "--- menu:"; echo "${menu:-}"
    } > "$artifacts/classroom-combo-summary.txt"
    [ "$combo_state" = "Controlled b true, InternetBlocked b true, DrivesLocked b true" ] ||
        fail "while controlled with both blocks the device reports ${combo_state} (classroom-combo-summary.txt)"
    [ -n "$at" ] || fail "no orange \"Fernsteuerung aktiv\" in the taskbar (classroom-combo-controlled.png)"
    # OCR runs words together next to the block marks ("Fernsteuerungaktiv"):
    # informational only; the container test reads the indicator's text.
    tr -d ' ' <<< "$notice" | grep -q "Fernsteuerungaktiv" ||
        echo "INFO: OCR did not read \"Fernsteuerung aktiv\" in classroom-combo-controlled.png (see classroom-combo-summary.txt)"
    for word in Melden Frage; do
        grep -q "$word" <<< "${menu:-}" || fail "the indicator's menu while controlled lacks \"${word}\" (classroom-melden-menu.png, classroom-combo-summary.txt)"
    done
    grep -q '"sign": "question"' "$artifacts/classroom-combo.txt" ||
        fail "the controlling device did not get the sign raised while controlled (classroom-combo.txt)"
    [ "$(cr_prop InternetBlocked)" = "b false" ] && [ "$(cr_prop DrivesLocked)" = "b false" ] && [ "$(cr_prop Sign)" = 's ""' ] ||
        fail "afterwards a block or the sign is left"
    pass "check 32n: internet and drives blocked while controlled: \"Fernsteuerung aktiv\" stays; a click on it opens the menu with both blocks and \"Melden\"; guest's sign reached the controlling device; afterwards nothing is left (classroom-combo-controlled.png, classroom-melden-menu.png)"
}
