# shellcheck shell=bash disable=SC2015,SC2034,SC2154 # sourced by in-container.sh: src, out, failed
# The large view ("Ansehen") and remote control ("Steuern") of the classroom
# management: sourced by in-container.sh after the app's checks, with its
# helpers (pass, fail, guest, prop, peer) and the pupil side running.

echo "== large view: RFB server and client"
python3 "$src/classroom/tests/rfb-test.py" > "$out/rfb-test.txt" 2>&1 || true
cat "$out/rfb-test.txt"
grep -q "^FAIL" "$out/rfb-test.txt" && failed=1
if python3 "$src/classroom/tests/pictures-test.py" > "$out/pictures-test.txt" 2>&1; then
    grep "^PASS" "$out/pictures-test.txt"
else
    cat "$out/pictures-test.txt"; fail "pictures-test.py ($out/pictures-test.txt)"
fi
grep -q "^PASS" "$out/rfb-test.txt" || fail "rfb-test.py did not run ($out/rfb-test.txt)"

rfbprobe() { python3 "$src/classroom/tests/rfb-probe.py" "$@"; }
summary() { tail -n 1 "$1" | python3 -c 'import json, sys; print(json.dumps(json.load(sys.stdin)["summary"]))'; }
# A full-screen window with a text field in guest's session (typing-window.py).
typing_window() { # out seconds
    (guest env WAYLAND_DISPLAY=wayland-0 GDK_DEBUG=no-portals python3 "$src/classroom/tests/typing-window.py" "$1" "$2" \
        > /dev/null 2>&1 &)
    for _ in $(seq 20); do [ -s "$1" ] && break; sleep 0.5; done
    sleep 1
}

# GNOME Shell starts in the overview, where typing goes to its search: one
# Escape through Mutter's RemoteDesktop (test setup only) leaves it.
guest python3 - <<'PY'
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
def call(path, iface, method, args=None, reply=None):
    return bus.call_sync("org.gnome.Mutter.RemoteDesktop", path, iface, method, args,
                         GLib.VariantType(reply) if reply else None, Gio.DBusCallFlags.NONE, 5000, None)
session = call("/org/gnome/Mutter/RemoteDesktop", "org.gnome.Mutter.RemoteDesktop", "CreateSession", None, "(o)")[0]
iface = "org.gnome.Mutter.RemoteDesktop.Session"
call(session, iface, "Start")
for state in (True, False):
    call(session, iface, "NotifyKeyboardKeysym", GLib.Variant("(ub)", (0xff1b, state)))
call(session, iface, "Stop")
PY
sleep 1

echo "== large view: watch"
rm -f /tmp/typed.json
typing_window /tmp/typed.json 25
rfbprobe client "$out/school_key" r204-07 47100 watch 12 "$out/view-watch" \
    3:type:hallo 4:keycode:30 5:click:640,500 > "$out/view-watch.txt" 2>&1 &
viewer=$!
sleep 6
viewed=$(prop Viewed)
wait "$viewer" || true
watch=$(summary "$out/view-watch.txt")
if python3 -c '
import json, sys
s = json.loads(sys.argv[1])
sys.exit(0 if (s["width"], s["height"]) == (1280, 800) and s["updates"] >= 1 and not s["errors"]
         and s["first_picture"] < 5 else 1)' "$watch"; then
    pass "large view over SSH (view watch): the full resolution 1280x800 at $(python3 -c 'import json, sys; print(json.loads(sys.argv[1])["first_picture"])' "$watch") s ($out/view-watch.png)"
else
    fail "large view over SSH: $watch"
fi
[ "$viewed" = "b true" ] && pass "Viewed is true while only a large view is open" || fail "Viewed during the large view: $viewed"
typed=$(cat /tmp/typed.json)
dropped=$(grep -o "[0-9]* input events dropped" "$out/daemon.log" | tail -n 1)
if python3 -c 'import json, sys; s = json.load(open("/tmp/typed.json")); sys.exit(0 if s["text"] == "" and not s["clicks"] else 1)' &&
    [ "${dropped%% *}" -ge 8 ] 2>/dev/null; then
    pass "watch: keys, a keycode and a click of the client reach nothing ($typed; $dropped)"
