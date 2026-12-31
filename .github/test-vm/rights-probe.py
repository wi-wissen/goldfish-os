#!/usr/bin/env python3
"""Checks on a running device which password opens what: the admin password
(account admin) only what belongs to teaching, the main password (root)
everything (SPEC "Accounts", README "The two passwords"). Real polkit, PAM,
logind and shadow-utils; run by rights-test.sh in a container of the image,
and usable in a VM.

    rights-probe.py            as root; the passwords in ADMIN_PW and MAIN_PW.
                               Sets them, opens a session on a text console
                               for admin and one for guest and runs the checks
                               in it. Prints one line per check; exit status 1
                               if one failed
    rights-probe.py --separate the same on a device that already has these
                               two passwords (the VM test)
    rights-probe.py session    inside such a session (started by the above)

Nothing is graphical: polkit asks through its text agent, which takes the
password of the account the rules name, as GNOME's dialog does.
"""

import hashlib
import json
import os
import pty
import re
import select
import subprocess
import sys
import tempfile
import time

APPLY = "/usr/libexec/goldfish/goldfish-apply-setup"
LESSONS = "/usr/libexec/goldfish/goldfish-apply-lessons"
SERVER = "/usr/libexec/goldfish-server/goldfish-server-admin"
SERVER_LESSONS = "/usr/libexec/goldfish-server/goldfish-server-lessons"
ACTIONS = "io.github.wi_wissen.GoldfishOS."
CONSOLES = {"admin": 8, "guest": 9}
LINK, UNLOCK = (f"/usr/libexec/goldfish-classroom/goldfish-classroom-{part}" for part in ("link", "unlock"))
KEY, PUPIL = "/run/goldfish-classroom/key", "/run/goldfish-classroom/pupil"
KEY_FILE = "/etc/goldfish/config/classroom.json"
HOST_CERT = "/etc/goldfish/classroom/host_ed25519_key-cert.pub"
PROMPT = re.compile(rb"(?i)pass(word|wort)[^\n]*: ?$")


def run(*command, **kwargs):
    return subprocess.run(command, capture_output=True, text=True, **kwargs)


def typed(command, *answers, seconds=25):
    """COMMAND on a terminal; each password prompt gets the next of ANSWERS.
    Returns (exit status, what it printed); a prompt without an answer left
    ends it."""
    pid, terminal = pty.fork()
    if pid == 0:
        os.environ["LC_ALL"] = "C.UTF-8"
        os.execvp(command[0], command)
    printed, seen, answers = b"", 0, list(answers)
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if select.select([terminal], [], [], 0.2)[0]:
            try:
                data = os.read(terminal, 4096)
            except OSError:
                break
            if not data:
                break
            printed += data
        elif PROMPT.search(printed[seen:]):
            seen = len(printed)
            if not answers:
                break
            os.write(terminal, answers.pop(0).encode() + b"\n")
    os.close(terminal)
    for _ in range(50):
        done, status = os.waitpid(pid, os.WNOHANG)
        if done:
            return os.waitstatus_to_exitcode(status), printed.decode(errors="replace")
        time.sleep(0.1)
    os.kill(pid, 9)
    os.waitpid(pid, 0)
    return -9, printed.decode(errors="replace")


def klassenraum(password):
    """The app's helper with PASSWORD, told to connect to this device itself:
    (exit status, the types of its messages until the device answered)."""
    with open("/etc/goldfish/config/device.json", encoding="utf-8") as f:
        device = json.load(f)
    name = f"{device['room']}-{device['number']}"
    process = subprocess.Popen(["pkexec", UNLOCK], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL)
    process.stdin.write(password.encode() + b"\n" + json.dumps(
        {"cmd": "connect", "name": name, "address": "127.0.0.1", "port": 47100}).encode() + b"\n")
    process.stdin.flush()
    messages, end, data = [], time.monotonic() + 25, b""
    while time.monotonic() < end and "state" not in messages and "closed" not in messages:
        if select.select([process.stdout], [], [], 0.5)[0]:
            chunk = os.read(process.stdout.fileno(), 65536)
            if not chunk:
                break
            data += chunk
            messages = re.findall(r'"type": ?"([a-z]+)"', data.decode(errors="replace"))
    process.stdin.close()
    return process.wait(10), messages


