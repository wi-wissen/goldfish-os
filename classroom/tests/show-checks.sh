# shellcheck shell=bash disable=SC2015,SC2034,SC2154 # sourced by in-container.sh: src, out, failed, libexec
# "Bildschirm zeigen": the teacher's screen on the device. Sourced by
# in-container.sh with its helpers (pass, fail, guest, prop) and the pupil
# side running. The teacher is a second headless session in the container
# (user lehrer) whose app Klassenraum runs under another host name; its root
# helper is started through fake-pkexec.py, as pkexec would, and opens the school key
# with the admin password.
# The VM test with three devices is .github/test-vm/classroom-show-test.sh.

echo "== Bildschirm zeigen"
install -m 0755 "$src/classroom/tests/fake-pkexec.py" /usr/local/bin/pkexec
(python3 /usr/local/bin/pkexec serve > "$out/fake-pkexec.log" 2>&1 &)
install -m 0644 "$src/classroom/io.github.wi_wissen.GoldfishOS.ClassroomShow.desktop" /usr/share/applications/
id lehrer > /dev/null 2>&1 || useradd -u 1101 -m lehrer  # 1001 is anna of netdrives-smb-checks.sh
install -d -m 0700 -o lehrer -g lehrer /run/user/1101
lehrer() { runuser -u lehrer -- env XDG_RUNTIME_DIR=/run/user/1101 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1101/bus WAYLAND_DISPLAY=wayland-0 GDK_DEBUG=no-portals "$@"; }
lehrer dbus-daemon --session --address=unix:path=/run/user/1101/bus --fork
(lehrer pipewire > "$out/pipewire-teacher.log" 2>&1 &)
sleep 1
(lehrer wireplumber > "$out/wireplumber-teacher.log" 2>&1 &)
(lehrer env LANG=de_DE.UTF-8 gnome-shell --headless --wayland --virtual-monitor 1280x800 > "$out/shell-teacher.log" 2>&1 &)
for _ in $(seq 40); do
    lehrer gdbus introspect --session -d org.gnome.Mutter.ScreenCast -o /org/gnome/Mutter/ScreenCast > /dev/null 2>&1 && break
    sleep 1
done
show_state=/tmp/show-app-state.json
rm -f $show_state $show_state.cmd
printf '%s\n' 'echo r204-lehrer > /proc/sys/kernel/hostname' \
    "exec runuser -u lehrer -- env XDG_RUNTIME_DIR=/run/user/1101 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1101/bus WAYLAND_DISPLAY=wayland-0 LANG=de_DE.UTF-8 GDK_DEBUG=no-portals PATH=/usr/local/bin:/usr/bin GOLDFISH_CLASSROOM_TEST_STATE=$show_state $libexec/goldfish-classroom" > /tmp/show-app.sh
(unshare --uts sh /tmp/show-app.sh > "$out/show-app.log" 2>&1 &)
show_cmd() { # command [seconds]
    rm -f $show_state.cmd
    lehrer sh -c "echo '$1' > $show_state.cmd"
    sleep "${2:-6}"
}
show_is() { # Python condition on the app's state s["show"]
    python3 -c "import json, sys; s = json.load(open('$show_state'))['show']; sys.exit(0 if ($1) else 1)" 2> /dev/null
}
for _ in $(seq 30); do [ -s $show_state ] && break; sleep 1; done
show_cmd "password $ADMIN_PASSWORD" 1     # a pupil device, like the app-*.py
for _ in $(seq 30); do
    python3 -c "import json, sys; s = json.load(open('$show_state')); sys.exit(0 if s['ready'] and s['devices'].get('r204-07', {}).get('connection') == 'connected' else 1)" 2> /dev/null && break
    sleep 1
done
show_shot() { # name: the device's screen, through its large view
    python3 "$src/classroom/tests/rfb-probe.py" client "$out/school_key" r204-07 47100 watch 4 "$out/$1" > "$out/$1.txt" 2>&1 || true
}

