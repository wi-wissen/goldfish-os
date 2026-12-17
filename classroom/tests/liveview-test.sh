# shellcheck shell=bash disable=SC2015
# The large view ("Ansehen") and remote control ("Steuern") of the classroom
# management: sourced by in-container.sh after the app's checks, with its
# helpers (pass, fail, schule, prop, peer) and the pupil side running.

echo "== large view: RFB server and client"
python3 "$src/classroom/tests/rfb-test.py" > "$out/rfb-test.txt" 2>&1 || true
cat "$out/rfb-test.txt"
grep -q "^FAIL" "$out/rfb-test.txt" && failed=1
grep -q "^PASS" "$out/rfb-test.txt" || fail "rfb-test.py did not run ($out/rfb-test.txt)"

rfbprobe() { python3 "$src/classroom/tests/rfb-probe.py" "$@"; }
summary() { tail -n 1 "$1" | python3 -c 'import json, sys; print(json.dumps(json.load(sys.stdin)["summary"]))'; }
# A full-screen window with a text field in schule's session (typing-window.py).
typing_window() { # out seconds
    (schule env WAYLAND_DISPLAY=wayland-0 GDK_DEBUG=no-portals python3 "$src/classroom/tests/typing-window.py" "$1" "$2" \
        > /dev/null 2>&1 &)
    for _ in $(seq 20); do [ -s "$1" ] && break; sleep 0.5; done
    sleep 1
}

# GNOME Shell starts in the overview, where typing goes to its search: one
# Escape through Mutter's RemoteDesktop (test setup only) leaves it.
schule python3 - <<'PY'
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
schule_view=$(schule python3 -c '
import socket
s = socket.socket(socket.AF_UNIX)
try:
    s.connect("/run/goldfish-classroom/view.sock")
    s.sendall(b"{\"cmd\": \"view\", \"mode\": \"watch\"}\n")
    s.settimeout(3)
    print("answer:", s.recv(100) or "closed")
except OSError as error:
    print("refused:", error)' 2>&1)
capture_pid=$(pgrep -u schule -f goldfish-classroom-capture | head -n 1 || true)
listening=$(ss -lxpn 2>/dev/null | grep -c "pid=${capture_pid:-none}," || true)
listening_tcp=$(ss -ltpn 2>/dev/null | grep -c "pid=${capture_pid:-none}," || true)
if grep -q "answer: closed\|refused" <<< "$schule_view" && [ "$listening" = 0 ] && [ "$listening_tcp" = 0 ]; then
    pass "schule cannot open a large view ($schule_view); the capture agent listens on no socket"
else
    fail "schule and the view socket: $schule_view; capture listening: unix $listening tcp $listening_tcp"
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
sys.exit(0 if v and v["mode"] == "watch" and (v["width"], v["height"]) == (1280, 800) and v["updates"] >= 1
         and v["shown"] and not v["ended"] and 0 < v["widget"][1] < 800 else 1)' "$view"; then
    pass "app: the large view shows r204-07 at 1280x800, scaled to the window ($view)"
else
    fail "app: large view $view ($out/app-view.log)"
fi
sleep 1
ended=$(grep -c "large view ended" "$out/daemon.log" || true)
opened=$(grep -c "large view opened" "$out/daemon.log" || true)
[ "$ended" = "$opened" ] && pass "every large view ended with its page or connection ($opened opened, $ended ended)" ||
    fail "large views still open: $opened opened, $ended ended"