def session():
    """In the session of admin or guest: a list of [name, passed, detail]."""
    user = os.environ["USER"]
    admin, main = os.environ["ADMIN_PW"], os.environ["MAIN_PW"]
    checks = []
    # First root asks polkit about this session, before a password was typed
    # in it: admin's is remembered for a few minutes (auth_admin_keep).
    while not os.path.exists(os.environ["PROBE_OUT"] + ".go"):
        time.sleep(0.1)

    def check(name, passed, detail=""):
        checks.append([f"{user}: {name}", bool(passed), " ".join(str(detail).split())[-300:]])

    def opens(name, command, password, expected, asked=None):
        code, out = typed(command, password)
        ok = (code == 0) == expected and (asked is None or f"({asked})" in out or f"as: {asked}" in out)
        check(name, ok, f"exit {code}: {out}")

    pkexec = ["pkexec"]
    # What belongs to teaching: the admin password.
    opens("desktop and apps stay closed with a wrong password", pkexec + [LESSONS, "--authorize"], "falsches-passwort", False)
    opens("... and open with the admin password", pkexec + [LESSONS, "--authorize"], admin, True, "admin")
    # The rest: only the main password. GNOME's dialog, too, takes the
    # password of the one account named here.
    opens("Device setup refuses the admin password", pkexec + [APPLY, "--authorize"], admin, False, "root")
    opens("Device setup opens with the main password", pkexec + [APPLY, "--authorize"], main, True, "root")
    opens("the app Schulserver refuses the admin password for everything", pkexec + [SERVER, "backup"], admin, False, "root")
    code, out = typed(pkexec + [LESSONS, "--reset", "classroom"], admin)
    check("the helper of the admin password refuses the school key", code != 0 and "main password" in out, out)
    code, out = typed(pkexec + [LESSONS, "--pair-server", "127.0.0.1", "00" * 32], admin)
    check("... and pairing", code != 0 and "main password" in out, out)
    # Klassenraum: its helper starts without a question, takes the admin
    # password itself and does nothing without it.
    code, out = typed(pkexec + [LINK])
    check("Klassenraum does not start without the password", code == 127 or code == 126, f"{code}: {out}")
    for name, password in (("a wrong password", "falsches-passwort"), ("the main password", main)):
        code, messages = klassenraum(password)
        check(f"Klassenraum does not open with {name}", code == 3 and not messages, f"{code}: {messages}")
    code, messages = klassenraum(admin)
    check("Klassenraum opens with the admin password and connects to this device with the school's key",
          "ready" in messages and "connected" in messages and "state" in messages, f"{code}: {messages}")
    for path in (KEY, KEY_FILE, KEY_FILE + ".cred"):
        try:
            with open(path, "rb"):
                check(f"{path} is not readable", False)
        except (PermissionError, FileNotFoundError):
            pass
    # A root shell.
    opens("su refuses the admin password", ["su", "-c", "id -u"], admin, False)
    opens("sudo refuses the admin password", ["sudo", "id", "-u"], admin, False)
    if user == "admin":
        opens("pkexec refuses the admin password", pkexec + ["/usr/bin/id", "-u"], admin, False, "root")
        opens("run0 refuses the admin password", ["run0", "id", "-u"], admin, False)
        code, out = typed(["su", "-c", "echo uid=$(id -u)."], main)
        check("su opens with the main password", code == 0 and "uid=0." in out, out)
    # The passwords themselves.
    code, out = typed(["passwd"], admin, "Ein-anderes-Passwort", "Ein-anderes-Passwort")
    check("passwd changes nothing", code != 0, f"exit {code}: {out}")
    for name in ("admin", "root"):
        code, out = typed(["busctl", "call", "--system", "org.freedesktop.Accounts",
                           f"/org/freedesktop/Accounts/User{0 if name == 'root' else os.environ['ADMIN_UID']}",
                           "org.freedesktop.Accounts.User", "SetPassword", "ss", "x", ""])
        check(f"Settings > Users changes no password of {name}", code != 0, f"exit {code}: {out}")
    tool = "/run/goldfish/admin/goldfish-update-now"
    check('"Update now" is there for admin only', os.access(tool, os.X_OK) == (user == "admin"))
    state = "/var/lib/goldfish/password-state.json"
    check("only admin reads the hints about the passwords", os.access(state, os.R_OK) == (user == "admin"))
    with open(os.environ["PROBE_OUT"], "w", encoding="utf-8") as f:
        json.dump(checks, f)