else
    fail "watch: input arrived or was not dropped: $typed; ${dropped:-nothing dropped}"
fi

echo "== large view: a foreign client and what is refused"
rfbprobe bridge "$out/school_key" r204-07 47100 watch 5977 20 > "$out/bridge.txt" 2>&1 &
bridge=$!
sleep 1
timeout 20 gvnccapture 127.0.0.1:77 "$out/view-gvnccapture.png" > "$out/gvnccapture.txt" 2>&1 || true
kill "$bridge" 2> /dev/null || true
size=$(python3 -c '
import gi, sys
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
p = GdkPixbuf.Pixbuf.new_from_file(sys.argv[1])
print(f"{p.get_width()}x{p.get_height()}")' "$out/view-gvnccapture.png" 2>&1 || true)
[ "$size" = "1280x800" ] && pass "gvnccapture (gtk-vnc) through SSH: a picture of 1280x800 ($out/view-gvnccapture.png)" ||
    fail "gvnccapture through SSH: $size $(cat "$out/gvnccapture.txt")"
refused=$(rfbprobe command "$out/school_key" r204-07 47100 view admin; rfbprobe command "$out/school_key" r204-07 47100 sh -c id)
echo "$refused" > "$out/view-refused.txt"
[ "$(grep -c '"exit": 1, "stdout": ""' <<< "$refused")" = 2 ] &&
    pass "SSH commands other than view watch|control are refused" || fail "other SSH commands: $refused"
guest_view=$(guest python3 -c '
import socket
s = socket.socket(socket.AF_UNIX)
try:
    s.connect("/run/goldfish-classroom/view.sock")
    s.sendall(b"{\"cmd\": \"view\", \"mode\": \"watch\"}\n")
    s.settimeout(3)
    print("answer:", s.recv(100) or "closed")
except OSError as error:
    print("refused:", error)' 2>&1)
capture_pid=$(pgrep -u guest -f goldfish-classroom-capture | head -n 1 || true)
listening=$(ss -lxpn 2>/dev/null | grep -c "pid=${capture_pid:-none}," || true)
listening_tcp=$(ss -ltpn 2>/dev/null | grep -c "pid=${capture_pid:-none}," || true)
if grep -q "answer: closed\|refused" <<< "$guest_view" && [ "$listening" = 0 ] && [ "$listening_tcp" = 0 ]; then
    pass "guest cannot open a large view ($guest_view); the capture agent listens on no socket"
else
    fail "guest and the view socket: $guest_view; capture listening: unix $listening tcp $listening_tcp"
fi

# The app Klassenraum (as in-container.sh's app()), with the large view of
# r204-07 opened after a third of the time.
app_view() { # seconds mode
    printf '%s\n' 'echo r204-lehrer > /proc/sys/kernel/hostname' \
        "exec env OPEN_VIEW=r204-07 VIEW_MODE=$2 GOLDFISH_CLASSROOM_TEST_STATE=/tmp/app-state.json python3 $src/classroom/tests/app-headless.py $1" > /tmp/app-view.sh
    XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 unshare --uts sh /tmp/app-view.sh 2> "$out/app-view.log" | tail -n 1
}

echo "== large view in the app"
app_view 15 watch > "$out/app-view.txt" &
app=$!
sleep 11
# What the screen shows meanwhile (the app runs on the same screen).
rfbprobe client "$out/school_key" r204-07 47100 watch 1 "$out/app-view-screen" > /dev/null 2>&1 || true
wait "$app" || true
view=$(python3 -c 'import json, sys; print(json.dumps(json.load(open(sys.argv[1])).get("view")))' "$out/app-view.txt" 2>&1)
if python3 -c '
import json, sys
v = json.loads(sys.argv[1])
# The app runs on the screen it shows, so the picture holds itself again and
# again and never calms down: the cap of 1 Mbit/s may have taken its last
# step, half the resolution (the VM test sees a device without the app on it).
sys.exit(0 if v and v["mode"] == "watch" and (v["width"], v["height"]) in ((1280, 800), (640, 400)) and v["updates"] >= 1
         and v["shown"] and not v["ended"] and 0 < v["widget"][1] < 800 else 1)' "$view"; then
    pass "app: the large view shows r204-07 (1280x800, or half of it at the cap's last step), scaled to the window ($view)"
else
    fail "app: large view $view ($out/app-view.log)"
fi
sleep 1
ended=$(grep -c "large view ended" "$out/daemon.log" || true)
opened=$(grep -c "large view opened" "$out/daemon.log" || true)
[ "$ended" = "$opened" ] && pass "every large view ended with its page or connection ($opened opened, $ended ended)" ||
    fail "large views still open: $opened opened, $ended ended"

# Orange pixels (#F5821F, the "Fernsteuerung aktiv" pill) in the panel of a
# picture of the screen.
panel_orange() {
    python3 - "$1" <<'PY'
import gi, sys
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
p = GdkPixbuf.Pixbuf.new_from_file(sys.argv[1])
n, stride, px = p.get_n_channels(), p.get_rowstride(), p.get_pixels()
print(sum(1 for y in range(min(32, p.get_height())) for x in range(p.get_width())
          if abs(px[y * stride + x * n] - 245) < 20 and abs(px[y * stride + x * n + 1] - 130) < 20
          and px[y * stride + x * n + 2] < 70))
PY
}
typed_text() { python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["text"])' "$1"; }

echo "== large view: control"
rm -f /tmp/typed.json
typing_window /tmp/typed.json 60
rfbprobe client "$out/school_key" r204-07 47100 control 9 "$out/view-control" \
    2:type:hallo 3:keycode:30 4:click:640,500 > "$out/view-control.txt" 2>&1 &
viewer=$!
sleep 6
controlled=$(prop Controlled)
wait "$viewer" || true
sleep 1
typed=$(cat /tmp/typed.json)
if python3 -c '
import json, sys
s = json.load(open("/tmp/typed.json"))
sys.exit(0 if s["text"] == "halloa" and s["clicks"] == [[640, 500]] else 1)'; then
    pass "control: keysyms, a keycode and a click at 640,500 arrive in the pupil's window ($typed)"
else
    fail "control: $typed ($(summary "$out/view-control.txt"))"
fi
[ "$controlled" = "b true" ] && [ "$(prop Controlled)" = "b false" ] &&
    pass "Controlled is true while a view controls, false afterwards" ||
    fail "Controlled while controlling: $controlled, afterwards: $(prop Controlled)"

# A key held when the view ends is let go: the next letters are not capitals.
rfbprobe client "$out/school_key" r204-07 47100 control 3 "$out/view-held" 1:down:ffe1 > /dev/null 2>&1 || true
rfbprobe client "$out/school_key" r204-07 47100 control 4 "$out/view-after" 2:type:abc > /dev/null 2>&1 || true
sleep 1
[ "$(typed_text /tmp/typed.json)" = "halloaabc" ] &&
    pass "a Shift held when the view ended was let go (then \"abc\": $(typed_text /tmp/typed.json))" ||
    fail "held key: $(cat /tmp/typed.json)"

# Locked: no input reaches the screen, also in mode control.
peer lock-control lock wait:1
rfbprobe client "$out/school_key" r204-07 47100 control 6 "$out/view-locked" 2:type:xxx 3:keycode:30 > /dev/null 2>&1 &
viewer=$!
sleep 4
locked_controlled=$(prop Controlled)
wait "$viewer" || true
peer unlock-control unlock wait:1
sleep 1
[ "$(typed_text /tmp/typed.json)" = "halloaabc" ] && [ "$locked_controlled" = "b false" ] &&
    grep -q "large view opened (control) while locked" "$out/daemon.log" &&
    pass "locked: control is refused (Controlled false, the keys reach nothing, logged)" ||
    fail "locked: Controlled $locked_controlled, text $(cat /tmp/typed.json)"
# (The cover took the focus; a click gives it back to the window.)
rfbprobe client "$out/school_key" r204-07 47100 control 4 "$out/view-unlocked" 1:click:640,500 2:type:ok \
    > /dev/null 2>&1 || true
sleep 1
[ "$(typed_text /tmp/typed.json)" = "halloaabcok" ] && pass "after unlocking, control works again (a click, \"ok\")" ||
    fail "after unlocking: $(cat /tmp/typed.json)"

# A view that opens while the capture agent of a controlling device that just
# left still ends (stopped here, so that it surely does): it gets the next one.
for _ in $(seq 50); do pgrep -f "^/usr/bin/python3 -I $libexec/goldfish-classroom-capture" > /dev/null || break; sleep 0.1; done
peer before-ending wait:3 &
viewer=$!
sleep 2
ending=$(pgrep -f "^/usr/bin/python3 -I $libexec/goldfish-classroom-capture" || true)
kill -STOP $ending || true
wait "$viewer" || true
rfbprobe client "$out/school_key" r204-07 47100 watch 6 "$out/view-ending" > "$out/view-ending.txt" 2>&1 &
viewer=$!
sleep 1.5
kill -CONT $ending || true
wait "$viewer" || true
[ -n "$ending" ] && grep -q '"width": 1280' "$out/view-ending.txt" && ! grep -q "large view not handed over" "$out/daemon.log" &&
    pass "a view that opens while the capture agent ends gets the next one" ||
    fail "view while the capture agent ends (pid $ending): $(summary "$out/view-ending.txt"); $(grep "not handed over" "$out/daemon.log" || true)"

echo "== control in the app"
rm -f /tmp/typed-app.json
app_view_control() {
    printf '%s\n' 'echo r204-lehrer > /proc/sys/kernel/hostname' \
        "exec env OPEN_VIEW=r204-07 VIEW_MODE=control TYPE=hallo GOLDFISH_CLASSROOM_TEST_STATE=/tmp/app-state.json python3 $src/classroom/tests/app-headless.py 16" > /tmp/app-control.sh
    XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 unshare --uts sh /tmp/app-control.sh 2> "$out/app-control.log" | tail -n 1
}
app_view_control > "$out/app-control.txt" &
app=$!
sleep 7
# The app holds the view in mode control; a window of the pupil comes in
# front of it and gets the keys the app sends.
typing_window /tmp/typed-app.json 12
app_controlled=$(prop Controlled)
sleep 2
rfbprobe client "$out/school_key" r204-07 47100 watch 1 "$out/app-control-screen" > /dev/null 2>&1 || true
wait "$app" || true
view=$(python3 -c 'import json, sys; print(json.dumps(json.load(open(sys.argv[1])).get("view")))' "$out/app-control.txt" 2>&1)
app_typed=$(cat /tmp/typed-app.json 2>/dev/null)
if [ "$app_controlled" = "b true" ] && python3 -c '
import json, sys
v = json.loads(sys.argv[1])
s = json.load(open("/tmp/typed-app.json"))
sys.exit(0 if v["mode"] == "control" and s["text"] == "hallo" and len(s["clicks"]) == 1
         and abs(s["clicks"][0][0] - 640) <= 3 and abs(s["clicks"][0][1] - 400) <= 3 else 1)' "$view"; then
    pass "app, Steuern: keys by keycode and a click in the middle of the picture arrive at 640,400 ($app_typed)"
else
    fail "app, Steuern: Controlled $app_controlled, view $view, typed $app_typed ($out/app-control.log)"
fi

echo "== what the pupil sees"
for p in $(pgrep -f "typing-window.py"); do kill "$p" 2> /dev/null || true; done
sleep 2
rfbprobe client "$out/school_key" r204-07 47100 watch 2 "$out/pupil-watched" > /dev/null 2>&1 || true
rfbprobe client "$out/school_key" r204-07 47100 control 5 "$out/view-notice" > /dev/null 2>&1 &
viewer=$!
sleep 3
rfbprobe client "$out/school_key" r204-07 47100 watch 1 "$out/pupil-controlled" > /dev/null 2>&1 || true
wait "$viewer" || true
watched=$(panel_orange "$out/pupil-watched.png")
controlled=$(panel_orange "$out/pupil-controlled.png")
[ "${controlled:-0}" -gt 300 ] && [ "${watched:-0}" -lt 50 ] &&
    pass "the panel shows the orange \"Fernsteuerung aktiv\" while controlled ($controlled orange pixels), not while watched ($watched) ($out/pupil-controlled.png, $out/pupil-watched.png)" ||
    fail "pupil notice: orange pixels $controlled while controlled, $watched while watched ($out/pupil-controlled.png)"
