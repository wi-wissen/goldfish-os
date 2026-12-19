"""The school server and the classroom management (stage S5 of the school
server in docs/SPEC.md): the teacher permission and power control.

On the school server (root, goldfish-server.service and the app's root
helper):

- The school's key of classroom.json acts as an OpenSSH certificate
  authority and never leaves the server. It signs, with ssh-keygen -s:
  a host certificate for each paired device's SSH host key (its device
  name as principal; the device sends the public key with its report), and
  a user certificate for a throw-away key (principal goldfish-classroom,
  valid until the next midnight) when a Lehrer:in is signed in on a paired
  device, or for a teacher PC. The key is written for ssh-keygen only, to a
  folder of root's that is removed at once.
- Each answer to a report carries "classroom": {"public_key",
  "host_key", "host_certificate"}, so the devices trust certificates of the
  school's key without holding it (goldfish-classroom-prepare removes a key
  that came from a stick).
- Power: wake (Wake-on-LAN with the inventory's wired MAC addresses),
  restart and switch off (with a notice on the device for 60 seconds first)
  and "Update jetzt laden", only for devices with an address in one of the
  server's own networks, through the classroom channel (SSH on port 47100
  with the school's key; the device shows a host certificate for its name).

On a paired device (root, goldfish-server-session and goldfish-server-client):

- grant(): makes a throw-away Ed25519 key in /run/goldfish-classroom-teacher
  (root only), has the school server sign it and writes the polkit rule that
  makes this device a teacher PC for the app Klassenraum, to /run. revoke()
  deletes both (sign-out); expire() deletes them once the certificate has
  expired (goldfish-server-classroom-expire.timer, just after midnight); a
  restart empties /run.

The request: POST /v1/classroom/certificate {"public_key", "session"} with
the device's token: the session of a signed-in Lehrer:in on this device
(goldfish_server_accounts), or without a session from a device that
reported the role teacher. 401 not paired or not signed in, 403 not a
Lehrer:in, 404 the server has no classroom.json.
"""

import base64
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timedelta

import goldfish_classroom as gc
import goldfish_config as config

PUBLIC = re.compile(r"^ssh-ed25519 [A-Za-z0-9+/]{68}$")
CERTIFICATE = re.compile(r"^ssh-ed25519-cert-v01@openssh\.com [A-Za-z0-9+/=]{100,4000}$")
NAME = re.compile(r"^[a-z0-9]+-[a-z0-9]+$")
WORK_DIR = "/run/goldfish-server"
POWER_ACTIONS = ("wake", "reboot", "poweroff", "update")
SSH_TIMEOUT = 15


def log(text):
    # stderr: in goldfish-server-session, stdout is the connection.
    print(text, file=sys.stderr, flush=True)


# --- On the school server --------------------------------------------------------------

def school_key():
    """The school's private key of this server's classroom.json, or None."""
    if not os.path.exists(gc.CONFIG):
        return None
    try:
        with open(gc.CONFIG, "rb") as f:
            doc = config.parse("classroom.json", f.read())
        if config.check_document("classroom", doc):
            return None
    except (OSError, config.ConfigError):
        return None
    return "\n".join(line.strip() for line in doc.data["private_key"].strip().splitlines()) + "\n"


def public_key(text=None):
    """The school's public key ("ssh-ed25519 AAAA..."), or None."""
    key = text or school_key()
    return " ".join(config.school_public_key(key).split()[:2]) if key else None


def valid_public(text):
    """TEXT as "ssh-ed25519 <base64>" if it is one Ed25519 public key, else None."""
    parts = str(text or "").split()
    if len(parts) < 2:
        return None
    candidate = f"{parts[0]} {parts[1]}"
    if not PUBLIC.match(candidate):
        return None
    try:
        blob = base64.b64decode(parts[1], validate=True)
    except ValueError:
        return None
    # string "ssh-ed25519" and string of 32 bytes
    if blob[:15] != b"\x00\x00\x00\x0bssh-ed25519" or blob[15:19] != b"\x00\x00\x00\x20" or len(blob) != 51:
        return None
    return candidate


