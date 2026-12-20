"""Secrets at rest on a device, encrypted with its TPM 2.0 where it has one.

A removed disk gives nothing: the files below are encrypted with a key that
never leaves the device's TPM (systemd-creds, --with-key=tpm2, bound to no
PCR, so that firmware, boot loader and system updates change nothing).
Nothing is typed and nothing is asked. A device without a TPM 2.0 keeps the
files in plain form, readable by root only, as before.

This protects against a disk that was taken out of the device. It does not
protect against someone who starts the device itself from another medium:
the boot order and the firmware password are the school's part.

A secret file PATH is stored as PATH + ".cred" (the Base64 text of
systemd-creds, mode 0600) instead of PATH:

    /etc/goldfish/config/classroom.json   the school key
    /etc/goldfish/config/server.json      the school's pairing key
    /var/lib/goldfish/server/pairing.json this device's token
    /etc/goldfish/wifi.nmconnection       the Wi-Fi connection with its
                                          password (only ever as .cred;
                                          goldfish-secrets.service writes it
                                          to /run/NetworkManager/ at boot,
                                          before NetworkManager starts)

If the TPM no longer opens a file (cleared in the firmware, another main
board), the file counts as missing: the device starts as one without it, and
the page USB stick of Device setup brings it back.

Only root can read or write secrets; for everyone else they are missing.
"""

import os
import subprocess
import sys
import tempfile

SUFFIX = ".cred"
CREDS = "/usr/bin/systemd-creds"
TPM_VERSION = "/sys/class/tpm/tpm0/tpm_version_major"
TPM_DEVICE = "/dev/tpmrm0"

# The Wi-Fi connection: NetworkManager's own file where there is no TPM;
# otherwise WIFI_STORE + ".cred" on the disk and WIFI_RUNTIME in memory.
WIFI_PLAIN = "/etc/NetworkManager/system-connections/goldfish-wifi.nmconnection"
WIFI_RUNTIME = "/run/NetworkManager/system-connections/goldfish-wifi.nmconnection"
WIFI_STORE = "/etc/goldfish/wifi.nmconnection"

# The plain files an installed device may still hold from before (encrypted
# at boot by goldfish-secrets.service).
FILES = ("/etc/goldfish/config/classroom.json", "/etc/goldfish/config/server.json",
         "/var/lib/goldfish/server/pairing.json")


def has_tpm():
    """True on a device with a TPM 2.0 the kernel drives."""
    if os.environ.get("GOLDFISH_SECRETS_PLAIN"):  # tests without a device
        return False
    try:
        with open(TPM_VERSION, encoding="ascii") as f:
            return f.read().strip() == "2" and os.path.exists(TPM_DEVICE) and os.path.exists(CREDS)
    except OSError:
        return False


def _name(path):
    return os.path.basename(path)


def _warn(message):
    print(f"Warning: {message}", file=sys.stderr)


def encrypt(name, data):
    """DATA (bytes) encrypted for this device's TPM under NAME, or None if
    that fails."""
    result = subprocess.run([CREDS, "encrypt", "--with-key=tpm2", "--tpm2-pcrs=", f"--name={name}", "-", "-"],
                            input=data, capture_output=True)
    if result.returncode != 0 or not result.stdout.strip():
        _warn(f"the TPM did not encrypt {name}: {result.stderr.decode(errors='replace').strip()}")
        return None
    return result.stdout


def decrypt(name, path):
    """The content (bytes) of the encrypted file PATH made under NAME, or
    None if this device's TPM does not open it."""
    try:
        result = subprocess.run([CREDS, "decrypt", f"--name={name}", path, "-"], capture_output=True)
    except OSError as error:
        _warn(f"{path} cannot be opened: {error}")
        return None
    if result.returncode != 0:
        if os.geteuid() == 0:
            _warn(f"the TPM does not open {path}; it counts as missing: "
                  f"{result.stderr.decode(errors='replace').strip()}")
        return None
    return result.stdout