def asks(pid, action, *details):
    """polkit's answer for a process of a session: "yes", "no" or "ask"."""
    start = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[19]
    uid = os.stat(f"/proc/{pid}").st_uid
    command = ["pkcheck", "--process", f"{pid},{start},{uid}", "--action-id", action]
    for key, value in details:
        command += ["--detail", key, value]
    return {0: "yes", 2: "ask"}.get(run(*command).returncode, "no")


def boot_menu_takes(password):
    with open("/boot/grub2/user.cfg", encoding="utf-8") as f:
        text = f.read()
    rounds, salt, digest = re.search(r"grub\.pbkdf2\.sha512\.(\d+)\.([0-9A-F]+)\.([0-9A-F]+)", text).groups()
    made = hashlib.pbkdf2_hmac("sha512", password.encode(), bytes.fromhex(salt), int(rounds), len(digest) // 2)
    return made == bytes.fromhex(digest)


def school_key_checks(check, apply, admin):
    """A pupil device gets its name and the school's key; the admin password
    is not typed with them, as on a device installed before."""
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", directory + "/key"], check=True)
        with open(directory + "/key", encoding="ascii") as f:
            private = f.read()
    answer = apply({"device": {"version": 1, "room": "r1", "number": "07"},
                    "classroom": {"version": 1, "private_key": private}})
    check("the pupil device takes the school key", answer.returncode == 0, answer.stderr)

    def stored():
        with open(KEY_FILE, encoding="utf-8") as f:
            return json.load(f)
    if os.path.exists(KEY_FILE + ".cred"):      # with a TPM: test-school-key.py has these checks
        return
    check("... in usable form until the admin password is typed", "private_key" in stored(), sorted(stored()))
    check("... which no service gets", not os.path.exists(KEY) and os.path.exists(PUPIL), os.listdir(os.path.dirname(KEY)))
    answer = apply({"admin": {"version": 1, "password": admin + "!"}})
    check("a new admin password encrypts it", "private_key" not in stored() and "locked_key" in stored(),
          f"{sorted(stored())} {answer.stderr}")
    answer = apply({"admin": {"version": 1, "password": admin}, "current_admin_password": "falsch"})
    check("a wrong password until now changes nothing", answer.returncode == 1, answer.stderr)
    answer = apply({"admin": {"version": 1, "password": admin}, "current_admin_password": admin + "!"})
    check("the right one encrypts the key anew", answer.returncode == 0 and "locked_key" in stored(), answer.stderr)
    before = run("cat", HOST_CERT).stdout
    run("systemctl", "restart", "goldfish-classroom-prepare.service", "goldfish-classroomd.service",
        "goldfish-classroom-ssh.socket")
    check("a restart needs no key: the same host certificate", before and before == run("cat", HOST_CERT).stdout)


def main():
    admin, main_password = os.environ["ADMIN_PW"], os.environ["MAIN_PW"]
    results = []

    def check(name, passed, detail=""):
        results.append(bool(passed))
        print(f"{'ok  ' if passed else 'FAIL'}  {name}" + (f"\n      {detail}" if not passed else ""), flush=True)

    def apply(package):
        return run(APPLY, "-", input=json.dumps(package))
    if "--separate" not in sys.argv:
        # A device installed when there was only the admin password: root gets it.
        run("useradd", "--create-home", "--groups", "wheel", "admin")
        subprocess.run(["chpasswd"], input=f"admin:{admin}\n", text=True, check=True)
        boot = run(APPLY, "--boot")
        groups = run("id", "-nG", "admin").stdout.split()
        code, out = typed(["runuser", "-u", "admin", "--", "su", "-c", "id -u"], admin)
        check("an installed device: root takes over the admin password once, admin leaves wheel",
              "wheel" not in groups and code == 0, f"{groups}, {code}: {out} {boot.stdout} {boot.stderr}")
        answer = apply({"admin": {"version": 1, "root_password": main_password}})
        check("Device setup sets the main password", answer.returncode == 0, answer.stderr)
        run(APPLY, "--boot")
        school_key_checks(check, apply, admin)
    code, out = typed(["runuser", "-u", "admin", "--", "su", "-c", "id -u"], admin)
    check("from then on the admin password opens no root shell, also after the next start", code != 0, out)
    check("the boot menu takes the main password", boot_menu_takes(main_password))
    check("... and not the admin password", not boot_menu_takes(admin))
    check("the same password twice is refused", apply({"admin": {"version": 1, "password": main_password}}).returncode == 1)

    for user, console in CONSOLES.items():
        out = f"/run/rights-probe-{user}.json"
        for path in (out, out + ".go"):
            if os.path.exists(path):
                os.remove(path)
        with open(out, "w"):
            pass
        os.chmod(out, 0o666)
        subprocess.run(["chvt", str(console)], check=True)
        unit = f"rights-probe-{user}"
        run("systemctl", "reset-failed", unit)
        settings = {"USER": user, "ADMIN_PW": admin, "MAIN_PW": main_password, "PROBE_OUT": out, "XDG_SEAT": "seat0",
                    "XDG_VTNR": str(console), "XDG_SESSION_TYPE": "tty",
                    "ADMIN_UID": run("id", "-u", "admin").stdout.strip()}
        subprocess.run(["systemd-run", "--quiet", "--collect", f"--unit={unit}", f"--property=User={user}",
                        "--property=PAMName=login", f"--property=TTYPath=/dev/tty{console}", "--property=StandardInput=tty",
                        *(f"--setenv={key}={value}" for key, value in settings.items()),
                        "python3", os.path.abspath(__file__), "session"], check=True)
        for _ in range(50):
            if run("pgrep", "-u", user, "-f", "rights-probe.py session").stdout:
                break
            time.sleep(0.1)
        pid = run("pgrep", "-u", user, "-f", "rights-probe.py session").stdout.split()[0]
        active = run("loginctl", "--no-legend", "list-sessions").stdout
        # Without a session at the device all of the answers below would be "no".
        check(f"{user}: polkit sees a session at the device", asks(pid, "org.freedesktop.login1.power-off") == "yes"
              or asks(pid, ACTIONS + "lessons-setup") == "ask", active)
        update = [("unit", "goldfish-update.service"), ("verb", "start")]
        expected = {
            "org.freedesktop.systemd1.manage-units": "ask",
            "org.freedesktop.Flatpak.app-install": "yes" if user == "admin" else "no",
            "org.freedesktop.Flatpak.modify-repo": "yes" if user == "admin" else "no",
            "org.projectatomic.rpmostree1.upgrade": "ask" if user == "admin" else "no",
            "org.projectatomic.rpmostree1.repo-refresh": "ask" if user == "admin" else "no",
            "org.projectatomic.rpmostree1.install-uninstall-packages": "ask" if user == "admin" else "no",
            "org.projectatomic.rpmostree1.rollback": "ask" if user == "admin" else "no",
            "org.freedesktop.fwupd.update-internal": "ask" if user == "admin" else "no",
            "org.freedesktop.hostname1.set-static-hostname": "ask",
            "org.freedesktop.NetworkManager.settings.modify.system": "ask" if user == "admin" else "no",
            "org.freedesktop.accounts.user-administration": "ask" if user == "admin" else "no",
            "org.freedesktop.accounts.change-own-password": "no",
            ACTIONS + "device-setup": "ask", ACTIONS + "lessons-setup": "ask",
            ACTIONS + "server": "ask", ACTIONS + "server-lessons": "ask", ACTIONS + "classroom": "no",
            ACTIONS + "classroom-unlock": "yes",
        }
        for action, answer in expected.items():
            check(f"{user}: polkit answers {answer} to {action}", asks(pid, action) == answer, asks(pid, action))
        check(f'{user}: "Update now" needs {"no password" if user == "admin" else "the main password"}',
              asks(pid, "org.freedesktop.systemd1.manage-units", *update) == ("yes" if user == "admin" else "ask"))
        if "--list" in sys.argv:
            for action in run("pkaction").stdout.split():
                print("     ", asks(pid, action), action)
        with open(out + ".go", "w"):
            pass
        found = []
        for _ in range(900):
            time.sleep(0.2)
            try:
                with open(out, encoding="utf-8") as f:
                    found = json.load(f)
                break
            except ValueError:
                continue
        for name, passed, detail in found:
            check(name, passed, detail)
        check(f"{user}: the checks in the session ran", found, run("journalctl", "-u", unit, "-n", "20", "--no-pager").stdout)
    print(f"{sum(results)} of {len(results)} checks passed.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(session() if sys.argv[1:] == ["session"] else main())
