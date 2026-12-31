"""The school's key on a device: who holds it in which form.

/etc/goldfish/config/classroom.json (root only, with a TPM encrypted once
more, see goldfish_secrets) holds

    school_public_key    always
    locked_key    the private key encrypted with the admin password, in the
                  format of OpenSSH (ssh-keygen -p: AES-256, bcrypt with
                  ROUNDS rounds)
    private_key   the usable private key: only on the school server and on a
                  teacher PC. A device that got the key without knowing the
                  admin password keeps it until the password is entered in
                  Klassenraum or the school server sends locked_key.

A pupil device needs the private key for nothing in daily use: it checks
others with the public key and shows CERTIFICATE, its own host certificate,
which is made when the device gets the key or a new name: with the private
key while it is at hand, or by the school server.

Nothing here is a cipher of its own: every step is ssh-keygen's.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

import goldfish_config as config

CONFIG = os.path.join(config.CONFIG_DIR, "classroom.json")
CERTIFICATE = "/etc/goldfish/classroom-host-cert.pub"
HOST_KEY = "/etc/ssh/ssh_host_ed25519_key"
ASKPASS = "/usr/libexec/goldfish/goldfish-askpass"
WORK_DIR = "/run"
ROUNDS = 100


def log(text):
    print(text, file=sys.stderr, flush=True)


# --- What the device holds ---------------------------------------------------------

def load():
    """{"public", "private" or None, "locked" or None}, or None without a
    valid classroom.json (one the TPM does not open counts as missing)."""
    import goldfish_secrets
    text = goldfish_secrets.read(CONFIG)
    if text is None:
        return None
    try:
        doc = config.parse("classroom.json", text)
        problems = config.check_document("classroom", doc)
    except config.ConfigError as error:
        problems = [error]
    if problems:
        log("classroom.json cannot be used: " + "; ".join(str(p) for p in problems))
        return None
    return state_of(doc.data)


def state_of(data):
    """The state of a checked classroom.json."""
    private = config.key_text(data["private_key"]) if data.get("private_key") else None
    public = config.school_public_key(private, "") if private else data["school_public_key"]
    locked = config.key_text(data["locked_key"]) if data.get("locked_key") else None
    return {"public": " ".join(public.split()[:2]), "private": private, "locked": locked}


def save(state):
    data = {"version": config.VERSION, "school_public_key": state["public"]}
    for key, name in (("private", "private_key"), ("locked", "locked_key")):
        if state[key]:
            data[name] = state[key]
    return config.write_secret_file(CONFIG, data)


def usable_here(server=None):
    """True on the devices that keep the usable key: the school server and a
    teacher PC. SERVER: server.json if it is not stored yet."""
    roles = config.effective_roles(config.load_applied("device"), server or config.load_applied("server"))
    return roles["server"] or config.device_role() == "teacher"


# --- Encrypting and opening it ---------------------------------------------------------

def _passphrase(key, password, *options):
    """KEY after ssh-keygen -p with PASSWORD as the answer to its questions,
    or None if it refuses."""
    work = tempfile.mkdtemp(prefix="goldfish-school-key-", dir=WORK_DIR)   # mode 0700, in memory
    try:
        path = os.path.join(work, "key")
        with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as f:
            f.write(key)
        result = subprocess.run(["ssh-keygen", "-q", "-p", *options, "-f", path],
                                env={"PATH": "/usr/bin:/bin", "SSH_ASKPASS": ASKPASS,
                                     "SSH_ASKPASS_REQUIRE": "force", "GOLDFISH_PASSPHRASE": password},
                                stdin=subprocess.DEVNULL, capture_output=True, text=True)
        if result.returncode != 0:
            return None
        with open(path, encoding="ascii") as f:
            return f.read()
    finally:
        shutil.rmtree(work, ignore_errors=True)


def lock(private, password):
    """PRIVATE encrypted with PASSWORD, or None if that failed. The result
    is checked: without an answer to its question ssh-keygen stores the key
    open and reports success."""
    locked = _passphrase(private, password, "-a", str(ROUNDS))
    try:
        if locked and config.parse_locked_key(locked) == config.parse_school_key(private):
            return locked
    except config.KeyFormatError:
        pass
    return None


def unlock(locked, password):
    """The private key in LOCKED, or None: another password."""
    if not password:
        return None
    private = _passphrase(locked, password, "-N", "")
    try:
        if private and config.parse_school_key(private) == config.parse_locked_key(locked):
            return private
    except config.KeyFormatError:
        pass
    return None


# --- The host certificate --------------------------------------------------------------

def device_name():
    device = config.load_applied("device") or {}
    if device.get("room") and device.get("number"):
        return f"{device['room']}-{device['number']}"
    import socket
    return socket.gethostname()


def host_key_valid():
    """Whether the SSH host key and its public half are there and match."""
    try:
        derived = subprocess.run(["ssh-keygen", "-y", "-f", HOST_KEY], capture_output=True, text=True,
                                 stdin=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return derived.returncode == 0 and derived.stdout.split()[:2] == host_public().split()


def host_public():
    try:
        with open(HOST_KEY + ".pub", encoding="utf-8") as f:
            return " ".join(f.read().split()[:2])
    except OSError:
        return ""


def ensure_host_key():
    if host_key_valid():
        return
    # Empty or cut off (power lost while it was written) or missing: sshd
    # could not use it. A new one; the controlling device trusts the
    # certificate, not the key.
    log(f"{HOST_KEY} is missing or damaged: making a new one.")
    for path in (HOST_KEY, HOST_KEY + ".pub"):
        if os.path.lexists(path):
            os.remove(path)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", HOST_KEY],
                   check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)


def certificate_valid(public, path=None):
    """Whether the stored host certificate is for this device's SSH host key
    and name and signed with the school's key PUBLIC (ssh-keygen -L checks
    the signature)."""
    try:
        out = subprocess.run(["ssh-keygen", "-L", "-f", path or CERTIFICATE], capture_output=True, text=True,
                             timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return False
    host = host_public()
    if out.returncode != 0 or not host:
        return False
    text = out.stdout
    principals = re.search(r"Principals: *\n((?: {16,}\S+\n)+)", text)
    return ("host certificate" in text
            and re.search(rf"Public key: \S+ {re.escape(config.public_key_fingerprint(host))}\s", text) is not None
            and re.search(rf"Signing CA: \S+ {re.escape(config.public_key_fingerprint(public))}\s", text) is not None
            and re.search(r"Valid: forever", text) is not None
            and principals is not None and principals.group(1).split() == [device_name()])


def store_certificate(text, public):
    """Keeps TEXT as this device's host certificate if it is one."""
    new = CERTIFICATE + ".new"
    with open(new, "w", encoding="ascii") as f:
        f.write(" ".join(text.split()[:2]) + "\n")
    if not certificate_valid(public, new):
        os.remove(new)
        return False
    os.chmod(new, 0o644)
    os.replace(new, CERTIFICATE)
    return True