def _write(path, data, mode):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # A temporary name of its own: two writers of the same file must not
    # move each other's half-written file into place.
    fd, temporary = tempfile.mkstemp(dir=os.path.dirname(path), prefix=os.path.basename(path) + ".")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def _remove(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def _shred(path):
    """Overwrite and remove a plain file. The file system overwrites in
    place, but a disk may keep old blocks elsewhere (an SSD's spare blocks):
    only secrets that never were on the disk in plain form are surely gone."""
    if os.path.exists(path):
        subprocess.run(["shred", "--remove", path], capture_output=True)
        _remove(path)


def exists(path):
    return os.path.exists(path + SUFFIX) or os.path.exists(path)


def read(path):
    """The content (bytes) of the secret file PATH, or None (missing, not
    readable, or not opened by this device's TPM)."""
    if os.path.exists(path + SUFFIX):
        data = decrypt(_name(path), path + SUFFIX)
        if data is not None:
            return data
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def write(path, data, mode=0o600):
    """Store DATA (bytes) as the secret file PATH: encrypted where the
    device has a TPM 2.0, otherwise plain with MODE. Returns True if it was
    encrypted."""
    sealed = encrypt(_name(path), data) if has_tpm() else None
    if sealed is None:
        _write(path, data, mode)
        _remove(path + SUFFIX)
        return False
    _write(path + SUFFIX, sealed, 0o600)
    _shred(path)
    return True


def remove(path):
    _shred(path)
    _remove(path + SUFFIX)


def migrate(path):
    """Encrypt a plain secret file of an installed device. True if done."""
    if not has_tpm() or not os.path.isfile(path):
        return False
    with open(path, "rb") as f:
        data = f.read()
    return write(path, data)


# --- The Wi-Fi connection ------------------------------------------------------------

def wifi_path():
    """The file NetworkManager reads the connection goldfish-wifi from now,
    or None."""
    for path in (WIFI_RUNTIME, WIFI_PLAIN):
        if os.path.exists(path):
            return path
    return None


def _wifi_runtime(data):
    directory = os.path.dirname(WIFI_RUNTIME)
    os.makedirs(directory, mode=0o755, exist_ok=True)
    _write(WIFI_RUNTIME, data, 0o600)
    # A directory made here before NetworkManager's first start gets its
    # SELinux label like one NetworkManager made itself.
    subprocess.run(["restorecon", "-R", os.path.dirname(directory)], capture_output=True)


def wifi_write(text):
    """Store the connection goldfish-wifi (keyfile TEXT with the password).
    The caller reloads NetworkManager's connections."""
    data = text.encode()
    sealed = encrypt(_name(WIFI_STORE), data) if has_tpm() else None
    if sealed is None:
        _write(WIFI_PLAIN, data, 0o600)
        _remove(WIFI_STORE + SUFFIX)
        _remove(WIFI_RUNTIME)
        return False
    _write(WIFI_STORE + SUFFIX, sealed, 0o600)
    _wifi_runtime(data)
    _shred(WIFI_PLAIN)
    return True


def wifi_remove():
    _shred(WIFI_PLAIN)
    _remove(WIFI_STORE + SUFFIX)
    _remove(WIFI_RUNTIME)


def wifi_boot():
    """At boot, before NetworkManager: encrypt a plain connection of an
    installed device, and give NetworkManager the encrypted one in memory.
    Returns what happened as text."""
    done = []
    if has_tpm() and os.path.isfile(WIFI_PLAIN):
        with open(WIFI_PLAIN, "rb") as f:
            data = f.read()
        sealed = encrypt(_name(WIFI_STORE), data)
        if sealed is not None:
            _write(WIFI_STORE + SUFFIX, sealed, 0o600)
            _shred(WIFI_PLAIN)
            done.append("Wi-Fi connection encrypted")
    if os.path.exists(WIFI_STORE + SUFFIX) and not os.path.exists(WIFI_PLAIN):
        data = decrypt(_name(WIFI_STORE), WIFI_STORE + SUFFIX)
        if data is not None:
            _wifi_runtime(data)
            done.append("Wi-Fi connection given to NetworkManager")
        else:
            done.append("Wi-Fi connection not opened by the TPM")
    return done
