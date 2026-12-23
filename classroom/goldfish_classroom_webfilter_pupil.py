"""The block "Webfilter" on a pupil device (goldfish-classroomd, root; used
by goldfish_classroom_controls.py). Three parts:

1. The filter service for the extension classroom-webfilter, which the
   policy of the image installs in Firefox (config/firefox/policies.json).
   The extension asks SERVICE every two seconds what applies and does the
   filtering itself, also for pages that are open already
   (https://github.com/wi-wissen/classroom-webfilter, "The filter service").
   The port is below 1024, so that no program of the pupil can take it.
   The service also runs while the filter is off and then says "off".

2. While the filter is on, only the programs of the school run, so that no
   other browser goes around it: every mount the shared account can write to
   (its home, /tmp, /var/tmp, /dev/shm, its runtime directory, USB sticks)
   gets the flag "noexec" (mount_setattr(2); the home and /var/tmp are no
   mounts of their own and are bound to themselves first). Programs that
   already run from a file that does not belong to root are ended. Flatpaks
   a pupil installed for themselves live in the home and are covered by both.
   Lifting the filter takes the flag away again.

3. Firefox without the extension (its troubleshoot mode switches all
   extensions off) does not call the service: such a Firefox is closed
   while the filter is on, and the state counts it ("webfilter_closed"),
   which the app shows as a message.

What is switched on is kept in STATE_FILE below /run: a restarted daemon goes
on with it, a restart of the device ends it.
"""

import ctypes
import http.server
import json
import os
import pwd
import signal
import threading
import time
import urllib.parse

import goldfish_classroom_webfilter as webfilter

ADDRESS = ("127.0.0.1", 910)
STATE_FILE = "/run/goldfish-classroom/webfilter.json"
WATCH_SECONDS = 3
# How long a Firefox may run before the extension must have called, and how
# long the extension may be silent afterwards.
FIREFOX_START = 60
FIREFOX_SILENT = 20
FIREFOX_NAMES = ("firefox", "firefox-bin")

AT_FDCWD = -100
MOUNT_ATTR_NOEXEC = 0x00000008
MS_BIND = 4096


class MountAttr(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in ("attr_set", "attr_clr", "propagation", "userns_fd")]


libc = ctypes.CDLL(None, use_errno=True)


def log(text):
    print(text, flush=True)


# --- Mounts ----------------------------------------------------------------------------

def mounts():
    """[(id, mount point, is noexec)] of this device."""
    result = []
    with open("/proc/self/mountinfo", encoding="utf-8", errors="surrogateescape") as f:
        for line in f:
            fields = line.split()
            path = fields[4]
            for code, char in (("\\040", " "), ("\\011", "\t"), ("\\012", "\n"), ("\\134", "\\")):
                path = path.replace(code, char)
            result.append((fields[0], path, "noexec" in fields[5].split(",")))
    return result


def set_noexec(path, on):
    attr = MountAttr(attr_set=MOUNT_ATTR_NOEXEC) if on else MountAttr(attr_clr=MOUNT_ATTR_NOEXEC)
    if libc.mount_setattr(AT_FDCWD, os.fsencode(path), 0, ctypes.byref(attr), ctypes.sizeof(attr)) != 0:
        log(f"webfilter: noexec {'on' if on else 'off'} for {path}: {os.strerror(ctypes.get_errno())}")
        return False
    return True


def bind_to_itself(path):
    raw = os.fsencode(path)
    if libc.mount(raw, raw, None, ctypes.c_ulong(MS_BIND), None) != 0:
        log(f"webfilter: bind {path}: {os.strerror(ctypes.get_errno())}")


# --- Processes ---------------------------------------------------------------------------

def processes(uid):
    """[(pid, start time)] of the account UID."""
    result = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            if os.stat(f"/proc/{entry}").st_uid != uid:
                continue
            with open(f"/proc/{entry}/stat", encoding="utf-8", errors="replace") as f:
                result.append((int(entry), f.read().rpartition(")")[2].split()[19]))
        except (OSError, IndexError):
            continue
    return result


def is_foreign(pid):
    """Whether PID runs a program that is not the system's: all files of the
    image and of the apps installed for the device belong to root."""
    try:
        return os.stat(f"/proc/{pid}/exe").st_uid != 0
    except PermissionError:
        return True    # on a file system the account mounted itself (FUSE)
    except OSError:
        return False   # ended meanwhile


def is_firefox(pid):
    """Whether PID is a Firefox itself, not one of its content processes
    (their command line comes in one piece from Firefox's fork server)."""
    try:
        name = os.path.basename(os.readlink(f"/proc/{pid}/exe"))
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return name in FIREFOX_NAMES and b"-contentproc" not in f.read()
    except OSError:
        return False


# --- The filter ----------------------------------------------------------------------------

class Handler(http.server.BaseHTTPRequestHandler):
    timeout = 5

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path != "/state":
            self.send_error(404)
            return
        if "applied" in urllib.parse.parse_qs(url.query, keep_blank_values=True):
            self.server.filter.called = time.monotonic()
        body = json.dumps(self.server.filter.answer()).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True


