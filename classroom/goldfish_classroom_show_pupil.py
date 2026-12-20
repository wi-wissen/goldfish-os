"""Showing the teacher's screen ("Bildschirm zeigen"): the pupil side, part
of goldfish-classroomd (root).

A controlling device says over its authenticated connection that it shows
its screen and how:
    {"cmd": "show", "mode": "fullscreen"|"window"|"off"}
and opens an SSH connection of its own with the command "view show", which
carries RFB with the teacher PC as the server (goldfish_classroom_show.py).
This service hands that connection as a file descriptor to
goldfish-classroom-viewer, which it starts as schule in schule's session.
The viewer listens nowhere and gets no address: without that descriptor it
shows nothing, so schule can neither start a showing nor reach a teacher
PC's screen; and a connection "view show" is only accepted from the SSH
sessions' system user, while a controlling device says that it shows.

    fullscreen  the property Shown is "fullscreen": the Shell extension puts
                its cover over everything, as for the lock (all input ends
                there), with the viewer's picture on it. If the viewer ends
                (schule can end its own process), the cover stays, and the
                teacher PC connects a new one.
    window      a normal window. If the pupil closes it, the showing is
                over for this device (Shown is "" again).

Added to the device's "state" message: "shown": the mode or "". D-Bus:
properties Shown (s) and ShownPid (u, the viewer's process, so that the
extension takes no other window for it). The showing ends with "off", when
the last controlling device disconnects, and with a restart (it lives in
memory only).
"""

import os
import subprocess
import sys

from gi.repository import GLib

sys.path.insert(0, "/usr/lib/goldfish")
import goldfish_classroom as gc  # noqa: E402

VIEWER = gc.LIBEXEC + "/goldfish-classroom-viewer"
PROPERTIES_XML = """
    <property name="Shown" type="s" access="read"/>
    <property name="ShownPid" type="u" access="read"/>"""


def log(text):
    print(text, flush=True)


class Shown:
    def __init__(self, daemon):
        self.daemon = daemon
        self.mode = ""
        self.viewer = None      # the viewer's subprocess.Popen

    # --- D-Bus ------------------------------------------------------------------------

    def get_property(self, name):
        if name == "Shown":
            return GLib.Variant("s", self.mode)
        if name == "ShownPid":
            return GLib.Variant("u", self.viewer.pid if self.viewer else 0)
        return None

    def changed(self):
        connection = self.daemon.connection
        if connection:
            values = {name: self.get_property(name) for name in ("Shown", "ShownPid")}
            connection.emit_signal(None, gc.OBJECT_PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                                   GLib.Variant("(sa{sv}as)", (gc.INTERFACE, values, [])))
        self.daemon.broadcast_state()

    def state(self):
        return {"shown": self.mode}

    # --- From a controlling device --------------------------------------------------------

    def command(self, header):
        """True if HEADER was the command "show"."""
        if header.get("cmd") != gc.SHOW:
            return False
        mode = header.get("mode")
        if mode not in gc.SHOW_MODES:
            self.end()
        elif mode != self.mode:
            self.stop_viewer()
            self.mode = mode
            log(f"the teacher's screen is shown ({mode})")
            self.changed()
        else:
            self.daemon.broadcast_state()
        return True

    def open(self, sock, rest):
        """The connection "view show" came: a viewer for it."""
        if not self.mode:
            log("show refused: no controlling device shows its screen")
            sock.close()
            return
        self.stop_viewer()
        session = self.daemon.session_environment()
        if not session:
            log("show: schule has no session")
            sock.close()
            return
        user, env = session
        sock.setblocking(True)
        env.update({"GOLDFISH_CLASSROOM_FD": str(sock.fileno()), "GOLDFISH_CLASSROOM_REST": rest.hex(),
                    "WAYLAND_DISPLAY": "wayland-0", "LANG": os.environ.get("LANG", "de_DE.UTF-8")})
        try:
            viewer = subprocess.Popen(
                [VIEWER, self.mode], env=env, stdin=subprocess.DEVNULL, pass_fds=(sock.fileno(),),
                user=user.pw_uid, group=user.pw_gid, extra_groups=[],
                cwd=user.pw_dir if os.path.isdir(user.pw_dir) else "/")
        except OSError as error:
            log(f"viewer not started: {error}")
            sock.close()
            return
        sock.close()
        self.viewer = viewer
        GLib.child_watch_add(GLib.PRIORITY_DEFAULT, viewer.pid, self.on_exit, viewer)
        log(f"viewer started (pid {viewer.pid}, {self.mode})")
        self.changed()

    def on_exit(self, pid, status, viewer):
        viewer.returncode = status      # reaped by GLib, not by subprocess
        if viewer is not self.viewer:
            return
        self.viewer = None
        log(f"viewer ended (pid {pid}, status {status})")
        if self.mode == "window":
            # The pupil closed the window (or the teacher PC is gone).
            self.mode = ""
            log("the teacher's screen is no longer shown")
        self.changed()

    def stop_viewer(self):
        viewer, self.viewer = self.viewer, None
        if viewer:
            try:
                os.kill(viewer.pid, 15)
            except ProcessLookupError:
                pass

    def end(self):
        had = bool(self.mode or self.viewer)
        self.stop_viewer()
        self.mode = ""
        if had:
            log("the teacher's screen is no longer shown")
            self.changed()
        else:
            self.daemon.broadcast_state()