def next_midnight(now=None):
    """The next local midnight (naive local time)."""
    now = now or datetime.now()
    return datetime(now.year, now.month, now.day) + timedelta(days=1)


def sign(public, identity, principal, host=False, valid_before=None, key=None):
    """An OpenSSH certificate of PUBLIC, signed with the school's key; None
    without classroom.json or if ssh-keygen refuses."""
    key = key or school_key()
    public = valid_public(public)
    if not key or not public:
        return None
    os.makedirs(WORK_DIR, mode=0o755, exist_ok=True)
    work = tempfile.mkdtemp(prefix="classroom-ca-", dir=WORK_DIR)   # mode 0700
    try:
        ca = os.path.join(work, "ca")
        fd = os.open(ca, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as f:
            f.write(key)
        subject = os.path.join(work, "subject.pub")
        with open(subject, "w", encoding="ascii") as f:
            f.write(public + "\n")
        command = ["ssh-keygen", "-q", "-s", ca, "-I", identity[:120], "-n", principal]
        if host:
            command.append("-h")
        else:
            # No extensions: the pupil side forces its command and allows no
            # forwarding, terminal or rc file anyway (restrict).
            command += ["-O", "clear"]
        if valid_before is not None:
            command += ["-V", "-5m:" + valid_before.strftime("%Y%m%d%H%M%S")]
        result = subprocess.run(command + [subject], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                timeout=20)
        if result.returncode != 0:
            log(f"ssh-keygen could not sign for {identity}: {result.stderr.strip()}")
            return None
        with open(os.path.join(work, "subject-cert.pub"), encoding="ascii") as f:
            certificate = " ".join(f.read().split()[:2])
        return certificate if CERTIFICATE.match(certificate) else None
    finally:
        shutil.rmtree(work, ignore_errors=True)


def issued_for(name, host_public):
    """What a report's answer carries for the device NAME: the school's
    public key and a host certificate for HOST_PUBLIC; None without
    classroom.json on this server."""
    key = school_key()
    if not key:
        return None
    answer = {"public_key": public_key(key)}
    host = valid_public(host_public)
    if host and NAME.match(str(name)):
        certificate = sign(host, name, name, host=True, key=key)
        if certificate:
            answer.update(host_key=host, host_certificate=certificate)
    return answer


def user_certificate(public, identity):
    """(certificate, valid_before ISO text) of a teacher permission, or None."""
    until = next_midnight()
    certificate = sign(public, identity, gc.CERT_PRINCIPAL, valid_before=until)
    return (certificate, until.astimezone().isoformat(timespec="seconds")) if certificate else None


# --- Power -----------------------------------------------------------------------------

def own_networks():
    """The IPv4 networks of this device's interfaces (loopback left out)."""
    try:
        out = subprocess.run(["ip", "-j", "-4", "addr", "show", "up"], capture_output=True, text=True,
                             timeout=5).stdout
        interfaces = json.loads(out or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    networks = []
    for interface in interfaces:
        if "LOOPBACK" in interface.get("flags", []):
            continue
        for info in interface.get("addr_info", []):
            try:
                networks.append(ipaddress.ip_interface(f"{info['local']}/{info['prefixlen']}").network)
            except (KeyError, ValueError):
                pass
    return networks


def local_address(device, networks):
    """The device's first reported IPv4 address in one of NETWORKS, or None."""
    for text in str(device.get("ip_addresses", "")).split():
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            continue
        if any(address in network for network in networks):
            return str(address)
    return None


def classroom_command(name, address, message, power_only=False):
    """Sends MESSAGE to the device NAME at ADDRESS over the classroom channel
    with the school's key. "ok" once the device answered, else a reason.
    POWER_ONLY (a teacher PC): with a short certificate of the school's key
    for the principal goldfish-power, the only one a teacher PC accepts."""
    if not (os.path.exists(gc.KEY) and os.path.exists(gc.KNOWN_HOSTS)):
        return "no_classroom"
    certificate = []
    if power_only:
        signed = sign(public_key(), "power from the school server", gc.POWER_PRINCIPAL,
                      valid_before=datetime.now() + timedelta(minutes=10))
        if signed is None:
            return "no_classroom"
        os.makedirs(WORK_DIR, mode=0o755, exist_ok=True)
        work = tempfile.mkdtemp(prefix="classroom-power-", dir=WORK_DIR)
        with open(os.path.join(work, "power-cert.pub"), "w", encoding="ascii") as f:
            f.write(signed + "\n")
        certificate = ["-o", "CertificateFile=" + os.path.join(work, "power-cert.pub")]
        try:
            return classroom_ssh(name, address, message, certificate)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return classroom_ssh(name, address, message, certificate)


def classroom_ssh(name, address, message, certificate):
    command = ["ssh", "-F", "none", "-T", "-x", "-a", "-i", gc.KEY, *certificate,
               "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none", "-o", "BatchMode=yes",
               "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={gc.KNOWN_HOSTS}",
               "-o", "GlobalKnownHostsFile=/dev/null", "-o", f"HostKeyAlias={name}",
               "-o", "CheckHostIP=no", "-o", "UpdateHostKeys=no", "-o", "ConnectTimeout=5",
               "-o", "LogLevel=ERROR", "-p", str(gc.SSH_PORT), "-l", gc.SSH_USER, "--", address]
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as error:
        return f"error: {error}"
    timer = threading.Timer(SSH_TIMEOUT, process.kill)
    timer.start()
    try:
        # No overview pictures for this connection: it only gives the command.
        process.stdin.write(gc.encode({"cmd": "pictures", "on": False}) + gc.encode(message))
        process.stdin.flush()
        reader, answered = gc.Reader(), False
        while not answered:
            data = process.stdout.read1(65536)
            if not data:
                break
            answered = any(header.get("type") == "state" for header, _ in reader.feed(data))
        process.stdin.close()
        process.wait()
    except (OSError, gc.ProtocolError):
        answered = False
    finally:
        timer.cancel()
        if process.poll() is None:
            process.kill()
            process.wait()
    if answered:
        return "ok"
    return "unreachable: " + process.stderr.read().decode(errors="replace").strip()[-200:]


def power(devices, action):
    """ACTION for DEVICES (inventory entries): {name: "ok" | reason}.
    Only devices with an address in one of this server's networks."""
    import goldfish_classroom_wol as wol
    networks = own_networks()
    results, threads = {}, []
    for device in devices:
        name = str(device.get("name", ""))
        if not NAME.match(name):
            continue
        address = local_address(device, networks)
        if address is None:
            results[name] = "not_local"
            continue
        if action == "wake":
            macs = [m for m in str(device.get("mac_wired", "")).split() if wol.valid_mac(m)]
            results[name] = "ok" if macs and wol.send_magic(macs) else "no_mac"
            continue
        message = {"cmd": "update"} if action == "update" else {"cmd": "power", "action": action, "notice": True}

        power_only = "teacher" in str(device.get("roles", "")).split()

        def run(name=name, address=address, message=message, power_only=power_only):
            results[name] = classroom_command(name, address, message, power_only)
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        threads.append(thread)
    for thread in threads:
        thread.join(SSH_TIMEOUT + 5)
    for name, result in sorted(results.items()):
        log(f"{action} for {name}: {result}")
    return results


# --- On a paired device -----------------------------------------------------------------

def certificate_info(path):
    """{"principals": [...], "valid_before": datetime or None, "public": "ssh-ed25519 ..."}
    of the user certificate at PATH (ssh-keygen -L), or None."""
    try:
        out = subprocess.run(["ssh-keygen", "-L", "-f", path], capture_output=True, text=True, timeout=10,
                             stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0 or "user certificate" not in out.stdout:
        return None
    lines = out.stdout.splitlines()
    info = {"principals": [], "valid_before": None}
    for index, line in enumerate(lines):
        text = line.strip()
        if text.startswith("Valid:"):
            match = re.search(r"to (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)", text)
            info["valid_before"] = datetime.fromisoformat(match.group(1)) if match else None
        elif text.startswith("Principals:"):
            for following in lines[index + 1:]:
                if not following.startswith(" " * 16):
                    break
                info["principals"].append(following.strip())
    return info


def revoke(kill=True):
    """Ends this device's teacher permission: the throw-away key, its
    certificate, the polkit rule and (where the device holds neither the
    school key nor the key the school server issued) the app's menu entry.
    With KILL, the app's root helper ends with it."""
    had = os.path.exists(gc.TEACHER_DIR)
    shutil.rmtree(gc.TEACHER_DIR, ignore_errors=True)
    keep_app = os.path.exists(gc.KEY) or os.path.exists(gc.SERVER_ISSUED)
    for path in (gc.SESSION_TEACHER_RULE,) + (() if keep_app else (gc.APP_LINK,)):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
    if had and kill and not os.path.exists(gc.KEY):
        # The app's root helper holds open connections: they end too.
        subprocess.run(["pkill", "-TERM", "-f", f"^/usr/bin/python3 -I {gc.LIBEXEC}/goldfish-classroom-link"],
                       capture_output=True)
    if had:
        log("Teacher permission ended.")


def grant(call, session=None, teacher_pc=False, rule=True, kill=True):
    """Gets a teacher permission from the school server. CALL(path, body)
    returns (HTTP status, answer). True if the device holds one now. RULE:
    the polkit rule for the session (not for a teacher PC, which has its own,
    nor for the admin password, which opens the app anyway); KILL: see
    revoke()."""
    revoke(kill=kill)
    os.makedirs(gc.TEACHER_DIR, mode=0o700)
    os.chmod(gc.TEACHER_DIR, 0o700)
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "goldfish-classroom-teacher",
                    "-f", gc.TEACHER_KEY], check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    with open(gc.TEACHER_KEY + ".pub", encoding="ascii") as f:
        public = " ".join(f.read().split()[:2])
    body = {"public_key": public}
    if session:
        body["session"] = session
    try:
        status, answer = call("/v1/classroom/certificate", body)
    except Exception:  # noqa: BLE001 - the caller reports unreachable servers
        revoke(kill=kill)
        raise
    certificate = str(answer.get("certificate", "")) if status == 200 and isinstance(answer, dict) else ""
    if not CERTIFICATE.match(certificate):
        revoke(kill=kill)
        if status not in (403, 404):
            log(f"No teacher permission: the school server answered {status}.")
        return False
    with open(gc.TEACHER_CERT + ".new", "w", encoding="ascii") as f:
        f.write(certificate + "\n")
    os.replace(gc.TEACHER_CERT + ".new", gc.TEACHER_CERT)
    info = certificate_info(gc.TEACHER_CERT)
    if not info or gc.CERT_PRINCIPAL not in info["principals"]:
        revoke(kill=kill)
        log("The school server's certificate is not a teacher permission.")
        return False
    if rule and not teacher_pc:
        # A teacher PC has its rule from goldfish-classroom-prepare (/etc).
        os.makedirs(os.path.dirname(gc.SESSION_TEACHER_RULE), mode=0o755, exist_ok=True)
        with open(gc.SESSION_TEACHER_RULE + ".new", "w", encoding="utf-8") as f:
            f.write(gc.teacher_rule("the school server's device side",
                                    "a Lehrer:in is signed in on this device.\n"
                                    "// Removed at sign-out, at midnight and by a restart."))
        os.chmod(gc.SESSION_TEACHER_RULE + ".new", 0o644)
        os.replace(gc.SESSION_TEACHER_RULE + ".new", gc.SESSION_TEACHER_RULE)
    if os.path.isdir(gc.RUN_DIR) and not os.path.lexists(gc.APP_LINK):
        os.symlink(gc.LIBEXEC + "/goldfish-classroom", gc.APP_LINK)
    log(f"Teacher permission until {answer.get('valid_before', '?')}"
        + (" (teacher PC)." if teacher_pc else "."))
    return True


def expire(now=None):
    """Removes the teacher permission once its certificate has expired.
    True if it was removed."""
    if not os.path.exists(gc.TEACHER_CERT):
        return False
    info = certificate_info(gc.TEACHER_CERT)
    if info and info["valid_before"] and info["valid_before"] > (now or datetime.now()):
        return False
    revoke()
    return True


def holds_permission():
    return os.path.exists(gc.TEACHER_CERT) and not expire()