class Webfilter:
    """GUARD_CLOSED is called (in the watching thread) after a Firefox
    without the extension was closed."""

    def __init__(self, user, guard_closed=lambda: None, address=ADDRESS, state_file=STATE_FILE):
        self.guard_closed = guard_closed
        self.address, self.state_file = address, state_file
        try:
            entry = pwd.getpwnam(user)
            self.uid, self.user = entry.pw_uid, user
            self.home = os.path.realpath(entry.pw_dir)
        except KeyError:
            self.uid = self.home = self.user = None
        self.on = False
        self.settings = webfilter.clean(webfilter.DEFAULT)
        self.revision = 0
        self.closed = 0          # how often a Firefox without the extension was closed
        self.called = 0.0        # when the extension called last
        self.since = 0.0         # when the filter was switched on
        self.flagged = {}        # mount id -> path: what got "noexec" here
        self.failed = set()      # mount ids that cannot be changed (hidden below another mount)
        self.seen = {}           # (pid, start time) of a Firefox -> since when
        self.ended = set()       # (pid, start time) that were asked to end
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.server = None
        self.serve()
        try:
            with open(state_file, encoding="utf-8") as f:
                state = json.load(f)
            self.flagged = dict(state["mounts"])
            settings = webfilter.clean(state["settings"])
        except (OSError, ValueError, KeyError, TypeError):
            settings = None
        if settings:
            self.set(True, settings)
        threading.Thread(target=self.watch, daemon=True).start()

    def serve(self):
        """Starts the service; True if it runs."""
        if self.server is None:
            try:
                self.server = Server(self.address, Handler)
            except OSError as error:
                log(f"webfilter: no service on {self.address[0]}:{self.address[1]}: {error}")
                return False
            self.server.filter = self
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return True

    def answer(self):
        """What the extension gets (version 1 of its protocol)."""
        if not self.on:
            return {"version": 1, "revision": str(self.revision), "mode": "off"}
        mode = self.settings["mode"]
        block = mode == "block"
        return {"version": 1, "revision": str(self.revision), "mode": mode,
                "categories": self.settings["categories"] if block else [],
                "block": self.settings["block"] if block else [],
                "allow": [] if block else self.settings["allow"]}

    def set(self, on, settings=None):
        """Switches the filter; returns whether it is on now."""
        with self.lock:
            on = on and self.serve()
            settings = webfilter.clean(settings) or self.settings
            if on and not self.on:
                self.since = time.monotonic()
            if (on, settings) != (self.on, self.settings):
                self.revision += 1
                log(f"webfilter on: {json.dumps(settings)}" if on else "webfilter off")
            self.settings = settings
            self.on = on
            if on:
                self.bind()
                self.flag()
            else:
                self.unflag()
            self.save()
        self.wake.set()   # ends foreign programs at once
        return on

    def save(self):
        if not self.on:
            try:
                os.unlink(self.state_file)
            except OSError:
                pass
            return
        os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
        tmp = self.state_file + ".new"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"settings": self.settings, "mounts": self.flagged}, f)
        os.replace(tmp, self.state_file)

    # --- Only the school's programs ---

    def places(self):
        """Where the shared account can write, and what is mounted below."""
        return [self.home, "/tmp", "/var/tmp", "/dev/shm", f"/run/user/{self.uid}", f"/run/media/{self.user}"] \
            if self.home else []

    def bind(self):
        points = {path for _id, path, _noexec in mounts()}
        for path in self.places()[:3]:
            if path not in points and os.path.isdir(path):
                bind_to_itself(path)

    def flag(self):
        """"noexec" for all of these places; True if one was new."""
        places = self.places()
        new = False
        for number, path, noexec in mounts():
            if not noexec and number not in self.failed and any(path == place or path.startswith(place + "/") for place in places):
                if set_noexec(path, True):
                    self.flagged[number] = path
                    new = True
                else:
                    self.failed.add(number)
        return new

    def unflag(self):
        for number, path, noexec in mounts():
            if noexec and self.flagged.get(number) == path:
                set_noexec(path, False)
        self.flagged = {}
        self.failed = set()

    def end(self, process, why):
        """SIGTERM, at the next look SIGKILL."""
        pid = process[0]
        again = process in self.ended
        self.ended.add(process)
        try:
            os.kill(pid, signal.SIGKILL if again else signal.SIGTERM)
        except OSError:
            return
        if not again:
            log(f"webfilter: process {pid} ended ({why})")

    def watch(self):
        while True:
            self.wake.wait(WATCH_SECONDS if self.on else None)
            self.wake.clear()
            try:
                closed = self.look()
            except OSError as error:
                log(f"webfilter: {error}")
                continue
            if closed:
                self.guard_closed()

    def look(self):
        """One round while the filter is on: new mounts, foreign programs,
        Firefox without the extension. True if such a Firefox was closed."""
        with self.lock:
            if not self.on or self.uid is None:
                self.seen, self.ended = {}, set()
                return False
            if self.flag():
                self.save()
            now = time.monotonic()
            running = processes(self.uid)
            self.ended &= set(running)
            silent = now - max(self.called, self.since) > FIREFOX_SILENT
            seen, closed = {}, False
            for process in running:
                if is_foreign(process[0]):
                    self.end(process, "not a program of the school")
                elif is_firefox(process[0]):
                    seen[process] = self.seen.get(process, now)
                    if silent and now - seen[process] > FIREFOX_START:
                        if process not in self.ended:
                            self.closed += 1
                            closed = True
                        self.end(process, "Firefox without the web filter")
            self.seen = seen
            return closed
