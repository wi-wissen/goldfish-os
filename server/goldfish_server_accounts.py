"""The accounts part of goldfish-server (stage S4 of the school server in
docs/SPEC.md): sign-in of persons through Meine Dateien on paired devices,
first passwords and the forced change, the teacher mode, the admin's
commands of the app Schulserver, and Samba in its container.

Everything here runs as root inside goldfish-server.service, only on the
device with the school server role. The store is goldfish_accounts.Store.

The persons' API (HTTPS on port 47110, as the rest of the protocol in
goldfish_server.py): every request carries the paired device's token
("Authorization: Bearer"); the device side is goldfish-server-session,
which keeps the person's session token where the shared account guest
cannot read it.

    POST /v1/account/signin   {"username", "password"}
         -> {"session", "state": "active"|"change", "username", "display_name",
             "role", "drives": [{"name", "share"}] (state "active" only)}
            403 wrong username or password (also an expired first password),
            423 {"seconds"} blocked after 5 wrong attempts for that account on
            this device (for 5 minutes), or after 20 on this device within 5
            minutes, whatever the names; a wrong attempt is answered a second
            later, without holding up the others
    POST /v1/account/password {"session", "new_password", "old_password"}
         state "change" (signed in with a first password): sets the own
         password without the old one -> {"state": "active", "drives"};
         state "active": needs the old password -> {"ok": true}
    POST /v1/account/signout  {"session"}
    POST /v1/classroom/certificate {"session", "public_key"}  role Lehrer:in only:
                              the classroom permission (stage S5, signed in
                              goldfish-server, see goldfish_server_classroom.py)
    POST /v1/teacher/pupils   {"session"}  -> {"pupils": [...]}     role Lehrer:in only
    POST /v1/teacher/reset    {"session", "account"} -> {"password", "expires"}
                              only for an account with the role Schüler:in

A session lives until sign-out, at the latest until midnight; it belongs
to the device that opened it. Any other path under /v1/account/,
/v1/teacher/ or /v1/admin/ is refused (403): the admin's commands come only
over the local socket below.

The admin's commands: a UNIX socket, /run/goldfish-server/admin.sock,
root only (and the peer's uid is checked), one JSON object per line. The
app's root helper (goldfish-server-admin, through polkit with the admin
password) forwards them; see AccountService.admin() for the commands.

Samba: the container goldfish-samba (quadlet unit goldfish-samba.service,
image pinned in the image's containers.lock) reads the sambacc configuration
that this service writes (/var/lib/goldfish-server/samba/config.json, root
only) and the folders (/var/srv/goldfish as /data). After a change the
service runs "samba-container update-config" in the container (users,
groups and shares without a restart); a removed account is also removed
from Samba's passdb (pdbedit -x) and its open connections end.

Full disk: below goldfish_accounts.FREE_LIMIT free on the file system of
/var/srv/goldfish all shares become read-only. Two steps, checked in the
stage: "read only = yes" in the configuration covers new connections
(smbd keeps the old value for an open connection after a reload), and the
container's /data is remounted read-only in its mount namespace, which
covers open connections without dropping them (writes then fail with
"write protected"). Above the limit both are undone.
"""

import hashlib
import hmac
import json
import os
import secrets
import socket
import struct
import subprocess
import tempfile
import threading
import time
from datetime import datetime, timezone

import goldfish_accounts as ga

SESSIONS = ga.STATE_DIR + "/sessions.json"   # root only: hashes of the persons' sessions
ADMIN_SOCKET = "/run/goldfish-server/admin.sock"
CONTAINER = "goldfish-samba"
UNIT = "goldfish-samba.service"
MAX_FAILURES = 5
BLOCK_SECONDS = 300
MAX_DEVICE_FAILURES = 20   # wrong attempts on one device within BLOCK_SECONDS, unknown names included
TICK = 30            # seconds between checks of the free space
SCAN_EVERY = 3600    # seconds between scans of the folders


def log(text):
    print(text, flush=True)


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


