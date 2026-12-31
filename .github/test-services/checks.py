#!/usr/bin/python3
"""Runs in the container of container-test.sh, as root: uses the services the
way the apps and other devices do, with the restrictions of their units."""

import json
import os
import socket
import ssl
import subprocess
import sys
import time

sys.path.insert(0, "/usr/lib/goldfish")
import goldfish_accounts as ga  # noqa: E402
import goldfish_cache as caches  # noqa: E402
import goldfish_classroom as gc  # noqa: E402
import goldfish_server as gs  # noqa: E402

MAIN = "Hauptpasswort-1"       # container-test.sh sets it
failed = 0


def check(ok, text, more=""):
    global failed
    print(("PASS: " if ok else "FAIL: ") + text, flush=True)
    if not ok:
        failed += 1
        print("  ", str(more)[-2000:], flush=True)


def run(*command, **options):
    done = subprocess.run(command, capture_output=True, text=True, timeout=60, **options)
    return done.returncode, done.stdout + done.stderr


def until(what, seconds=30):
    end = time.time() + seconds
    while not (result := what()) and time.time() < end:
        time.sleep(0.5)
    return result


def lines(path, *requests, user=None):
    """The answers of a local socket, one JSON object per line."""
    code = ("import json, socket, sys\ns = socket.socket(socket.AF_UNIX); s.settimeout(60); s.connect(sys.argv[1])\n"
            "f = s.makefile('rw')\n"
            "for r in sys.argv[2:]:\n    f.write(r + '\\n'); f.flush(); print(f.readline(), end='')\n")
    command = [sys.executable, "-c", code, path, *map(json.dumps, requests)]
    if user:
        command = ["runuser", "-u", user, "--", *command]
    status, text = run(*command)
    try:
        return [json.loads(line) for line in text.splitlines()]
    except ValueError:
        return [{"error": f"{status} {text}"}]


def admin(command, **request):
    return lines("/run/goldfish-server/admin.sock", {"command": command, **request})[0]


def active(*units):
    return run("systemctl", "is-active", *units)[1].split() == ["active"] * len(units)


def new_errors(unit):
    """What the journal says about a refusal of the kernel or of systemd."""
    text = run("journalctl", "-b", "--no-pager", "-o", "cat", "-u", unit)[1]
    words = ("Read-only file system", "Operation not permitted", "Permission denied", "Traceback",
             "Failed at step", "Operation not supported")
    return [line for line in text.splitlines() if any(w in line for w in words) and "pids.max" not in line]


# --- The school server and its containers -------------------------------------------
units = ("goldfish-server.service", "goldfish-samba.service", "goldfish-cache-zot.service", "goldfish-cache-nginx.service")
check(until(lambda: active(*units), 60), "the school server, Samba, zot and nginx run", run("systemctl", "status", *units)[1])
check(os.path.exists("/etc/avahi/services/goldfish-server.service") and os.path.islink("/run/goldfish-server/goldfish-server-app"),
      "the server is announced and its app shows")

with open(gs.CERT, encoding="ascii") as f:
    pem = f.read()
fingerprint = gs.pem_fingerprint(pem)


def call(path, body, token=None):
    return gs.call("127.0.0.1", fingerprint, pem, "POST", path, body, token=token)


status, _data = call("/v1/pair", {"device_id": "abc123", "name": "r13-01", "password": "falsch"})
check(status == 403, "a wrong main password pairs nothing", status)
status, _data = call("/v1/pair", {"device_id": "abc123", "name": "r13-01", "password": "Adminpasswort-1"})
check(status == 403, "the admin password pairs nothing", status)
status, data = call("/v1/pair", {"device_id": "abc123", "name": "r13-01", "password": MAIN})
check(status == 200 and data.get("token"), "a device pairs with the main password", (status, data))
token = data.get("token", "")

