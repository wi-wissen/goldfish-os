"""The two passwords that administer a device (root only).

admin   the admin password: what belongs to teaching (background, layout,
        bookmarks, apps, Klassenraum, update now; on the school server the
        devices and the passwords of Schüler:innen). The account has no root
        rights.
root    the main password: everything, also the boot menu.

A device installed before there were two gives root the admin password once
(goldfish-apply-setup). Until one of them is changed they are the same, and
the admin password still opens everything.
"""

import ctypes
import ctypes.util
import hmac
import threading

ADMIN_USER = "admin"
MAIN_USER = "root"
SHADOW = "/etc/shadow"

_crypt = None
_lock = threading.Lock()


def stored_hash(user):
    """The password hash of USER in /etc/shadow; None if no password can
    match (no account, locked, or no password at all)."""
    try:
        with open(SHADOW, encoding="utf-8") as f:
            for line in f:
                fields = line.rstrip("\n").split(":")
                if fields[0] == user and len(fields) > 1:
                    return fields[1] if fields[1] and fields[1][0] not in "!*" else None
    except OSError:
        pass
    return None


def matches(password, stored):
    """True if PASSWORD belongs to the hash STORED (crypt(3))."""
    global _crypt
    if not isinstance(password, str) or not password or len(password) > 1024 or "\0" in password or not stored:
        return False
    with _lock:  # crypt() keeps its result in a static buffer
        if _crypt is None:
            _crypt = ctypes.CDLL(ctypes.util.find_library("crypt") or "libcrypt.so.2", use_errno=True)
            _crypt.crypt.restype = ctypes.c_char_p
            _crypt.crypt.argtypes = (ctypes.c_char_p, ctypes.c_char_p)
        result = _crypt.crypt(password.encode(), stored.encode())
    return result is not None and hmac.compare_digest(result, stored.encode())


def same():
    """True while both accounts have the same password hash: the device took
    the admin password over for root, and neither was changed since."""
    main = stored_hash(MAIN_USER)
    return main is not None and main == stored_hash(ADMIN_USER)