show_cmd "show fullscreen" 9
show_shot show-fullscreen
show_is "s['active'] and s['viewers'] == 1 and s['devices']['r204-07']['shown'] == 'fullscreen'" &&
    [ "$(prop Shown)" = 's "fullscreen"' ] && [ "$(prop ShownPid)" != "u 0" ] &&
    pass "Bildschirm zeigen: the device shows the teacher's screen in full screen, the app reports it ($out/show-fullscreen.png)" ||
    fail "full screen: $(cat $show_state | head -c 600) Shown $(prop Shown)"

old=$(prop ShownPid)
guest pkill -f 'goldfish-classroom-[v]iewer' || true
sleep 1
kept=$(prop Shown)
sleep 6
[ "$kept" = 's "fullscreen"' ] && [ "$(prop ShownPid)" != "u 0" ] && [ "$(prop ShownPid)" != "$old" ] &&
    pass "the viewer ended by guest in full screen: the cover stays and the teacher PC connects a new viewer" ||
    fail "after the viewer ended: Shown $kept, ShownPid $old -> $(prop ShownPid)"

viewer_rc=0
guest env WAYLAND_DISPLAY=wayland-0 "$libexec/goldfish-classroom-viewer" fullscreen > /dev/null 2>&1 || viewer_rc=$?
refused=$(guest python3 -c '
import socket
answers = []
for path in ("/run/goldfish-classroom/view.sock", "/run/user/1101/goldfish-classroom-show.sock"):
    s = socket.socket(socket.AF_UNIX)
    try:
        s.connect(path)
        s.sendall(b"{\"cmd\": \"view\", \"mode\": \"show\"}\n")
        s.settimeout(3)
        answers.append("data" if s.recv(64) else "closed")
    except OSError:
        answers.append("closed")
print(*answers)')
[ "$viewer_rc" = 1 ] && [ "$refused" = "closed closed" ] &&
    pass "guest cannot start a viewer (exit 1) and gets nothing from the view socket or the sending side" ||
    fail "guest: viewer exit $viewer_rc, sockets: $refused"

peer show-lock wait:1 lock wait:1
sleep 1
locked_shown="$(prop Locked) $(prop Shown)"
show_cmd "show end" 4
after="$(prop Locked) $(prop Shown) $(prop ShownPid)"
peer show-unlock wait:1 unlock wait:1
[ "$locked_shown" = 'b true s "fullscreen"' ] && [ "$after" = 'b true s "" u 0' ] && show_is "not s['active']" &&
    ! pgrep -f 'goldfish-classroom-[c]apture --show' > /dev/null &&
    pass "locked while shown: the showing stays; Beenden ends it (no viewer, no sending side), the lock stays" ||
    fail "lock and show: $locked_shown; after Beenden: $after"

show_cmd "show window" 8
show_shot show-window
window="$(prop Shown)"
guest pkill -f 'goldfish-classroom-[v]iewer' || true
sleep 4
# Over for this device only: a device of the room that is not connected now
# (r204-02) gets the window when it comes, so the showing to the room goes on.
[ "$window" = 's "window"' ] && [ "$(prop Shown)" = 's ""' ] && show_is "s['devices']['r204-07']['show'] is None" &&
    pass "Im Fenster zeigen: a window ($out/show-window.png); when it is closed the showing is over for the device and the app says so" ||
    fail "window: $window, after closing $(prop Shown), $(python3 -c "import json; print(json.load(open('$show_state'))['show'])" 2>&1)"
show_cmd "show end" 3

show_cmd "show fullscreen" 8
shown="$(prop Shown)"
pkill -u lehrer -f 'goldfish-classroom$' || true
sleep 4
[ "$shown" = 's "fullscreen"' ] && [ "$(prop Shown)" = 's ""' ] && ! pgrep -f 'goldfish-classroom-[c]apture --show|goldfish-classroom-[v]iewer' > /dev/null &&
    pass "the app closed while showing: the device is back on its own screen, nothing keeps running" ||
    fail "app closed: before $shown, after $(prop Shown), $(pgrep -af 'goldfish-classroom-[cv]' | head -c 300)"
pkill -u lehrer gnome-shell || true