teacher = admin("create_account", first_name="Konrad", last_name="Beispiel", role="teacher", groups=[])
pupil = admin("create_account", first_name="Paula", last_name="Beispiel", role="pupil", groups=[])
check("password" in teacher and "password" in pupil, "the app creates accounts", (teacher, pupil))


def samba(name, password, *commands):
    return run("smbclient", "//127.0.0.1/schule", "-s", "/dev/null", "-U", f"{name}%{password}", "-c", ";".join(commands or ("ls",)))


# This device itself signs in at its own server, as a paired one does.
os.makedirs(gs.CLIENT_DIR, mode=0o700, exist_ok=True)
with open(gs.PAIRED_CERT, "w", encoding="ascii") as f:
    f.write(pem)
gs.write_pairing({"kind": "server", "address": "127.0.0.1", "fingerprint": fingerprint, "token": token})
answers = lines("/run/goldfish-server-session.sock",
                {"command": "signin", "username": "konrad.beispiel", "password": teacher.get("password", "")},
                {"command": "set_password", "new_password": "Ein-gutes-Passwort-7"}, {"command": "state"}, user="guest")
check([a.get("result") for a in answers] == ["change", "ok", "ok"], "a person signs in and sets a password", answers)
print("  ", answers[1] if len(answers) > 1 else answers)
check(os.path.exists("/run/goldfish/server-session.json"), "the session is kept below /run")
check(until(lambda: samba("konrad.beispiel", "Ein-gutes-Passwort-7")[0] == 0, 30),
      "Samba takes the password (podman exec from the service)", samba("konrad.beispiel", "Ein-gutes-Passwort-7")[1])
with open("/tmp/x", "w", encoding="utf-8") as f:
    f.write("hallo")
check(samba("konrad.beispiel", "Ein-gutes-Passwort-7", "put /tmp/x x.txt")[0] == 0, "a file is written to the school folder")