def sign_host(private, public):
    """Makes this device's host certificate with the private key."""
    ensure_host_key()
    name = device_name()
    work = tempfile.mkdtemp(prefix="goldfish-school-key-", dir=WORK_DIR)
    try:
        ca, subject = os.path.join(work, "ca"), os.path.join(work, "host.pub")
        with open(os.open(ca, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as f:
            f.write(private)
        with open(subject, "w", encoding="ascii") as f:
            f.write(host_public() + "\n")
        subprocess.run(["ssh-keygen", "-q", "-s", ca, "-h", "-I", name, "-n", name, subject],
                       check=True, stdin=subprocess.DEVNULL)
        with open(os.path.join(work, "host-cert.pub"), encoding="ascii") as f:
            return store_certificate(f.read(), public)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def remove_certificate():
    try:
        os.remove(CERTIFICATE)
    except FileNotFoundError:
        pass


def settled():
    """Whether nothing is missing for the classroom management."""
    state = load()
    return state is None or certificate_valid(state["public"])


# --- For the windows ------------------------------------------------------------------

def report(state):
    """What Device setup may know (goldfish-classroom-prepare writes it,
    readable by all): no secrets."""
    return {"locked": bool(state["locked"]), "private": bool(state["private"]), "usable": usable_here(),
            "certificate": certificate_valid(state["public"])}