# Port 445 is open only while the school server runs (not in the image's
# zone goldfish): runtime rules of firewalld, added when the role starts and
# removed when it stops. goldfish-server.service is PartOf firewalld.service
# (a restart adds them again), and the periodic check adds them after a
# reload of firewalld.
SAMBA_SOURCES = (("ipv4", "10.0.0.0/8"), ("ipv4", "172.16.0.0/12"), ("ipv4", "192.168.0.0/16"),
                 ("ipv6", "fc00::/7"), ("ipv6", "fe80::/10"))


def samba_port(open_it):
    """Opens or closes 445/tcp for the private networks in the zone goldfish
    (one call of firewall-cmd; rules already there or gone are no error)."""
    option = "--add-rich-rule" if open_it else "--remove-rich-rule"
    command = ["firewall-cmd", "--quiet", "--zone=goldfish"]
    for family, source in SAMBA_SOURCES:
        command += [option, f'rule family="{family}" source address="{source}" port port="445" protocol="tcp" accept']
    try:
        subprocess.run(command, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass


def samba_port_open():
    family, source = SAMBA_SOURCES[0]
    rule = f'rule family="{family}" source address="{source}" port port="445" protocol="tcp" accept'
    try:
        return subprocess.run(["firewall-cmd", "--quiet", "--zone=goldfish", "--query-rich-rule", rule],
                              capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return True   # no firewalld: nothing to do


class Samba:
    """The container and its configuration."""

    def __init__(self, store):
        self.store = store
        self.read_only = False
        self.mounted_read_only = None   # (container pid, read-only) last applied

    @staticmethod
    def run(args, **kwargs):
        return subprocess.run(args, capture_output=True, text=True, timeout=120, **kwargs)

    def write_config(self):
        os.makedirs(ga.SAMBA_DIR, mode=0o700, exist_ok=True)
        os.chmod(ga.SAMBA_DIR, 0o700)
        ga.write_private(ga.SAMBA_CONFIG, json.dumps(self.store.samba_config(self.read_only), indent=1))

    def pid(self):
        try:
            result = self.run(["podman", "container", "inspect", "--format", "{{.State.Running}} {{.State.Pid}}",
                               CONTAINER])
        except (OSError, subprocess.SubprocessError):
            return 0
        fields = result.stdout.split()
        return int(fields[1]) if result.returncode == 0 and len(fields) == 2 and fields[0] == "true" else 0

    def start(self):
        """Starts the container (pulls the pinned image the first time)."""
        self.run(["systemctl", "start", "--no-block", UNIT])

    def apply(self, removed=()):
        """The configuration as it is now, in the running container; REMOVED:
        usernames that leave Samba (deleted, or a password reset)."""
        self.write_config()
        if not self.pid():
            return False   # the container reads the configuration when it starts
        result = self.run(["podman", "exec", CONTAINER, "samba-container", "update-config"])
        if result.returncode != 0:
            log(f"Samba: update-config failed: {result.stderr.strip()[-300:]}")
        for name in removed:
            self.run(["podman", "exec", CONTAINER, "pdbedit", "-x", "-u", name])
            self.end_connections(name)
        self.mount_state()
        return result.returncode == 0

    def end_connections(self, username, keep=()):
        """Ends the smbd processes that serve USERNAME (signing in ends at
        once), except those for a device with one of the addresses KEEP."""
        result = self.run(["podman", "exec", CONTAINER, "smbstatus", "--processes", "--json"])
        try:
            sessions = json.loads(result.stdout or "{}").get("sessions", {})
        except ValueError:
            return
        for session in sessions.values():
            if session.get("username") == username and str(session.get("remote_machine")).split("%")[0] not in keep:
                pid = str(session.get("server_id", {}).get("pid", ""))
                if pid.isdigit():
                    self.run(["podman", "exec", CONTAINER, "kill", "-TERM", pid])

    def mount_state(self):
        """The container's /data read-only or writable, as self.read_only says."""
        pid = self.pid()
        if not pid or self.mounted_read_only == (pid, self.read_only):
            return
        option = "ro" if self.read_only else "rw"
        result = self.run(["nsenter", "-t", str(pid), "-m", "mount", "-o", f"remount,bind,{option}", "/data"])
        if result.returncode == 0:
            self.mounted_read_only = (pid, self.read_only)
        else:
            log(f"Samba: /data not remounted {option}: {result.stderr.strip()}")


class AccountService:
    def __init__(self, store_path=ga.STORE, data_dir=ga.DATA, sessions_path=SESSIONS, samba=True):
        self.lock = threading.RLock()
        self.store = ga.Store(store_path, data_dir)
        self.sessions_path = sessions_path
        self.sessions = self._load_sessions()
        # (account id, device id) -> (count, blocked until, last failure), all monotonic
        self.failures = {}
        # device id -> times of its wrong attempts, whatever the username (monotonic)
        self.device_failures = {}
        self.samba = Samba(self.store) if samba else None
        self.usage = self._load_usage()
        self.scanning = False
        self.devices = None   # goldfish-server's list of paired devices

    # --- State ------------------------------------------------------------------------

    def _load_sessions(self):
        try:
            with open(self.sessions_path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_sessions(self):
        moment = datetime.now(timezone.utc)
        self.sessions = {k: v for k, v in self.sessions.items()
                         if (ga.parse_time(v.get("expires")) or moment) > moment}
        ga.write_private(self.sessions_path, json.dumps(self.sessions))

    @staticmethod
    def _load_usage():
        try:
            with open(ga.USAGE, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {"items": [], "time": ""}

    def save(self, removed=()):
        """The store, then Samba (configuration and container)."""
        self.store.save()
        try:
            self.store.ensure_folders()
        except OSError as error:
            log(f"Folders: {error}")
        if self.samba:
            self.samba.apply(removed)

    # --- Start and periodic work --------------------------------------------------------

    def start(self):
        with self.lock:
            self.store.save()
            try:
                self.store.ensure_folders()
            except OSError as error:
                log(f"Folders: {error}")
            self.check_space()
            if self.samba:
                self.samba.write_config()
                self.samba.start()
        threading.Thread(target=self.serve_admin, daemon=True).start()
        threading.Thread(target=self.periodic, daemon=True).start()

    def check_space(self):
        """Read-only below the free-space limit, writable above it."""
        try:
            _total, free = ga.disk(self.store.data_dir)
        except OSError:
            return
        full = free < ga.FREE_LIMIT
        if self.samba and full != self.samba.read_only:
            self.samba.read_only = full
            log("Free space below the limit: all shares are read-only." if full
                else "Free space above the limit again: the shares are writable.")
            self.samba.apply()
        elif self.samba:
            self.samba.mount_state()

    def periodic(self):
        last_scan = 0
        while True:
            time.sleep(TICK)
            if self.samba and not samba_port_open():
                log("Port 445 was closed (firewalld reloaded?); opening it again.")
                samba_port(True)
            with self.lock:
                try:
                    self.check_space()
                    if time.monotonic() - last_scan > SCAN_EVERY:
                        gone = self.store.purge()
                        if gone:
                            log(f"Removed the files of deleted accounts after {ga.KEEP_DELETED_DAYS} days: {', '.join(gone)}")
                            self.store.save()
                except Exception as error:  # keep the thread alive
                    log(f"Periodic check failed: {error}")
            if time.monotonic() - last_scan > SCAN_EVERY:
                last_scan = time.monotonic()
                self.rescan()

    def rescan(self):
        with self.lock:
            if self.scanning:
                return
            self.scanning = True
            store_copy = ga.Store.__new__(ga.Store)
            store_copy.path, store_copy.data_dir = self.store.path, self.store.data_dir
            store_copy.data = json.loads(json.dumps(self.store.data))
        try:
            items = store_copy.scan()
            usage = {"items": items, "time": ga.now()}
            ga.write_private(ga.USAGE, json.dumps(usage, ensure_ascii=False))
            with self.lock:
                self.usage = usage
        except OSError as error:
            log(f"Scan of the folders failed: {error}")
        finally:
            with self.lock:
                self.scanning = False

    # --- Sessions -----------------------------------------------------------------------

    def _new_session(self, account, device, state):
        token = secrets.token_urlsafe(32)
        self.sessions[_digest(token)] = {"account": account["id"], "device": device, "state": state,
                                         "expires": ga.next_midnight()}
        self._save_sessions()
        return token

    def _session(self, data, device):
        token = data.get("session") if isinstance(data, dict) else None
        if not isinstance(token, str) or not token:
            return None, None
        entry = self.sessions.get(_digest(token))
        if not entry or not hmac.compare_digest(entry.get("device", ""), device):
            return None, None
        if (ga.parse_time(entry.get("expires")) or datetime.now(timezone.utc)) <= datetime.now(timezone.utc):
            return None, None
        try:
            return entry, self.store.account(entry["account"])
        except ga.AccountError:
            return None, None

    def _end_sessions(self, account_id, but=None):
        self.sessions = {k: v for k, v in self.sessions.items() if v.get("account") != account_id or v is but}
        self._save_sessions()

    def _addresses(self, device, address):
        """The addresses of DEVICE: the one it asks from, and those of its last report."""
        inventory = (self.devices.inventory(device) if self.devices else None) or {}
        return {address.removeprefix("::ffff:").split("%")[0], *str(inventory.get("ip_addresses", "")).replace(",", " ").split()}

    def remove_device(self, device_id):
        """A device leaves the school (lost, or no longer in use): its
        access, its entry as a cache and the sessions opened on it end at
        once. It can only be paired again."""
        import goldfish_cache
        name = self.devices.remove(device_id) if self.devices and isinstance(device_id, str) else None
        if name is None:
            raise ga.AccountError("Das Gerät gibt es nicht.")
        goldfish_cache.withdraw(device_id)
        self.sessions = {k: v for k, v in self.sessions.items() if v.get("device") != device_id}
        self._save_sessions()
        self.failures = {k: v for k, v in self.failures.items() if k[1] != device_id}
        self.device_failures.pop(device_id, None)
        ga.audit(f"device {name} removed by the admin")
        log(f"Device {name} removed.")
        return {"ok": True, "name": name}

    # Wrong passwords count per account and paired device (decided on 19 Dec 2026): a pupil
    # who types a neighbour's name wrongly blocks that name on their own device only.
    # All wrong attempts on a device count together too, so that names cannot be tried without end.
    # ACCOUNT: None for an unknown name.
    def _blocked(self, account, device):
        _, until, _ = self.failures.get((account["id"], device), (0, 0, 0)) if account else (0, 0, 0)
        times = self.device_failures.get(device, [])
        if len(times) >= MAX_DEVICE_FAILURES:
            until = max(until, times[-MAX_DEVICE_FAILURES] + BLOCK_SECONDS)
        left = until - time.monotonic()
        return int(left) + 1 if left > 0 else 0

    def _failed(self, account, device, device_name):
        now = time.monotonic()
        self.device_failures = {key: recent for key, times in self.device_failures.items()
                                if (recent := [t for t in times if t + BLOCK_SECONDS > now])}
        times = self.device_failures.setdefault(device, [])
        times.append(now)
        if len(times) == MAX_DEVICE_FAILURES:
            log(f"Sign-in on {device_name} blocked after {MAX_DEVICE_FAILURES} wrong attempts "
                f"within {BLOCK_SECONDS // 60} minutes.")
        if account is None:
            return
        # Entries expire: a block when it ends, a count after BLOCK_SECONDS without a failure.
        self.failures = {key: value for key, value in self.failures.items()
                         if value[1] > now or value[2] + BLOCK_SECONDS > now}
        key = (account["id"], device)
        count, until, _ = self.failures.get(key, (0, 0, 0))
        count += 1
        if count >= MAX_FAILURES:
            self.failures[key] = (0, now + BLOCK_SECONDS, now)
            log(f"Account {account['username']} blocked on {device_name} for {BLOCK_SECONDS // 60} minutes "
                f"after {MAX_FAILURES} wrong attempts.")
        else:
            self.failures[key] = (count, until, now)

    def _clear_failures(self, account, device=None):
        """Forget the wrong attempts of an account on one device, or on all devices."""
        self.failures = {key: value for key, value in self.failures.items()
                         if key[0] != account["id"] or (device is not None and key[1] != device)}

    def _person(self, account, extra=None):
        answer = {"username": account["username"], "display_name": self.store.display_name(account),
                  "role": account["role"]}
        answer.update(extra or {})
        return answer

    # --- The persons' API ----------------------------------------------------------------

    def handle(self, path, data, device, device_name="", address=""):
        """One request of a paired device at ADDRESS: (HTTP status, answer)."""
        if data is None:
            return 400, {"error": "bad request"}
        status, answer = self._handle(path, data, device, device_name, address)
        if answer.get("error") == "wrong":
            # Only this request waits: the lock is free again.
            time.sleep(1)
        return status, answer

    def _handle(self, path, data, device, device_name, address):
        with self.lock:
            if path == "/v1/account/signin":
                return self.sign_in(data, device, device_name)
            entry, account = self._session(data, device)
            if account is None:
                return 401, {"error": "not signed in"}
            if path == "/v1/account/password":
                return self.change_password(entry, account, data, device_name, address)
            if path == "/v1/account/signout":
                self.sessions.pop(_digest(data["session"]), None)
                self._save_sessions()
                return 200, {"ok": True}
            if entry["state"] != "active":
                return 403, {"error": "not allowed"}
            if path == "/v1/account/drives":
                return 200, {"drives": self.store.drives(account)}
            if path.startswith("/v1/teacher/") and account["role"] == "teacher":
                if path == "/v1/teacher/pupils":
                    pupils = [{k: info[k] for k in ("id", "display_name", "username", "groups")}
                              for info in (self.store.public(a) for a in self.store.accounts() if a["role"] == "pupil")]
                    pupils.sort(key=lambda p: (p["display_name"].lower(), p["username"]))
                    return 200, {"pupils": pupils, "own_groups": self.store.public(account)["groups"]}
                if path == "/v1/teacher/reset":
                    return self.teacher_reset(account, data, device_name)
            log(f"Refused {path} for {account['username']} ({ga.ROLE_NAMES[account['role']]}) from {device_name}.")
            return 403, {"error": "not allowed"}

    def teacher_permission(self, data, device, device_name=""):
        """Whether DATA's session is a Lehrer:in signed in on DEVICE (stage
        S5: the classroom permission): (200, username), (401, "") not
        signed in, (403, "") another role."""
        with self.lock:
            entry, account = self._session(data, device)
            if account is None:
                return 401, ""
            if entry["state"] != "active" or account["role"] != "teacher":
                log(f"Classroom permission refused for {account['username']} "
                    f"({ga.ROLE_NAMES[account['role']]}) on {device_name}.")
                return 403, ""
            ga.audit(f"classroom permission for {account['username']} (Lehrer:in) on device {device_name}")
            return 200, account["username"]

    def sign_in(self, data, device, device_name):
        username, password = data.get("username"), data.get("password")
        if not isinstance(username, str) or not isinstance(password, str) or len(password) > 1024:
            return 400, {"error": "bad request"}
        account = self.store.by_username(username)
        left = self._blocked(account, device)
        if left:
            log(f"Sign-in of {account['username'] if account else 'an unknown username'} on {device_name} "
                "refused: blocked.")
            return 423, {"error": "locked", "seconds": left}
        if account is None:
            self._failed(None, device, device_name)
            log(f"Sign-in on {device_name} refused: unknown username.")
            return 403, {"error": "wrong"}
        kind = self.store.check_sign_in(account, password)
        if kind is None:
            self._failed(account, device, device_name)
            log(f"Sign-in of {account['username']} on {device_name} refused: wrong password.")
            left = self._blocked(account, device)
            if left:
                return 423, {"error": "locked", "seconds": left}
            return 403, {"error": "wrong"}
        self._clear_failures(account, device)
        if kind == "first":
            # Valid for this one sign-in: it is used up now, whatever happens next.
            account["first_password"] = ""
            account["first_expires"] = None
            self.store.save()
            token = self._new_session(account, device, "change")
            log(f"{account['username']} signed in on {device_name} with the first password; a new one is due.")
            return 200, self._person(account, {"session": token, "state": "change"})
        token = self._new_session(account, device, "active")
        log(f"{account['username']} signed in on {device_name}.")
        return 200, self._person(account, {"session": token, "state": "active",
                                           "drives": self.store.drives(account)})

    def change_password(self, entry, account, data, device_name, address):
        new = data.get("new_password")
        try:
            ga.check_new_password(new)
        except ga.AccountError as error:
            return 400, {"error": "weak", "message": str(error)}
        if entry["state"] == "active":
            left = self._blocked(account, entry["device"])
            if left:
                return 423, {"error": "locked", "seconds": left}
            if not ga.password_matches(data.get("old_password"), account.get("password_hash")):
                self._failed(account, entry["device"], device_name)
                log(f"Password change of {account['username']} on {device_name} refused: wrong old password.")
                return 403, {"error": "wrong"}
        self.store.set_password(account, new)
        entry["state"] = "active"
        # Whoever else is signed in with the old password is signed out: sessions and drives.
        self._end_sessions(account["id"], but=entry)
        self.save()
        if self.samba:
            self.samba.end_connections(account["username"], self._addresses(entry["device"], address))
        log(f"{account['username']} set a new password on {device_name}.")
        return 200, {"ok": True, "state": "active", "drives": self.store.drives(account)}

    def teacher_reset(self, teacher, data, device_name):
        try:
            pupil = self.store.account(data.get("account"))
        except ga.AccountError:
            return 404, {"error": "no such account"}
        if pupil["role"] != "pupil":
            log(f"Refused: {teacher['username']} tried to reset the password of {pupil['username']} "
                f"({ga.ROLE_NAMES[pupil['role']]}) from {device_name}.")
            return 403, {"error": "not allowed"}
        password = self.reset(pupil)
        ga.audit(f"password reset by {teacher['username']} (Lehrer:in, device {device_name}) for {pupil['username']}")
        log(f"Password of {pupil['username']} reset by {teacher['username']} on {device_name}.")
        return 200, {"password": password, "expires": pupil["first_expires"],
                     "display_name": self.store.display_name(pupil)}

    def reset(self, account):
        password = self.store.reset_password(account)
        self._end_sessions(account["id"])
        self._clear_failures(account)          # on all devices
        self.save(removed=[account["username"]])
        return password

    # --- The admin's commands (local socket) ---------------------------------------------

    def serve_admin(self):
        os.makedirs(os.path.dirname(ADMIN_SOCKET), mode=0o755, exist_ok=True)
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        # Closed to everybody else from the first moment, by the folder it is made in. Not by the umask: that belongs to
        # the whole process, and the folders the cache makes at the same time would get no right to be entered.
        with tempfile.TemporaryDirectory(dir=os.path.dirname(ADMIN_SOCKET)) as private:
            new = os.path.join(private, "s")
            server.bind(new)
            os.chmod(new, 0o600)
            server.listen(8)
            os.replace(new, ADMIN_SOCKET)
        while True:
            connection, _ = server.accept()
            threading.Thread(target=self.admin_connection, args=(connection,), daemon=True).start()

    def admin_connection(self, connection):
        with connection:
            _pid, uid, _gid = struct.unpack("3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                                        struct.calcsize("3i")))
            if uid != 0:
                return
            stream = connection.makefile("rw", encoding="utf-8")
            for line in stream:
                try:
                    request = json.loads(line)
                    answer = self.admin(request) if isinstance(request, dict) else {"error": "bad request"}
                except ga.AccountError as error:
                    answer = {"error": str(error)}
                except ValueError:
                    answer = {"error": "bad request"}
                stream.write(json.dumps(answer, ensure_ascii=False) + "\n")
                stream.flush()

    def status(self):
        total, free = ga.disk(self.store.data_dir)
        return {"accounts": len(self.store.accounts()), "groups": len(self.store.data["groups"]),
                "read_only": bool(self.samba and self.samba.read_only), "total": total, "free": free,
                "limit": ga.FREE_LIMIT, "samba": bool(self.samba and self.samba.pid()),
                "pattern": self.store.data["pattern"], "school_write": self.store.data["school_write"]}

    def admin(self, request):
        """The commands of the app (admin mode). Each answers a JSON object;
        a refused change answers {"error": text}."""
        command = request.get("command")
        if command == "usage":
            if request.get("rescan"):
                self.rescan()
            with self.lock:
                return dict(self.usage, **self.status())
        with self.lock:
            store = self.store
            if command == "status":
                return self.status()
            if command == "accounts":
                return {**self.status(), "accounts": [store.public(a) for a in store.accounts()],
                        "groups": [store.public_group(g) for g in store.data["groups"]]}
            if command == "create_account":
                account = store.new_account(request.get("first_name"), request.get("last_name"),
                                            request.get("role"), self._group_ids(request.get("groups", [])))
                self.save()
                ga.audit(f"account {account['username']} created by the admin")
                return {"account": store.public(account), "password": account["first_password"]}
            if command == "update_account":
                account = store.account(request.get("id"))
                if "role" in request:
                    if request["role"] not in ga.ROLES:
                        raise ga.AccountError("Unbekannte Rolle.")
                    account["role"] = request["role"]
                if "groups" in request:
                    account["groups"] = self._group_ids(request["groups"])
                for key in ("first_name", "last_name"):
                    if key in request:
                        account[key] = str(request[key]).strip()[:100]
                removed = []
                if "locked" in request and bool(request["locked"]) != bool(account.get("locked")):
                    account["locked"] = bool(request["locked"])
                    ga.audit(f"account {account['username']} {'locked' if account['locked'] else 'unlocked'} by the admin")
                    if account["locked"]:
                        self._end_sessions(account["id"])
                        removed.append(account["username"])
                self.save(removed=removed)
                return {"account": store.public(account)}
            if command == "remove_device":
                return self.remove_device(request.get("id"))
            if command == "delete_account":
                account = store.account(request.get("id"))
                store.delete_account(account)
                self._end_sessions(account["id"])
                self.save(removed=[account["username"]])
                ga.audit(f"account {account['username']} deleted by the admin; files kept {ga.KEEP_DELETED_DAYS} days")
                log(f"Account {account['username']} deleted.")
                return {"ok": True}
            if command == "reset_password":
                account = store.account(request.get("id"))
                if "role" in request and account["role"] != request["role"]:
                    # The admin password resets only those of Schüler:innen.
                    log(f"Refused: password reset for {account['username']} ({ga.ROLE_NAMES[account['role']]}) "
                        "without the main password.")
                    return {"error": "Dafür ist das Hauptpasswort nötig.", "main_password": True}
                password = self.reset(account)
                ga.audit(f"password reset by the admin for {account['username']}")
                log(f"Password of {account['username']} reset by the admin.")
                return {"password": password, "expires": account["first_expires"],
                        "display_name": store.display_name(account)}
            if command == "password_list":
                rows = store.password_list(request.get("group") or None)
                return {"rows": rows, "with_first": len(rows), "accounts": len(store.accounts())}
            if command in ("import_preview", "import_apply"):
                # A CSV file ("csv"), or the rows of the import from beste.schule
                # ("rows", "groups"; goldfish_bestschule in the app's root helper).
                if request.get("source") == "beste.schule":
                    source, label = "beste.schule", "beste.schule import"
                    rows, groups = ga.check_rows(request.get("rows"), request.get("groups", []))
                else:
                    source, label, groups = "csv", "CSV import", None
                    rows = ga.parse_csv(str(request.get("csv", "")))
                # The word for a kept old group whose name a new one takes, in the app's language.
                old_word = "old" if request.get("old_word") == "old" else "alt"
                if command == "import_preview":
                    preview = self._strip(store.preview(rows, source, groups, old_word=old_word))
                    # Groups no longer in the source: with the size of their folder (last scan).
                    sizes = {i["id"]: i["bytes"] for i in (self.usage or {}).get("items", []) if i["kind"] == "group"}
                    for item in preview["missing_groups"]:
                        item["bytes"] = sizes.get(item["id"])
                    return {"preview": preview, "rows": len(rows)}
                missing = request.get("missing") or ("delete" if request.get("delete_missing") else "keep")
                delete_groups = request.get("delete_groups") or []
                if not isinstance(delete_groups, list):
                    raise ga.AccountError("Unbekannte Einstellung.")
                result = store.apply_import(rows, missing, source, groups, delete_groups, old_word)
                for username in result["locked"]:
                    self._end_sessions(store.by_username(username)["id"])
                self.save(removed=result["deleted"] + result["locked"])
                ga.audit(f"{label} by the admin: {len(result['new'])} new, {len(result['changed'])} changed, "
                         f"{len(result['deleted'])} deleted, {len(result['locked'])} locked, "
                         f"{len(result['deleted_groups'])} groups deleted")
                return {"result": self._strip(result)}
            if command == "export_csv":
                return {"csv": store.export_csv(request.get("separator", ";"))}
            if command == "create_group":
                group = store.new_group(request.get("name"), "group", "manual", folder=request.get("folder", True))
                self.save()
                return {"group": store.public_group(group)}
            if command == "update_group":
                group = store.group(request.get("id"))
                if "folder" in request:
                    group["folder"] = bool(request["folder"])
                if "write" in request:
                    if request["write"] not in ga.WRITE:
                        raise ga.AccountError("Unbekannte Einstellung.")
                    group["write"] = request["write"]
                self.save()
                return {"group": store.public_group(group)}
            if command == "delete_group":
                store.delete_group(store.group(request.get("id")))
                self.save()
                return {"ok": True}
            if command == "set_school_write":
                if request.get("write") not in ga.WRITE:
                    raise ga.AccountError("Unbekannte Einstellung.")
                store.data["school_write"] = request["write"]
                self.save()
                return self.status()
            if command == "set_pattern":
                store.data["pattern"] = ga.check_pattern(request.get("pattern"))
                store.save()
                return self.status()
            if command == "open_folder":
                account = store.account(request.get("id"))
                if account["role"] != "pupil":
                    log(f"Refused to open the folder of {account['username']}: not a Schüler:in.")
                    return {"error": "Nur Ordner von Schüler:innen."}
                ga.audit(f"folder of {account['username']} opened by the admin")
                log(f"The admin opened the folder of {account['username']}.")
                return {"path": os.path.join(store.data_dir, "eigene", account["username"])}
        if command == "fix_folders":
            with self.lock:
                self.store.fix_folders()
                if self.samba:
                    relabel(self.store.data_dir)
            self.rescan()
            log("Folders checked (Mit Ordnern abgleichen).")
            with self.lock:
                return dict(self.usage, **self.status())
        return {"error": "unknown command"}

    def _group_ids(self, names_or_ids):
        ids = []
        for item in names_or_ids or []:
            if any(g["id"] == item for g in self.store.data["groups"]):
                ids.append(item)
            else:
                group = self.store.group_by_name(str(item))
                if group is None:
                    raise ga.AccountError(f"Die Gruppe „{item}“ gibt es nicht.")
                ids.append(group["id"])
        return ids

    @staticmethod
    def _strip(result):
        """The preview without the parsed rows (the app shows the rest)."""
        clean = {}
        for key, items in result.items():
            clean[key] = [{k: v for k, v in item.items() if k not in ("row", "refs")} if isinstance(item, dict) else item
                          for item in items] if isinstance(items, list) else items
        return clean


def relabel(path):
    """The SELinux label the Samba container may use, on files copied in
    directly with another label ("Mit Ordnern abgleichen")."""
    try:
        subprocess.run(["chcon", "-R", "-t", "container_file_t", "-l", "s0", path],
                       capture_output=True, timeout=3600)
    except (OSError, subprocess.SubprocessError):
        pass