open_one = subprocess.Popen(["smbclient", "//127.0.0.1/schule", "-s", "/dev/null", "-U", "konrad.beispiel%Ein-gutes-Passwort-7"],
                            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def connections():
    return len(json.loads(run("podman", "exec", "goldfish-samba", "smbstatus", "--json")[1] or "{}").get("sessions", {}))


until(lambda: connections() == 1, 15)
account = next(a for a in admin("accounts")["accounts"] if a["username"] == "konrad.beispiel")
admin("reset_password", id=account["id"])
check(until(lambda: connections() == 0, 20), "a reset ends the open connection")
open_one.kill()
check("LOGON_FAILURE" in samba("konrad.beispiel", "Ein-gutes-Passwort-7")[1], "and the old password is refused")

# A full disk: within a minute the service makes /data in the container
# read-only (nsenter), and writable again when there is room.
def container_mount(option):
    options = run("podman", "exec", "goldfish-samba", "grep", " /data ", "/proc/mounts")[1].split()
    return len(options) > 3 and options[3].split(",")[0] == option


size = ga.disk(ga.DATA)[1] - ga.FREE_LIMIT + 200 * 1024 ** 2
subprocess.run(["fallocate", "-l", str(size), "/var/tmp/full"], check=True)
check(until(lambda: admin("status").get("read_only") and container_mount("ro"), 80),
      "a full disk makes the folders read-only, also in the container", admin("status"))
os.remove("/var/tmp/full")
check(until(lambda: not admin("status").get("read_only") and container_mount("rw"), 80),
      "and writable again afterwards", admin("status"))
check(lines("/run/goldfish-server-session.sock", {"command": "signout"}, user="guest")[0].get("result") in ("ok", "signed_out"),
      "the person signs out")


# --- The caches -----------------------------------------------------------------------
def cache(path):
    context = ssl._create_unverified_context()
    with socket.create_connection(("127.0.0.1", 47111), timeout=20) as raw, context.wrap_socket(raw) as s:
        s.sendall(f"GET {path} HTTP/1.1\r\nHost: r12-01:47111\r\nConnection: close\r\n\r\n".encode())
        return s.makefile("rb").readline().decode().split(" ")[1]


def cache_answers():
    try:
        return cache("/status") == "200"
    except (OSError, IndexError):
        return False


check(cache("/status") == "200", "nginx answers on port 47111", run("podman", "logs", "goldfish-cache-nginx")[1])
check(cache("/v2/") == "200", "zot answers behind it")
check(cache(f"/extra-data/{'0' * 64}/x") in ("400", "403", "404"), "the fetcher of the service answers behind it")
status, text = run("podman", "exec", "goldfish-cache-nginx", "su", "-s", "/bin/sh", "nginx", "-c",
                   "touch /var/cache/nginx/apps/t && rm /var/cache/nginx/apps/t && ! touch /usr/t 2>/dev/null")
check(status == 0, "nginx's worker writes its cache and nothing else", text)
check(run("podman", "exec", "goldfish-cache-nginx", "nginx", "-s", "reload")[0] == 0 and cache("/status") == "200", "nginx reloads")

# --- An app source of the school's own, through the cache -------------------------------
# A signed Flatpak repository on this machine. nginx has to trust its certificate.
SOURCE = """
set -eu
mkdir -p /var/tmp/source/app/files /var/tmp/source/app/export /etc/containers/systemd/goldfish-cache-nginx.container.d
cd /var/tmp/source
export GNUPGHOME=$PWD/gpg
mkdir -m 0700 gpg
gpg --batch --quiet --passphrase '' --quick-gen-key test@example.org
printf '[Application]\\nname=org.example.Own\\nruntime=org.example.Platform/x86_64/1\\n' > app/metadata
head -c 300000 /dev/urandom > app/files/data
flatpak build-export --gpg-sign=test@example.org --gpg-homedir=gpg repo app stable
flatpak build-update-repo --gpg-sign=test@example.org --gpg-homedir=gpg repo
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 2 -subj /CN=source -keyout key -out crt \\
    -addext subjectAltName=DNS:127.0.0.1,IP:127.0.0.1 2> /dev/null
cp crt /etc/pki/ca-trust/source/anchors/source.pem
update-ca-trust
printf '[Container]\\nVolume=/var/tmp/source/crt:/etc/ssl/certs/ca-certificates.crt:ro,z\\n' \\
    > /etc/containers/systemd/goldfish-cache-nginx.container.d/test.conf
systemctl daemon-reload
for signed in yes no; do
    printf '[Flatpak Ref]\\nName=org.example.Own\\nBranch=stable\\nUrl=https://127.0.0.1:8443/repo/\\n'
    [ $signed = no ] || printf 'GPGKey=%s\\n' "$(gpg --export | base64 -w0)"
done > both
head -n 5 both > own.flatpakref
sed 's|/repo/|/loose/|' both | tail -n 4 > loose.flatpakref
"""
SERVE = """
import http.server, ssl
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/repo/moved"):
            self.send_response(302); self.send_header("Location", "http://127.0.0.1:8443/repo/config"); self.end_headers()
        elif self.path.startswith("/repo/away"):
            self.send_response(302); self.send_header("Location", "https://127.0.0.1:8443/repo/config"); self.end_headers()
        else:
            super().do_GET()
server = http.server.ThreadingHTTPServer(("127.0.0.1", 8443), Handler)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); context.load_cert_chain("crt", "key")
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
"""


def cache_client(*files):
    return run("/usr/libexec/goldfish-server/goldfish-cache-client", "apps", *files)[1]


def remote_url():
    return dict(line.split()[:2] for line in run("flatpak", "remotes", "--system", "--columns=name,url")[1].splitlines()
                if len(line.split()) > 1).get(own_path, "")


def asked():
    with open("/var/tmp/source/log", encoding="utf-8") as log:
        return sum("GET /repo/objects/" in line or "GET /repo/deltas/" in line for line in log)


def install_own():
    # Without its runtime, and without starting it.
    return run("flatpak", "install", "--system", "--noninteractive", "-y", "--no-deps", "--no-related", own_path, "org.example.Own")


status, text = run("bash", "-c", SOURCE)
check(status == 0, "a signed app source of the test", text)
with open("/var/tmp/source/log", "w", encoding="utf-8") as log:
    source = subprocess.Popen([sys.executable, "-c", SERVE], cwd="/var/tmp/source", stderr=log)
own, loose = "/var/tmp/source/own.flatpakref", "/var/tmp/source/loose.flatpakref"
own_path = caches.source_path("https://127.0.0.1:8443/repo/")
check(cache(f"/{own_path}/summary") == "404", "the cache fetches nothing from a source that is not in the list")
text = cache_client(own, loose)
check(until(lambda: cache_answers() and cache(f"/{own_path}/summary") == "200", 60),
      "a source in the app list of the cache is there right away", text + run("podman", "logs", "goldfish-cache-nginx")[1])
check(cache(f"/{caches.source_path('https://127.0.0.1:8443/loose/')}/summary") == "404", "one without a signature is not", text)
check(cache(f"/{own_path}/away") == "200" and cache(f"/{own_path}/moved") == "502", "a redirect leads only to https")
certificate = caches.cache_certificate()
known = {"name": "r12-01", "address": "r12-01", "room": "r12", "fingerprint": "0" * 64, "certificate": certificate}
os.makedirs(gs.CLIENT_DIR, exist_ok=True)
with open(caches.CACHES, "w", encoding="utf-8") as f:
    json.dump({known["fingerprint"]: known}, f)
caches.apply_trust([known], *caches.image_repository(), print)
text = cache_client(own, loose)
check(remote_url() == f"https://r12-01:47111/{own_path}/", "a device gets it as a remote through the cache", text)
status, text = install_own()
first = asked()
check(status == 0 and first > 0, "Flatpak installs the app through the cache", text)
run("flatpak", "uninstall", "--system", "--noninteractive", "-y", "org.example.Own")
run("ostree", "prune", "--repo=/var/lib/flatpak/repo", "--refs-only")
status, text = install_own()
check(status == 0 and asked() == first, "the second time nothing but the list of apps comes from the source", f"{first} {asked()} {text}")
text = cache_client()
check(remote_url() == "https://127.0.0.1:8443/repo/", "a source that left the list is no longer switched", text)
check(until(lambda: cache_answers() and cache(f"/{own_path}/summary") == "404", 60), "and the cache does not offer it any more", text)
source.kill()

# --- The wallpaper of a signed-in person ------------------------------------------------
answer = lines("/run/goldfish-account-db.sock", {"command": "layout", "layout": None, "phase": "on"}, user="guest")[0]
check("error" not in answer and os.path.exists("/run/goldfish/dconf/goldfish-account"), "the layout of a person is written", answer)

# --- The classroom management ---------------------------------------------------------
check(active("goldfish-classroomd.service", "goldfish-classroom-ssh.socket"), "the classroom management runs",
      run("systemctl", "status", "goldfish-classroomd.service")[1])
probe = "/repo/.github/test-vm/classroom-probe.py"


def on_guests_home():
    """Seen from another process, as programs of the shared account see it."""
    return "noexec" in run("findmnt", "-n", "-o", "OPTIONS", "/var/home/guest")[1]


def classroom(*actions):
    # Not "localhost": sshd shows its host certificate for the device's name.
    return run(sys.executable, probe, "peer", "/etc/goldfish/test_school_key", socket.gethostname(), "47100", "/tmp/out", *actions)[1]


def message(**fields):
    return "send:" + json.dumps(fields)


check(not on_guests_home(), "the home of the shared account runs programs before the web filter")
text = classroom("wait:1", message(cmd="storage", on=True), message(cmd="media", on=True), message(cmd="internet", on=True),
                 message(cmd="webfilter", on=True, settings={"mode": "allow", "sites": ["example.org"]}), "wait:6")
check('"type": "state"' in text, "a teacher's device connects through sshd", text)
print("  ", [line for line in text.splitlines() if '"type": "state"' in line][-1:])
check(os.path.exists("/run/polkit-1/rules.d/05-goldfish-classroom-storage.rules"), "USB sticks are blocked", text)
check(os.path.exists("/run/udev/rules.d/72-goldfish-classroom-media.rules"), "media devices are blocked", text)
check(on_guests_home(), "the web filter reaches the mounts every other program sees",
      run("journalctl", "-b", "-o", "cat", "-u", "goldfish-classroomd")[1])
classroom("wait:1", message(cmd="storage", on=False), message(cmd="media", on=False), message(cmd="internet", on=False),
          message(cmd="webfilter", on=False), "wait:6")
check(not on_guests_home() and not os.path.exists("/run/polkit-1/rules.d/05-goldfish-classroom-storage.rules"),
      "everything is lifted again")

# Power of a teacher PC: the unit starts a timer; it is stopped at once.
open(gc.POWER_MARK, "w").close()
run("systemctl", "start", "goldfish-classroom-power.socket")
with socket.socket(socket.AF_UNIX) as s:
    s.connect(gc.POWER_SOCKET)
    s.sendall(gc.encode({"cmd": "power", "action": "reboot"}))
    s.settimeout(20)
    s.recv(4096)
    check(until(lambda: active("goldfish-classroom-power-action.timer"), 10), "a restart is scheduled for a teacher PC",
          run("journalctl", "-b", "-o", "cat", "-u", "goldfish-classroom-power@*")[1])
run("systemctl", "stop", "goldfish-classroom-power-action.timer")

# What these units start as the shared account and as root, with the
# restrictions of each unit.
for unit, commands in {
    "goldfish-classroomd.service": [["runuser", "-u", "guest", "--", "true"], ["ss", "-K", "-n", "-t", "state", "established", "dst 192.0.2.1"],
                                    ["loginctl", "list-sessions"], ["firewall-cmd", "--state"]],
    "goldfish-classroom-power@1.service": [["runuser", "-u", "guest", "--", "true"], ["loginctl", "list-sessions"]],
}.items():
    path = run("systemctl", "show", "-P", "FragmentPath", unit)[1].strip()
    with open(path, encoding="utf-8") as f:
        keep = [line.strip() for line in f if line.startswith(("Protect", "Private", "Restrict", "NoNew", "Capab", "Lock", "SystemCall"))
                and not line.startswith("RestartSec")]
    for command in commands:
        status, text = run("systemd-run", "--quiet", "--wait", "--pipe", "--collect", *[f"--property={line}" for line in keep], "--", *command)
        check(status == 0, f"{unit}: {' '.join(command)}", text)

# --- Stop and start -------------------------------------------------------------------
run("systemctl", "restart", "goldfish-server.service")
check(until(lambda: active(*units), 60), "after a restart of the service everything runs again")
config = "/etc/goldfish/config/device.json"
with open(config, encoding="utf-8") as f:
    device = json.load(f)
with open(config, "w", encoding="utf-8") as f:
    json.dump({**device, "server": False, "cache": False}, f)
run("systemctl", "stop", "goldfish-server.service")
check(until(lambda: "active" not in run("systemctl", "is-active", *units)[1].split(), 40)
      and not os.path.exists("/etc/avahi/services/goldfish-server.service"),
      "switched off, the containers end and the announcement goes", run("systemctl", "is-active", *units)[1])
for unit in (*units, "goldfish-classroomd.service", "goldfish-server-session@*", "goldfish-account-db@*",
             "goldfish-classroom-ssh@*", "goldfish-classroom-power@*"):
    check(not new_errors(unit), f"{unit}: no refusal in the journal", "\n".join(new_errors(unit)))
print("All checks passed." if not failed else f"{failed} check(s) failed.")
sys.exit(1 if failed else 0)
